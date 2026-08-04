"""Hybrid deterministic + optional AI master-list interpretation."""

from app.services.master_list_interpretation.ai import (
    AIInterpreter,
    AIProviderClient,
    CallableAIProviderClient,
)
from app.services.master_list_interpretation.base import MasterListInterpreter
from app.services.master_list_interpretation.convert import (
    interpretation_to_parsed_master_list,
    sections_from_parsed,
)
from app.services.master_list_interpretation.deterministic import DeterministicInterpreter
from app.services.master_list_interpretation.factory import get_master_list_interpreter
from app.services.master_list_interpretation.hybrid import HybridInterpreter
from app.services.master_list_interpretation.types import (
    GroupDebugReport,
    InterpretedGroup,
    InterpretationResult,
    MasterListSection,
    XlsxInterpretationContext,
)

__all__ = [
    "AIInterpreter",
    "AIProviderClient",
    "CallableAIProviderClient",
    "DeterministicInterpreter",
    "GroupDebugReport",
    "HybridInterpreter",
    "InterpretedGroup",
    "InterpretationResult",
    "MasterListInterpreter",
    "MasterListSection",
    "XlsxInterpretationContext",
    "get_master_list_interpreter",
    "interpretation_to_parsed_master_list",
    "sections_from_parsed",
]
