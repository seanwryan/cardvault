"""Import checklist rows from an uploaded XLSX/CSV file into a CardSet catalog."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.card_set import CardSet
from app.models.catalog import CatalogCard, CatalogSet
from app.models.checklist_link import CardChecklistLink
from app.services.checklist_classification import (
    classification_fields,
    identity_key,
    normalize_number,
    normalize_text,
)
from app.services.checklist_file_columns import REQUIRED_ANY_OF, TARGET_FIELDS
from app.services.checklist_file_parse import (
    ParsedWorkbook,
    SheetGrid,
    build_preview_payload,
    parse_upload,
    rows_as_dicts,
)
from app.services.checklist_metadata_inference import (
    apply_inference_to_mapping,
    infer_row_metadata,
)
from app.services import checklist_file_store as token_store


def _json_dumps(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str)


def _metadata_fields_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Build CatalogCard metadata kwargs from a prepared import row."""
    inferred = {}
    if not row.get("metadata_evidence"):
        result = infer_row_metadata(
            card_number=row.get("card_number"),
            player_name=row.get("player_name"),
            team=row.get("team"),
            subset=row.get("subset"),
            parallel=row.get("parallel"),
            variation=row.get("variation"),
            notes=row.get("notes"),
            source_section=row.get("source_section") or row.get("subset"),
            source_sheet=row.get("source_sheet") or row.get("sheet_name"),
            column_values={
                "rookie_card": row.get("rookie_card_raw")
                or (row.get("rookie_card") if isinstance(row.get("rookie_card"), str) else None),
                "autograph": row.get("autograph_raw"),
                "memorabilia": row.get("memorabilia_raw"),
                "print_run": row.get("print_run"),
                "notes": row.get("notes"),
                "parallel": row.get("parallel"),
                "variation": row.get("variation"),
            },
        )
        inferred = apply_inference_to_mapping(result)
    return {
        "rookie_card": bool(row.get("rookie_card", inferred.get("rookie_card", False))),
        "autograph": bool(row.get("autograph", inferred.get("autograph", False))),
        "memorabilia": bool(row.get("memorabilia", inferred.get("memorabilia", False))),
        "variation_name": row.get("variation_name") or inferred.get("variation_name"),
        "insert_name": row.get("insert_name") or inferred.get("insert_name"),
        "card_type": row.get("card_type") or inferred.get("card_type"),
        "is_numbered": bool(row.get("is_numbered", inferred.get("is_numbered", False))),
        "serial_number_limit": row.get("serial_number_limit")
        if row.get("serial_number_limit") is not None
        else inferred.get("serial_number_limit"),
        "print_run_text": row.get("print_run_text") or inferred.get("print_run_text"),
        "source_sheet": row.get("source_sheet") or row.get("sheet_name"),
        "source_section": row.get("source_section") or row.get("subset") or None,
        "source_row": row.get("source_row"),
        "raw_source_values": _json_dumps(row.get("raw_source_values")),
        "metadata_evidence": row.get("metadata_evidence")
        or inferred.get("metadata_evidence"),
        "metadata_confidence": row.get("metadata_confidence")
        or inferred.get("metadata_confidence"),
        "checklist_group": row.get("checklist_group") or inferred.get("checklist_group"),
        "subset_name": row.get("subset_name") or inferred.get("subset_name"),
        "parallel_name": row.get("parallel_name")
        or inferred.get("parallel_name")
        or (row.get("parallel") or None),
        "card_number_normalized": row.get("card_number_normalized"),
        "player_normalized": row.get("player_normalized"),
        "team_normalized": row.get("team_normalized"),
    }


