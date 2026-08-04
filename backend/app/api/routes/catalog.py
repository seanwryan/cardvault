"""Catalog search, valuation, import, and local set APIs."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.integrations.card_catalog import service as catalog_service
from app.integrations.pricing import service as pricing_service
from app.models.card import Sport
from app.schemas.catalog import (
    CatalogCardResponse,
    CatalogSearchResponse,
    ValuationResponse,
)
from app.schemas.catalog_import import (
    CSV_COLUMNS,
    CatalogImportSummary,
    CatalogSetCardResponse,
    CatalogSetResponse,
)
from app.services import catalog_import as catalog_import_service
from app.services import catalog_sets as catalog_sets_service
from app.services import combined_import as combined_import_service

router = APIRouter(prefix="/api/catalog", tags=["Catalog"])
settings = get_settings()


@router.get(
    "/search",
    response_model=CatalogSearchResponse,
    summary="Search card catalog",
    description=(
        "Search the configured catalog provider and return normalized matches. "
        "With provider=auto (default), CardSight is tried first when configured, "
        "then local catalog, then mock. Failures fall back instead of hard errors "
        "when other providers return results."
    ),
)
def search_catalog(
    q: str = Query(..., min_length=1, description="Free-text catalog query"),
    limit: int = Query(default=20, ge=1, le=50),
    provider: Optional[str] = Query(
        default=None,
        description="Catalog provider override (auto, cardsight, local, mock, combined)",
    ),
    db: Session = Depends(get_db),
) -> CatalogSearchResponse:
    """Search catalog cards by keyword."""
    results, warning, fallback_used = catalog_service.search_catalog(
        q,
        limit=limit,
        db=db,
        provider=provider,
    )
    active = (provider or settings.catalog_provider).lower()
    return CatalogSearchResponse(
        query=q,
        results=[CatalogCardResponse.from_catalog(item) for item in results],
        count=len(results),
        provider=active,
        fallback_used=fallback_used,
        warning=warning,
    )


@router.get(
    "/schema",
    summary="Catalog CSV schema",
    description="Return the expected CSV columns for checklist imports.",
)
def get_catalog_csv_schema() -> dict:
    """Document the stable CSV import format."""
    return {
        "columns": CSV_COLUMNS,
        "required": [
            "sport",
            "season",
            "manufacturer",
            "product_name",
            "card_number",
            "player_name",
            "source_name",
        ],
        "notes": (
            "This format is for user-supplied checklist data. CardVault does not "
            "scrape or redistribute proprietary checklists."
        ),
    }


@router.post(
    "/imports/validate",
    response_model=CatalogImportSummary,
    summary="Validate catalog CSV",
    description="Parse and validate a checklist CSV without writing records.",
)
async def validate_catalog_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CatalogImportSummary:
    """Dry-run validation for a catalog CSV upload."""
    content = (await file.read()).decode("utf-8-sig")
    return catalog_import_service.validate_catalog_import(content, db)


@router.post(
    "/imports",
    response_model=CatalogImportSummary,
    summary="Import catalog CSV",
    description=(
        "Import valid checklist rows. Requires confirm=true. "
        "Duplicates are skipped (idempotent)."
    ),
)
async def import_catalog_csv(
    confirm: bool = Query(
        default=False,
        description="Must be true to persist imported rows",
    ),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CatalogImportSummary:
    """Import catalog checklist rows from CSV."""
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Import requires confirm=true. "
                "Use POST /api/catalog/imports/validate for a dry run."
            ),
        )
    content = (await file.read()).decode("utf-8-sig")
    return catalog_import_service.import_catalog_csv(content, db, confirm=True)


@router.post(
    "/imports/combined/validate",
    summary="Validate a pasted master card list",
)
async def validate_combined_master_list(
    master_list_text: Optional[str] = None,
    master_list_file: Optional[UploadFile] = File(default=None),
) -> dict:
    text = master_list_text
    if (not text or not text.strip()) and master_list_file is not None:
        raw = await master_list_file.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
    if not (text or "").strip():
        raise HTTPException(status_code=400, detail="master_list_text or master_list_file required")
    return combined_import_service.validate_master_list_text(text or "")


@router.post(
    "/imports/combined/preview",
    summary="Preview master list parse (without XLSX matching)",
)
async def preview_combined_master_list(
    master_list_text: Optional[str] = None,
    master_list_file: Optional[UploadFile] = File(default=None),
) -> dict:
    text = master_list_text
    if (not text or not text.strip()) and master_list_file is not None:
        raw = await master_list_file.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
    if not (text or "").strip():
        raise HTTPException(status_code=400, detail="master_list_text or master_list_file required")
    return combined_import_service.validate_master_list_text(text or "")


@router.get(
    "/sets",
    response_model=List[CatalogSetResponse],
    summary="List imported catalog sets",
)
def list_catalog_sets(
    sport: Optional[Sport] = Query(default=None),
    season: Optional[str] = Query(default=None),
    manufacturer: Optional[str] = Query(default=None),
    product_name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[CatalogSetResponse]:
    """List imported sets with optional filters."""
    return catalog_sets_service.list_catalog_sets(
        db,
        sport=sport,
        season=season,
        manufacturer=manufacturer,
        product_name=product_name,
    )


@router.get(
    "/sets/{set_id}",
    response_model=CatalogSetResponse,
    summary="Get a catalog set",
    responses={404: {"description": "Catalog set not found"}},
)
def get_catalog_set(set_id: str, db: Session = Depends(get_db)) -> CatalogSetResponse:
    """Return set metadata and card count."""
    return catalog_sets_service.get_catalog_set(db, set_id)


@router.get(
    "/sets/{set_id}/cards",
    response_model=List[CatalogSetCardResponse],
    summary="List cards in a catalog set",
    responses={404: {"description": "Catalog set not found"}},
)
def list_catalog_set_cards(
    set_id: str,
    q: Optional[str] = Query(default=None, description="Search within the set"),
    limit: int = Query(default=settings.default_page_limit, ge=1, le=settings.max_page_limit),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> List[CatalogSetCardResponse]:
    """Search and paginate cards inside one imported set."""
    return catalog_sets_service.list_catalog_set_cards(
        db,
        set_id,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/cards/{provider}/{provider_card_id}",
    response_model=CatalogCardResponse,
    summary="Get a catalog card",
    responses={404: {"description": "Catalog card not found"}},
)
def get_catalog_card(
    provider: str,
    provider_card_id: str,
    db: Session = Depends(get_db),
) -> CatalogCardResponse:
    """Fetch one normalized catalog card."""
    card = catalog_service.get_catalog_card(provider, provider_card_id, db=db)
    return CatalogCardResponse.from_catalog(card)


@router.get(
    "/cards/{provider}/{provider_card_id}/valuation",
    response_model=ValuationResponse,
    summary="Get estimated market value",
    description=(
        "Return an estimated value for a catalog card. Local catalog identification "
        "does not invent pricing data. CardSight estimates never invent prices."
    ),
    responses={404: {"description": "Valuation unavailable"}},
)
def get_catalog_valuation(
    provider: str,
    provider_card_id: str,
    condition: Optional[str] = Query(default=None),
    grading_company: Optional[str] = Query(default=None),
    grade: Optional[str] = Query(default=None),
    force: bool = Query(
        default=False,
        description="Backend-only force refresh past pricing cooldown",
    ),
    db: Session = Depends(get_db),
) -> ValuationResponse:
    """Look up a valuation estimate without mutating inventory."""
    result = pricing_service.get_valuation(
        provider=provider,
        provider_card_id=provider_card_id,
        condition=condition,
        grading_company=grading_company,
        grade=grade,
        force=force,
        db=db,
    )
    return ValuationResponse.model_validate(result.model_dump())
