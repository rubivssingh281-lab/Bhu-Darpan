"""Validation and normalization for Open-Meteo's multi-station forecast payload."""
from __future__ import annotations

import math
from typing import Any


_WMO = {
    0: ("Clear sky", "☀️"),
    1: ("Mainly clear", "\U0001f324️"), 2: ("Partly cloudy", "⛅"), 3: ("Overcast", "☁️"),
    45: ("Fog", "\U0001f32b️"), 48: ("Rime fog", "\U0001f32b️"),
    51: ("Light drizzle", "\U0001f327️"), 53: ("Drizzle", "\U0001f327️"), 55: ("Heavy drizzle", "\U0001f327️"),
    56: ("Freezing drizzle", "\U0001f327️"), 57: ("Freezing drizzle", "\U0001f327️"),
    61: ("Light rain", "\U0001f326️"), 63: ("Rain", "\U0001f327️"), 65: ("Heavy rain", "\U0001f327️"),
    66: ("Freezing rain", "\U0001f327️"), 67: ("Freezing rain", "\U0001f327️"),
    71: ("Light snow", "\U0001f328️"), 73: ("Snow", "\U0001f328️"), 75: ("Heavy snow", "❄️"),
    77: ("Snow grains", "\U0001f328️"),
    80: ("Rain showers", "\U0001f326️"), 81: ("Rain showers", "\U0001f327️"), 82: ("Violent showers", "⛈️"),
    85: ("Snow showers", "\U0001f328️"), 86: ("Heavy snow showers", "❄️"),
    95: ("Thunderstorm", "⛈️"), 96: ("Storm w/ hail", "⛈️"), 99: ("Storm w/ hail", "⛈️"),
}
_UNKNOWN_CONDITION = ("—", "\U0001f321️")
_DAILY_FIELDS = (
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_probability_max",
)


def describe_weather_code(code: Any) -> tuple[str, str]:
    try:
        numeric_code = int(code) if code is not None else -1
    except (TypeError, ValueError, OverflowError):
        numeric_code = -1
    return _WMO.get(numeric_code, _UNKNOWN_CONDITION)


def finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def parse_forecast(payload: Any, stations: list[tuple[str, float, float]]) -> dict:
    """Validate an Open-Meteo response and normalize it to the weather API shape."""
    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(stations):
        raise ValueError(
            f"Open-Meteo returned {len(locations)} locations for {len(stations)} requested stations"
        )

    for location in locations:
        if (
            not isinstance(location, dict)
            or not isinstance(location.get("current"), dict)
            or not isinstance(location.get("daily"), dict)
            or any(
                not isinstance(location["daily"].get(field), list)
                or not location["daily"][field]
                for field in _DAILY_FIELDS
            )
        ):
            raise ValueError("Open-Meteo returned a malformed station forecast")

    normalized_stations = []
    for (name, latitude, longitude), location in zip(stations, locations):
        current = location["current"]
        daily = location["daily"]
        label, icon = describe_weather_code(current.get("weather_code"))
        normalized_stations.append({
            "name": name,
            "lat": latitude,
            "lon": longitude,
            "temp_c": finite_number(current.get("temperature_2m")),
            "feels_c": finite_number(current.get("apparent_temperature")),
            "humidity_pct": finite_number(current.get("relative_humidity_2m")),
            "precip_mm": finite_number(current.get("precipitation")),
            "wind_kmh": finite_number(current.get("wind_speed_10m")),
            "condition": label,
            "icon": icon,
            "high_c": finite_number(daily["temperature_2m_max"][0]),
            "low_c": finite_number(daily["temperature_2m_min"][0]),
            "rain_chance_pct": finite_number(daily["precipitation_probability_max"][0]),
            "observed_at": current.get("time"),
        })

    return {
        "region": "Jammu & Kashmir",
        "source": "Open-Meteo (live forecast API)",
        "updated_at": normalized_stations[0]["observed_at"] if normalized_stations else None,
        "stations": normalized_stations,
    }
