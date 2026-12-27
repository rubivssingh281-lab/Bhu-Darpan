"""Unit tests for router input validation, upload MIME handling, and path-traversal guards."""
from __future__ import annotations

import asyncio
import io
import pathlib
import sys
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.config import settings
from app.main import app
from app.routers import gridded
from app.uploads import read_image_upload


class _DummyUpload:
    def __init__(self, payload: bytes, content_type: str | None) -> None:
        self._buf = io.BytesIO(payload)
        self.content_type = content_type

    async def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


def test_uploads_normalizes_mime_and_rejects_bad_max_bytes() -> None:
    raw = asyncio.run(read_image_upload(_DummyUpload(b"abc", "IMAGE/JPEG; charset=utf-8")))
    assert raw == b"abc"

    raw_jpg = asyncio.run(read_image_upload(_DummyUpload(b"xyz", "image/jpg")))
    assert raw_jpg == b"xyz"

    try:
        asyncio.run(read_image_upload(_DummyUpload(b"abc", "image/png"), max_bytes=0))
        raise AssertionError("Expected ValueError for max_bytes=0")
    except ValueError:
        pass


def test_gridded_blocks_path_traversal_and_invalid_ids() -> None:
    assert gridded._field("../manifest") is None
    assert gridded._field("..\\secret") is None
    assert gridded._field("sub/dir") is None
    assert gridded._field("") is None


def test_fusion_and_router_validation_via_testclient() -> None:
    orig_refresh = settings.auto_refresh_hours
    settings.auto_refresh_hours = 0
    try:
        with TestClient(app) as client:
            r_reg = client.get("/api/fusion/status?region=bad_region")
            assert r_reg.status_code == 400

            r_var = client.get("/api/fusion/field?var=invalid&region=jk")
            assert r_var.status_code == 400

            r_st = client.get("/api/fusion/surface-temp?region=bad_region")
            assert r_st.status_code == 400

            r_grid = client.get("/api/gridded/field?id=../secret")
            assert r_grid.status_code == 404
    finally:
        settings.auto_refresh_hours = orig_refresh


def test_dashboard_handles_partial_records_and_uses_count_documents() -> None:
    from app.routers import dashboard

    sample_analyses = [
        {"id": "1", "name": "a.png", "created_at": "2026-01-01", "land_cover": None, "object_counts": None, "confidence": None},
        {"id": "2", "name": "b.png", "created_at": "2026-01-02", "land_cover": {"Forest": 60.0}, "object_counts": {"Tree": "2"}, "confidence": 80.0},
    ]
    fake_analyses = SimpleNamespace(find=lambda q: list(sample_analyses))
    fake_changes = SimpleNamespace(count_documents=lambda q: 5)
    fake_db = SimpleNamespace(analyses=fake_analyses, changes=fake_changes, info=lambda: {"backend": "sqlite"})

    with patch.object(dashboard, "db", fake_db):
        out = dashboard.dashboard(user={"id": "u1"})

    assert out["totals"]["images"] == 2
    assert out["totals"]["changes"] == 5
    assert out["totals"]["objects"] == 2
    assert out["avg_confidence"] == 40.0
    assert out["recent"][0]["dominant"] == "Forest"


def test_analysis_and_disaster_reject_bad_coords() -> None:
    from app.routers import analysis, disaster

    fake_file = _DummyUpload(b"pngbytes", "image/png")
    try:
        asyncio.run(analysis.create_analysis(file=fake_file, name="x", lat=95.0, lon=74.0, clusters=None, user={"id": "u1"}))
        raise AssertionError("Expected HTTPException for invalid lat")
    except HTTPException as exc:
        assert exc.status_code == 400

    try:
        asyncio.run(disaster.detect(file=_DummyUpload(b"pngbytes", "image/png"), lat=34.0, lon=None, user={"id": "u1"}))
        raise AssertionError("Expected HTTPException for unpaired lat/lon")
    except HTTPException as exc:
        assert exc.status_code == 400


if __name__ == "__main__":
    test_uploads_normalizes_mime_and_rejects_bad_max_bytes()
    test_gridded_blocks_path_traversal_and_invalid_ids()
    test_fusion_and_router_validation_via_testclient()
    test_dashboard_handles_partial_records_and_uses_count_documents()
    test_analysis_and_disaster_reject_bad_coords()
    print("All router hardening unit tests passed successfully!")
