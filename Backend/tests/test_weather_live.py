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
        weather_live._WeatherCache(),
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
        weather_live._WeatherCache(),
    )
    fallback = {"source": "synthetic fallback"}
    monkeypatch.setattr(weather_live, "_station_fallback", lambda: fallback)
    monkeypatch.setattr(weather_live.requests, "get", lambda *args, **kwargs: Response())

    assert weather_live.current() == fallback


def test_current_reuses_fresh_cached_forecast(monkeypatch):
    cached = {"source": "cached forecast"}
    monkeypatch.setattr(
        weather_live,
        "_cache",
        weather_live._WeatherCache(updated_at=900.0, data=cached),
    )
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: 1000.0)
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected fetch")),
    )

    result = weather_live.current()

    assert result == cached
    assert result is not cached


def test_current_starts_cache_ttl_after_successful_fetch(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {}

    times = iter((1000.0, 1010.0))
    cache = weather_live._WeatherCache()
    monkeypatch.setattr(weather_live, "_cache", cache)
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(weather_live.requests, "get", lambda *args, **kwargs: Response())
    forecast = {"source": "parsed forecast"}
    monkeypatch.setattr(weather_live, "parse_forecast", lambda payload, stations: forecast)

    assert weather_live.current() == forecast
    assert cache.updated_at == 1010.0


def test_current_starts_failure_cooldown_after_failed_fetch(monkeypatch):
    times = iter((1000.0, 1010.0))
    cache = weather_live._WeatherCache()
    monkeypatch.setattr(weather_live, "_cache", cache)
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("upstream unavailable")),
    )
    monkeypatch.setattr(weather_live, "_station_fallback", lambda: {"source": "fallback"})

    assert weather_live.current() == {"source": "fallback"}
    assert cache.fail_until == 1010.0 + weather_live._FAIL_COOLDOWN


def test_current_uses_monotonic_time_for_cache_deadlines(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {}

    cache = weather_live._WeatherCache()
    monkeypatch.setattr(weather_live, "_cache", cache)
    monkeypatch.setattr(weather_live.time, "time", lambda: 9000.0)
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: 123.0)
    monkeypatch.setattr(weather_live.requests, "get", lambda *args, **kwargs: Response())
    forecast = {"source": "parsed forecast"}
    monkeypatch.setattr(weather_live, "parse_forecast", lambda payload, stations: forecast)

    assert weather_live.current() == forecast
    assert cache.updated_at == 123.0


def test_current_does_not_expose_mutable_cached_station_data(monkeypatch):
    cached = {"stations": [{"name": "Srinagar"}]}
    monkeypatch.setattr(
        weather_live,
        "_cache",
        weather_live._WeatherCache(updated_at=900.0, data=cached),
    )
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: 1000.0)
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected fetch")),
    )

    result = weather_live.current()
    result["stations"][0]["name"] = "modified"

    assert cached["stations"][0]["name"] == "Srinagar"
    assert weather_live.current()["stations"][0]["name"] == "Srinagar"


def test_current_uses_stale_cache_during_upstream_cooldown(monkeypatch):
    cached = {"source": "stale forecast"}
    monkeypatch.setattr(
        weather_live,
        "_cache",
        weather_live._WeatherCache(fail_until=1100.0, data=cached),
    )
    monkeypatch.setattr(weather_live.time, "monotonic", lambda: 1000.0)
    monkeypatch.setattr(
        weather_live.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected fetch")),
    )

    result = weather_live.current()

    assert result == cached
    assert result is not cached


def test_describe_uses_unknown_condition_for_invalid_weather_codes():
    assert describe_weather_code("not-a-code") == ("—", "\U0001f321️")


def test_finite_number_rejects_invalid_upstream_values():
    assert finite_number("12.5") == 12.5
    assert finite_number("not-a-number") is None
