"""Unit tests for email header guards, disaster location/mask safety, Cressman NaN safety, and detection shape checks."""
from __future__ import annotations

import pathlib
import sys
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services import detection, disaster, email_service, gridded_analysis


def _assert_raises(exc_type, fn, *args, **kwargs) -> None:
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_email_rejects_header_injection_and_bad_inputs() -> None:
    _assert_raises(ValueError, email_service.send_otp_email, "user@example.com\r\nBcc:evil@x.com", "123456", "login")
    _assert_raises(ValueError, email_service.send_otp_email, "not-an-email", "123456", "login")
    _assert_raises(ValueError, email_service.send_otp_email, "user@example.com", "12\n34", "login")
    assert "<script>" not in email_service._html("<script>", "login")


def test_disaster_handles_empty_mask_and_partial_location() -> None:
    assert disaster._pct(np.zeros((0, 0), dtype=bool)) == 0.0

    # Minimal valid PNG bytes generated via PIL in memory
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (30, 120, 40)).save(buf, format="PNG")
    res = disaster.detect(buf.getvalue(), region_name="Jammu & Kashmir", location={})
    assert "authority_alert" in res


def test_gridded_assimilate_skips_nan_background_and_sample_returns_none() -> None:
    lats = np.array([34.0, 34.5])
    lons = np.array([74.0, 74.5])
    bg = np.array([[np.nan, 10.0], [11.0, 12.0]], dtype=float)
    obs = [(34.0, 74.0, 20.0)]  # nearest cell is NaN; must not poison finite cells
    fused = gridded_analysis.assimilate(bg, lats, lons, obs)
    assert np.isfinite(fused[0, 1]) and fused[0, 1] == 10.0

    assert gridded_analysis._sample(np.array([]), lons, bg, 34.0, 74.0) is None

    fake_anom = {
        "var": "tmean", "region": "jk", "units": "degC", "period": "20260101–20260130",
        "source": "POWER", "res_deg": 0.25, "lats": lats, "lons": lons,
        "value": bg, "anomaly": bg, "anomaly_pct": None,
        "amin": 10.0, "amax": 12.0, "amean": 11.0, "n_cells": 4, "valid_cells": 3,
    }
    with patch.object(gridded_analysis, "anomaly", return_value=fake_anom):
        with patch.object(gridded_analysis, "markers_for", return_value=[("Baramulla", 34.0, 74.0)]):
            d = gridded_analysis.districts("tmean", "jk")
    assert d["districts"][0]["value"] is None
    assert d["districts"][0]["anomaly"] is None


def test_detection_validates_array_and_class_map_shapes() -> None:
    assert detection._blob_boxes(np.zeros((0, 0), dtype=np.uint8), 1, 10) == []
    _assert_raises(ValueError, detection.detect_objects, np.zeros((10, 10), dtype=np.uint8), np.zeros((10, 10), dtype=np.int32))
    _assert_raises(ValueError, detection.detect_objects, np.zeros((10, 10, 3), dtype=np.uint8), np.zeros((8, 8), dtype=np.int32))


if __name__ == "__main__":
    test_email_rejects_header_injection_and_bad_inputs()
    test_disaster_handles_empty_mask_and_partial_location()
    test_gridded_assimilate_skips_nan_background_and_sample_returns_none()
    test_detection_validates_array_and_class_map_shapes()
    print("All vision & grid hardening unit tests passed successfully!")
