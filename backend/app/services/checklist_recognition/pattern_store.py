"""Anonymous layout fingerprints for local pattern learning (offline only)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from app.services.checklist_recognition.recognition_models import (
    ClassifiedSheet,
    PatternFingerprint,
    RecognitionWorkbook,
)


def _store_path() -> Path:
    root = Path(__file__).resolve().parents[3] / "data"
    root.mkdir(parents=True, exist_ok=True)
    return root / "recognition_patterns.json"


def build_fingerprint(
    workbook: RecognitionWorkbook,
    sheets: Sequence[ClassifiedSheet],
    *,
    strategy: Optional[str],
    section_count: int,
    column_order: Sequence[str],
    card_count: int,
) -> PatternFingerprint:
    purposes = {s.name: s.purpose for s in sheets}
    density = (
        "xlarge"
        if card_count >= 800
        else "large"
        if card_count >= 300
        else "medium"
        if card_count >= 80
        else "small"
    )
    section_bucket = (
        "many" if section_count >= 20 else "some" if section_count >= 5 else "few"
    )
    payload = {
        "sheet_purposes_sorted": sorted(purposes.values()),
        "strategy": strategy,
        "section_bucket": section_bucket,
        "column_order": list(column_order),
        "density": density,
        "sheet_count_bucket": (
            "multi" if workbook.sheet_count >= 3 else "dual" if workbook.sheet_count == 2 else "single"
        ),
    }
    raw = json.dumps(payload, sort_keys=True)
    signature = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    label = None
    if strategy == "sectioned_sheet" and section_count >= 15 and density in {"large", "xlarge"}:
        label = "sectioned_multi_sheet_sports_checklist"
    return PatternFingerprint(
        signature=signature,
        sheet_purposes=purposes,
        strategy=strategy,
        section_spacing_hint=section_bucket,
        column_order=list(column_order),
        row_density_bucket=density,
        section_count_bucket=section_bucket,
        label=label,
    )


def load_patterns() -> List[Dict]:
    path = _store_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return list(data.get("patterns") or [])


def save_fingerprint(fp: PatternFingerprint) -> Optional[str]:
    """Persist or increment an anonymous fingerprint. Returns matched label if any."""
    patterns = load_patterns()
    matched_label = None
    found = False
    for item in patterns:
        if item.get("signature") == fp.signature:
            item["match_count"] = int(item.get("match_count") or 1) + 1
            matched_label = item.get("label") or fp.label
            found = True
            break
    if not found:
        patterns.append(
            {
                "signature": fp.signature,
                "sheet_purposes": fp.sheet_purposes,
                "strategy": fp.strategy,
                "section_spacing_hint": fp.section_spacing_hint,
                "column_order": fp.column_order,
                "row_density_bucket": fp.row_density_bucket,
                "section_count_bucket": fp.section_count_bucket,
                "match_count": 1,
                "label": fp.label,
            }
        )
        matched_label = fp.label
    path = _store_path()
    path.write_text(
        json.dumps({"patterns": patterns[-200:]}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return matched_label


def find_similar_pattern(fp: PatternFingerprint) -> Optional[str]:
    for item in load_patterns():
        if item.get("signature") == fp.signature:
            return item.get("label") or fp.label
        # Soft match: same strategy + density + section bucket
        if (
            item.get("strategy") == fp.strategy
            and item.get("row_density_bucket") == fp.row_density_bucket
            and item.get("section_count_bucket") == fp.section_count_bucket
            and int(item.get("match_count") or 0) >= 1
        ):
            return item.get("label")
    return None
