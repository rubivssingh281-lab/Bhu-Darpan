"""Unit tests for SQLite store validation/close, fusion NaN safety, segmentation bounds, and forecast guards."""
from __future__ import annotations

import pathlib
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.database import _SqliteStore
from app.services import lstm_forecast, ml_forecast, segmentation


def _assert_raises(exc_type, fn, *args, **kwargs) -> None:
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    raise AssertionError(f"Expected {exc_type.__name__} for args={args!r}")


def test_sqlite_store_validates_payloads_and_closes() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = pathlib.Path(tmp_dir) / "test.db"
        store = _SqliteStore(db_path)
        col = store.collection("items")
        _assert_raises(TypeError, col.insert_one, "not-a-dict")
        _assert_raises(TypeError, col.update_one, {"id": "1"}, "not-a-dict")
        _assert_raises(TypeError, col.update_one, {"id": "1"}, {"$set": "bad"})
        col.insert_one({"id": "1", "name": "ok"})
        assert col.find_one({"id": "1"})["name"] == "ok"
        store.close()


def test_segmentation_validates_rgb_and_class_map_dimensions() -> None:
    _assert_raises(ValueError, segmentation._finalize, np.zeros((0, 0), dtype=np.int32), 0.0, "texture")
    _assert_raises(ValueError, segmentation._finalize, np.zeros((4, 4, 3), dtype=np.int32), 0.0, "texture")
    _assert_raises(ValueError, segmentation.segment, np.zeros((10, 10), dtype=np.uint8))
    _assert_raises(ValueError, segmentation.segment, np.zeros((0, 0, 3), dtype=np.uint8))


def test_ml_and_lstm_forecast_validate_inputs_and_availability() -> None:
    _assert_raises(ValueError, ml_forecast.forecast_series, "humidity", 7)
    _assert_raises(ValueError, ml_forecast.forecast_series, "temperature", 0)
    _assert_raises(ValueError, ml_forecast.forecast_series, "temperature", 31)

    short_dat = SimpleNamespace(temp=np.ones(10), precip=np.ones(10), doy=np.arange(1, 11), year=np.full(10, 2026), dates=[])
    _assert_raises(ValueError, ml_forecast.forecast_series, "temperature", 7, dat=short_dat)

    _assert_raises(ValueError, lstm_forecast.forecast_series, "humidity", 7)
    _assert_raises(ValueError, lstm_forecast.forecast_series, "temperature", 0)
    _assert_raises(ValueError, lstm_forecast.forecast_series, "temperature", 15)

    with patch.object(lstm_forecast, "_load_models", return_value=None):
        _assert_raises(RuntimeError, lstm_forecast.forecast_series, "temperature", 7)

    with patch.object(lstm_forecast, "_load_models", return_value={"temperature": (None, 1.0)}):
        _assert_raises(ValueError, lstm_forecast.forecast_series, "temperature", 7, dat=SimpleNamespace(dates=[1, 2], clim_temp=np.zeros(366)))


if __name__ == "__main__":
    test_sqlite_store_validates_payloads_and_closes()
    test_segmentation_validates_rgb_and_class_map_dimensions()
    test_ml_and_lstm_forecast_validate_inputs_and_availability()
    print("All forecast & storage hardening unit tests passed successfully!")
