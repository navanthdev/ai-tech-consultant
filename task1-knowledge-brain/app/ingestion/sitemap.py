
"""Discover page URLs from a sitemap or sitemap index."""

from collections import deque
from math import isfinite
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

import httpx

from app.ingestion.errors import SitemapError
from app.ingestion.models import SitemapEntry


def _local_name(tag: str) -> str:
    """Extract XML tag name without its namespace."""
    return tag.rsplit("}", 1)[-1]


def _child_text(node: ET.Element, name: str) -> str | None:
    """Get non-empty text from a direct child XML element."""
    for child in list(node):
        if _local_name(child.tag) == name and child.text:
            text = child.text.strip()
            if text:
                return text
    return None


def _validate_url(url: str) -> str:
    """Validate and normalize a sitemap URL."""
    url = url.strip()

    parsed = urlparse(url)

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise SitemapError(f"Invalid sitemap URL: {url}")

    if parsed.username or parsed.password:
        raise SitemapError("Sitemap URLs must not contain credentials")

    return url


def parse_sitemap_xml(
    xml_text: str,
) -> tuple[list[SitemapEntry], list[str]]:
    """Return page entries and nested sitemap URLs from one sitemap document."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise SitemapError("Sitemap XML is not well formed") from exc

    root_name = _local_name(root.tag)

    if root_name not in {"urlset", "sitemapindex"}:
        raise SitemapError(
            f"Unsupported sitemap root element: {root_name}"
        )

    entries: list[SitemapEntry] = []
    children: list[str] = []

    for node in list(root):
        kind = _local_name(node.tag)
        loc = _child_text(node, "loc")

        if not loc:
            continue

        if kind == "url":
            priority_text = _child_text(node, "priority")
            priority: float | None = None

            if priority_text is not None:
                try:
                    parsed_priority = float(priority_text)

                    if isfinite(parsed_priority) and 0 <= parsed_priority <= 1:
                        priority = parsed_priority

                except ValueError:
                    priority = None

            entries.append(
                SitemapEntry(
                    loc=loc,
                    lastmod=_child_text(node, "lastmod"),
                    changefreq=_child_text(node, "changefreq"),
                    priority=priority,
                )
            )

        elif kind == "sitemap":
            children.append(_validate_url(loc))

    return entries, children


def load_sitemap(
    sitemap_url: str,
    client: httpx.Client,
    *,
    max_sitemaps: int = 10,
) -> list[SitemapEntry]:
    """Fetch a sitemap URL, following nested sitemaps up to max_sitemaps."""

    if max_sitemaps < 1:
        raise SitemapError("max_sitemaps must be at least 1")

    sitemap_url = _validate_url(sitemap_url)

    pending = deque([sitemap_url])
    seen: set[str] = set()
    entries: list[SitemapEntry] = []
    seen_locs: set[str] = set()

    while pending:
        current = pending.popleft()

        if current in seen:
            continue

        if len(seen) >= max_sitemaps:
            raise SitemapError(
                f"Sitemap index exceeded {max_sitemaps} documents"
            )

        seen.add(current)

        try:
            response = client.get(current)
            response.raise_for_status()

        except httpx.HTTPError as exc:
            raise SitemapError(
                f"Failed to fetch sitemap {current}"
            ) from exc

        page_entries, children = parse_sitemap_xml(response.text)

        for entry in page_entries:
            if entry.loc in seen_locs:
                continue

            seen_locs.add(entry.loc)
            entries.append(entry)

        for child in children:
            if child not in seen:
                pending.append(child)

    return entries


def list_urls(
    sitemap_url: str,
    client: httpx.Client,
    *,
    max_sitemaps: int = 10,
) -> list[str]:
    """Return only page URLs from the sitemap."""
    return [
        entry.loc
        for entry in load_sitemap(
            sitemap_url,
            client,
            max_sitemaps=max_sitemaps,
        )
    ]
