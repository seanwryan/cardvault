"""Combined checklist XLSX + optional master card list import."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.card_set import CardSet
from app.models.catalog import CatalogCard
from app.models.checklist_group import ChecklistGroup
from app.models.checklist_variant import ChecklistVariant
from app.services import checklist_file_import as checklist_file_service
from app.services import checklist_groups as groups_service
from app.services.group_matching import (
    GroupMatchResult,
    build_xlsx_summaries,
    match_master_to_xlsx,
)
from app.services.master_list_interpretation import (
    XlsxInterpretationContext,
    get_master_list_interpreter,
    interpretation_to_parsed_master_list,
)
from app.services.master_list_parse import ParsedMasterList, parse_master_list


def _rows_from_catalog(db: Session, catalog_set_id: str) -> List[Dict[str, Any]]:
    rows = list(
        db.scalars(
            select(CatalogCard).where(CatalogCard.catalog_set_id == catalog_set_id)
        ).all()
    )
    return [
        {
            "subset": r.subset,
            "subset_name": r.subset_name,
            "source_section": r.source_section,
            "card_number": r.card_number,
            "player_name": r.player_name,
            "checklist_group": r.checklist_group,
        }
        for r in rows
    ]


def _interpret_master_list(
    master_list_text: Optional[str],
    xlsx_summaries: Dict[str, Any],
    *,
    card_set: Optional[CardSet] = None,
) -> tuple[ParsedMasterList, Dict[str, Any]]:
    """Run configured interpreter; always returns a ParsedMasterList for matching."""
    text = master_list_text or ""
    if not text.strip():
        return ParsedMasterList(), {
            "interpreter_mode": "deterministic",
            "ai_used": False,
            "ambiguous_sections_sent": 0,
            "debug_reports": [],
        }

    interpreter = get_master_list_interpreter()
    context = XlsxInterpretationContext(
        groups=xlsx_summaries,
        set_name=getattr(card_set, "display_name", None) if card_set else None,
        year=getattr(card_set, "year", None) if card_set else None,
        manufacturer=getattr(card_set, "manufacturer", None) if card_set else None,
    )
    # Prefer interpret_text when available (deterministic/hybrid)
    if hasattr(interpreter, "interpret_text"):
        result = interpreter.interpret_text(text, context)  # type: ignore[attr-defined]
    else:
        from app.services.master_list_interpretation.convert import sections_from_parsed

        parsed_seed = parse_master_list(text)
        result = interpreter.interpret_sections(
            sections_from_parsed(parsed_seed), context
        )
    master = interpretation_to_parsed_master_list(result)
    return master, result.to_preview_meta()


def preview_from_texts(
    *,
    checklist_entry_count: int,
    xlsx_rows: Sequence[Dict[str, Any]],
    master_list_text: Optional[str],
    card_set: Optional[CardSet] = None,
) -> Dict[str, Any]:
    """Build combined preview metrics and group match review payload."""
    xlsx_summaries = build_xlsx_summaries(list(xlsx_rows))
    master, interpretation_meta = _interpret_master_list(
        master_list_text, xlsx_summaries, card_set=card_set
    )
    matches = match_master_to_xlsx(master, xlsx_summaries) if master.groups else []

    matched = [m for m in matches if m.confidence in {"exact", "high"}]
    needs_review = [m for m in matches if m.confidence in {"review", "unmatched"}]
    variant_defs = sum(len(m.master_group.variants) for m in matches)

    all_groups = [_match_to_preview(m, xlsx_summaries) for m in matches]
    auto_accepted = [g for g in all_groups if g["confidence"] in {"exact", "high"}]
    review_groups = [
        g for g in all_groups if g["confidence"] in {"review", "unmatched"}
    ]

    warnings = list(master.warnings)
    for w in interpretation_meta.get("warnings") or []:
        if w not in warnings:
            warnings.append(w)

    # Invariant: review count only from real group matches.
    assert len(needs_review) == len(review_groups)

    return {
        "checklist_entries_found": checklist_entry_count,
        "checklist_groups_found": len(xlsx_summaries),
        "master_list_groups_matched": len(matched),
        "variant_definitions_found": variant_defs,
        "groups_needing_review": len(needs_review),
        "warnings": warnings,
        "master_list_present": bool((master_list_text or "").strip()),
        # Review Matches shows only uncertain real groups.
        "groups": review_groups,
        "auto_accepted_groups": auto_accepted,
        "all_groups": all_groups,
        "xlsx_groups": [
            {
                "name": s.name,
                "category": s.category,
                "card_count": s.card_count,
            }
            for s in xlsx_summaries.values()
        ],
        "interpretation": interpretation_meta,
        "ignored_diagnostics": interpretation_meta.get("ignored_diagnostics") or [],
        "ignored_line_count": interpretation_meta.get("ignored_line_count") or 0,
        "discarded_candidates": interpretation_meta.get("discarded_candidates") or [],
    }


def _match_to_preview(match: GroupMatchResult, xlsx_summaries: Dict) -> Dict[str, Any]:
    mg = match.master_group
    variants = []
    if mg.has_standard and mg.variant_section != "version":
        variants.append(
            {
                "name": "Standard",
                "variant_type": "standard",
                "serial_limit": None,
                "one_of_one": False,
                "is_standard": True,
                "ignored": False,
            }
        )
    for v in mg.variants:
        label = v.name
        if v.one_of_one or v.serial_limit == 1:
            display = f"{label} 1/1"
        elif v.serial_limit is not None:
            display = f"{label} /{v.serial_limit}"
        else:
            display = label
        variants.append(
            {
                "name": v.name,
                "display_name": display,
                "variant_type": v.variant_type,
                "serial_limit": v.serial_limit,
                "one_of_one": v.one_of_one,
                "odds_text": v.odds_text,
                "raw_line": v.raw_line,
                "is_standard": False,
                "ignored": False,
            }
        )
    return {
        "master_group_name": mg.name,
        "category": mg.category,
        "expected_card_count": mg.expected_card_count,
        "xlsx_group_name": match.xlsx_group_name,
        "confidence": match.confidence,
        "match_method": match.match_method,
        "checklist_entries": (
            xlsx_summaries[match.xlsx_group_name].card_count
            if match.xlsx_group_name and match.xlsx_group_name in xlsx_summaries
            else None
        ),
        "master_list_rows": len(mg.card_rows) or mg.expected_card_count,
        "rows_aligned": match.rows_aligned,
        "variant_count": len(variants),
        "has_standard": mg.has_standard,
        "status": (
            "Matched"
            if match.confidence in {"exact", "high"}
            else "Needs review"
            if match.confidence == "review"
            else "Unmatched"
        ),
        "notes": match.notes,
        "variants": variants,
        "source_heading": mg.source_heading,
        "source_line_start": mg.source_line_start,
        "source_line_end": mg.source_line_end,
        "range_metadata": [
            {
                "range_label": r.range_label,
                "range_start": r.range_start,
                "range_end": r.range_end,
                "raw_range_line": r.raw_range_line,
                "line_number": r.line_number,
            }
            for r in getattr(mg, "range_metadata", []) or []
        ],
        "eligibility_reason": getattr(mg, "eligibility_reason", None),
    }


def apply_master_list_to_set(
    db: Session,
    card_set: CardSet,
    master_list_text: Optional[str],
    *,
    review_overrides: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Attach master-list variants to existing checklist groups after XLSX import.

    review_overrides items may include:
      master_group_name, xlsx_group_name (or null), ignore, has_standard,
      ignored_variants: [names], edited_variants: [{name, serial_limit, one_of_one}]
    """
    if not card_set.catalog_set_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Import a checklist before applying a master list",
        )

    groups_service.ensure_groups_for_catalog(
        db,
        card_set_id=card_set.id,
        catalog_set_id=card_set.catalog_set_id,
        create_standard=True,
    )

    if not (master_list_text or "").strip():
        db.commit()
        return {
            "applied": False,
            "groups_updated": 0,
            "variants_created": 0,
            "warnings": [],
            "review_remaining": 0,
        }

    xlsx_rows = _rows_from_catalog(db, card_set.catalog_set_id)
    xlsx_summaries = build_xlsx_summaries(xlsx_rows)
    master, interpretation_meta = _interpret_master_list(
        master_list_text, xlsx_summaries, card_set=card_set
    )
    matches = match_master_to_xlsx(master, xlsx_summaries)

    overrides_by_name = {
        (o.get("master_group_name") or "").strip(): o
        for o in (review_overrides or [])
        if o.get("master_group_name")
    }

    variants_created = 0
    groups_updated = 0
    review_remaining = 0
    warnings = list(master.warnings)
    for w in interpretation_meta.get("warnings") or []:
        if w not in warnings:
            warnings.append(w)

    existing_groups = {
        g.name: g
        for g in db.scalars(
            select(ChecklistGroup).where(ChecklistGroup.card_set_id == card_set.id)
        ).all()
    }

    for match in matches:
        mg = match.master_group
        override = overrides_by_name.get(mg.name, {})
        if override.get("ignore"):
            continue

        target_name = override.get("xlsx_group_name", match.xlsx_group_name)
        confidence = match.confidence
        if override.get("xlsx_group_name") is not None:
            confidence = "exact" if target_name else "unmatched"
            match.match_method = "manual"

        if confidence in {"review", "unmatched"} and "xlsx_group_name" not in override:
            review_remaining += 1
            # Still create an unmatched master-only group for inspectability? Skip attach.
            if not target_name:
                warnings.append(f"Left unmatched: {mg.name}")
                continue

        if not target_name:
            review_remaining += 1
            warnings.append(f"Left unmatched: {mg.name}")
            continue

        group = existing_groups.get(target_name)
        if group is None:
            # Create group from master if XLSX label missing (shouldn't usually)
            group = ChecklistGroup(
                card_set_id=card_set.id,
                catalog_set_id=card_set.catalog_set_id,
                name=target_name,
                category=mg.category,
                expected_card_count=mg.expected_card_count,
                sort_order=len(existing_groups),
                has_standard=mg.has_standard,
                source="master_list",
                source_heading=mg.source_heading,
                match_method=match.match_method,
                match_confidence=confidence,
            )
            db.add(group)
            db.flush()
            existing_groups[target_name] = group

        has_standard = override.get("has_standard", mg.has_standard)
        group.has_standard = bool(has_standard)
        group.category = mg.category or group.category
        group.match_method = match.match_method
        group.match_confidence = confidence
        if mg.expected_card_count is not None:
            group.expected_card_count = mg.expected_card_count
        groups_updated += 1

        if group.has_standard:
            groups_service.ensure_standard_variant(db, group)
        else:
            # Remove auto Standard if versions-only
            for std in db.scalars(
                select(ChecklistVariant).where(
                    ChecklistVariant.checklist_group_id == group.id,
                    ChecklistVariant.is_standard.is_(True),
                )
            ).all():
                # Keep if owned — for now just clear is_standard flag only when unused
                std.is_standard = False

        ignored = {
            n.casefold()
            for n in (override.get("ignored_variants") or [])
            if isinstance(n, str)
        }
        edits = {
            (e.get("name") or "").casefold(): e
            for e in (override.get("edited_variants") or [])
            if e.get("name")
        }

        existing_variants = {
            v.name.casefold(): v
            for v in db.scalars(
                select(ChecklistVariant).where(
                    ChecklistVariant.checklist_group_id == group.id
                )
            ).all()
        }

        order = max((v.sort_order for v in existing_variants.values()), default=0)
        for parsed in mg.variants:
            if parsed.name.casefold() in ignored:
                continue
            edit = edits.get(parsed.name.casefold(), {})
            name = (edit.get("name") or parsed.name).strip()
            serial = (
                edit["serial_limit"]
                if "serial_limit" in edit
                else parsed.serial_limit
            )
            one_of_one = (
                bool(edit["one_of_one"])
                if "one_of_one" in edit
                else parsed.one_of_one
            )
            key = name.casefold()
            if key in existing_variants:
                row = existing_variants[key]
                row.serial_limit = serial
                row.one_of_one = one_of_one
                row.variant_type = parsed.variant_type
                row.odds_text = parsed.odds_text
                row.raw_line = parsed.raw_line
                row.source_heading = mg.source_heading
                row.source = "master_list"
                continue
            order += 1
            row = ChecklistVariant(
                card_set_id=card_set.id,
                checklist_group_id=group.id,
                name=name,
                variant_type=parsed.variant_type,
                serial_limit=serial,
                one_of_one=one_of_one,
                is_standard=False,
                sort_order=order,
                source_heading=mg.source_heading,
                raw_line=parsed.raw_line,
                odds_text=parsed.odds_text,
                source="master_list",
            )
            db.add(row)
            existing_variants[key] = row
            variants_created += 1

    db.commit()
    return {
        "applied": True,
        "groups_updated": groups_updated,
        "variants_created": variants_created,
        "warnings": warnings,
        "review_remaining": review_remaining,
        "status": (
            "Imported with review items" if review_remaining else "Imported"
        ),
    }