def _build_catalog_card(
    *,
    catalog_set_id: str,
    sport: Sport,
    season: str,
    manufacturer: str,
    product_name: str,
    row: Dict[str, Any],
    variation_override: Optional[str] = None,
) -> CatalogCard:
    meta = _metadata_fields_from_row(row)
    class_fields = classification_fields(
        card_number=row.get("card_number"),
        player_name=row.get("player_name"),
        team=row.get("team"),
        subset=row.get("subset") or "",
        parallel=row.get("parallel") or meta.get("parallel_name") or "",
    )
    for key, value in class_fields.items():
        meta.setdefault(key, value)
    return CatalogCard(
        catalog_set_id=catalog_set_id,
        sport=sport,
        season=season,
        manufacturer=manufacturer,
        product_name=product_name,
        card_number=row.get("card_number") or "",
        player_name=row.get("player_name") or "",
        team=row.get("team"),
        subset=row.get("subset") or "",
        parallel=row.get("parallel") or "",
        notes=row.get("notes"),
        source_record_id=row.get("source_record_id"),
        variation=variation_override
        if variation_override is not None
        else (row.get("variation") or ""),
        **meta,
    )


def _guess_sport(value: Optional[str]) -> Sport:
    text = (value or "").strip().lower()
    if "baseball" in text or text in {"mlb", "base"}:
        return Sport.BASEBALL
    return Sport.BASKETBALL


def _mapping_valid(mapping: Dict[str, Optional[str]]) -> None:
    used: Dict[str, str] = {}
    for field, source in mapping.items():
        if not source:
            continue
        if field not in TARGET_FIELDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown target field: {field}",
            )
        if source in used and used[source] != field:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Column '{source}' is mapped to more than one field. "
                    "Each file column can only map to one CardVault field."
                ),
            )
        used[source] = field
    if not any(mapping.get(field) for field in REQUIRED_ANY_OF):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We could not find a card number or player column. Map at least one of them.",
        )


def _get_mapped(
    row: Dict[str, Optional[str]],
    mapping: Dict[str, Optional[str]],
    field: str,
) -> Optional[str]:
    source = mapping.get(field)
    if not source:
        return None
    value = row.get(source)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _row_identity(
    *,
    source_record_id: Optional[str],
    card_number: Optional[str],
    player_name: Optional[str],
    subset: Optional[str],
    parallel: Optional[str],
) -> Tuple[str, ...]:
    if source_record_id:
        return ("src", normalize_text(source_record_id))
    number = normalize_number(card_number)
    subset_n = normalize_text(subset)
    parallel_n = normalize_text(parallel)
    if number:
        return ("num", number, subset_n, parallel_n)
    return (
        "full",
        number,
        normalize_text(player_name),
        subset_n,
        parallel_n,
    )


def _catalog_identity(row: CatalogCard) -> Tuple[str, ...]:
    return _row_identity(
        source_record_id=row.source_record_id,
        card_number=row.card_number,
        player_name=row.player_name,
        subset=row.subset_name or row.subset,
        parallel=row.parallel_name or row.parallel,
    )


def preview_file_upload(
    db: Session,
    card_set: CardSet,
    upload: UploadFile,
) -> Dict[str, Any]:
    """Parse an uploaded file and return a preview + import_token (no CardSight)."""
    from app.services.checklist_file_analyze import analyze_workbook

    raw = upload.file.read()
    file_name = upload.filename or "checklist.xlsx"
    parsed = parse_upload(raw, file_name=file_name)
    analysis = analyze_workbook(parsed)
    token = token_store.store_preview(
        card_set_id=card_set.id,
        parsed=parsed,
        raw_bytes=raw,
        analysis=analysis,
    )
    payload = build_preview_payload(parsed)
    # Prefer analyzer's canonical sheet in the legacy preview fields.
    if analysis.get("canonical_sheet"):
        payload["selected_sheet"] = analysis["canonical_sheet"]
    if analysis.get("inferred_mapping") and analysis.get("recommended_import_strategy") == "sectioned_sheet":
        payload["suggested_column_mapping"] = {
            "card_number": "Column A",
            "player_name": "Column B",
            "team": "Column C",
            "subset": "Section title",
            "parallel": None,
            "sport": None,
            "year": None,
            "manufacturer": None,
            "brand": None,
            "image_url": None,
            "notes": None,
            "source_record_id": None,
        }
    payload["import_token"] = token
    payload["card_set_id"] = card_set.id
    payload["already_imported"] = bool(card_set.catalog_set_id)
    payload["existing_card_count"] = card_set.checklist_card_count
    # Public analysis (omit bulky prepared_rows)
    public_analysis = {k: v for k, v in analysis.items() if k != "prepared_rows"}
    payload["analysis"] = public_analysis
    return payload


