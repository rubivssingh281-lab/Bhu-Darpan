"""Unit tests for NASA POWER ingestion source validation and temp-file cleanup."""
from __future__ import annotations

import pathlib
import sys
import tempfile
from unittest.mock import patch

import numpy as np
import xarray as xr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ingest.sources import power


def _assert_raises(exc_type, fn, *args) -> None:
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_fetch_rejects_invalid_inputs() -> None:
    _assert_raises(ValueError, power.fetch, "unknown_var", "jk", "20230601", "20230630")
    _assert_raises(ValueError, power.fetch, "rain", "unknown_region", "20230601", "20230630")
    _assert_raises(ValueError, power.fetch, "rain", "jk", "2023-06-01", "20230630")
    _assert_raises(ValueError, power.fetch, "rain", "jk", "20230701", "20230630")


def test_fetch_climatology_rejects_invalid_inputs() -> None:
    _assert_raises(ValueError, power.fetch_climatology, "unknown_var", "jk")
    _assert_raises(ValueError, power.fetch_climatology, "rain", "unknown_region")


def test_open_netcdf_bytes_cleans_up_temp_file() -> None:
    ds = xr.Dataset(
        {"PRECTOTCORR": (("latitude", "longitude"), np.array([[1.5, 2.5], [3.5, 4.5]]))},
        coords={"latitude": [34.0, 34.5], "longitude": [74.0, 74.5]},
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        src_nc = pathlib.Path(tmp_dir) / "sample.nc"
        ds.to_netcdf(src_nc)
        payload = src_nc.read_bytes()
        src_nc.unlink()

        orig_ntf = tempfile.NamedTemporaryFile

        def _scoped_ntf(*args, **kwargs):
            kwargs["dir"] = tmp_dir
            return orig_ntf(*args, **kwargs)

        with patch("ingest.sources.power.tempfile.NamedTemporaryFile", side_effect=_scoped_ntf):
            loaded = power._open_netcdf_bytes(payload)

        assert "lat" in loaded.coords and "lon" in loaded.coords
        assert float(loaded["PRECTOTCORR"].values[0, 0]) == 1.5
        assert list(pathlib.Path(tmp_dir).iterdir()) == []


if __name__ == "__main__":
    test_fetch_rejects_invalid_inputs()
    test_fetch_climatology_rejects_invalid_inputs()
    test_open_netcdf_bytes_cleans_up_temp_file()
    print("All NASA POWER source unit tests passed successfully!")
