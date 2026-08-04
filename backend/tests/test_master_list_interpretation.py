"""Hybrid master-list interpretation tests (Hoops fixture + AI validation)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from app.core.config import Settings
from app.services.group_matching import XlsxGroupSummary, build_xlsx_summaries, match_master_to_xlsx
from app.services.master_list_interpretation import (
    AIInterpreter,
    CallableAIProviderClient,
    DeterministicInterpreter,
    HybridInterpreter,
    XlsxInterpretationContext,
    get_master_list_interpreter,
    interpretation_to_parsed_master_list,
)
from app.services.master_list_interpretation.convert import sections_from_parsed
from app.services.master_list_parse import parse_master_list
from app.services.combined_import import preview_from_texts

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "synthetic_demo_master_card_list.txt"
)


def _hoops_xlsx_context() -> XlsxInterpretationContext:
    rows = []
    for name, count, prefix in [
        ("Base Set", 300, None),
        ("Jam Packed", 15, "JP"),
        ("Bounce House", 25, None),
        ("Hoops Rookie Signatures", 40, "HRS"),
        ("Finals Pursuit", 100, "FP"),
        ("Oasis", 25, None),
        ("Base – Highlights", 10, None),
        ("Base – All-Stars", 30, None),
    ]:
        for i in range(count):
            number = f"{prefix}-{i+1}" if prefix else str(i + 1)
            rows.append(
                {
                    "subset_name": name,
                    "card_number": number,
                    "player_name": f"Player {i}",
                    "checklist_group": "base" if "Base" in name else "insert",
                }
            )
    return XlsxInterpretationContext(groups=build_xlsx_summaries(rows))


def test_deterministic_hoops_variants_and_versions():
    text = FIXTURE.read_text(encoding="utf-8")
    interpreter = DeterministicInterpreter()
    result = interpreter.interpret_text(text, _hoops_xlsx_context())
    by_name = {g.name: g for g in result.groups}

    base = by_name["Base Set"]
    assert base.has_standard is True
    variant_names = {v.name for v in base.variants}
    assert "Rainbow" in variant_names
    assert "Rainbow Yellow" in variant_names
    assert "Pixel Burst Platinum" in variant_names
    assert len(base.variants) >= 5  # not only Standard (Standard is added at preview)

    jam = by_name["Jam Packed"]
    jam_names = {v.name for v in jam.variants}
    assert jam_names == {
        "Green Hoops",
        "Orange Hoops",
        "Light Burst",
        "Light Burst Purple",
        "Light Burst Platinum",
    }
    assert "Rainbow" not in jam_names

    hrs = by_name["Hoops Rookie Signatures"]
    assert hrs.category == "autograph"
    assert {v.name for v in hrs.variants} >= {"Pixel Burst", "Pixel Burst Purple", "Platinum"}

    finals = by_name["Finals Pursuit"]
    assert finals.has_standard is False
    assert finals.variant_section == "version"
    assert "First Round" in {v.name for v in finals.variants}
    assert not any(v.name.casefold() == "standard" for v in finals.variants)

    # Debug report present for each group
    assert len(result.debug_reports) >= 5
    jam_report = next(r for r in result.debug_reports if r.group_name == "Jam Packed")
    assert jam_report.deterministic_result is not None
    assert jam_report.final_merged_result is not None
    assert jam_report.source_lines


def test_exact_high_confidence_groups_not_needing_review():
    text = FIXTURE.read_text(encoding="utf-8")
    context = _hoops_xlsx_context()
    rows = []
    for summary in context.groups.values():
        for i in range(summary.card_count):
            rows.append(
                {
                    "subset_name": summary.name,
                    "card_number": next(iter(summary.card_numbers), str(i)),
                    "player_name": f"P{i}",
                }
            )
    preview = preview_from_texts(
        checklist_entry_count=sum(s.card_count for s in context.groups.values()),
        xlsx_rows=rows,
        master_list_text=text,
    )
    review_names = {g["master_group_name"] for g in preview["groups"]}
    auto_names = {g["master_group_name"] for g in preview["auto_accepted_groups"]}
    for required in (
        "Base Set",
        "Jam Packed",
        "Bounce House",
        "Hoops Rookie Signatures",
        "Finals Pursuit",
        "Base – Highlights",
        "Base – All-Stars",
    ):
        assert required in auto_names
        assert required not in review_names
    assert preview["groups_needing_review"] == 0


def test_deterministic_mode_without_ai_provider(monkeypatch):
    monkeypatch.setenv("MASTER_LIST_INTERPRETER", "deterministic")
    monkeypatch.setenv("MASTER_LIST_AI_PROVIDER", "")
    # Clear cached settings
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        interpreter = get_master_list_interpreter(
            Settings(
                master_list_interpreter="deterministic",
                master_list_ai_provider=None,
                master_list_ai_model=None,
            )
        )
        assert isinstance(interpreter, DeterministicInterpreter)
        text = FIXTURE.read_text(encoding="utf-8")
        result = interpreter.interpret_text(text, _hoops_xlsx_context())
        assert result.ai_used is False
        assert any(g.name == "Base Set" for g in result.groups)
    finally:
        get_settings.cache_clear()


def test_hybrid_without_ai_provider_falls_back():
    interpreter = HybridInterpreter(
        deterministic=DeterministicInterpreter(),
        ai=AIInterpreter(client=None),
    )
    text = FIXTURE.read_text(encoding="utf-8")
    result = interpreter.interpret_text(text, _hoops_xlsx_context())
    assert result.interpreter_mode == "hybrid"
    assert result.ai_used is False
    assert any(g.name == "Jam Packed" for g in result.groups)


def test_unsupported_ai_variants_are_rejected():
    # Force an ambiguous section so Hybrid sends it to AI
    ambiguous_text = (
        "Mystery Insert\n"
        "12 cards\n"
        "\n"
        "Parallels\n"
        "!!!\n"  # malformed → marks group ambiguous
        "Green Foil /99\n"
    )
    parsed = parse_master_list(ambiguous_text)
    assert parsed.groups
    assert parsed.groups[0].ambiguous is True
    sections = sections_from_parsed(parsed)

    def fake_complete(*, system: str, user: str) -> Dict[str, Any]:
        del system, user
        return {
            "groups": [
                {
                    "name": "Mystery Insert",
                    "category": "insert",
                    "expected_card_count": 12,
                    "has_standard": True,
                    "variant_section": "parallel",
                    "variants": [
                        {
                            "name": "Green Foil",
                            "serial_limit": 99,
                            "one_of_one": False,
                            "variant_type": "parallel",
                            "raw_line": "Green Foil /99",
                        },
                        {
                            "name": "Invented Ultra Rare Phantom",
                            "serial_limit": 1,
                            "one_of_one": True,
                            "variant_type": "parallel",
                            "raw_line": "Invented Ultra Rare Phantom 1/1",
                        },
                    ],
                    "card_number_examples": [],
                    "player_examples": [],
                    "confidence": "medium",
                }
            ]
        }

    hybrid = HybridInterpreter(
        deterministic=DeterministicInterpreter(),
        ai=AIInterpreter(client=CallableAIProviderClient(fake_complete)),
    )
    context = XlsxInterpretationContext(
        groups={
            "Mystery Insert": XlsxGroupSummary(
                name="Mystery Insert", card_count=12
            )
        }
    )
    result = hybrid.interpret_sections(sections, context)
    assert result.ai_used is True
    mystery = next(g for g in result.groups if g.name == "Mystery Insert")
    names = {v.name for v in mystery.variants}
    assert "Green Foil" in names
    assert "Invented Ultra Rare Phantom" not in names
    assert any("Rejected unsupported AI variant" in w for w in result.warnings)

    report = next(r for r in result.debug_reports if r.group_name == "Mystery Insert")
    assert report.ai_interpretation is not None
    assert any("Invented" in w or "Rejected" in w for w in report.warnings)
    assert report.final_merged_result is not None


def test_hybrid_rejects_ai_invented_checklist_card_numbers():
    ambiguous_text = "Oasis\n25 cards\n\nParallels\n!!!\nPlatinum 1/1\n"
    sections = sections_from_parsed(parse_master_list(ambiguous_text))

    def fake_complete(*, system: str, user: str) -> Dict[str, Any]:
        del system, user
        return {
            "groups": [
                {
                    "name": "Oasis",
                    "category": "insert",
                    "expected_card_count": 25,
                    "has_standard": True,
                    "variant_section": "parallel",
                    "variants": [
                        {
                            "name": "Platinum",
                            "serial_limit": 1,
                            "one_of_one": True,
                            "variant_type": "parallel",
                            "raw_line": "Platinum 1/1",
                        }
                    ],
                    "card_number_examples": ["FAKE-999"],
                    "player_examples": ["Nobody Real"],
                    "confidence": "high",
                }
            ]
        }

    hybrid = HybridInterpreter(
        ai=AIInterpreter(client=CallableAIProviderClient(fake_complete))
    )
    result = hybrid.interpret_sections(
        sections,
        XlsxInterpretationContext(
            groups={"Oasis": XlsxGroupSummary(name="Oasis", card_count=25)}
        ),
    )
    oasis = next(g for g in result.groups if g.name == "Oasis")
    assert "FAKE-999" not in oasis.card_number_examples
    assert any("Ignored AI card-number" in w or "not in source" in w for w in result.warnings)


def test_interpretation_to_parsed_preserves_match_pipeline():
    text = FIXTURE.read_text(encoding="utf-8")
    result = DeterministicInterpreter().interpret_text(text, _hoops_xlsx_context())
    master = interpretation_to_parsed_master_list(result)
    matches = match_master_to_xlsx(master, _hoops_xlsx_context().groups)
    exact = [m for m in matches if m.confidence == "exact"]
    assert len(exact) >= 5
    finals = next(m for m in matches if m.master_group.name == "Finals Pursuit")
    assert finals.master_group.has_standard is False