async def combined_preview(
    db: Session,
    card_set: CardSet,
    *,
    checklist_file: Optional[UploadFile] = None,
    import_token: Optional[str] = None,
    master_list_text: Optional[str] = None,
    master_list_file: Optional[UploadFile] = None,
    sheet_names: Optional[List[str]] = None,
    smart_import: bool = True,
) -> Dict[str, Any]:
    """Preview combining a checklist upload (or token) with an optional master list."""
    text = await _read_master_text(master_list_text, master_list_file)
    token = (import_token or "").strip() or None

    if checklist_file is not None and checklist_file.filename:
        # Re-ingest the checklist file so Analyze does not depend on a prior token.
        upload_preview = checklist_file_service.preview_file_upload(
            db, card_set, checklist_file
        )
        token = upload_preview.get("import_token") or token

    if token:
        dry = checklist_file_service.dry_run_import(
            db,
            card_set,
            import_token=token,
            sheet_names=sheet_names or [],
            header_row=0,
            column_mapping={},
            import_mode="replace",
            duplicate_behavior="skip",
            default_values={},
            use_sheet_as_subset=False,
            smart_import=smart_import,
        )
        sample_rows = dry.get("matching_rows") or []
        if not sample_rows and card_set.catalog_set_id:
            sample_rows = _rows_from_catalog(db, card_set.catalog_set_id)
        entry_count = int(
            dry.get("unique_checklist_entries")
            or dry.get("rows_valid")
            or len(sample_rows)
        )
        preview = preview_from_texts(
            checklist_entry_count=entry_count,
            xlsx_rows=sample_rows,
            master_list_text=text,
            card_set=card_set,
        )
        preview["import_token"] = token
        preview["status"] = "Analysis complete"
        preview["dry_run"] = {
            k: dry.get(k)
            for k in (
                "rows_read",
                "rows_valid",
                "unique_checklist_entries",
                "warnings",
            )
            if k in dry
        }
        return preview

    if card_set.catalog_set_id:
        rows = _rows_from_catalog(db, card_set.catalog_set_id)
        preview = preview_from_texts(
            checklist_entry_count=len(rows),
            xlsx_rows=rows,
            master_list_text=text,
            card_set=card_set,
        )
        preview["status"] = "Analysis complete"
        return preview

    raise HTTPException(
        status_code=400,
        detail=(
            "Provide checklist_file (or import_token), or import a checklist first."
        ),
    )


