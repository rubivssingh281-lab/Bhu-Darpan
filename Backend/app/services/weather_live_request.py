"""Open-Meteo request construction for the live J&K station forecast."""
from __future__ import annotations

from collections.abc import Sequence


def build_forecast_params(
    stations: Sequence[tuple[str, float, float]],
) -> dict[str, str | int]:
    """Build the provider query using the supplied ordered station coordinates."""
    return {
        "latitude": ",".join(f"{station[1]:.4f}" for station in stations),
        "longitude": ",".join(f"{station[2]:.4f}" for station in stations),
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,precipitation_probability_max"
        ),
        "timezone": "Asia/Kolkata",
        "forecast_days": 1,
    }
