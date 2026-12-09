"""Focused tests for weather news result limits."""
import pytest

from app.services import weather_news


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


@pytest.mark.parametrize("fetcher", [weather_news._fetch_newsapi, weather_news._fetch_gnews])
def test_provider_rejects_non_object_response(monkeypatch, fetcher):
    monkeypatch.setattr(weather_news.requests, "get", lambda *args, **kwargs: _Response([]))

    with pytest.raises(RuntimeError, match="malformed response"):
        fetcher("test-key", 5)


@pytest.mark.parametrize("fetcher", [weather_news._fetch_newsapi, weather_news._fetch_gnews])
def test_provider_rejects_non_list_articles(monkeypatch, fetcher):
    payload = {"status": "ok", "articles": None}
    monkeypatch.setattr(
        weather_news.requests, "get", lambda *args, **kwargs: _Response(payload)
    )

    with pytest.raises(RuntimeError, match="malformed response"):
        fetcher("test-key", 5)


@pytest.mark.parametrize(
    ("fetcher", "payload"),
    [
        (
            weather_news._fetch_newsapi,
            {
                "status": "ok",
                "articles": [
                    None,
                    {
                        "title": "Snow expected",
                        "description": "Forecast",
                        "url": "https://example.test/story",
                        "source": "Example Wire",
                    },
                ],
            },
        ),
        (
            weather_news._fetch_gnews,
            {
                "articles": [
                    None,
                    {
                        "title": "Snow expected",
                        "description": "Forecast",
                        "url": "https://example.test/story",
                        "source": "Example Wire",
                    },
                ],
            },
        ),
    ],
)
def test_provider_skips_malformed_article_rows(monkeypatch, fetcher, payload):
    monkeypatch.setattr(
        weather_news.requests, "get", lambda *args, **kwargs: _Response(payload)
    )

    assert fetcher("test-key", 5) == [
        {
            "title": "Snow expected",
            "summary": "Forecast",
            "url": "https://example.test/story",
            "image": None,
            "source": None,
            "published_at": None,
        }
    ]


def test_headlines_caps_requested_limit(monkeypatch):
    seen = {}

    def fake_fetch(_key, limit):
        seen["limit"] = limit
        return []

    monkeypatch.setattr(weather_news.settings, "news_api_key", "test-key")
    monkeypatch.setattr(weather_news.settings, "news_provider", "newsapi")
    monkeypatch.setattr(weather_news, "_fetch_newsapi", fake_fetch)
    weather_news._cache.update(at=0.0, key=None, data=None)

    weather_news.headlines(limit=999)

    assert seen["limit"] == 20


def test_headlines_cache_key_includes_provider_and_limit(monkeypatch):
    calls = []

    def fake_fetch(_key, limit):
        calls.append(limit)
        return []

    monkeypatch.setattr(weather_news.settings, "news_api_key", "test-key")
    monkeypatch.setattr(weather_news.settings, "news_provider", "newsapi")
    monkeypatch.setattr(weather_news, "_fetch_newsapi", fake_fetch)
    weather_news._cache.update(at=0.0, key=None, data=None)

    weather_news.headlines(limit=5)
    weather_news.headlines(limit=5)
    weather_news.headlines(limit=7)

    assert calls == [5, 7]


def test_headlines_returns_independent_cached_articles(monkeypatch):
    article = {
        "title": "Snow expected",
        "url": "https://example.test/story",
        "source": "Example Wire",
    }
    monkeypatch.setattr(weather_news.settings, "news_api_key", "test-key")
    monkeypatch.setattr(weather_news.settings, "news_provider", "newsapi")
    monkeypatch.setattr(weather_news, "_fetch_newsapi", lambda _key, _limit: [article])
    monkeypatch.setattr(weather_news.time, "monotonic", lambda: 1000.0)
    weather_news._cache.update(at=0.0, key=None, data=None)

    first = weather_news.headlines()
    first["articles"][0]["title"] = "Changed by caller"
    second = weather_news.headlines()

    assert second["articles"][0]["title"] == "Snow expected"
    assert second is not first


def test_headlines_starts_cache_ttl_after_provider_request(monkeypatch):
    times = iter((1000.0, 1010.0))
    monkeypatch.setattr(weather_news.settings, "news_api_key", "test-key")
    monkeypatch.setattr(weather_news.settings, "news_provider", "newsapi")
    monkeypatch.setattr(weather_news, "_fetch_newsapi", lambda _key, _limit: [])
    monkeypatch.setattr(weather_news.time, "monotonic", lambda: next(times))
    weather_news._cache.update(at=0.0, key=None, data=None)

    weather_news.headlines()

    assert weather_news._cache["at"] == 1010.0


def test_headlines_freshness_uses_monotonic_clock(monkeypatch):
    cached = {"configured": True, "articles": []}
    monkeypatch.setattr(weather_news.settings, "news_api_key", "test-key")
    monkeypatch.setattr(weather_news.settings, "news_provider", "newsapi")
    monkeypatch.setattr(weather_news.time, "monotonic", lambda: 1001.0)
    monkeypatch.setattr(weather_news.time, "time", lambda: 100000.0)
    monkeypatch.setattr(
        weather_news,
        "_fetch_newsapi",
        lambda *_args: (_ for _ in ()).throw(AssertionError("unexpected provider request")),
    )
    weather_news._cache.update(at=1000.0, key=("newsapi", 8), data=cached)

    assert weather_news.headlines() == cached


def test_article_url_accepts_only_http_links():
    assert weather_news._valid_article_url("https://example.com/story")
    assert not weather_news._valid_article_url("javascript:alert(1)")
