"""Focused tests for live weather response validation."""

from app.services import weather_live
from app.services.weather_live_payload import describe_weather_code, finite_number


def test_current_falls_back_on_partial_station_payload(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return [{}]

    monkeypatch.setattr(
        weather_live,
        "_cache",
        {"at": 0.0, "fail_until": 0.0, "data": None},
    )
    fallback = {"source": "synthetic fallback"}
    monkeypatch.setattr(weather_live, "_station_fallback", lambda: fallback)
    monkeypatch.setattr(weather_live.requests, "get", lambda *args, **kwargs: Response())

    assert weather_live.current() == fallback


def test_current_falls_back_on_malformed_station_payload(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return [{} for _ in weather_live.STATIONS]

    monkeypatch.setattr(
        weather_live,
        "_cache",
        {"at": 0.0, "fail_until": 0.0, "data": None},
    )
    fallback = {"source": "synthetic fallback"}
    monkeypatch.setattr(weather_live, "_station_fallback", lambda: fallback)
    monkeypatch.setattr(weather_live.requests, "get", lambda *args, **kwargs: Response())

    assert weather_live.current() == fallback


def test_current_reuses_fresh_cached_forecast(monkeypatch):
    cached = {"source": "cached forecast"}
    monkeypatch.setattr(weather_live, "_cache", {
        "at": 900.0,
        "fail_until": 0.0,
        "data": cached,
    })
    monkeypatch.setattr(weather_live.time, "time", lambda: 1000.0)
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected fetch")),
    )

    assert weather_live.current() is cached


def test_current_uses_stale_cache_during_upstream_cooldown(monkeypatch):
    cached = {"source": "stale forecast"}
    monkeypatch.setattr(weather_live, "_cache", {
        "at": 0.0,
        "fail_until": 1100.0,
        "data": cached,
    })
    monkeypatch.setattr(weather_live.time, "time", lambda: 1000.0)
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected fetch")),
    )

    assert weather_live.current() is cached


def test_describe_uses_unknown_condition_for_invalid_weather_codes():
    assert describe_weather_code("not-a-code") == ("—", "\U0001f321️")


def test_finite_number_rejects_invalid_upstream_values():
    assert finite_number("12.5") == 12.5
    assert finite_number("not-a-number") is None
