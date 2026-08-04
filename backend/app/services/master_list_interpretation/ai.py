"""AI-assisted master-list section interpreter (optional providers)."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Sequence

from app.services.master_list_interpretation.base import MasterListInterpreter
from app.services.master_list_interpretation.types import (
    InterpretedGroup,
    InterpretedVariant,
    InterpretationResult,
    MasterListSection,
    XlsxInterpretationContext,
    group_to_dict,
)


class AIProviderClient(ABC):
    """Pluggable structured-output client for master-list interpretation."""

    @abstractmethod
    def complete_json(self, *, system: str, user: str) -> Dict[str, Any]:
        raise NotImplementedError


class NullAIProviderClient(AIProviderClient):
    def complete_json(self, *, system: str, user: str) -> Dict[str, Any]:
        del system, user
        return {"groups": []}


class CallableAIProviderClient(AIProviderClient):
    """Test/helper wrapper around a callable returning a dict."""

    def __init__(self, fn) -> None:
        self._fn = fn

    def complete_json(self, *, system: str, user: str) -> Dict[str, Any]:
        return self._fn(system=system, user=user)


_SYSTEM_PROMPT = """You interpret ambiguous sports-card master-list sections.
Return STRICT JSON only with this shape:
{
  "groups": [
    {
      "name": "string",
      "category": "base|insert|autograph|other",
      "expected_card_count": 0,
      "has_standard": true,
      "variant_section": "parallel|version|null",
      "variants": [
        {
          "name": "string",
          "serial_limit": null,
          "one_of_one": false,
          "variant_type": "parallel|version|autograph",
          "odds_text": null,
          "raw_line": "string",
          "source_line_start": 1,
          "source_line_end": 1
        }
      ],
      "card_number_examples": ["JP-1"],
      "player_examples": ["Player Name"],
      "source_line_start": 1,
      "source_line_end": 10,
      "confidence": "high|medium|low"
    }
  ]
}
Rules:
- Do not invent checklist cards that are not evidenced in the provided lines.
- Variants must come from the source text.
- Versions sections have has_standard=false.
- card_number_examples are evidence only; XLSX remains authoritative for checklist entries.
"""


def _build_user_payload(
    sections: Sequence[MasterListSection],
    xlsx_context: XlsxInterpretationContext,
) -> str:
    xlsx_names = [
        {"name": s.name, "card_count": s.card_count, "prefixes": sorted(s.prefixes)}
        for s in xlsx_context.groups.values()
    ]
    payload = {
        "xlsx_groups": xlsx_names[:80],
        "set_name": xlsx_context.set_name,
        "year": xlsx_context.year,
        "manufacturer": xlsx_context.manufacturer,
        "sections": [
            {
                "section_id": s.section_id,
                "line_start": s.line_start,
                "line_end": s.line_end,
                "ambiguous_reasons": s.ambiguous_reasons,
                "context_before": s.neighboring_context_before,
                "lines": s.lines,
                "context_after": s.neighboring_context_after,
                "deterministic_partial": (
                    group_to_dict(s.deterministic_group)
                    if s.deterministic_group
                    else None
                ),
            }
            for s in sections
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


def _parse_variant(raw: Dict[str, Any]) -> Optional[InterpretedVariant]:
    name = str(raw.get("name") or "").strip()
    if not name:
        return None
    serial = raw.get("serial_limit")
    try:
        serial_limit = int(serial) if serial is not None else None
    except (TypeError, ValueError):
        serial_limit = None
    return InterpretedVariant(
        name=name,
        serial_limit=serial_limit,
        one_of_one=bool(raw.get("one_of_one")) or serial_limit == 1,
        variant_type=str(raw.get("variant_type") or "parallel"),
        odds_text=raw.get("odds_text"),
        raw_line=raw.get("raw_line") or name,
        source_line_start=raw.get("source_line_start"),
        source_line_end=raw.get("source_line_end"),
    )


def parse_ai_groups_payload(payload: Dict[str, Any]) -> List[InterpretedGroup]:
    groups_raw = payload.get("groups") if isinstance(payload, dict) else None
    if not isinstance(groups_raw, list):
        # Allow a bare list
        if isinstance(payload, list):
            groups_raw = payload
        else:
            return []
    out: List[InterpretedGroup] = []
    for item in groups_raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        variants = []
        for v in item.get("variants") or []:
            if isinstance(v, dict):
                parsed = _parse_variant(v)
                if parsed:
                    variants.append(parsed)
        variant_section = item.get("variant_section")
        if variant_section in ("", "null", None):
            variant_section = None
        has_standard = bool(item.get("has_standard", True))
        if variant_section == "version":
            has_standard = False
        out.append(
            InterpretedGroup(
                name=name,
                category=str(item.get("category") or "insert"),
                expected_card_count=(
                    int(item["expected_card_count"])
                    if item.get("expected_card_count") is not None
                    else None
                ),
                has_standard=has_standard,
                variant_section=variant_section,
                variants=variants,
                card_number_examples=[
                    str(x) for x in (item.get("card_number_examples") or []) if x
                ],
                player_examples=[
                    str(x) for x in (item.get("player_examples") or []) if x
                ],
                source_line_start=item.get("source_line_start"),
                source_line_end=item.get("source_line_end"),
                confidence=str(item.get("confidence") or "medium"),
                source="ai",
            )
        )
    return out


def extract_json_object(text: str) -> Dict[str, Any]:
    """Best-effort extract of a JSON object from a model response."""
    text = (text or "").strip()
    if not text:
        return {"groups": []}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {"groups": data}
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            return {"groups": []}
    return {"groups": []}


class AIInterpreter(MasterListInterpreter):
    """Send ambiguous sections to a structured-output AI provider.

    When no client is configured, returns an empty result (caller should fall back).
    """

    def __init__(self, client: Optional[AIProviderClient] = None) -> None:
        self.client = client

    @property
    def available(self) -> bool:
        return self.client is not None and not isinstance(
            self.client, NullAIProviderClient
        )

    def interpret_sections(
        self,
        sections: Sequence[MasterListSection],
        xlsx_context: XlsxInterpretationContext,
    ) -> InterpretationResult:
        if not sections:
            return InterpretationResult(
                interpreter_mode="ai",
                ai_used=False,
                ambiguous_sections_sent=0,
            )
        if not self.available or self.client is None:
            return InterpretationResult(
                warnings=["AI interpreter unavailable; no provider configured"],
                interpreter_mode="ai",
                ai_used=False,
                ambiguous_sections_sent=0,
            )
        try:
            payload = self.client.complete_json(
                system=_SYSTEM_PROMPT,
                user=_build_user_payload(sections, xlsx_context),
            )
            if isinstance(payload, str):
                payload = extract_json_object(payload)
            groups = parse_ai_groups_payload(payload if isinstance(payload, dict) else {})
            return InterpretationResult(
                groups=groups,
                interpreter_mode="ai",
                ai_used=True,
                ambiguous_sections_sent=len(sections),
            )
        except Exception as exc:  # noqa: BLE001 — AI is optional; never fail import
            return InterpretationResult(
                warnings=[f"AI interpretation failed: {exc}"],
                interpreter_mode="ai",
                ai_used=False,
                ambiguous_sections_sent=len(sections),
            )
