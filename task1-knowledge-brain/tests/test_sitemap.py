import httpx
import pytest

from app.ingestion.errors import SitemapError
from app.ingestion.sitemap import load_sitemap, parse_sitemap_xml

URLSET = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://example.com/support/solutions/articles/1-one</loc>
    <lastmod>2026-01-01T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://example.com/support/home</loc>
    <priority>not-a-number</priority>
  </url>
  <url></url>
</urlset>
"""

INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/child.xml</loc></sitemap>
</sitemapindex>
"""


def test_parse_urlset_skips_blank_locs_and_bad_priority():
    entries, children = parse_sitemap_xml(URLSET)
    assert children == []
    assert [str(entry.loc) for entry in entries] == [
        "https://example.com/support/solutions/articles/1-one",
        "https://example.com/support/home",
    ]
    assert entries[0].lastmod == "2026-01-01T00:00:00+00:00"
    assert entries[0].priority == 0.8
    assert entries[1].priority is None


def test_parse_rejects_malformed_xml():
    with pytest.raises(SitemapError, match="not well formed"):
        parse_sitemap_xml("<urlset>")


def test_load_sitemap_follows_index_and_dedupes():
    def routed(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/index.xml"):
            return httpx.Response(200, text=INDEX)
        return httpx.Response(200, text=URLSET)

    client = httpx.Client(transport=httpx.MockTransport(routed))
    entries = load_sitemap("https://example.com/index.xml", client)
    assert len(entries) == 2
    assert str(entries[0].loc).endswith("/1-one")


def test_load_sitemap_reports_http_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="missing")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(SitemapError, match="Failed to fetch sitemap"):
        load_sitemap("https://example.com/sitemap.xml", client)
