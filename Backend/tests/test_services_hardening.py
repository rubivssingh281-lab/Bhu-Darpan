"""Unit tests for report PDF safety, multispectral guards, biomass validation, and news providers."""
from __future__ import annotations

import pathlib
import sys
import tempfile
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services import biomass, multispectral, report, weather_news


def _assert_raises(exc_type, fn, *args, **kwargs) -> None:
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_report_handles_tall_images_and_xml_chars() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        # Tall aspect ratio (40x400) that previously exceeded A4 page height
        tall_img = Image.new("RGB", (40, 400), (30, 120, 40))
        orig_p = tmp / "orig.png"
        seg_p = tmp / "seg.png"
        det_p = tmp / "det.png"
        out_pdf = tmp / "report.pdf"
        for p in (orig_p, seg_p, det_p):
            tall_img.save(p, format="PNG")

        analysis = {
            "id": "id<&>1",
            "name": "scene_<test>&1.png",
            "created_at": "2026-12-26 00:00:00 UTC",
            "width": 40,
            "height": 400,
            "confidence": 91.5,
            "land_cover": {"Forest": 50.0, "Water": 20.0, "Agriculture": 20.0, "Urban": 5.0, "Others": 5.0},
            "object_counts": {"Vegetation": 2},
        }
        pdf_path = report.generate_report(analysis, out_pdf, orig_p, seg_p, det_p)
        assert pdf_path.exists() and pdf_path.stat().st_size > 500


def test_multispectral_rejects_2d_stack_and_invalid_bands() -> None:
    _assert_raises(ValueError, multispectral.indices, b"", {"green": 1, "red": 2, "nir": 3})
    _assert_raises(ValueError, multispectral.indices, b"", {"green": 0, "red": 2, "nir": 3, "swir": 4})
    _assert_raises(ValueError, multispectral.preview_rgb, b"", {"green": True, "red": 2, "nir": 3})

    assert multispectral.indices(b"") is None
    with patch("app.services.multispectral._read_stack", return_value=np.ones((64, 64), dtype=np.float32)):
        assert multispectral.indices(b"fake-2d") is None
        assert multispectral.preview_rgb(b"fake-2d") is None


def test_biomass_validates_inputs_and_caps_loss() -> None:
    _assert_raises(ValueError, biomass.estimate_carbon_flux, float("nan"))
    _assert_raises(ValueError, biomass.estimate_carbon_flux, -10.0, total_pixels=-1)
    _assert_raises(ValueError, biomass.estimate_carbon_flux, -10.0, gsd_m=0.0)

    res = biomass.estimate_carbon_flux(forest_delta_pct=-150.0, agri_delta_pct=0.0, total_pixels=10000, gsd_m=10.0)
    assert res["forest_loss_ha"] == 100.0


def test_weather_news_rejects_unsupported_provider_and_bool_limit() -> None:
    _assert_raises(ValueError, weather_news.headlines, limit=True)

    orig_key = weather_news.settings.news_api_key
    orig_provider = weather_news.settings.news_provider
    try:
        weather_news.settings.news_api_key = "dummy-key"
        weather_news.settings.news_provider = "unknown_provider"
        _assert_raises(ValueError, weather_news.headlines, limit=5)
    finally:
        weather_news.settings.news_api_key = orig_key
        weather_news.settings.news_provider = orig_provider


if __name__ == "__main__":
    test_report_handles_tall_images_and_xml_chars()
    test_multispectral_rejects_2d_stack_and_invalid_bands()
    test_biomass_validates_inputs_and_caps_loss()
    test_weather_news_rejects_unsupported_provider_and_bool_limit()
    print("All service hardening unit tests passed successfully!")
