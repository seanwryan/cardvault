"""CSV import service for local catalog checklists."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.card import Sport
from app.models.catalog import CatalogCard, CatalogSet
from app.schemas.catalog_import import (
    REQUIRED_CSV_COLUMNS,
    CatalogImportSummary,
    ImportRowError,
)

TRUE_VALUES = {"1", "true", "t", "yes", "y"}
FALSE_VALUES = {"0", "false", "f", "no", "n", ""}

IdentityKey = Tuple[str, str, str, str, str, str, str, str, str]


@dataclass
class ParsedCatalogRow:
    """Normalized row ready for persistence."""

    row_number: int
    sport: Sport
    season: str
    year: Optional[int]
    manufacturer: str
    product_name: str
    release_name: Optional[str]
    card_number: str
    player_name: str
    team: Optional[str]
    subset: str
    parallel: str
    rookie_card: bool
    autograph: bool
    memorabilia: bool
    variation: str
    notes: Optional[str]
    source_name: str
    source_url: Optional[str]
    source_date: Optional[date]
    source_record_id: Optional[str]

    @property
    def identity_key(self) -> IdentityKey:
        return (
            self.sport.value,
            self.season.lower(),
            self.manufacturer.lower(),
            self.product_name.lower(),
            self.card_number.lower(),
            self.player_name.lower(),
            self.subset.lower(),
            self.parallel.lower(),
            self.variation.lower(),
        )

    @property
    def set_key(self) -> Tuple[str, str, str, str, str, str]:
        return (
            self.sport.value,
            self.season.lower(),
            self.manufacturer.lower(),
            self.product_name.lower(),
            (self.release_name or "").lower(),
            self.source_name.lower(),
        )


@dataclass
class ParseResult:
    """Outcome of parsing/validating a CSV payload."""

    rows: List[ParsedCatalogRow] = field(default_factory=list)
    errors: List[ImportRowError] = field(default_factory=list)
    duplicate_in_file: int = 0
    missing_columns: List[str] = field(default_factory=list)


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _clean_identity(value: Optional[str]) -> str:
    """Normalize optional identity fields to empty string for uniqueness."""
    return (_clean(value) or "").strip()


def _parse_bool(raw: Optional[str], field_name: str) -> bool:
    if raw is None or str(raw).strip() == "":
        return False
    normalized = str(raw).strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ValueError(f"Invalid boolean for {field_name}: '{raw}'")


def _parse_year(raw: Optional[str]) -> Optional[int]:
    cleaned = _clean(raw)
    if cleaned is None:
        return None
    year = int(cleaned)
    if year < 1800 or year > 2100:
        raise ValueError(f"Year out of range: {year}")
    return year


def _parse_date(raw: Optional[str]) -> Optional[date]:
    cleaned = _clean(raw)
    if cleaned is None:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{cleaned}' (expected YYYY-MM-DD)")


def _parse_sport(raw: Optional[str]) -> Sport:
    cleaned = _clean(raw)
    if cleaned is None:
        raise ValueError("sport is required")
    try:
        return Sport(cleaned.lower())
    except ValueError as exc:
        raise ValueError(
            f"Unsupported sport '{cleaned}'. Expected baseball or basketball."
        ) from exc


def parse_catalog_csv(content: str) -> ParseResult:
    """Parse and validate CSV text without writing to the database."""
    result = ParseResult()
    if not content or not content.strip():
        result.errors.append(
            ImportRowError(row_number=0, message="CSV content is empty")
        )
        return result

    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        result.errors.append(
            ImportRowError(row_number=0, message="CSV is missing a header row")
        )
        return result

    headers = [h.strip() for h in reader.fieldnames if h and h.strip()]
    header_set = {h.lower(): h for h in headers}
    missing = [col for col in REQUIRED_CSV_COLUMNS if col not in header_set]
    if missing:
        result.missing_columns = missing
        result.errors.append(
            ImportRowError(
                row_number=0,
                message=f"Missing required columns: {', '.join(missing)}",
            )
        )
        return result

    seen_in_file: Set[IdentityKey] = set()

    for index, raw_row in enumerate(reader, start=2):
        # Normalize keys to lowercase for lookup.
        row = {
            (key or "").strip().lower(): (value if value is not None else "")
            for key, value in raw_row.items()
        }
        try:
            sport = _parse_sport(row.get("sport"))
            season = _clean(row.get("season"))
            manufacturer = _clean(row.get("manufacturer"))
            product_name = _clean(row.get("product_name"))
            card_number = _clean(row.get("card_number"))
            player_name = _clean(row.get("player_name"))
            source_name = _clean(row.get("source_name"))

            required_map = {
                "season": season,
                "manufacturer": manufacturer,
                "product_name": product_name,
                "card_number": card_number,
                "player_name": player_name,
                "source_name": source_name,
            }
            missing_fields = [k for k, v in required_map.items() if not v]
            if missing_fields:
                raise ValueError(
                    "Missing required field values: " + ", ".join(missing_fields)
                )

            parsed = ParsedCatalogRow(
                row_number=index,
                sport=sport,
                season=season or "",
                year=_parse_year(row.get("year")),
                manufacturer=manufacturer or "",
                product_name=product_name or "",
                release_name=_clean(row.get("release_name")),
                card_number=card_number or "",
                player_name=player_name or "",
                team=_clean(row.get("team")),
                subset=_clean_identity(row.get("subset")),
                parallel=_clean_identity(row.get("parallel")),
                rookie_card=_parse_bool(row.get("rookie_card"), "rookie_card"),
                autograph=_parse_bool(row.get("autograph"), "autograph"),
                memorabilia=_parse_bool(row.get("memorabilia"), "memorabilia"),
                variation=_clean_identity(row.get("variation")),
                notes=_clean(row.get("notes")),
                source_name=source_name or "",
                source_url=_clean(row.get("source_url")),
                source_date=_parse_date(row.get("source_date")),
                source_record_id=_clean(row.get("source_record_id")),
            )

            if parsed.year is None:
                # Derive a display year from seasons like 2025-26 when possible.
                season_prefix = parsed.season.split("-")[0]
                if season_prefix.isdigit():
                    parsed.year = int(season_prefix)

            if parsed.identity_key in seen_in_file:
                result.duplicate_in_file += 1
                result.errors.append(
                    ImportRowError(
                        row_number=index,
                        message="Duplicate row within the uploaded CSV",
                        raw=dict(row),
                    )
                )
                continue

            seen_in_file.add(parsed.identity_key)
            result.rows.append(parsed)
        except Exception as exc:  # noqa: BLE001 - collect row errors for the user
            result.errors.append(
                ImportRowError(
                    row_number=index,
                    message=str(exc),
                    raw={k: v for k, v in row.items() if v},
                )
            )

    return result


def _existing_identity_keys(db: Session) -> Set[IdentityKey]:
    rows = db.execute(
        select(
            CatalogCard.sport,
            CatalogCard.season,
            CatalogCard.manufacturer,
            CatalogCard.product_name,
            CatalogCard.card_number,
            CatalogCard.player_name,
            CatalogCard.subset,
            CatalogCard.parallel,
            CatalogCard.variation,
        )
    ).all()
    keys: Set[IdentityKey] = set()
    for row in rows:
        sport = row[0].value if hasattr(row[0], "value") else str(row[0])
        keys.add(
            (
                sport,
                str(row[1]).lower(),
                str(row[2]).lower(),
                str(row[3]).lower(),
                str(row[4]).lower(),
                str(row[5]).lower(),
                str(row[6] or "").lower(),
                str(row[7] or "").lower(),
                str(row[8] or "").lower(),
            )
        )
    return keys


def _get_or_create_set(db: Session, row: ParsedCatalogRow, cache: Dict) -> CatalogSet:
    key = row.set_key
    if key in cache:
        return cache[key]

    existing = db.scalars(
        select(CatalogSet).where(
            CatalogSet.sport == row.sport,
            func.lower(CatalogSet.season) == row.season.lower(),
            func.lower(CatalogSet.manufacturer) == row.manufacturer.lower(),
            func.lower(CatalogSet.product_name) == row.product_name.lower(),
            func.lower(func.coalesce(CatalogSet.release_name, ""))
            == (row.release_name or "").lower(),
            func.lower(CatalogSet.source_name) == row.source_name.lower(),
        )
    ).first()

    if existing is not None:
        cache[key] = existing
        return existing

    catalog_set = CatalogSet(
        sport=row.sport,
        season=row.season,
        year=row.year,
        manufacturer=row.manufacturer,
        product_name=row.product_name,
        release_name=row.release_name,
        source_name=row.source_name,
        source_url=row.source_url,
        source_date=row.source_date,
    )
    db.add(catalog_set)
    db.flush()
    cache[key] = catalog_set
    return catalog_set


def validate_catalog_import(content: str, db: Session) -> CatalogImportSummary:
    """Validate CSV content against schema and existing catalog data."""
    parsed = parse_catalog_csv(content)
    if parsed.missing_columns:
        return CatalogImportSummary(
            valid=0,
            invalid=len(parsed.errors),
            duplicate=0,
            inserted=0,
            skipped=0,
            errors=parsed.errors,
            dry_run=True,
            confirmed=False,
        )

    existing = _existing_identity_keys(db)
    duplicate_existing = 0
    valid_rows = 0

    for row in parsed.rows:
        if row.identity_key in existing:
            duplicate_existing += 1
            parsed.errors.append(
                ImportRowError(
                    row_number=row.row_number,
                    message="Duplicate of an existing catalog record (will be skipped on import)",
                )
            )
        else:
            valid_rows += 1

    invalid = len([e for e in parsed.errors if "Duplicate" not in e.message])
    # Count all error rows that are not "will be skipped" duplicates as invalid;
    # file duplicates + parse errors are invalid; existing duplicates are separate.
    parse_and_file_dup_errors = [
        e
        for e in parsed.errors
        if "existing catalog record" not in e.message
    ]

    return CatalogImportSummary(
        valid=valid_rows,
        invalid=len(parse_and_file_dup_errors),
        duplicate=duplicate_existing + parsed.duplicate_in_file,
        inserted=0,
        skipped=duplicate_existing,
        errors=parsed.errors,
        dry_run=True,
        confirmed=False,
    )


def import_catalog_csv(
    content: str,
    db: Session,
    *,
    confirm: bool,
) -> CatalogImportSummary:
    """Import valid CSV rows. Requires confirm=True to persist."""
    if not confirm:
        summary = validate_catalog_import(content, db)
        summary.confirmed = False
        return summary

    from app.services import integration_runs as runs

    run = runs.start_run(
        db,
        integration_name="Local Catalog CSV Import",
        integration_type="catalog_import",
        direction="inbound",
        source_system="CSV",
        target_system="CardVault Local Catalog",
        commit=False,
    )

    try:
        parsed = parse_catalog_csv(content)
        received = len(parsed.rows) + len(
            [e for e in parsed.errors if e.row_number > 0]
        )
        # Prefer counting data rows from the CSV parse outcome.
        received = max(len(parsed.rows) + parsed.duplicate_in_file, len(parsed.rows))

        if parsed.missing_columns:
            for err in parsed.errors:
                runs.record_item(
                    db,
                    run,
                    status=runs.ITEM_STATUS_FAILED,
                    row_number=err.row_number,
                    error_code="invalid_row",
                    error_message=err.message,
                    source_data=err.raw,
                    commit=False,
                )
            runs.update_counts(
                db,
                run,
                received_count=0,
                failed_count=len(parsed.errors),
                commit=False,
            )
            runs.complete_run(
                db,
                run,
                error_summary="CSV missing required columns",
                force_failed=True,
                commit=True,
            )
            return CatalogImportSummary(
                valid=0,
                invalid=len(parsed.errors),
                duplicate=0,
                inserted=0,
                skipped=0,
                errors=parsed.errors,
                dry_run=False,
                confirmed=True,
                integration_run_id=run.id,
                received_count=0,
                failed_count=len(parsed.errors),
            )

        existing = _existing_identity_keys(db)
        set_cache: Dict = {}
        inserted = 0
        skipped = 0
        valid_new = 0

        for err in parsed.errors:
            runs.record_item(
                db,
                run,
                status=runs.ITEM_STATUS_FAILED
                if "Duplicate" in err.message or "duplicate" in err.message.lower()
                else runs.ITEM_STATUS_FAILED,
                row_number=err.row_number,
                error_code="parse_or_duplicate",
                error_message=err.message,
                source_data=err.raw,
                action="rejected",
                commit=False,
            )

        for row in parsed.rows:
            if row.identity_key in existing:
                skipped += 1
                message = "Skipped duplicate of an existing catalog record"
                parsed.errors.append(
                    ImportRowError(
                        row_number=row.row_number,
                        message=message,
                    )
                )
                runs.record_item(
                    db,
                    run,
                    status=runs.ITEM_STATUS_SKIPPED,
                    row_number=row.row_number,
                    source_identifier=row.source_record_id or row.player_name,
                    action="skip_duplicate",
                    warning_message=message,
                    commit=False,
                )
                continue

            valid_new += 1
            catalog_set = _get_or_create_set(db, row, set_cache)
            card = CatalogCard(
                catalog_set_id=catalog_set.id,
                sport=row.sport,
                season=row.season,
                manufacturer=row.manufacturer,
                product_name=row.product_name,
                card_number=row.card_number,
                player_name=row.player_name,
                team=row.team,
                subset=row.subset,
                parallel=row.parallel,
                rookie_card=row.rookie_card,
                autograph=row.autograph,
                memorabilia=row.memorabilia,
                variation=row.variation,
                notes=row.notes,
                source_record_id=row.source_record_id,
            )
            db.add(card)
            existing.add(row.identity_key)
            inserted += 1

        parse_errors = [
            e
            for e in parsed.errors
            if "Skipped duplicate" not in e.message
            and "existing catalog record" not in e.message
        ]

        # Reset incremental counts from record_item and set reconciled totals.
        run.created_count = 0
        run.skipped_count = 0
        run.failed_count = 0
        run.warning_count = 0
        runs.update_counts(
            db,
            run,
            received_count=len(parsed.rows) + parsed.duplicate_in_file,
            created_count=inserted,
            skipped_count=skipped + parsed.duplicate_in_file,
            failed_count=len(parse_errors),
            warning_count=skipped,
            commit=False,
        )
        runs.complete_run(db, run, commit=True)

        return CatalogImportSummary(
            valid=valid_new,
            invalid=len(parse_errors),
            duplicate=skipped + parsed.duplicate_in_file,
            inserted=inserted,
            skipped=skipped,
            errors=parsed.errors,
            dry_run=False,
            confirmed=True,
            integration_run_id=run.id,
            received_count=len(parsed.rows) + parsed.duplicate_in_file,
            warning_count=skipped,
            failed_count=len(parse_errors),
        )
    except Exception as exc:  # noqa: BLE001
        runs.fail_run(db, run, error_summary=str(exc), commit=True)
        raise
