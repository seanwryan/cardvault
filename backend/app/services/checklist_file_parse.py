"""Parse XLSX/CSV checklist uploads into sheet grids (local-only)."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException, status
from openpyxl import load_workbook

from app.core.config import get_settings
from app.services.checklist_file_columns import (
    detect_header_row,
    score_sheet_as_checklist,
    suggest_column_mapping,
)

PLACEHOLDER_NULLS = frozenset(
    {
        "",
        "-",
        "--",
        "—",
        "n/a",
        "na",
        "none",
        "null",
        "nil",
        "#n/a",
        "#na",
        "nan",
        "undefined",
    }
)

UNSUPPORTED_EXTENSIONS = frozenset(
    {".xls", ".xlsm", ".xlsb", ".ods", ".pdf", ".doc", ".docx"}
)
SUPPORTED_EXTENSIONS = frozenset({".xlsx", ".csv", ".txt"})


@dataclass
class SheetGrid:
    name: str
    rows: List[List[Optional[str]]] = field(default_factory=list)

    @property
    def non_empty(self) -> bool:
        return any(any(str(c or "").strip() for c in row) for row in self.rows)


@dataclass
class ParsedWorkbook:
    file_name: str
    file_type: str
    checksum: str
    sheets: List[SheetGrid]
    warnings: List[str] = field(default_factory=list)


def sanitize_file_name(name: str) -> str:
    base = Path(name or "checklist").name
    base = re.sub(r"[^\w.\- ()\[\]]+", "_", base).strip(" ._")
    return (base or "checklist")[:200]


def _nullish(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.lower() in PLACEHOLDER_NULLS:
        return None
    return text


def normalize_cell_value(raw: Any) -> Optional[str]:
    """Normalize a spreadsheet cell to text for checklist storage."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return "true" if raw else "false"
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float):
        if raw != raw:  # NaN
            return None
        if raw.is_integer():
            return str(int(raw))
        text = format(raw, "f").rstrip("0").rstrip(".")
        return text or None
    text = str(raw).strip()
    # Excel-ish numeric strings ending in .0
    if re.fullmatch(r"-?\d+\.0+", text):
        return text.split(".", 1)[0]
    return _nullish(text)


def _extension(file_name: str) -> str:
    return Path(file_name).suffix.lower()


def validate_upload_meta(*, file_name: str, size: int) -> str:
    settings = get_settings()
    if size <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )
    if size > settings.checklist_upload_max_bytes:
        mb = settings.checklist_upload_max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"That file is too large. Maximum size is {mb} MB.",
        )
    ext = _extension(file_name)
    if ext in {".xls"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Old .xls files are not supported. Open the file in Excel or "
                "Google Sheets and save it as .xlsx or .csv, then try again."
            ),
        )
    if ext in {".xlsm", ".xlsb"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Macro-enabled Excel files are not supported for safety. "
                "Save a copy as .xlsx or .csv without macros."
            ),
        )
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload an .xlsx or .csv checklist.",
        )
    return ext.lstrip(".")


def parse_csv_bytes(data: bytes, *, file_name: str) -> ParsedWorkbook:
    settings = get_settings()
    warnings: List[str] = []
    text: Optional[str] = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We could not read that CSV file. Try saving it as UTF-8.",
        )
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t|;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows: List[List[Optional[str]]] = []
    for i, row in enumerate(reader):
        if i >= settings.checklist_upload_max_rows:
            warnings.append(
                f"Only the first {settings.checklist_upload_max_rows:,} rows were read."
            )
            break
        if len(row) > settings.checklist_upload_max_columns:
            row = row[: settings.checklist_upload_max_columns]
            warnings.append("Extra columns beyond the limit were ignored.")
        cells = [normalize_cell_value(c) for c in row]
        rows.append(cells)
    if not any(any(c for c in row) for row in rows):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This file has no usable rows.",
        )
    checksum = hashlib.sha256(data).hexdigest()
    return ParsedWorkbook(
        file_name=sanitize_file_name(file_name),
        file_type="csv",
        checksum=checksum,
        sheets=[SheetGrid(name="Sheet1", rows=rows)],
        warnings=warnings,
    )


