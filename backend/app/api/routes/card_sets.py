"""Card set registry API routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from typing import List, Optional, Union

from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.card_set import (
    CardSetEnrichmentResponse,
    CardSetResponse,
    CardSetSearchResponse,
    CardSetUpdateRequest,
    ChecklistFileDryRunResponse,
    ChecklistFileImportRequest,
    ChecklistFileImportResponse,
    ChecklistFilePreviewResponse,
    ChecklistFileSheetPreviewRequest,
    ChecklistFileSheetPreviewResponse,
    ChecklistGroupsResponse,
    ChecklistImportPreviewResponse,
    ChecklistImportResponse,
    ChecklistReanalysisResponse,
    ChecklistVariantCreateRequest,
    ChecklistVariantItem,
    ChecklistVariantListResponse,
    ChecklistVariantUpdateRequest,
    CombinedImportConfirmResponse,
    CombinedImportPreviewResponse,
    ParallelDefinitionImportRequest,
    ParallelDefinitionImportResponse,
    ParallelDefinitionListResponse,
    ParallelDefinitionPreviewRequest,
    ParallelDefinitionPreviewResponse,
    ReleaseCardSearchResponse,
)
from app.schemas.catalog import CatalogCardResponse
from app.services import card_set_enrichment as enrichment_service
from app.services import card_sets as card_sets_service
from app.services import checklist_file_import as checklist_file_service
from app.services import checklist_import as checklist_service
from app.services import checklist_reanalysis as reanalysis_service
from app.services import checklist_variants as checklist_variants_service
from app.services import combined_import as combined_import_service
from app.services import parallel_definitions as parallel_definitions_service
from app.services import release_card_search as release_search_service

router = APIRouter(prefix="/api/card-sets", tags=["Card Sets"])


@router.get(
    "/search",
    response_model=CardSetSearchResponse,
    summary="Search local tracked card sets",
    description="Search CardVault's local CardSet registry only. Never calls CardSight.",
)
def search_local_card_sets(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> CardSetSearchResponse:
    return card_sets_service.search_local_card_sets(db, q, limit=limit)


@router.get(
    "/providers/cardsight/search",
    response_model=CardSetSearchResponse,
    summary="Search CardSight releases/sets",
    description=(
        "Explicit external search. Call only when the user submits a search. "
        "Uses cache, local monthly budget, and integration run tracking."
    ),
)
def search_cardsight_card_sets(
    q: str = Query(..., min_length=3),
    limit: int = Query(default=15, ge=1, le=20),
    db: Session = Depends(get_db),
) -> CardSetSearchResponse:
    return card_sets_service.search_cardsight_sets(db, q, limit=limit)


@router.get(
    "/{card_set_id}",
    response_model=CardSetResponse,
    summary="Get a tracked card set",
)
def get_card_set(card_set_id: str, db: Session = Depends(get_db)) -> CardSetResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    return enrichment_service.card_set_to_response(card_set)


@router.patch(
    "/{card_set_id}",
    response_model=CardSetResponse,
    summary="Edit set details",
    description="Manually correct CardSet metadata. Does not call CardSight.",
)
def update_card_set(
    card_set_id: str,
    payload: CardSetUpdateRequest,
    db: Session = Depends(get_db),
) -> CardSetResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    updated = enrichment_service.update_card_set_manual(db, card_set, payload)
    return enrichment_service.card_set_to_response(updated)


@router.post(
    "/{card_set_id}/enrich",
    response_model=CardSetEnrichmentResponse,
    summary="Refresh set details from provider",
)
def enrich_card_set(
    card_set_id: str,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> CardSetEnrichmentResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = enrichment_service.enrich_card_set(db, card_set, force=force, commit=True)
    return CardSetEnrichmentResponse.model_validate(result)


@router.get(
    "/{card_set_id}/cards/search",
    response_model=ReleaseCardSearchResponse,
    summary="Search cards within a linked release",
)
def search_card_set_cards(
    card_set_id: str,
    player: str = Query(default="", max_length=255),
    card_number: str = Query(default="", max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> ReleaseCardSearchResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = release_search_service.search_card_set_release_cards(
        db,
        card_set,
        player_name=player,
        card_number=card_number,
        limit=limit,
    )
    return ReleaseCardSearchResponse(
        results=[CatalogCardResponse.from_catalog(item) for item in result["results"]],
        count=result["count"],
        provider=result["provider"],
        cached=result["cached"],
        external_call_made=result["external_call_made"],
        budget_remaining=result.get("budget_remaining"),
        warning=result.get("warning"),
        release_id=result["release_id"],
        source=result.get("source"),
    )


@router.get(
    "/{card_set_id}/checklist/preview",
    response_model=ChecklistImportPreviewResponse,
    summary="Preview checklist import cost",
)
def preview_checklist(
    card_set_id: str,
    db: Session = Depends(get_db),
) -> ChecklistImportPreviewResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = checklist_service.preview_checklist_import(db, card_set)
    return ChecklistImportPreviewResponse.model_validate(result)


@router.post(
    "/{card_set_id}/checklist/import",
    response_model=ChecklistImportResponse,
    summary="Import release checklist",
)
def import_checklist(
    card_set_id: str,
    confirm: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ChecklistImportResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = checklist_service.import_checklist(db, card_set, confirm=confirm)
    return ChecklistImportResponse.model_validate(result)


@router.post(
    "/{card_set_id}/checklist-file/preview",
    response_model=ChecklistFilePreviewResponse,
    summary="Preview an uploaded XLSX/CSV checklist",
    description="Local-only file parse. Never contacts CardSight.",
)
async def preview_checklist_file(
    card_set_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ChecklistFilePreviewResponse:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = checklist_file_service.preview_file_upload(db, card_set, file)
    return ChecklistFilePreviewResponse.model_validate(result)


@router.post(
    "/{card_set_id}/checklist-file/sheet-preview",
    response_model=ChecklistFileSheetPreviewResponse,
    summary="Re-preview a sheet/header selection for an upload token",
)
def preview_checklist_file_sheet(
    card_set_id: str,
    payload: ChecklistFileSheetPreviewRequest,
    db: Session = Depends(get_db),
) -> ChecklistFileSheetPreviewResponse:
    enrichment_service.get_card_set_or_404(db, card_set_id)
    result = checklist_file_service.sheet_preview(
        card_set_id=card_set_id,
        import_token=payload.import_token,
        sheet_name=payload.sheet_name,
        header_row=payload.header_row,
    )
    return ChecklistFileSheetPreviewResponse.model_validate(result)


@router.post(
    "/{card_set_id}/checklist-file/import",
    response_model=Union[ChecklistFileImportResponse, ChecklistFileDryRunResponse],
    summary="Import or dry-run an uploaded checklist file",
    description="Uses the server-side import_token. Never contacts CardSight.",
)
def import_checklist_file(
    card_set_id: str,
    payload: ChecklistFileImportRequest,
    db: Session = Depends(get_db),
) -> Union[ChecklistFileImportResponse, ChecklistFileDryRunResponse]:
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    sheets = list(payload.sheet_names)
    if payload.sheet_name and payload.sheet_name not in sheets:
        sheets.insert(0, payload.sheet_name)
    if not sheets and not payload.smart_import:
        raise HTTPException(status_code=400, detail="Select at least one sheet to import.")
    if payload.smart_import and not sheets:
        # Server-side analysis already chose the canonical sheet.
        analysis_sheet = None
        # Best-effort: import service reads analysis from token.
        sheets = []

    if payload.dry_run:
        result = checklist_file_service.dry_run_import(
            db,
            card_set,
            import_token=payload.import_token,
            sheet_names=sheets,
            header_row=payload.header_row,
            column_mapping=payload.column_mapping,
            import_mode=payload.import_mode,
            duplicate_behavior=payload.duplicate_behavior,
            default_values=payload.default_values,
            use_sheet_as_subset=payload.use_sheet_as_subset,
            smart_import=payload.smart_import,
        )
        return ChecklistFileDryRunResponse.model_validate(result)

    result = checklist_file_service.import_file_checklist(
        db,
        card_set,
        import_token=payload.import_token,
        sheet_names=sheets,
        header_row=payload.header_row,
        column_mapping=payload.column_mapping,
        import_mode=payload.import_mode,
        duplicate_behavior=payload.duplicate_behavior,
        default_values=payload.default_values,
        use_sheet_as_subset=payload.use_sheet_as_subset,
        accept_metadata=payload.accept_metadata,
        source_label=payload.source_label,
        smart_import=payload.smart_import,
    )
    return ChecklistFileImportResponse.model_validate(result)


@router.post(
    "/{card_set_id}/checklist/reanalyze",
    response_model=ChecklistReanalysisResponse,
    summary="Reanalyze checklist metadata locally",
    description="Re-runs inference on stored raw/section data. Zero external calls.",
)
def reanalyze_checklist(
    card_set_id: str,
    db: Session = Depends(get_db),
) -> ChecklistReanalysisResponse:
    result = reanalysis_service.reanalyze_card_set_checklist(db, card_set_id)
    return ChecklistReanalysisResponse.model_validate(result)


@router.get(
    "/{card_set_id}/parallel-definitions",
    response_model=ParallelDefinitionListResponse,
    summary="[Deprecated] List parallel definitions — prefer group variants",
    deprecated=True,
)
def list_parallel_definitions(
    card_set_id: str,
    db: Session = Depends(get_db),
) -> ParallelDefinitionListResponse:
    items = parallel_definitions_service.list_parallel_definitions(db, card_set_id)
    return ParallelDefinitionListResponse(
        card_set_id=card_set_id,
        items=items,
        count=len(items),
    )


@router.get(
    "/{card_set_id}/checklist-groups",
    response_model=ChecklistGroupsResponse,
    summary="List checklist groups with variants",
)
def list_checklist_groups(
    card_set_id: str,
    db: Session = Depends(get_db),
) -> ChecklistGroupsResponse:
    items = checklist_variants_service.list_all_groups_with_variants(db, card_set_id)
    return ChecklistGroupsResponse(
        card_set_id=card_set_id,
        items=items,
        count=len(items),
    )


@router.get(
    "/{card_set_id}/checklist-groups/{group_id}/variants",
    response_model=ChecklistVariantListResponse,
    summary="List variants for a checklist group",
)
def list_group_variants(
    card_set_id: str,
    group_id: str,
    db: Session = Depends(get_db),
) -> ChecklistVariantListResponse:
    items = checklist_variants_service.list_variants(db, card_set_id, group_id)
    return ChecklistVariantListResponse(
        card_set_id=card_set_id,
        checklist_group_id=group_id,
        items=items,
        count=len(items),
    )


@router.post(
    "/{card_set_id}/checklist-groups/{group_id}/variants",
    response_model=ChecklistVariantItem,
    summary="Create a checklist variant on a group",
)
def create_group_variant(
    card_set_id: str,
    group_id: str,
    payload: ChecklistVariantCreateRequest,
    db: Session = Depends(get_db),
) -> ChecklistVariantItem:
    result = checklist_variants_service.create_variant(
        db,
        card_set_id,
        group_id,
        name=payload.name,
        variant_type=payload.variant_type,
        serial_limit=payload.serial_limit,
        one_of_one=payload.one_of_one,
        is_standard=payload.is_standard,
        sort_order=payload.sort_order,
    )
    return ChecklistVariantItem.model_validate(result)


@router.patch(
    "/checklist-variants/{variant_id}",
    response_model=ChecklistVariantItem,
    summary="Update a checklist variant",
)
def patch_checklist_variant(
    variant_id: str,
    payload: ChecklistVariantUpdateRequest,
    db: Session = Depends(get_db),
) -> ChecklistVariantItem:
    result = checklist_variants_service.update_variant(
        db,
        variant_id,
        name=payload.name,
        variant_type=payload.variant_type,
        serial_limit=payload.serial_limit,
        one_of_one=payload.one_of_one,
        is_standard=payload.is_standard,
        sort_order=payload.sort_order,
        clear_serial_limit=payload.clear_serial_limit,
    )
    return ChecklistVariantItem.model_validate(result)


@router.delete(
    "/checklist-variants/{variant_id}",
    summary="Delete an unused checklist variant",
)
def delete_checklist_variant(
    variant_id: str,
    db: Session = Depends(get_db),
) -> dict:
    return checklist_variants_service.delete_variant(db, variant_id)


@router.get(
    "/{card_set_id}/checklist-entries/{entry_id}/variants",
    response_model=ChecklistVariantListResponse,
    summary="List variants for a checklist entry's group",
)
def list_entry_variants(
    card_set_id: str,
    entry_id: str,
    db: Session = Depends(get_db),
) -> ChecklistVariantListResponse:
    from app.models.catalog import CatalogCard

    enrichment_service.get_card_set_or_404(db, card_set_id)
    entry = db.get(CatalogCard, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Checklist entry not found")
    group_id = entry.checklist_group_id
    if not group_id:
        # Ensure groups exist then re-read
        card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
        if card_set.catalog_set_id:
            from app.services import checklist_groups as groups_service

            groups_service.ensure_groups_for_catalog(
                db,
                card_set_id=card_set_id,
                catalog_set_id=card_set.catalog_set_id,
                create_standard=True,
            )
            db.commit()
            db.refresh(entry)
            group_id = entry.checklist_group_id
    if not group_id:
        return ChecklistVariantListResponse(
            card_set_id=card_set_id,
            checklist_group_id="",
            items=[],
            count=0,
        )
    items = checklist_variants_service.list_variants(db, card_set_id, group_id)
    return ChecklistVariantListResponse(
        card_set_id=card_set_id,
        checklist_group_id=group_id,
        items=items,
        count=len(items),
    )


@router.post(
    "/{card_set_id}/imports/combined/preview",
    response_model=CombinedImportPreviewResponse,
    summary="Preview combined checklist + master list import",
)
async def preview_combined_import(
    card_set_id: str,
    checklist_file: Optional[UploadFile] = File(default=None),
    master_list_file: Optional[UploadFile] = File(default=None),
    master_list_text: Optional[str] = Form(default=None),
    import_token: Optional[str] = Form(default=None),
    smart_import: bool = Form(default=True),
    db: Session = Depends(get_db),
) -> CombinedImportPreviewResponse:
    """Accept multipart FormData with checklist_file and master_list_file|master_list_text."""
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = await combined_import_service.combined_preview(
        db,
        card_set,
        checklist_file=checklist_file,
        import_token=import_token,
        master_list_text=master_list_text,
        master_list_file=master_list_file,
        smart_import=smart_import,
    )
    return CombinedImportPreviewResponse.model_validate(result)


@router.post(
    "/{card_set_id}/imports/combined",
    response_model=CombinedImportConfirmResponse,
    summary="Confirm combined checklist + master list import",
)
async def confirm_combined_import(
    card_set_id: str,
    confirm: bool = Query(default=False),
    checklist_file: Optional[UploadFile] = File(default=None),
    master_list_file: Optional[UploadFile] = File(default=None),
    master_list_text: Optional[str] = Form(default=None),
    import_token: Optional[str] = Form(default=None),
    smart_import: bool = Form(default=True),
    source_label: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
) -> CombinedImportConfirmResponse:
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Pass confirm=true to persist the combined import.",
        )
    card_set = enrichment_service.get_card_set_or_404(db, card_set_id)
    result = await combined_import_service.combined_confirm(
        db,
        card_set,
        import_token=import_token,
        checklist_file=checklist_file,
        master_list_text=master_list_text,
        master_list_file=master_list_file,
        smart_import=smart_import,
        source_label=source_label,
    )
    return CombinedImportConfirmResponse.model_validate(result)


@router.post(
    "/{card_set_id}/parallel-definitions/preview",
    response_model=ParallelDefinitionPreviewResponse,
    summary="[Deprecated] Preview pasted parallel definitions",
    deprecated=True,
)
def preview_parallel_definitions(
    card_set_id: str,
    payload: ParallelDefinitionPreviewRequest,
    db: Session = Depends(get_db),
) -> ParallelDefinitionPreviewResponse:
    enrichment_service.get_card_set_or_404(db, card_set_id)
    result = parallel_definitions_service.preview_parallel_definitions(payload.text)
    return ParallelDefinitionPreviewResponse.model_validate(result)


@router.post(
    "/{card_set_id}/parallel-definitions/import",
    response_model=ParallelDefinitionImportResponse,
    summary="[Deprecated] Import pasted parallel definitions — use Import Set instead",
    deprecated=True,
)
def import_parallel_definitions(
    card_set_id: str,
    payload: ParallelDefinitionImportRequest,
    db: Session = Depends(get_db),
) -> ParallelDefinitionImportResponse:
    result = parallel_definitions_service.import_parallel_definitions(
        db,
        card_set_id,
        payload.text,
        replace=payload.replace,
    )
    return ParallelDefinitionImportResponse.model_validate(result)
