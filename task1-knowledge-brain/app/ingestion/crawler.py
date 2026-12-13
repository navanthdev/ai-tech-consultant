
"""Fetch support pages one at a time, with retries and recorded failures."""

import time
from collections.abc import Callable
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel

from app.ingestion.models import FetchFailure

RETRY_STATUSES = {429, 500, 502, 503, 504}


class FetchResult(BaseModel):
    """Result of fetching a single page."""

    url: str
    status_code: int | None = None
    error: str = ""
    html: str | None = None

    @property
    def ok(self) -> bool:
        return self.status_code is not None and self.status_code < 400 and self.html is not None and self.error == ""


def fetch_urls(
    urls: list[str],
    client: httpx.Client,
    *,
    user_agent: str,
    delay_seconds: float = 1.0,
    max_retries: int = 2,
    robots: RobotFileParser | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[FetchResult]:
    """Fetch each URL. One failed page does not stop the rest of the batch."""

    if delay_seconds < 0:
        raise ValueError("delay_seconds cannot be negative")

    if max_retries < 0:
        raise ValueError("max_retries cannot be negative")

    if not user_agent.strip():
        raise ValueError("user_agent cannot be empty")

    results: list[FetchResult] = []
    sent_request = False

    for url in urls:

        # Respect robots.txt when a parser is available.
        if robots is not None and not robots.can_fetch(user_agent, url):
            results.append(
                FetchResult(
                    url=url,
                    status_code=None,
                    error="Blocked by robots.txt",
                )
            )
            continue

        # Delay between page requests.
        if sent_request and delay_seconds > 0:
            sleep(delay_seconds)

        result = _fetch_one(
            url,
            client,
            max_retries=max_retries,
            sleep=sleep,
            delay_seconds=delay_seconds,
        )

        results.append(result)
        sent_request = True

    return results


def _fetch_one(
    url: str,
    client: httpx.Client,
    *,
    max_retries: int,
    sleep: Callable[[float], None],
    delay_seconds: float,
) -> FetchResult:
    """Fetch one URL and retry temporary failures."""

    attempt = 0

    while True:
        try:
            response = client.get(url)

        except httpx.HTTPError as exc:
            if attempt >= max_retries:
                return FetchResult(
                    url=url,
                    status_code=None,
                    error=str(exc),
                )

            attempt += 1
            _backoff(sleep, delay_seconds, attempt)
            continue

        if response.status_code in RETRY_STATUSES and attempt < max_retries:
            attempt += 1
            _backoff(sleep, delay_seconds, attempt)
            continue

        if response.status_code >= 400:
            return FetchResult(
                url=url,
                status_code=response.status_code,
                error=f"HTTP {response.status_code}",
            )

        return FetchResult(
            url=url,
            status_code=response.status_code,
            error="",
            html=response.text,
        )


def _backoff(
    sleep: Callable[[float], None],
    delay_seconds: float,
    attempt: int,
) -> None:
    """Wait before retrying a failed request."""

    wait = delay_seconds * attempt

    if wait > 0:
        sleep(wait)


def load_robots(
    robots_url: str,
    client: httpx.Client,
) -> tuple[RobotFileParser | None, str | None]:
    """Return a robots parser, or a warning when robots.txt cannot be read."""

    try:
        response = client.get(robots_url)
        response.raise_for_status()

    except httpx.HTTPError as exc:
        return None, f"Could not read robots.txt: {exc}"

    parser = RobotFileParser()
    parser.parse(response.text.splitlines())

    return parser, None
