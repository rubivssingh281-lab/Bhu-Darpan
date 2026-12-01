"""Fast, offline tests for the API, EO inference, and climate scenario paths."""

import numpy as np
import pytest

from app.services import climate, disaster, landcover_model, segmentation
from app.services.constants import CLASSES


@pytest.fixture
def whatif_baseline(monkeypatch):
    baseline = {
        "rain_mm_day": 4.0,
        "et0": 4.0,
        "kc": 0.85,
        "sm": 0.42,
        "tmean_c": 10.0,
        "season": "synthetic 30-day season",
        "soil_as_of": "synthetic",
    }
    monkeypatch.setattr(climate, "_live_baseline", lambda: baseline)
    return baseline


def test_climate_current_endpoint(client, monkeypatch):
    expected = {"region": "Jammu & Kashmir", "source": "synthetic"}
    monkeypatch.setattr(climate, "current_state", lambda: expected)

    response = client.get("/api/climate/current")

    assert response.status_code == 200
    assert response.json() == expected


def test_climate_forecast_rejects_unknown_variable(client):
    response = client.get("/api/climate/forecast", params={"var": "humidity"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"rain_pct": "not-a-number", "temp_c": 1},
        {"rain_pct": -10, "temp_c": None},
    ],
)
def test_whatif_rejects_non_numeric_inputs(client, whatif_baseline, body):
    response = client.post("/api/climate/whatif", json=body)

    assert response.status_code == 400
    assert response.json()["detail"] == "rain_pct and temp_c must be numbers"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("rain_pct", "NaN"),
        ("rain_pct", "Infinity"),
        ("rain_pct", "-Infinity"),
        ("temp_c", "NaN"),
        ("temp_c", "Infinity"),
        ("temp_c", "-Infinity"),
    ],
)
def test_whatif_rejects_non_finite_inputs(client, whatif_baseline, field, value):
    body = {"rain_pct": -10, "temp_c": 1}
    body[field] = value

    response = client.post("/api/climate/whatif", json=body)

    assert response.status_code == 400
    assert response.json()["detail"] == "rain_pct and temp_c must be finite numbers"


def test_whatif_rejects_rainfall_reduction_below_physical_limit(client, whatif_baseline):
    response = client.post("/api/climate/whatif", json={"rain_pct": -100.01, "temp_c": 0})

    assert response.status_code == 400
    assert response.json()["detail"] == "rain_pct cannot be less than -100"


def test_whatif_accepts_complete_rainfall_loss_boundary(client, whatif_baseline):
    response = client.post("/api/climate/whatif", json={"rain_pct": -100, "temp_c": 0})

    assert response.status_code == 200
    assert response.json()["inputs"]["rain_pct"] == -100.0


def test_whatif_neutral_scenario_matches_baseline(client, whatif_baseline):
    response = client.post("/api/climate/whatif", json={"rain_pct": 0, "temp_c": 0})

    assert response.status_code == 200
    result = response.json()
    assert result["inputs"] == {"rain_pct": 0.0, "temp_c": 0.0}
    assert result["soil_moisture_index"] == result["baseline"]["soil_moisture_index"]
    assert result["drought_risk_score"] == result["baseline"]["drought_risk_score"]
    assert result["crop_water_stress_score"] == result["baseline"]["crop_water_stress_score"]
    assert result["reservoir_inflow_change_pct"] == 0
    assert 0.05 <= result["soil_moisture_index"] <= 0.95
    assert 0 <= result["drought_risk_score"] <= 100
    assert 0 <= result["crop_water_stress_score"] <= 100


def test_whatif_dry_hot_scenario_worsens_drought(client, whatif_baseline):
    neutral = client.post("/api/climate/whatif", json={"rain_pct": 0, "temp_c": 0}).json()
    dry_hot = client.post(
        "/api/climate/whatif", json={"rain_pct": -30, "temp_c": 2}
    ).json()
    wet_cool = client.post(
        "/api/climate/whatif", json={"rain_pct": 30, "temp_c": -2}
    ).json()

    assert dry_hot["soil_moisture_index"] < neutral["soil_moisture_index"]
    assert dry_hot["drought_risk_score"] > neutral["drought_risk_score"]
    assert wet_cool["soil_moisture_index"] > neutral["soil_moisture_index"]
    assert wet_cool["drought_risk_score"] < neutral["drought_risk_score"]
    for result in (dry_hot, wet_cool):
        assert 0.05 <= result["soil_moisture_index"] <= 0.95
        assert 0 <= result["drought_risk_score"] <= 100


@pytest.mark.skipif(not landcover_model._TORCH, reason="PyTorch is an optional dependency")
@pytest.mark.parametrize(
    ("image_shape", "expected_windows"),
    [
        ((31, 47), 1),
        ((65, 130), 8),
    ],
)
def test_predict_proba_tiles_and_covers_synthetic_image(
    monkeypatch, image_shape, expected_windows
):
    torch = landcover_model.torch
    seen_batch_sizes = []

    class FixedCpuModel:
        _tta = 1

        def __call__(self, batch):
            assert batch.device.type == "cpu"
            assert batch.shape[1:] == (3, landcover_model.PATCH, landcover_model.PATCH)
            seen_batch_sizes.append(batch.shape[0])
            logits = torch.zeros((batch.shape[0], len(landcover_model.EUROSAT_CLASSES)))
            logits[:, 0] = 4.0
            return logits

    monkeypatch.setattr(landcover_model, "_load", lambda: FixedCpuModel())
    image = np.zeros((*image_shape, 3), dtype=np.uint8)

    prediction = landcover_model.predict_proba(image)

    assert prediction is not None
    p5, p10, confidence = prediction
    assert seen_batch_sizes == [expected_windows]
    assert p5.shape == (*image_shape, len(CLASSES))
    assert p10.shape == (*image_shape, len(landcover_model.EUROSAT_CLASSES))
    assert np.isfinite(p5).all()
    assert np.isfinite(p10).all()
    np.testing.assert_allclose(p5.sum(axis=2), 1.0, atol=1e-6)
    np.testing.assert_allclose(p10.sum(axis=2), 1.0, atol=1e-6)
    np.testing.assert_allclose(p5[..., CLASSES.index("Agriculture")], 1.0, atol=1e-6)
    assert confidence == 100.0


def test_disaster_vegetation_mask_uses_strict_exg_threshold():
    # Integer RGB samples straddle 0.08: 20/255 is below, 21/255 is above.
    image = np.array([[[0, 10, 0], [1, 11, 0]]], dtype=np.uint8)

    vegetation = disaster._index_masks(image)["veg"]

    assert vegetation.tolist() == [[False, True]]


def test_hybrid_refinement_overrides_cnn_for_physical_water():
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[..., 2] = 150
    p5 = np.zeros((64, 64, len(CLASSES)), dtype=np.float32)
    p5[..., CLASSES.index("Forest")] = 1.0
    p10 = np.zeros(
        (64, 64, len(landcover_model.EUROSAT_CLASSES)),
        dtype=np.float32,
    )

    result = segmentation._hybrid_segment(image, p5, p10)

    assert np.all(result == CLASSES.index("Water"))


def test_segmentation_falls_back_when_cnn_is_unavailable(monkeypatch):
    monkeypatch.setattr(landcover_model, "available", lambda: False)
    image = np.zeros((32, 32, 3), dtype=np.uint8)
    image[:] = (24, 180, 28)

    result = segmentation.segment(image)

    assert result.method == "texture"
    assert result.class_map.shape == image.shape[:2]
    assert result.mask_rgb.shape == image.shape
    assert result.percentages["Agriculture"] > 0
