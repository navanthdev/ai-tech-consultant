from urllib.robotparser import RobotFileParser

import httpx

from app.ingestion.crawler import fetch_urls

AGENT = "tester"


def test_fetch_records_http_errors_and_continues():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/missing"):
            return httpx.Response(404, text="nope")
        return httpx.Response(200, text="<html>ok</html>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sleeps: list[float] = []
    results = fetch_urls(
        ["https://example.com/missing", "https://example.com/ok"],
        client,
        user_agent=AGENT,
        delay_seconds=1.0,
        max_retries=0,
        sleep=sleeps.append,
    )
    assert results[0].ok is False
    assert results[0].status_code == 404
    assert results[1].ok is True
    assert results[1].html == "<html>ok</html>"
    assert sleeps == [1.0]


def test_fetch_retries_then_succeeds():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, text="ready")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    results = fetch_urls(
        ["https://example.com/flaky"],
        client,
        user_agent=AGENT,
        delay_seconds=0,
        max_retries=1,
        sleep=lambda _seconds: None,
    )
    assert results[0].ok is True
    assert calls["n"] == 2


def test_fetch_skips_urls_blocked_by_robots():
    robots = RobotFileParser()
    robots.parse(["User-agent: *", "Disallow: /support/search"])
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, text="nope")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    results = fetch_urls(
        ["https://example.com/support/search"],
        client,
        user_agent=AGENT,
        delay_seconds=0,
        robots=robots,
    )
    assert results[0].error == "Blocked by robots.txt"
    assert seen == []