def sheet_preview(
    *,
    card_set_id: str,
    import_token: str,
    sheet_name: str,
    header_row: int,
) -> Dict[str, Any]:
    record = token_store.get_preview(import_token, card_set_id=card_set_id)
    parsed = token_store.parsed_from_record(record)
    sheet = _require_sheet(parsed, sheet_name)
    headers, dicts = rows_as_dicts(sheet, header_row=header_row)
    from app.services.checklist_file_columns import suggest_column_mapping

    mapping = suggest_column_mapping(headers)
    sample = dicts[:8]
    return {
        "sheet_name": sheet_name,
        "header_row": header_row,
        "detected_columns": headers,
        "suggested_column_mapping": mapping,
        "sample_rows": sample,
        "row_count_estimate": len(dicts),
    }


def _require_sheet(parsed: ParsedWorkbook, sheet_name: str) -> SheetGrid:
    for sheet in parsed.sheets:
        if sheet.name == sheet_name:
            return sheet
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Sheet '{sheet_name}' was not found. "
            "Try selecting the checklist sheet from the list."
        ),
    )


def _normalize_import_rows(
    *,
    parsed: ParsedWorkbook,
    sheet_names: Sequence[str],
    header_row: int,
    column_mapping: Dict[str, Optional[str]],
    default_values: Optional[Dict[str, Optional[str]]],
    use_sheet_as_subset: bool,
) -> Dict[str, Any]:
    _mapping_valid(column_mapping)
    defaults = default_values or {}
    rows_read = 0
    rows_valid = 0
    rows_skipped = 0
    invalid_rows = 0
    ambiguous_rows = 0
    prepared: List[Dict[str, Any]] = []
    seen_ids: Dict[Tuple[str, ...], int] = {}
    duplicate_rows = 0

    for sheet_name in sheet_names:
        sheet = _require_sheet(parsed, sheet_name)
        _, dicts = rows_as_dicts(sheet, header_row=header_row)
        for raw in dicts:
            rows_read += 1
            card_number = _get_mapped(raw, column_mapping, "card_number")
            player_name = _get_mapped(raw, column_mapping, "player_name")
            if not card_number and not player_name:
                rows_skipped += 1
                invalid_rows += 1
                continue
            subset = _get_mapped(raw, column_mapping, "subset")
            if not subset and use_sheet_as_subset:
                subset = sheet_name if sheet_name.lower() not in {"sheet1", "sheet 1"} else None
            if not subset:
                subset = defaults.get("subset")
            parallel = _get_mapped(raw, column_mapping, "parallel") or defaults.get(
                "parallel"
            )
            team = _get_mapped(raw, column_mapping, "team") or defaults.get("team")
            sport = _get_mapped(raw, column_mapping, "sport") or defaults.get("sport")
            year = _get_mapped(raw, column_mapping, "year") or defaults.get("year")
            manufacturer = _get_mapped(raw, column_mapping, "manufacturer") or defaults.get(
                "manufacturer"
            )
            brand = _get_mapped(raw, column_mapping, "brand") or defaults.get("brand")
            notes = _get_mapped(raw, column_mapping, "notes")
            image_url = _get_mapped(raw, column_mapping, "image_url")
            source_record_id = _get_mapped(raw, column_mapping, "source_record_id")

            # Card number is required on CatalogCard model — use placeholder only if player present.
            stored_number = card_number or ""
            stored_player = player_name or (f"Card {card_number}" if card_number else "")
            if not stored_player and not stored_number:
                rows_skipped += 1
                invalid_rows += 1
                continue

            identity = _row_identity(
                source_record_id=source_record_id,
                card_number=stored_number or None,
                player_name=stored_player or None,
                subset=subset,
                parallel=parallel,
            )
            if identity in seen_ids:
                duplicate_rows += 1
                seen_ids[identity] += 1
                continue
            seen_ids[identity] = 1

            classed = classification_fields(
                card_number=stored_number or None,
                player_name=stored_player or None,
                team=team,
                subset=subset or "",
                parallel=parallel or "",
            )
            prepared.append(
                {
                    "card_number": stored_number,
                    "player_name": stored_player,
                    "team": team,
                    "subset": subset or "",
                    "parallel": parallel or "",
                    "notes": notes,
                    "image_url": image_url,
                    "source_record_id": source_record_id,
                    "sport": sport,
                    "year": year,
                    "manufacturer": manufacturer,
                    "brand": brand,
                    "sheet_name": sheet_name,
                    "identity": identity,
                    **classed,
                }
            )
            rows_valid += 1

    return {
        "rows_read": rows_read,
        "rows_valid": rows_valid,
        "rows_skipped": rows_skipped,
        "duplicate_rows": duplicate_rows,
        "ambiguous_rows": ambiguous_rows,
        "invalid_rows": invalid_rows,
        "rows": prepared,
        "unique_count": len(prepared),
    }


