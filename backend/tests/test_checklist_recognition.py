"""Recognition Engine tests — workbook → canonical checklist."""

from __future__ import annotations

from pathlib import Path

from app.services.checklist_file_parse import ParsedWorkbook, SheetGrid, parse_upload
from app.services.checklist_recognition import recognize_workbook
from app.services.checklist_recognition.column_interpreter import interpret_columns
from app.services.checklist_recognition.section_detector import detect_rows
from app.services.checklist_recognition.sheet_classifier import classify_sheets
from app.services.checklist_recognition.workbook_analyzer import analyze_workbook_structure

SYNTHETIC = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "synthetic_demo_basketball_checklist.xlsx"
)


def _grid(name: str, rows: list) -> SheetGrid:
    return SheetGrid(name=name, rows=rows)


def test_workbook_analyzer_filename_hints_only() -> None:
    parsed = parse_upload(SYNTHETIC.read_bytes(), file_name=SYNTHETIC.name)
    wb = analyze_workbook_structure(parsed)
    assert wb.sheet_count == 5
    assert wb.likely_sport == "Basketball"
    assert "Full Checklist" in wb.candidate_canonical_sheets or wb.sheet_names


def test_sheet_classifier_synthetic_purposes() -> None:
    parsed = parse_upload(SYNTHETIC.read_bytes(), file_name=SYNTHETIC.name)
    sheets = classify_sheets(parsed)
    by_name = {s.name: s for s in sheets}
    assert by_name["Full Checklist"].purpose == "canonical"
    assert by_name["Teams"].purpose == "enrichment"
    assert by_name["Base"].purpose == "enrichment"


def test_section_detector_row_types() -> None:
    sheet = _grid(
        "Demo",
        [
            ["Jam Packed", None, None],
            ["15 cards", None, None],
            ["Base: #s 1-10", None, None],
                    ["JP-13", "Casey Insert,", "Metro Hawks"],
            [None, None, None],
        ],
    )
    rows = detect_rows(sheet)
    types = [r.row_type for r in rows]
    assert types[0] == "section_title"
    assert types[1] == "count_label"
    assert types[2] == "note"
    assert types[3] == "card"
    assert types[4] == "blank"


def test_simple_table_workbook_recognition() -> None:
    parsed = ParsedWorkbook(
        file_name="simple.csv",
        file_type="csv",
        checksum="abc",
        sheets=[
            _grid(
                "Checklist",
                [
                    ["Card #", "Player", "Team", "Subset"],
                    ["1", "Player A", "Team A", "Base"],
                    ["2", "Player B", "Team B", "Insert"],
                ],
            )
        ],
        warnings=[],
    )
    result = recognize_workbook(parsed, persist_pattern=False)
    assert result.sheets[0].purpose == "canonical"
    assert len(result.checklist.entries) == 2
    meanings = interpret_columns(parsed.sheets[0])
    assert meanings["card_number"].source_header == "Card #"
    assert meanings["player"].source_header == "Player"


def test_missing_headers_still_recognizes_cards() -> None:
    parsed = ParsedWorkbook(
        file_name="no-headers.xlsx",
        file_type="xlsx",
        checksum="def",
        sheets=[
            _grid(
                "Sheet1",
                [
                    ["Base Set", None, None],
                    ["1", "Alpha,", "NYK"],
                    ["2", "Beta,", "BOS"],
                    ["3", "Gamma,", "CHI"],
                    ["4", "Delta,", "MIA"],
                    ["5", "Epsilon,", "DAL"],
                    ["6", "Zeta,", "DEN"],
                    ["7", "Eta,", "LAL"],
                    ["8", "Theta,", "GSW"],
                    ["9", "Iota,", "PHX"],
                    ["10", "Kappa,", "SAC"],
                ],
            )
        ],
        warnings=[],
    )
    result = recognize_workbook(parsed, persist_pattern=False)
    assert len(result.checklist.entries) >= 10
    assert result.recommended_import_strategy == "sectioned_sheet"


def test_multiple_canonical_candidates_picks_one() -> None:
    rows = [["Full Checklist", None, None]] + [
        [str(i), f"Player {i},", "Team"] for i in range(1, 60)
    ]
    alt = [["Checklist", None, None]] + [
        [str(i), f"Other {i},", "Team"] for i in range(1, 20)
    ]
    parsed = ParsedWorkbook(
        file_name="multi.xlsx",
        file_type="xlsx",
        checksum="ghi",
        sheets=[_grid("Full Checklist", rows), _grid("Checklist", alt)],
        warnings=[],
    )
    result = recognize_workbook(parsed, persist_pattern=False)
    canonical = [s for s in result.sheets if s.purpose == "canonical"]
    assert len(canonical) == 1
    assert canonical[0].name == "Full Checklist"


def test_duplicate_team_sheet_does_not_add_rows() -> None:
    parsed = parse_upload(SYNTHETIC.read_bytes(), file_name=SYNTHETIC.name)
    result = recognize_workbook(parsed, persist_pattern=False)
    assert len(result.checklist.entries) == 1040
    assert sum(1 for e in result.checklist.entries if e.card_number == "JP-13") == 1


def test_synthetic_regression_recognition_engine() -> None:
    parsed = parse_upload(SYNTHETIC.read_bytes(), file_name=SYNTHETIC.name)
    result = recognize_workbook(parsed, persist_pattern=False)
    assert [s.name for s in result.sheets if s.purpose == "canonical"] == ["Full Checklist"]
    assert "Teams" in [s.name for s in result.sheets if s.purpose == "enrichment"]
    assert len(result.checklist.entries) == 1040
    assert result.report.recognized_sections == 27
    assert result.report.overall_confidence == "high"
    assert "Ready to import" in result.report.recommendations

    jp = next(
        e
        for e in result.checklist.entries
        if e.card_number == "JP-13" and e.player_name == "Casey Insert"
    )
    assert jp.subset == "Jam Packed"
    assert jp.checklist_group == "insert"
    assert jp.rookie_card is False

    hrs = next(e for e in result.checklist.entries if e.card_number == "HRS-AB")
    assert hrs.rookie_card is True
    assert hrs.autograph is True
