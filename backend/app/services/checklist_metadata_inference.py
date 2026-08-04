"""Compatibility shim — inference lives in checklist_recognition."""

from app.services.checklist_recognition.metadata_inference import (  # noqa: F401
    FieldEvidence,
    InferredMetadata,
    apply_inference_to_mapping,
    confidence_summary,
    display_labels_from_flags,
    evidence_to_json,
    infer_from_column_values,
    infer_from_enrichment_sheet_name,
    infer_from_section_title,
    infer_row_metadata,
    merge_inference,
    parse_boolean_marker,
    parse_print_run,
)

__all__ = [
    "FieldEvidence",
    "InferredMetadata",
    "apply_inference_to_mapping",
    "confidence_summary",
    "display_labels_from_flags",
    "evidence_to_json",
    "infer_from_column_values",
    "infer_from_enrichment_sheet_name",
    "infer_from_section_title",
    "infer_row_metadata",
    "merge_inference",
    "parse_boolean_marker",
    "parse_print_run",
]
