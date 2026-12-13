"""Regression coverage for bounded image-upload reads."""
import asyncio

import pytest
from fastapi import HTTPException, status

from app.deps import get_current_user
from app.uploads import read_image_upload


class _Upload:
    def __init__(self, content: bytes, content_type: str = "image/png"):
        self.content = content
        self.content_type = content_type
        self.read_sizes = []

    async def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if size < 0:
            result, self.content = self.content, b""
            return result
        result, self.content = self.content[:size], self.content[size:]
        return result


def test_read_image_upload_reads_chunks_and_accepts_exact_limit(monkeypatch):
    monkeypatch.setattr("app.uploads._READ_CHUNK_BYTES", 4)
    upload = _Upload(b"12345678")

    result = asyncio.run(read_image_upload(upload, max_bytes=8))

    assert result == b"12345678"
    assert len(upload.read_sizes) > 1
    assert all(size > 0 for size in upload.read_sizes)


def test_read_image_upload_rejects_file_over_limit():
    upload = _Upload(b"123456789")

    with pytest.raises(HTTPException) as error:
        asyncio.run(read_image_upload(upload, max_bytes=8))

    assert error.value.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    assert upload.content == b""


def test_read_image_upload_rejects_unsupported_type_before_reading():
    upload = _Upload(b"image-data", content_type="text/plain")

    with pytest.raises(HTTPException) as error:
        asyncio.run(read_image_upload(upload, max_bytes=8))

    assert error.value.status_code == status.HTTP_400_BAD_REQUEST
    assert upload.read_sizes == []


def test_read_image_upload_accepts_supported_image_types():
    for content_type in ("image/jpeg", "image/png", "image/webp", "image/tiff", "image/bmp"):
        upload = _Upload(b"image-data", content_type=content_type)
        assert asyncio.run(read_image_upload(upload, max_bytes=10)) == b"image-data"


@pytest.mark.parametrize(
    ("path", "files"),
    [
        ("/api/analysis", {"file": ("scene.png", b"123456789", "image/png")}),
        (
            "/api/change",
            {
                "before": ("before.png", b"123456789", "image/png"),
                "after": ("after.png", b"small", "image/png"),
            },
        ),
        (
            "/api/disaster/detect",
            {"file": ("scene.png", b"123456789", "image/png")},
        ),
    ],
)
def test_image_endpoints_reject_oversized_uploads(client, monkeypatch, path, files):
    from app import uploads

    monkeypatch.setattr(uploads, "MAX_IMAGE_UPLOAD_BYTES", 8)
    monkeypatch.setitem(
        client.app.dependency_overrides,
        get_current_user,
        lambda: {"id": "test-user"},
    )

    response = client.post(path, files=files)

    assert response.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    assert response.json()["detail"].startswith("Image exceeds the ")


def test_disaster_endpoint_bounds_optional_baseline_image(client, monkeypatch):
    from app import uploads

    monkeypatch.setattr(uploads, "MAX_IMAGE_UPLOAD_BYTES", 8)
    monkeypatch.setitem(
        client.app.dependency_overrides,
        get_current_user,
        lambda: {"id": "test-user"},
    )

    response = client.post(
        "/api/disaster/detect",
        files={
            "file": ("scene.png", b"small", "image/png"),
            "before": ("baseline.png", b"123456789", "image/png"),
        },
    )

    assert response.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE


def test_disaster_endpoint_rejects_unsupported_baseline_image(client, monkeypatch):
    monkeypatch.setitem(
        client.app.dependency_overrides,
        get_current_user,
        lambda: {"id": "test-user"},
    )

    response = client.post(
        "/api/disaster/detect",
        files={
            "file": ("scene.png", b"small", "image/png"),
            "before": ("baseline.txt", b"not an image", "text/plain"),
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"] == "Unsupported image type: text/plain"
