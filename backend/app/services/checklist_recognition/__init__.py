"""CardVault Checklist Recognition Engine.

Workbook → Recognition → Canonical Checklist → Import
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.checklist_recognition.recognition_models import (
        CanonicalChecklist,
        ChecklistEntry,
        RecognitionReport,
        RecognitionResult,
    )


def recognize_workbook(*args, **kwargs):
    from app.services.checklist_recognition.recognition_engine import (
        recognize_workbook as _recognize,
    )

    return _recognize(*args, **kwargs)


__all__ = [
    "recognize_workbook",
    "RecognitionResult",
    "RecognitionReport",
    "CanonicalChecklist",
    "ChecklistEntry",
]


def __getattr__(name: str):
    if name in {
        "RecognitionResult",
        "RecognitionReport",
        "CanonicalChecklist",
        "ChecklistEntry",
    }:
        from app.services.checklist_recognition import recognition_models as models

        return getattr(models, name)
    raise AttributeError(name)
