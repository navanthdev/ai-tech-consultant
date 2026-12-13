import httpx
from unittest.mock import MagicMock, patch

from app.services.ingestion_service import ingest_sitemap, select_article_entries
from app.ingestion.models import SitemapEntry

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/support/home</loc></url>
  <url>
    <loc>https://example.com/support/solutions/articles/9-alpha</loc>
    <lastmod>2026-03-01T00:00:00+00:00</lastmod>
  </url>
  <url><loc>https://example.com/support/solutions/articles/10-beta</loc></url>
  <url><loc>https://example.com/support/solutions/articles/11-missing</loc></url>
</urlset>
"""

ARTICLE = """
<html><head>
  <meta property="og:description" content="Alpha help" />
</head><body>
  <article class="article-body">
    <h1>Alpha</h1>
    <p>Alpha body text for the knowledge base.</p>
  </article>
</body></html>
"""

ROBOTS = "User-agent: *\nDisallow: /support/search\nAllow: /\n"


def test_select_article_entries_caps_pages():
    entries = [
        SitemapEntry(loc="https://example.com/support/home"),
        SitemapEntry(loc="https://example.com/support/solutions/articles/1-a"),
        SitemapEntry(loc="https://example.com/support/solutions/articles/2-b"),
    ]
    selected = select_article_entries(entries, max_pages=1)
    assert [str(entry.loc) for entry in selected] == [
        "https://example.com/support/solutions/articles/1-a"
    ]


def test_ingest_sitemap_parses_articles_and_records_failures():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/sitemap.xml"):
            return httpx.Response(200, text=SITEMAP)
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if path.endswith("/11-missing"):
            return httpx.Response(404, text="missing")
        if path.endswith("/9-alpha"):
            return httpx.Response(200, text=ARTICLE)
        return httpx.Response(200, text="<html><title>Empty</title><body></body></html>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    db = MagicMock()
    db.scalar.side_effect = [MagicMock(id=1), 0]

    with (
        patch("app.services.ingestion_service.is_unchanged_and_indexed", return_value=False),
        patch("app.services.ingestion_service.save_documents", return_value={"rebuild_document_ids": [1]}) as save,
        patch("app.services.ingestion_service.rebuild_chunks_for_documents") as rebuild,
        patch("app.services.ingestion_service.generate_and_store_embeddings") as embed,
        patch("app.services.ingestion_service.describe_image"),
        patch("app.services.ingestion_service.mark_removed_documents") as remove,
    ):
        report = ingest_sitemap(
        "https://example.com/sitemap.xml",
        client,
        db,
        user_agent="tester",
        max_pages=10,
        delay_seconds=0,
        max_retries=0,
    )
    save.assert_called_once()
    rebuild.assert_called_once_with(db, [1])
    embed.assert_called_once_with(db, document_ids=[1])
    remove.assert_not_called()
    db.rollback.assert_called_once()

    assert len(report.pages) == 1
    assert report.discovered == 4
    assert report.selected == 3
    assert [page.title for page in report.pages] == ["Alpha"]
    assert report.pages[0].metadata["lastmod"] == "2026-03-01T00:00:00+00:00"
    assert {str(failure.url).rsplit("/", 1)[-1] for failure in report.failures} == {
        "10-beta",
    }
    assert report.robots_warning is None