def _normalized_from_smart_analysis(
    record: Any,
    *,
    default_values: Optional[Dict[str, Optional[str]]] = None,
) -> Dict[str, Any]:
    analysis = getattr(record, "analysis", None) or {}
    prepared = list(analysis.get("prepared_rows") or [])
    if not prepared:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Smart analysis is not available for this upload. "
                "Open advanced settings or upload the file again."
            ),
        )
    defaults = default_values or {}
    rows: List[Dict[str, Any]] = []
    for row in prepared:
        card_number = row.get("card_number") or ""
        player_name = row.get("player_name") or ""
        subset = row.get("subset") or defaults.get("subset") or ""
        parallel = row.get("parallel") or defaults.get("parallel") or ""
        identity = _row_identity(
            source_record_id=row.get("source_record_id"),
            card_number=card_number or None,
            player_name=player_name or None,
            subset=subset,
            parallel=parallel,
        )
        item = dict(row)
        item["identity"] = identity
        item["subset"] = subset
        item["parallel"] = parallel
        if defaults.get("sport") and not item.get("sport"):
            item["sport"] = defaults["sport"]
        if defaults.get("year") and not item.get("year"):
            item["year"] = defaults["year"]
        if defaults.get("manufacturer") and not item.get("manufacturer"):
            item["manufacturer"] = defaults["manufacturer"]
        if defaults.get("brand") and not item.get("brand"):
            item["brand"] = defaults["brand"]
        rows.append(item)
    return {
        "rows_read": int(analysis.get("unique_row_count") or len(rows))
        + int(analysis.get("duplicate_row_count") or 0)
        + int(analysis.get("skipped_note_count") or 0),
        "rows_valid": len(rows),
        "rows_skipped": int(analysis.get("skipped_note_count") or 0),
        "duplicate_rows": int(analysis.get("duplicate_row_count") or 0),
        "ambiguous_rows": 0,
        "invalid_rows": 0,
        "rows": rows,
        "unique_count": len(rows),
    }


