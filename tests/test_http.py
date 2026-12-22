import pytest
import requests

from ecs.ingest.http import Fetcher, RateLimited


def test_fetcher_caches_and_logs_failures(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        response = requests.Response()
        response.status_code = 404 if "bad" in url else 200
        response._content = b"ok"
        return response

    fetcher = Fetcher(tmp_path, "test", min_interval=0)
    monkeypatch.setattr(fetcher.session, "get", fake_get)
    assert fetcher.get("http://x/a") == fetcher.get("http://x/a") == b"ok"
    assert fetcher.get("http://x/bad") is None
    assert fetcher.get("http://x/pdf", starts_with=b"%PDF") is None
    assert fetcher.get("http://x/pdf", starts_with=b"ok") == b"ok"
    assert calls == ["http://x/a", "http://x/bad", "http://x/pdf", "http://x/pdf"]
    assert "http://x/bad" in fetcher.failures.read_text()


def test_fetcher_stops_when_rate_limited(tmp_path, monkeypatch):
    response = requests.Response()
    response.status_code = 429
    fetcher = Fetcher(tmp_path, "test", min_interval=0)
    monkeypatch.setattr(fetcher.session, "get", lambda url, timeout: response)
    with pytest.raises(RateLimited):
        fetcher.get("http://x/a")