def parse_xlsx_bytes(data: bytes, *, file_name: str) -> ParsedWorkbook:
    settings = get_settings()
    warnings: List[str] = []
    try:
        wb = load_workbook(
            filename=io.BytesIO(data),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
    except Exception as exc:  # noqa: BLE001 — surface as user-facing error
        message = str(exc).lower()
        if "password" in message or "encrypted" in message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password-protected workbooks are not supported. Remove the password and try again.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We could not open that workbook. It may be damaged or password-protected.",
        ) from exc

    sheets: List[SheetGrid] = []
    for sheet_index, sheet_name in enumerate(wb.sheetnames):
        if sheet_index >= settings.checklist_upload_max_sheets:
            warnings.append(
                f"Only the first {settings.checklist_upload_max_sheets} sheets were scanned."
            )
            break
        ws = wb[sheet_name]
        rows: List[List[Optional[str]]] = []
        for r_i, row in enumerate(ws.iter_rows(values_only=True)):
            if r_i >= settings.checklist_upload_max_rows:
                warnings.append(
                    f"Sheet '{sheet_name}' was truncated at "
                    f"{settings.checklist_upload_max_rows:,} rows."
                )
                break
            values = list(row or ())
            if len(values) > settings.checklist_upload_max_columns:
                values = values[: settings.checklist_upload_max_columns]
            cells = [normalize_cell_value(c) for c in values]
            rows.append(cells)
        grid = SheetGrid(name=sheet_name, rows=rows)
        if grid.non_empty:
            sheets.append(grid)
    wb.close()
    if not sheets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This workbook has no usable sheets or rows.",
        )
    checksum = hashlib.sha256(data).hexdigest()
    return ParsedWorkbook(
        file_name=sanitize_file_name(file_name),
        file_type="xlsx",
        checksum=checksum,
        sheets=sheets,
        warnings=warnings,
    )


def parse_upload(data: bytes, *, file_name: str) -> ParsedWorkbook:
    ext = validate_upload_meta(file_name=file_name, size=len(data))
    if ext == "csv" or ext == "txt":
        return parse_csv_bytes(data, file_name=file_name)
    return parse_xlsx_bytes(data, file_name=file_name)


def build_preview_payload(parsed: ParsedWorkbook) -> Dict[str, Any]:
    sheet_scores: List[Tuple[str, int]] = []
    for sheet in parsed.sheets:
        sample = sheet.rows[:40]
        sheet_scores.append((sheet.name, score_sheet_as_checklist(sample)))
    sheet_scores.sort(key=lambda item: item[1], reverse=True)
    selected_sheet = sheet_scores[0][0] if sheet_scores else parsed.sheets[0].name
    sheet = next(s for s in parsed.sheets if s.name == selected_sheet)
    header_row, headers, header_score = detect_header_row(sheet.rows)
    mapping = suggest_column_mapping(headers)
    sample_start = header_row + 1
    sample_rows = []
    for row in sheet.rows[sample_start : sample_start + 8]:
        sample_rows.append(
            {
                headers[i] if i < len(headers) else f"Column {i + 1}": (
                    row[i] if i < len(row) else None
                )
                for i in range(max(len(headers), len(row)))
            }
        )
    warnings = list(parsed.warnings)
    if header_score < 3:
        warnings.append(
            "We could not confidently find checklist headers. "
            "Try selecting a different sheet or header row."
        )
    if sheet_scores and sheet_scores[0][1] < 20 and len(parsed.sheets) > 1:
        warnings.append(
            "This workbook appears to contain a title sheet. "
            "Try selecting a sheet with card numbers and player names."
        )
    estimate = max(len(sheet.rows) - header_row - 1, 0)
    return {
        "file_name": parsed.file_name,
        "file_type": parsed.file_type,
        "sheet_names": [s.name for s in parsed.sheets],
        "selected_sheet": selected_sheet,
        "detected_header_row": header_row,
        "detected_columns": headers,
        "sample_rows": sample_rows,
        "row_count_estimate": estimate,
        "suggested_column_mapping": mapping,
        "warnings": warnings,
        "sheet_scores": {name: score for name, score in sheet_scores},
        "checksum": parsed.checksum,
    }


def rows_as_dicts(
    sheet: SheetGrid,
    *,
    header_row: int,
    headers_override: Optional[Sequence[str]] = None,
) -> Tuple[List[str], List[Dict[str, Optional[str]]]]:
    if header_row < 0 or header_row >= len(sheet.rows):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That header row is outside the sheet.",
        )
    header_cells = sheet.rows[header_row]
    if headers_override:
        headers = list(headers_override)
    else:
        headers = []
        for i, cell in enumerate(header_cells):
            label = str(cell).strip() if cell is not None and str(cell).strip() else f"Column {i + 1}"
            headers.append(label)
    # Deduplicate headers for dict keys
    seen: Dict[str, int] = {}
    unique_headers: List[str] = []
    for h in headers:
        if h in seen:
            seen[h] += 1
            unique_headers.append(f"{h} ({seen[h]})")
        else:
            seen[h] = 1
            unique_headers.append(h)
    dicts: List[Dict[str, Optional[str]]] = []
    for row in sheet.rows[header_row + 1 :]:
        if not any(str(c or "").strip() for c in row):
            continue
        item: Dict[str, Optional[str]] = {}
        for i, header in enumerate(unique_headers):
            item[header] = row[i] if i < len(row) else None
        dicts.append(item)
    return unique_headers, dicts
