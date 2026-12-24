"""Unit tests for preprocessing validation, vectorized change detection, and MOSDAC reader."""
from __future__ import annotations

import pathlib
import sys
import tempfile

import numpy as np
import xarray as xr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services import change_detection, preprocessing
from ingest.sources import mosdac


def _assert_raises(exc_type, fn, *args) -> None:
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_preprocessing_rejects_invalid_inputs() -> None:
    _assert_raises(ValueError, preprocessing.load_image, b"")
    _assert_raises(ValueError, preprocessing.load_image, b"not-an-image")
    _assert_raises(ValueError, preprocessing.resize_max, np.empty((0, 0, 3), dtype=np.uint8), 100)
    _assert_raises(ValueError, preprocessing.resize_max, np.zeros((10, 10, 3), dtype=np.uint8), -5)


def test_change_detection_vectorized_transitions() -> None:
    # Green vegetation -> bright grey urban in the right half
    before = np.zeros((80, 80, 3), dtype=np.uint8)
    before[:, :] = (25, 110, 35)
    after = before.copy()
    after[:, 40:] = (200, 200, 200)

    res = change_detection.detect_change(before, after)
    assert res.changed_percent > 20.0
    assert isinstance(res.transitions, list) and len(res.transitions) >= 1
    assert res.transitions[0]["pct"] > 0


def test_mosdac_read_local_closes_handle_and_validates() -> None:
    _assert_raises(ValueError, mosdac.read_local, "", "lst")

    with tempfile.TemporaryDirectory() as tmp_dir:
        empty_nc = pathlib.Path(tmp_dir) / "empty.nc"
        xr.Dataset(coords={"lat": [34.0], "lon": [74.0]}).to_netcdf(empty_nc)
        _assert_raises(ValueError, mosdac.read_local, str(empty_nc), "lst")

        valid_nc = pathlib.Path(tmp_dir) / "valid.nc"
        xr.Dataset(
            {"LST": (("latitude", "longitude"), np.array([[295.0, 296.0], [297.0, 298.0]]))},
            coords={"latitude": [34.0, 34.5], "longitude": [74.0, 74.5]},
        ).to_netcdf(valid_nc)

        ds = mosdac.read_local(str(valid_nc), "lst")
        assert "lat" in ds.coords and "lon" in ds.coords
        assert float(ds["lst"].values[0, 0]) == 295.0
        # Ensure file handle is closed so unlink succeeds on Windows
        valid_nc.unlink()
        assert not valid_nc.exists()


if __name__ == "__main__":
    test_preprocessing_rejects_invalid_inputs()
    test_change_detection_vectorized_transitions()
    test_mosdac_read_local_closes_handle_and_validates()
    print("All vision & MOSDAC unit tests passed successfully!")
