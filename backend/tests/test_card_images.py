"""Tests for local card image validation and storage."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.services import card_images


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _jpeg_bytes(color: tuple[int, int, int] = (20, 120, 200)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (80, 110), color).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_validate_and_store_image_creates_original_and_thumb(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_ROOT", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    upload = UploadFile(
        file=BytesIO(_jpeg_bytes()),
        filename="front.jpg",
        headers={"content-type": "image/jpeg"},
    )
    result = card_images.validate_and_store_image(upload)

    assert result["local_image_path"].startswith("cards/")
    assert result["local_image_thumb_path"].endswith("_thumb.webp")
    assert (Path(get_settings().media_root) / result["local_image_path"]).is_file()
    assert (Path(get_settings().media_root) / result["local_image_thumb_path"]).is_file()
    get_settings.cache_clear()


def test_reject_unsupported_mime(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_ROOT", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    upload = UploadFile(
        file=BytesIO(b"not-an-image"),
        filename="notes.txt",
        headers={"content-type": "text/plain"},
    )
    with pytest.raises(Exception) as exc:
        card_images.validate_and_store_image(upload)
    assert "Unsupported image type" in str(exc.value.detail)
    get_settings.cache_clear()


def test_reject_oversize_image(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_ROOT", str(tmp_path / "uploads"))
    monkeypatch.setenv("MAX_IMAGE_UPLOAD_BYTES", "100")
    get_settings.cache_clear()

    upload = UploadFile(
        file=BytesIO(_jpeg_bytes()),
        filename="front.jpg",
        headers={"content-type": "image/jpeg"},
    )
    with pytest.raises(Exception) as exc:
        card_images.validate_and_store_image(upload)
    assert "maximum size" in str(exc.value.detail).lower()
    get_settings.cache_clear()


def test_media_upload_endpoint(client: TestClient, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_ROOT", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    response = client.post(
        "/api/media/images",
        files={"file": ("front.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["local_image_path"]
    assert payload["url"].startswith("/media/")
    get_settings.cache_clear()
