"""Master-list interpreter provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from app.services.master_list_interpretation.types import (
    InterpretationResult,
    MasterListSection,
    XlsxInterpretationContext,
)


class MasterListInterpreter(ABC):
    """Interpret segmented master-list sections into structured groups/variants.

    Implementations must not invent checklist card entries. The XLSX remains
    authoritative for which cards exist.
    """

    @abstractmethod
    def interpret_sections(
        self,
        sections: Sequence[MasterListSection],
        xlsx_context: XlsxInterpretationContext,
    ) -> InterpretationResult:
        raise NotImplementedError
