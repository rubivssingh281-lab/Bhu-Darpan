"""Unit tests for Open-Meteo forecast validation and normalization."""
import pytest

from app.services.weather_live_payload import (
    describe_weather_code,
    finite_number,
    parse_forecast,
)


STATIONS = [("Srinagar", 34.08, 74.80), ("Jammu", 32.73, 74.87)]


def location(temp, code=0):
    return {
        "current": {
            "temperature_2m": temp,
            "apparent_temperature": temp - 1,
            "relative_humidity_2m": 50,
            "precipitation": 0,
            "weather_code": code,
            "wind_speed_10m": 5,
            "time": "2026-12-06T12:00",
        },
        "daily": {
            "temperature_2m_max": [temp + 2],
            "temperature_2m_min": [temp - 2],
            "precipitation_probability_max": [10],
        },
    }


def test_parse_forecast_normalizes_multiple_stations():
    result = parse_forecast([location(10), location(20, 3)], STATIONS)

    assert result["region"] == "Jammu & Kashmir"
    assert result["source"] == "Open-Meteo (live forecast API)"
    assert result["updated_at"] == "2026-12-06T12:00"
    assert [station["name"] for station in result["stations"]] == ["Srinagar", "Jammu"]
    assert result["stations"][0]["temp_c"] == 10
    assert result["stations"][1]["condition"] == "Overcast"


@pytest.mark.parametrize("payload", [None, [], [{}], [location(1)]])
def test_parse_forecast_rejects_wrong_station_count(payload):
    with pytest.raises(ValueError, match="locations"):
        parse_forecast(payload, STATIONS)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"current": [], "daily": {}},
        {
            "current": location(1)["current"],
            "daily": {
                **location(1)["daily"],
                "temperature_2m_max": [],
            },
        },
    ],
)
def test_parse_forecast_rejects_malformed_station_records(payload):
    with pytest.raises(ValueError, match="malformed"):
        parse_forecast([payload, location(2)], STATIONS)


def test_parse_forecast_uses_none_for_non_finite_measurements():
    payload = location(float("nan"))

    result = parse_forecast([payload], STATIONS[:1])

    assert result["stations"][0]["temp_c"] is None


@pytest.mark.parametrize("value", ["not-a-number", "nan", "inf", "-inf", None])
def test_finite_number_rejects_unusable_values(value):
    assert finite_number(value) is None


def test_describe_weather_code_uses_unknown_label_for_invalid_code():
    assert describe_weather_code("unknown") == ("—", "\U0001f321️")
