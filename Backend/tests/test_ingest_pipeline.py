from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest

from ingest import pipeline


def test_run_rejects_invalid_date_before_fetch() -> None:
    with patch("ingest.pipeline.importlib.import_module") as import_module:
        with pytest.raises(ValueError, match="valid YYYYMMDD"):
            pipeline.run("power", "rain", "jk", "20230230", "20230630")
    import_module.assert_not_called()


def test_run_rejects_unknown_source_before_fetch() -> None:
    with patch("ingest.pipeline.importlib.import_module") as import_module:
        with pytest.raises(ValueError, match="unknown source"):
            pipeline.run("unknown", "rain", "jk", "20230601", "20230630")
    import_module.assert_not_called()


def test_run_ingests_mock_grid(tmp_path: Path) -> None:
    field = Mock()
    field.dims = ("time", "lat", "lon")
    field.values = np.array([[[1.0, 2.0], [3.0, 4.0]]])
    field.mean.return_value = field
    field.sizes = {"time": 1, "lat": 2, "lon": 2}

    raw = Mock(attrs={"source": "power", "native_res_deg": 0.25})
    grid = Mock()
    grid.__getitem__ = Mock(return_value=field)
    source_module = SimpleNamespace(fetch=Mock(return_value=raw))

    with (
        patch("ingest.pipeline.GRIDDED_DIR", tmp_path),
        patch("ingest.pipeline.MANIFEST", tmp_path / "manifest.json"),
        patch("ingest.pipeline.regrid", return_value=grid),
        patch("ingest.pipeline.importlib.import_module", return_value=source_module),
    ):
        entry = pipeline.run("power", "rain", "jk", "20230601", "20230630")

    assert entry["id"] == "power_rain_jk_20230601_20230630"
    assert entry["valid_cells"] == 4
    assert entry["grid_shape"] == [2, 2]
    source_module.fetch.assert_called_once_with(
        "rain", "jk", "20230601", "20230630"
    )