async def combined_confirm(
    db: Session,
    card_set: CardSet,
    *,
    import_token: Optional[str] = None,
    checklist_file: Optional[UploadFile] = None,
    master_list_text: Optional[str] = None,
    master_list_file: Optional[UploadFile] = None,
    sheet_names: Optional[List[str]] = None,
    smart_import: bool = True,
    review_overrides: Optional[List[Dict[str, Any]]] = None,
    source_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Import checklist from token or uploaded file, then apply master-list enrichment."""
    text = await _read_master_text(master_list_text, master_list_file)
    token = (import_token or "").strip() or None
    if checklist_file is not None and checklist_file.filename and not token:
        upload_preview = checklist_file_service.preview_file_upload(
            db, card_set, checklist_file
        )
        token = upload_preview.get("import_token")
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Provide checklist_file or import_token to confirm import.",
        )
    checklist_result = checklist_file_service.import_file_checklist(
        db,
        card_set,
        import_token=token,
        sheet_names=sheet_names or [],
        header_row=0,
        column_mapping={},
        import_mode="replace",
        duplicate_behavior="skip",
        default_values={},
        use_sheet_as_subset=False,
        accept_metadata=True,
        source_label=source_label,
        smart_import=smart_import,
    )
    db.refresh(card_set)
    master_result = apply_master_list_to_set(
        db,
        card_set,
        text,
        review_overrides=review_overrides,
    )
    return {
        "checklist": checklist_result,
        "master_list": master_result,
        "status": master_result.get("status") or "Imported",
        "warnings": master_result.get("warnings") or [],
    }


async def _read_master_text(
    master_list_text: Optional[str],
    master_list_file: Optional[UploadFile],
) -> Optional[str]:
    if master_list_text and master_list_text.strip():
        return master_list_text
    if master_list_file is None:
        return None
    raw = await master_list_file.read()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def validate_master_list_text(text: str) -> Dict[str, Any]:
    parsed: ParsedMasterList = parse_master_list(text)
    return {
        "ok": True,
        "group_count": len(parsed.groups),
        "variant_count": sum(len(g.variants) for g in parsed.groups),
        "category_count": parsed.category_count,
        "warnings": parsed.warnings,
        "groups": [
            {
                "name": g.name,
                "category": g.category,
                "expected_card_count": g.expected_card_count,
                "variant_count": len(g.variants),
                "has_standard": g.has_standard,
                "variant_section": g.variant_section,
            }
            for g in parsed.groups
        ],
    }
