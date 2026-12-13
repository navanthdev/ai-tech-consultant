
"""Extract article text, titles, URLs, metadata, and images from HTML."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.ingestion.image_processor import extract_images
from app.ingestion.models import ParsedPage

_ARTICLE_ID = re.compile(r"/articles/(\d+)")


def _clean_text(value: str) -> str:
    """Remove unnecessary whitespace from extracted text."""
    value = value.replace("\xa0", " ")
    lines = [
        re.sub(r"[ \t]+", " ", line).strip()
        for line in value.splitlines()
    ]
    return "\n".join(line for line in lines if line)


def _meta_content(
    soup: BeautifulSoup,
    *,
    name: str | None = None,
    prop: str | None = None,
) -> str:
    """Extract content from an HTML meta tag."""
    if name:
        tag = soup.find("meta", attrs={"name": name})
    elif prop:
        tag = soup.find("meta", attrs={"property": prop})
    else:
        return ""

    if tag is None:
        return ""

    return _clean_text(tag.get("content") or "")


def parse_html(
    html: str,
    url: str,
    *,
    lastmod: str | None = None,
) -> ParsedPage:
    """Parse a support page and return structured article data."""

    soup = BeautifulSoup(html, "html.parser")

    article = soup.select_one(
        "article.article-body, article#article-body, #article-body"
    )

    page_type = "article" if article is not None else "other"
    container = article if article is not None else soup.body or soup

    # Remove navigation, scripts, advertisements, and other noise.
    noise_selectors = [
        "script",
        "style",
        "noscript",
        "iframe",
        "nav",
        "footer",
        "header",
        "aside",
        "form",
        ".the-article-link",
        ".cookie-banner",
        ".advertisement",
    ]

    for noise in container.select(", ".join(noise_selectors)):
        noise.decompose()

    # Extract title.
    title = ""

    if article is not None:
        heading = article.find(["h1", "h2"])
        if heading is not None:
            title = _clean_text(heading.get_text(" ", strip=True))

    if not title:
        title = _meta_content(soup, prop="og:title")

    if not title and soup.title:
        title = _clean_text(soup.title.get_text())

    if not title:
        heading = soup.find("h1")
        if heading is not None:
            title = _clean_text(heading.get_text(" ", strip=True))

    if not title:
        title = "Untitled page"

    # Extract readable text.
    text = _clean_text(container.get_text("\n", strip=True))

    if not text:
        raise ValueError(f"No readable text found on page: {url}")

    # Extract article ID.
    match = _ARTICLE_ID.search(url)
    article_id = match.group(1) if match else ""

    # Extract metadata.
    canonical = _meta_content(soup, prop="og:url") or url
    canonical = urljoin(url, canonical)

    metadata = {
        "source_url": url,
        "canonical_url": canonical,
        "description": (
            _meta_content(soup, prop="og:description")
            or _meta_content(soup, name="description")
        ),
        "site_name": _meta_content(soup, prop="og:site_name"),
        "article_id": article_id,
        "lastmod": lastmod or "",
    }

    metadata = {
        key: value
        for key, value in metadata.items()
        if value
    }

    # Extract images.
    images = extract_images(container, url)

    return ParsedPage(
        url=url,
        title=title,
        text=text,
        metadata=metadata,
        images=images,
        page_type=page_type,
    )
