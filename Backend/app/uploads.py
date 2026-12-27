"""Shared validation and bounded reads for image uploads."""
from __future__ import annotations

from fastapi import HTTPException, UploadFile, status

MAX_IMAGE_UPLOAD_BYTES = 25 * 1024 * 1024
_READ_CHUNK_BYTES = 1024 * 1024
_IMAGE_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/tiff",
    "image/bmp",
}


async def read_image_upload(
    file: UploadFile,
    *,
    max_bytes: int | None = None,
) -> bytes:
    """Validate the declared image type and read no more than the configured limit."""
    if max_bytes is None:
        max_bytes = MAX_IMAGE_UPLOAD_BYTES
    if max_bytes <= 0:
        raise ValueError(f"max_bytes must be positive, got {max_bytes}")

    raw_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if raw_type not in _IMAGE_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Unsupported image type: {file.content_type}",
        )

    data = bytearray()
    while len(data) <= max_bytes:
        chunk = await file.read(min(_READ_CHUNK_BYTES, max_bytes - len(data) + 1))
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                "Image exceeds the 25 MiB upload limit.",
            )
    return bytes(data)
