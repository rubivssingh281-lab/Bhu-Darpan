"""Unit tests for grid ML forecast, climate cache/NaN guards, live weather, and land-cover vision checks."""
from __future__ import annotations

import pathlib
import sys
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.services import climate, grid_ml_forecast, gridded_analysis, landcover_model, weather_live


def _assert_raises(exc_type, fn, *args, **kwargs) -> None:
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_grid_ml_forecast_guards() -> None:
    _assert_raises(ValueError, grid_ml_forecast.forecast_field, "tmean", lead=0)
    _assert_raises(ValueError, grid_ml_forecast.forecast_field, "tmean", lead=15)

    short_rec = {
        "obs": np.ones((10, 4, 4), dtype=np.float32),
        "table": np.zeros((367, 4, 4), dtype=np.float32),
        "doy": np.ones(10, dtype=int),
        "lats": np.linspace(32.0, 35.0, 4),
        "lons": np.linspace(74.0, 77.0, 4),
        "units": "C",
    }
    grid_ml_forecast.train.cache_clear()
    try:
        with patch.object(grid_ml_forecast, "_load_record", return_value=short_rec):
            assert grid_ml_forecast.train("tmean", "__short__") is None
    finally:
        grid_ml_forecast.train.cache_clear()


def test_climate_live_state_and_forecast_guards() -> None:
    _assert_raises(ValueError, climate.forecast, "invalid_var")

    nan_t = {"amean": float("nan"), "value": np.array([[10.0, 12.0]]), "period": "20260101–20260107"}
    valid_r = {"value": np.array([[1.0, 2.0]]), "anomaly_pct": np.array([[0.0, 0.0]])}
    with patch.object(gridded_analysis, "anomaly", side_effect=[nan_t, valid_r]):
        assert climate._live_state() is None

    all_nan_t = {"amean": 0.5, "value": np.array([[np.nan, np.nan]]), "period": "20260101–20260107"}
    with patch.object(gridded_analysis, "anomaly", side_effect=[all_nan_t, valid_r]):
        assert climate._live_state() is None


def test_weather_live_region_and_response_close() -> None:
    _assert_raises(ValueError, weather_live.current, "")
    _assert_raises(ValueError, weather_live.current, "   ")

    closed = {"flag": False}

    class DummyResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[dict]:
            return [{} for _ in weather_live.STATIONS]

        def close(self) -> None:
            closed["flag"] = True

    fallback = {"source": "synthetic fallback"}
    with (
        patch.object(weather_live, "_cache", weather_live._WeatherCache()),
        patch.object(weather_live, "_station_fallback", return_value=fallback),
        patch.object(weather_live.requests, "get", return_value=DummyResp()),
    ):
        assert weather_live.current("jk") == fallback
    assert closed["flag"] is True


def test_landcover_model_input_and_checkpoint_guards() -> None:
    _assert_raises(ValueError, landcover_model.predict_proba, np.zeros((32, 32), dtype=np.uint8))
    _assert_raises(ValueError, landcover_model.predict_proba, np.zeros((32, 32, 1), dtype=np.uint8))
    _assert_raises(ValueError, landcover_model.predict_proba, np.zeros((0, 0, 3), dtype=np.uint8))

    if landcover_model._TORCH:
        landcover_model._load.cache_clear()
        try:
            with (
                patch.object(type(landcover_model.WEIGHTS_PATH), "exists", return_value=True),
                patch.object(landcover_model.torch, "load", return_value={"arch": "cnn3"}),
            ):
                assert landcover_model._load() is None
        finally:
            landcover_model._load.cache_clear()


if __name__ == "__main__":
    test_grid_ml_forecast_guards()
    test_climate_live_state_and_forecast_guards()
    test_weather_live_region_and_response_close()
    test_landcover_model_input_and_checkpoint_guards()
    print("All climate and vision guard tests passed.")
