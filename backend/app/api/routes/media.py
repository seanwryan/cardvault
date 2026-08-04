"""Local media upload endpoints."""

from fastapi import APIRouter, File, UploadFile

from app.services import card_images

router = APIRouter(prefix="/api/media", tags=["Media"])


@router.post(
    "/images",
    summary="Upload a local card image",
    description=(
        "Accepts JPEG, PNG, or WebP up to the configured size limit. "
        "Stores the original and a generated thumbnail under the local media root. "
        "Returns relative paths for SQLite storage and public /media URLs."
    ),
)
def upload_image(file: UploadFile = File(...)) -> dict:
    return card_images.validate_and_store_image(file)