def dry_run_import(
    db: Session,
    card_set: CardSet,
    *,
    import_token: str,
    sheet_names: Sequence[str],
    header_row: int,
    column_mapping: Dict[str, Optional[str]],
    import_mode: str,
    duplicate_behavior: str,
    default_values: Optional[Dict[str, Optional[str]]] = None,
    use_sheet_as_subset: bool = True,
    smart_import: bool = False,
) -> Dict[str, Any]:
    if import_mode not in {"replace", "merge"}:
        raise HTTPException(status_code=400, detail="import_mode must be replace or merge")
    if duplicate_behavior not in {"skip", "update", "keep_both"}:
        raise HTTPException(
            status_code=400,
            detail="duplicate_behavior must be skip, update, or keep_both",
        )
    record = token_store.get_preview(import_token, card_set_id=card_set.id)
    if smart_import:
        normalized = _normalized_from_smart_analysis(
            record, default_values=default_values
        )
    else:
        parsed = token_store.parsed_from_record(record)
        normalized = _normalize_import_rows(
            parsed=parsed,
            sheet_names=sheet_names,
            header_row=header_row,
            column_mapping=column_mapping,
            default_values=default_values,
            use_sheet_as_subset=use_sheet_as_subset,
        )
    existing_by_id: Dict[Tuple[str, ...], CatalogCard] = {}
    if card_set.catalog_set_id:
        existing = list(
            db.scalars(
                select(CatalogCard).where(
                    CatalogCard.catalog_set_id == card_set.catalog_set_id
                )
            ).all()
        )
        for row in existing:
            existing_by_id[_catalog_identity(row)] = row

    new_rows = 0
    updated_rows = 0
    skipped_dupes = 0
    for row in normalized["rows"]:
        identity = row["identity"]
        if identity in existing_by_id:
            if import_mode == "replace":
                new_rows += 1  # replace rebuilds
            elif duplicate_behavior == "skip":
                skipped_dupes += 1
            elif duplicate_behavior == "update":
                updated_rows += 1
            else:
                new_rows += 1
        else:
            new_rows += 1

    if import_mode == "replace":
        new_rows = normalized["unique_count"]
        updated_rows = 0
        skipped_dupes = 0

    suggestions = _metadata_suggestions(card_set, normalized["rows"], default_values)
    matching_rows = [
        {
            "card_number": r.get("card_number"),
            "player_name": r.get("player_name"),
            "team": r.get("team"),
            "subset": r.get("subset") or None,
            "subset_name": r.get("subset_name") or r.get("subset") or None,
            "source_section": r.get("source_section") or r.get("subset") or None,
            "parallel": r.get("parallel") or None,
            "checklist_group": r.get("checklist_group"),
        }
        for r in normalized["rows"]
    ]
    return {
        "card_set_id": card_set.id,
        "import_mode": import_mode,
        "duplicate_behavior": duplicate_behavior,
        "rows_read": normalized["rows_read"],
        "rows_valid": normalized["rows_valid"],
        "rows_skipped": normalized["rows_skipped"],
        "new_rows": new_rows,
        "updated_rows": updated_rows,
        "duplicate_rows": normalized["duplicate_rows"] + skipped_dupes,
        "ambiguous_rows": normalized["ambiguous_rows"],
        "invalid_rows": normalized["invalid_rows"],
        "unique_checklist_entries": normalized["unique_count"],
        "metadata_suggestions": suggestions,
        "warnings": list(record.warnings),
        "matching_rows": matching_rows,
        "preview_rows": [
            {
                "card_number": r["card_number"],
                "player_name": r["player_name"],
                "team": r["team"],
                "subset": r["subset"] or None,
                "parallel": r["parallel"] or None,
                "group": r["checklist_group"],
            }
            for r in normalized["rows"][:12]
        ],
    }


def _metadata_suggestions(
    card_set: CardSet,
    rows: List[Dict[str, Any]],
    defaults: Optional[Dict[str, Optional[str]]],
) -> Dict[str, Optional[str]]:
    defaults = defaults or {}

    def first_nonempty(key: str) -> Optional[str]:
        if defaults.get(key):
            return defaults[key]
        for row in rows:
            value = row.get(key)
            if value:
                return str(value)
        return None

    suggestions = {
        "year": None if card_set.year else first_nonempty("year"),
        "sport": None if card_set.sport else first_nonempty("sport"),
        "manufacturer": None if card_set.manufacturer else first_nonempty("manufacturer"),
        "brand": None if card_set.brand else first_nonempty("brand"),
        "expected_card_count": None
        if card_set.expected_card_count is not None
        else str(len(rows)) if rows else None,
    }
    return suggestions


