"""Tests for the Open-Meteo request contract."""
from app.services.weather_live_request import build_forecast_params


def test_forecast_params_preserve_station_coordinates_and_fields():
    stations = [("Srinagar", 34.08, 74.80), ("Jammu", 32.73, 74.87)]

    params = build_forecast_params(stations)

    assert params["latitude"] == "34.0800,32.7300"
    assert params["longitude"] == "74.8000,74.8700"
    assert params["current"] == (
        "temperature_2m,relative_humidity_2m,apparent_temperature,"
        "precipitation,weather_code,wind_speed_10m"
    )
    assert params["daily"] == (
        "weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_sum,precipitation_probability_max"
    )
    assert params["timezone"] == "Asia/Kolkata"
    assert params["forecast_days"] == 1
