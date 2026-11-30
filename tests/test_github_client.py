from urllib.error import HTTPError

import pytest

from app.github_client import GitHubRESTClient


@pytest.mark.parametrize(
    ("headers", "now", "expected"),
    [
        ({"Retry-After": "30"}, 1000, 30),
        ({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1120"}, 1000, 121),
    ],
)
def test_rate_limit_retry_honors_server_headers(monkeypatch, headers, now, expected):
    delays = []
    monkeypatch.setattr("time.time", lambda: now)
    monkeypatch.setattr("time.sleep", delays.append)
    client = GitHubRESTClient()
    client._sleep_before_retry(headers, 0)
    assert delays == [expected]


def test_rate_limit_response_is_retried(monkeypatch):
    client = GitHubRESTClient()
    calls = []

    def request(url):
        calls.append(url)
        if len(calls) == 1:
            raise HTTPError(url, 429, "rate limited", {"Retry-After": "2"}, None)
        return []

    delays = []
    monkeypatch.setattr(GitHubRESTClient, "_get_json_once", lambda self, url: request(url))
    monkeypatch.setattr("time.sleep", delays.append)
    assert client.get_json("https://example.com") == []
    assert len(calls) == 2
    assert delays == [2]


def test_reset_is_honored_for_rate_limit_without_remaining_header(monkeypatch):
    delays = []
    monkeypatch.setattr("time.time", lambda: 1000)
    monkeypatch.setattr("time.sleep", delays.append)
    GitHubRESTClient()._sleep_before_retry({"X-RateLimit-Reset": "1120"}, 0, status_code=429)
    assert delays == [121]