def import_file_checklist(
    db: Session,
    card_set: CardSet,
    *,
    import_token: str,
    sheet_names: Sequence[str],
    header_row: int,
    column_mapping: Dict[str, Optional[str]],
    import_mode: str,
    duplicate_behavior: str = "skip",
    default_values: Optional[Dict[str, Optional[str]]] = None,
    use_sheet_as_subset: bool = True,
    accept_metadata: Optional[Dict[str, bool]] = None,
    source_label: Optional[str] = None,
    smart_import: bool = False,
) -> Dict[str, Any]:
    dry = dry_run_import(
        db,
        card_set,
        import_token=import_token,
        sheet_names=sheet_names,
        header_row=header_row,
        column_mapping=column_mapping,
        import_mode=import_mode,
        duplicate_behavior=duplicate_behavior,
        default_values=default_values,
        use_sheet_as_subset=use_sheet_as_subset,
        smart_import=smart_import,
    )
    record = token_store.get_preview(import_token, card_set_id=card_set.id)
    if smart_import:
        normalized = _normalized_from_smart_analysis(
            record, default_values=default_values
        )
    else:
        parsed = token_store.parsed_from_record(record)
        normalized = _normalize_import_rows(
            parsed=parsed,
            sheet_names=sheet_names,
            header_row=header_row,
            column_mapping=column_mapping,
            default_values=default_values,
            use_sheet_as_subset=use_sheet_as_subset,
        )

    sport = _guess_sport(
        (default_values or {}).get("sport")
        or card_set.sport
        or (normalized["rows"][0]["sport"] if normalized["rows"] else None)
    )
    season = (
        (default_values or {}).get("year")
        or card_set.year
        or (normalized["rows"][0]["year"] if normalized["rows"] else None)
        or ""
    )
    manufacturer = (
        (default_values or {}).get("manufacturer")
        or card_set.manufacturer
        or (normalized["rows"][0]["manufacturer"] if normalized["rows"] else None)
        or "Unknown"
    )
    product_name = (
        (default_values or {}).get("brand")
        or card_set.brand
        or card_set.display_name
        or "Checklist"
    )

    now = datetime.now(timezone.utc)
    links_preserved = 0
    links_lost = 0

    if import_mode == "replace":
        old_catalog_id = card_set.catalog_set_id
        old_by_identity: Dict[Tuple[str, ...], str] = {}
        if old_catalog_id:
            old_rows = list(
                db.scalars(
                    select(CatalogCard).where(CatalogCard.catalog_set_id == old_catalog_id)
                ).all()
            )
            for row in old_rows:
                old_by_identity[_catalog_identity(row)] = row.id

            # Capture manual links before delete.
            old_ids = [r.id for r in old_rows]
            links: List[CardChecklistLink] = []
            if old_ids:
                links = list(
                    db.scalars(
                        select(CardChecklistLink).where(
                            CardChecklistLink.catalog_card_id.in_(old_ids)
                        )
                    ).all()
                )
            link_snapshots = [
                {
                    "card_id": link.card_id,
                    "collection_id": link.collection_id,
                    "old_catalog_card_id": link.catalog_card_id,
                    "match_method": link.match_method,
                    "is_manual": link.is_manual,
                    "identity": next(
                        (
                            ident
                            for ident, cid in old_by_identity.items()
                            if cid == link.catalog_card_id
                        ),
                        None,
                    ),
                }
                for link in links
            ]
            # CatalogCard delete cascades checklist links — recreate from snapshots after.
            db.execute(
                delete(CatalogCard).where(CatalogCard.catalog_set_id == old_catalog_id)
            )
            db.flush()
        else:
            link_snapshots = []
            catalog_set = CatalogSet(
                sport=sport,
                season=str(season)[:32] or "unknown",
                year=_year_int(season),
                manufacturer=manufacturer,
                product_name=product_name,
                release_name=card_set.release_name or card_set.display_name,
                source_name="Uploaded checklist file",
            )
            db.add(catalog_set)
            db.flush()
            card_set.catalog_set_id = catalog_set.id
            old_catalog_id = catalog_set.id

        assert card_set.catalog_set_id
        catalog_set_id = card_set.catalog_set_id
        # Ensure CatalogSet exists
        catalog_set = db.get(CatalogSet, catalog_set_id)
        if catalog_set is None:
            catalog_set = CatalogSet(
                id=catalog_set_id,
                sport=sport,
                season=str(season)[:32] or "unknown",
                year=_year_int(season),
                manufacturer=manufacturer,
                product_name=product_name,
                release_name=card_set.release_name or card_set.display_name,
                source_name="Uploaded checklist file",
            )
            db.add(catalog_set)
            db.flush()

        catalog_set.source_name = "Uploaded checklist file"
        new_id_by_identity: Dict[Tuple[str, ...], str] = {}
        created = 0
        for row in normalized["rows"]:
            card = _build_catalog_card(
                catalog_set_id=catalog_set.id,
                sport=sport,
                season=str(season)[:32] or "unknown",
                manufacturer=manufacturer,
                product_name=product_name,
                row=row,
            )
            db.add(card)
            db.flush()
            new_id_by_identity[row["identity"]] = card.id
            created += 1

        for snap in link_snapshots:
            identity = snap["identity"]
            new_id = new_id_by_identity.get(identity) if identity else None
            if new_id:
                db.add(
                    CardChecklistLink(
                        card_id=snap["card_id"],
                        catalog_card_id=new_id,
                        collection_id=snap["collection_id"],
                        match_method=snap["match_method"],
                        is_manual=snap["is_manual"],
                    )
                )
                links_preserved += 1
            else:
                links_lost += 1

        imported_count = created
        updated_count = 0
        skipped_count = normalized["rows_skipped"] + normalized["duplicate_rows"]

    else:
        # merge
        if not card_set.catalog_set_id:
            catalog_set = CatalogSet(
                sport=sport,
                season=str(season)[:32] or "unknown",
                year=_year_int(season),
                manufacturer=manufacturer,
                product_name=product_name,
                release_name=card_set.release_name or card_set.display_name,
                source_name="Uploaded checklist file",
            )
            db.add(catalog_set)
            db.flush()
            card_set.catalog_set_id = catalog_set.id
        catalog_set = db.get(CatalogSet, card_set.catalog_set_id)
        assert catalog_set is not None
        existing = list(
            db.scalars(
                select(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set.id)
            ).all()
        )
        existing_by_id = {_catalog_identity(row): row for row in existing}
        created = 0
        updated_count = 0
        skipped_count = normalized["rows_skipped"]
        for row in normalized["rows"]:
            identity = row["identity"]
            current = existing_by_id.get(identity)
            if current is None:
                card = _build_catalog_card(
                    catalog_set_id=catalog_set.id,
                    sport=sport,
                    season=str(season)[:32] or "unknown",
                    manufacturer=manufacturer,
                    product_name=product_name,
                    row=row,
                )
                db.add(card)
                created += 1
                continue
            if duplicate_behavior == "skip":
                skipped_count += 1
                continue
            if duplicate_behavior == "keep_both":
                card = _build_catalog_card(
                    catalog_set_id=catalog_set.id,
                    sport=sport,
                    season=str(season)[:32] or "unknown",
                    manufacturer=manufacturer,
                    product_name=product_name,
                    row=row,
                    variation_override=f"file:{row['sheet_name']}",
                )
                db.add(card)
                created += 1
                continue
            # update: fill blanks only
            changed = False
            for attr, value in (
                ("team", row["team"]),
                ("subset", row["subset"]),
                ("parallel", row["parallel"]),
                ("notes", row["notes"]),
                ("source_record_id", row["source_record_id"]),
                ("player_name", row["player_name"]),
                ("card_number", row["card_number"]),
            ):
                existing_val = getattr(current, attr)
                if (existing_val is None or str(existing_val).strip() == "") and value:
                    setattr(current, attr, value)
                    changed = True
            meta = _metadata_fields_from_row(row)
            for attr, value in meta.items():
                if value is None or value == "" or value is False:
                    continue
                existing_val = getattr(current, attr, None)
                if existing_val is None or existing_val == "" or existing_val is False:
                    setattr(current, attr, value)
                    changed = True
            if changed:
                fields = classification_fields(
                    card_number=current.card_number,
                    player_name=current.player_name,
                    team=current.team,
                    subset=current.subset,
                    parallel=current.parallel,
                )
                for key, value in fields.items():
                    if getattr(current, key, None) in (None, ""):
                        setattr(current, key, value)
                updated_count += 1
            else:
                skipped_count += 1
        imported_count = created
        db.flush()

    # Apply metadata suggestions when accepted
    accept = accept_metadata or {}
    suggestions = dry["metadata_suggestions"]
    if accept.get("year") and suggestions.get("year") and not card_set.year:
        card_set.year = suggestions["year"]
    if accept.get("sport") and suggestions.get("sport") and not card_set.sport:
        card_set.sport = suggestions["sport"]
    if (
        accept.get("manufacturer")
        and suggestions.get("manufacturer")
        and not card_set.manufacturer
    ):
        card_set.manufacturer = suggestions["manufacturer"]
    if accept.get("brand") and suggestions.get("brand") and not card_set.brand:
        card_set.brand = suggestions["brand"]
    if (
        accept.get("expected_card_count")
        and suggestions.get("expected_card_count")
        and card_set.expected_card_count is None
    ):
        try:
            card_set.expected_card_count = int(suggestions["expected_card_count"])
        except (TypeError, ValueError):
            pass
    elif card_set.expected_card_count is None:
        # Unique imported entries as expected count when empty.
        total_now = db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == card_set.catalog_set_id)
        ).all()
        card_set.expected_card_count = len(list(total_now))

    total_cards = len(
        list(
            db.scalars(
                select(CatalogCard).where(
                    CatalogCard.catalog_set_id == card_set.catalog_set_id
                )
            ).all()
        )
    )
    card_set.checklist_card_count = total_cards
    if card_set.checklist_imported_at is None:
        card_set.checklist_imported_at = now
    card_set.checklist_last_refreshed_at = now
    card_set.checklist_source_type = "file"
    card_set.checklist_source_file_name = record.file_name
    card_set.checklist_source_file_format = record.file_type
    card_set.checklist_source_label = (source_label or "").strip() or None
    card_set.checklist_source_sheet_names = json.dumps(list(sheet_names))
    card_set.checklist_import_mode = import_mode
    card_set.checklist_import_checksum = record.checksum
    card_set.checklist_import_mapping_json = json.dumps(column_mapping)
    warnings = list(record.warnings)
    if links_lost:
        warnings.append(
            f"{links_lost} manual checklist link(s) could not be preserved after replace."
        )
    card_set.checklist_import_warnings_json = json.dumps(warnings)
    card_set.checklist_skipped_row_count = skipped_count

    db.commit()
    token_store.delete_preview(import_token)

    # Materialize checklist groups + Standard variants for XLSX-only imports.
    try:
        from app.services import checklist_groups as groups_service

        if card_set.catalog_set_id:
            groups_service.ensure_groups_for_catalog(
                db,
                card_set_id=card_set.id,
                catalog_set_id=card_set.catalog_set_id,
                create_standard=True,
            )
            db.commit()
    except Exception:
        db.rollback()
        # Group materialization must not fail the checklist import itself.
        pass

    return {
        "card_set_id": card_set.id,
        "catalog_set_id": card_set.catalog_set_id,
        "cards_imported": imported_count,
        "cards_updated": updated_count,
        "cards_skipped": skipped_count,
        "checklist_card_count": total_cards,
        "checklist_imported_at": card_set.checklist_imported_at,
        "checklist_last_refreshed_at": card_set.checklist_last_refreshed_at,
        "import_mode": import_mode,
        "links_preserved": links_preserved,
        "links_lost": links_lost,
        "warnings": warnings,
        "provenance": {
            "source_type": card_set.checklist_source_type,
            "original_file_name": card_set.checklist_source_file_name,
            "file_format": card_set.checklist_source_file_format,
            "sheet_names": sheet_names,
            "imported_at": card_set.checklist_imported_at,
            "imported_row_count": total_cards,
            "skipped_row_count": skipped_count,
            "checksum": card_set.checklist_import_checksum,
            "import_mode": import_mode,
            "source_label": card_set.checklist_source_label,
        },
        "external_call_made": False,
    }


def _year_int(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    match = __import__("re").search(r"(19|20)\d{2}", str(value))
    if match:
        return int(match.group(0))
    return None
