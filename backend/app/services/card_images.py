"""Local card image storage, validation, and thumbnails."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, Tuple

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings

ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

THUMB_MAX_EDGE = 320


def media_root() -> Path:
    settings = get_settings()
    root = Path(settings.media_root).expanduser()
    if not root.is_absolute():
        # Resolve relative to backend working directory.
        root = (Path.cwd() / root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    (root / "cards").mkdir(parents=True, exist_ok=True)
    return root


def media_url_for(relative_path: str | None) -> str | None:
    if not relative_path:
        return None
    cleaned = relative_path.lstrip("/")
    prefix = get_settings().media_url_prefix.rstrip("/")
    return f"{prefix}/{cleaned}"


def _safe_relative(path: str) -> Path:
    """Ensure a stored relative path stays under media_root/cards."""
    root = media_root()
    cards_root = (root / "cards").resolve()
    candidate = (root / path).resolve()
    if cards_root not in candidate.parents and candidate != cards_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image path",
        )
    return candidate


def validate_and_store_image(upload: UploadFile) -> Dict[str, str]:
    """Validate MIME/size, store original + thumbnail, return relative paths."""
    settings = get_settings()
    content_type = (upload.content_type or "").lower().strip()
    if content_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Use JPEG, PNG, or WebP.",
        )

    data = upload.file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty image upload",
        )
    if len(data) > settings.max_image_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image exceeds maximum size of {settings.max_image_upload_bytes} bytes",
        )

    extension = ALLOWED_IMAGE_MIME_TYPES[content_type]
    file_id = str(uuid.uuid4())
    relative_original = f"cards/{file_id}{extension}"
    relative_thumb = f"cards/{file_id}_thumb.webp"

    root = media_root()
    original_path = root / relative_original
    thumb_path = root / relative_thumb

    try:
        from io import BytesIO

        with Image.open(BytesIO(data)) as image:
            image.load()
            original = image.convert("RGB") if image.mode not in {"RGB", "RGBA"} else image
            # Preserve original bytes for JPEG/PNG/WebP as uploaded.
            original_path.write_bytes(data)

            thumb = original.copy()
            thumb.thumbnail((THUMB_MAX_EDGE, THUMB_MAX_EDGE))
            if thumb.mode == "RGBA":
                background = Image.new("RGB", thumb.size, (255, 255, 255))
                background.paste(thumb, mask=thumb.split()[3])
                thumb = background
            elif thumb.mode != "RGB":
                thumb = thumb.convert("RGB")
            thumb.save(thumb_path, format="WEBP", quality=80)
    except UnidentifiedImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is not a valid image",
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to process image upload",
        ) from exc

    return {
        "local_image_path": relative_original,
        "local_image_thumb_path": relative_thumb,
        "url": media_url_for(relative_original) or "",
        "thumb_url": media_url_for(relative_thumb) or "",
    }


def delete_local_images(paths: Tuple[str | None, str | None]) -> None:
    for relative in paths:
        if not relative:
            continue
        try:
            path = _safe_relative(relative)
            if path.exists() and path.is_file():
                path.unlink()
        except HTTPException:
            continue
