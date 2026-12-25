"""Unit tests for basemap baseline fetcher and satellite surface-temperature fusion."""
from __future__ import annotations

import pathlib
import sys
from unittest.mock import MagicMock, patch

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services import basemap, satellite_fusion


def test_fetch_baseline_rejects_invalid_coords_and_clamps_size() -> None:
    with patch("app.services.basemap.requests.get") as mock_get:
        assert basemap.fetch_baseline(float("nan"), 74.8) is None
        assert basemap.fetch_baseline(95.0, 74.8) is None
        assert basemap.fetch_baseline(34.0, 185.0) is None
        mock_get.assert_not_called()

        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {"Content-Type": "image/jpeg"}
        resp.content = b"\xff\xd8\xff\xe0"
        resp.__enter__ = MagicMock(return_value=resp)
        resp.__exit__ = MagicMock(return_value=False)
        mock_get.return_value = resp

        data = basemap.fetch_baseline(34.08, 74.80, size=9999)
        assert data == b"\xff\xd8\xff\xe0"
        assert mock_get.call_args.kwargs["params"]["size"] == "2048,2048"


def test_fuse_surface_temperature_resamples_and_guards_nan() -> None:
    air = {
        "lats": [34.0, 34.5],
        "lons": [74.5, 75.0],
        "value": [[np.nan, 12.0], [11.0, 13.0]],
        "source": "POWER",
        "period": "2026-01-01..2026-01-30",
    }
    lst = {
        "lats": [33.8, 34.2, 34.6],
        "lons": [74.3, 74.8, 75.2],
        "value": [[15.0, 16.0, 17.0], [14.0, 15.5, 16.5], [13.0, 14.5, 15.5]],
    }

    def _fake_anomaly(var, region="jk"):
        return air if var == "tmean" else lst

    def _fake_assimilate(bg, lats, lons, obs, radius_deg=0.6, alpha=0.5):
        out = np.asarray(bg, float).copy()
        out[0, 0] = 15.0  # simulate filling a NaN air cell from nearby satellite obs
        return out

    with (
        patch("app.services.satellite_fusion.ga.anomaly", side_effect=_fake_anomaly),
        patch("app.services.satellite_fusion.ga.assimilate", side_effect=_fake_assimilate),
        patch("app.services.satellite_fusion.ga.markers_for", return_value=[("Srinagar", 34.0, 74.5)]),
    ):
        res = satellite_fusion.fuse_surface_temperature("jk")

    assert res is not None
    assert res["n_satellite_obs"] == 4
    assert res["districts"][0]["air_temp"] is None
    assert res["districts"][0]["adjustment"] is None
    assert res["districts"][0]["fused"] == 15.0


if __name__ == "__main__":
    test_fetch_baseline_rejects_invalid_coords_and_clamps_size()
    test_fuse_surface_temperature_resamples_and_guards_nan()
    print("All basemap & surface fusion unit tests passed successfully!")
