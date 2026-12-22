"""Unit tests for Open-Meteo, IMD, and spatial regridding edge cases."""
from __future__ import annotations

import pathlib
import sys
from unittest.mock import patch

import numpy as np
import xarray as xr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ingest import regrid
from ingest.sources import imd, openmeteo


def _assert_raises(exc_type, fn, *args) -> None:
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_openmeteo_rejects_invalid_inputs() -> None:
    _assert_raises(ValueError, openmeteo.fetch, "unknown_var", "jk", "20230601", "20230630")
    _assert_raises(ValueError, openmeteo.fetch, "rain", "unknown_region", "20230601", "20230630")
    _assert_raises(ValueError, openmeteo.fetch, "rain", "jk", "2023-06-01", "20230630")
    _assert_raises(ValueError, openmeteo.fetch, "rain", "jk", "20230701", "20230630")


def test_openmeteo_rejects_empty_response() -> None:
    with patch("ingest.sources.openmeteo._get", return_value=[]):
        _assert_raises(RuntimeError, openmeteo.fetch, "rain", "jk", "20230601", "20230602")


def test_imd_rejects_unsupported_var_and_bad_dates() -> None:
    _assert_raises(ValueError, imd.fetch, "lst", "jk", "20230601", "20230630")
    _assert_raises(ValueError, imd.fetch, "rain", "unknown_region", "20230601", "20230630")
    _assert_raises(ValueError, imd.fetch, "rain", "jk", "20230701", "20230630")


def test_regrid_sorts_descending_and_handles_single_point() -> None:
    _assert_raises(ValueError, regrid.regrid, xr.Dataset(), "unknown_region")

    # Descending coordinates should be sorted before linear interpolation
    ds_desc = xr.Dataset(
        {"rain": (("lat", "lon"), np.array([[1.0, 2.0], [3.0, 4.0]]))},
        coords={"lat": [37.0, 32.0], "lon": [80.0, 72.0]},
    )
    out = regrid.regrid(ds_desc, "jk")
    assert out.attrs["region"] == "jk"
    assert np.isfinite(out["rain"].values).any()

    # Single-point coordinate array should not raise IndexError
    ds_single = xr.Dataset(
        {"rain": (("lat", "lon"), np.array([[5.0]]))},
        coords={"lat": [34.0], "lon": [75.0]},
    )
    out_single = regrid.regrid(ds_single, "jk")
    assert out_single["rain"].ndim == 2


if __name__ == "__main__":
    test_openmeteo_rejects_invalid_inputs()
    test_openmeteo_rejects_empty_response()
    test_imd_rejects_unsupported_var_and_bad_dates()
    test_regrid_sorts_descending_and_handles_single_point()
    print("All ingest source & regrid unit tests passed successfully!")
