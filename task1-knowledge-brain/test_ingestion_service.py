
from unittest.mock import MagicMock, patch

import httpx

from app.ingestion.crawler import FetchResult
from app.ingestion.models import ParsedPage, SitemapEntry
from app.services.ingestion_service import ingest_sitemap


SITEMAP_URL = (
    "https://support.brilliantdirectories.com/support/sitemap.xml"
)

ARTICLE_URL = (
    "https://support.brilliantdirectories.com/"
    "support/solutions/articles/test-article"
)


def test_failed_article_does_not_advance_checkpoint():
    """A failed article must not trigger a checkpoint."""

    db = MagicMock()
    client = MagicMock(spec=httpx.Client)

    sitemap_entries = [
        SitemapEntry(loc=ARTICLE_URL)
    ]

    checkpoint_callback = MagicMock()

    failed_result = FetchResult(
        url=ARTICLE_URL,
        status_code=503,
        error="HTTP 503",
        html=None,
    )

    with (
        patch(
            "app.services.ingestion_service.load_sitemap",
            return_value=sitemap_entries,
        ),
        patch(
            "app.services.ingestion_service.fetch_urls",
            return_value=[failed_result],
        ),
        patch(
            "app.services.ingestion_service.load_robots",
            return_value=(None, None),
        ),
    ):
        report = ingest_sitemap(
            SITEMAP_URL,
            client,
            db,
            user_agent="TestCrawler/1.0",
            max_pages=1,
            delay_seconds=0,
            progress_callback=checkpoint_callback,
        )

    assert len(report.pages) == 0
    assert len(report.failures) == 1
    assert report.failures[0].status_code == 503

    checkpoint_callback.assert_not_called()
    db.commit.assert_not_called()

    print("PASS: Failed article did not advance checkpoint.")


def test_successful_article_advances_checkpoint():
    """A successfully indexed article must trigger a checkpoint."""

    db = MagicMock()
    client = MagicMock(spec=httpx.Client)

    sitemap_entries = [
        SitemapEntry(loc=ARTICLE_URL)
    ]

    page = ParsedPage(
        url=ARTICLE_URL,
        title="Test Article",
        text="This is test article content.",
        metadata={},
        images=[],
        page_type="article",
    )

    checkpoint_callback = MagicMock()

    successful_result = FetchResult(
        url=ARTICLE_URL,
        status_code=200,
        error="",
        html="<html><body>Test article</body></html>",
    )

    document = MagicMock()
    document.id = 10

    save_result = {
        "rebuild_document_ids": [10]
    }

    with (
        patch(
            "app.services.ingestion_service.load_sitemap",
            return_value=sitemap_entries,
        ),
        patch(
            "app.services.ingestion_service.fetch_urls",
            return_value=[successful_result],
        ),
        patch(
            "app.services.ingestion_service.load_robots",
            return_value=(None, None),
        ),
        patch(
            "app.services.ingestion_service.parse_html",
            return_value=page,
        ),
        patch(
            "app.services.ingestion_service.save_documents",
            return_value=save_result,
        ),
        patch(
            "app.services.ingestion_service.rebuild_chunks_for_documents"
        ),
        patch(
            "app.services.ingestion_service.generate_and_store_embeddings",
            return_value={
                "chunks_found": 1,
                "embeddings_created": 1,
            },
        ),
        patch.object(
            db,
            "scalar",
            side_effect=[document, 1],
        ),
        patch(
            "app.services.ingestion_service.mark_removed_documents",
            return_value=0,
        ),
    ):
        report = ingest_sitemap(
            SITEMAP_URL,
            client,
            db,
            user_agent="TestCrawler/1.0",
            max_pages=1,
            delay_seconds=0,
            progress_callback=checkpoint_callback,
        )

    assert len(report.pages) == 1
    assert len(report.failures) == 0

    checkpoint_callback.assert_called_once_with(
        ARTICLE_URL,
        1,
    )

    print("PASS: Successful article advanced checkpoint.")


def test_new_article_before_checkpoint_is_not_missed():
    """A new article before the checkpoint must be processed."""

    new_url = ARTICLE_URL.replace("test-article", "new-article")
    article_a = ARTICLE_URL.replace("test-article", "article-a")
    article_b = ARTICLE_URL.replace("test-article", "article-b")
    article_c = ARTICLE_URL.replace("test-article", "article-c")

    sitemap_entries = [
        SitemapEntry(loc=new_url, lastmod="2026-12-11"),
        SitemapEntry(loc=article_a, lastmod="2026-12-10"),
        SitemapEntry(loc=article_b, lastmod="2026-12-10"),
        SitemapEntry(loc=article_c, lastmod="2026-12-10"),
    ]

    db = MagicMock()
    client = MagicMock(spec=httpx.Client)

    page = ParsedPage(
        url=new_url,
        title="New Article",
        text="New article content.",
        metadata={},
        images=[],
        page_type="article",
    )

    successful_result = FetchResult(
        url=new_url,
        status_code=200,
        error="",
        html="<html><body>New article</body></html>",
    )

    document = MagicMock()
    document.id = 20

    checkpoint_callback = MagicMock()

    with (
        patch(
            "app.services.ingestion_service.load_sitemap",
            return_value=sitemap_entries,
        ),
        patch(
            "app.services.ingestion_service.is_unchanged_and_indexed",
            side_effect=[False, False, True, True, True],
        ),
        patch(
            "app.services.ingestion_service.fetch_urls",
            return_value=[successful_result],
        ) as mock_fetch,
        patch(
            "app.services.ingestion_service.load_robots",
            return_value=(None, None),
        ),
        patch(
            "app.services.ingestion_service.parse_html",
            return_value=page,
        ),
        patch(
            "app.services.ingestion_service.save_documents",
            return_value={"rebuild_document_ids": [20]},
        ),
        patch(
            "app.services.ingestion_service.rebuild_chunks_for_documents"
        ),
        patch(
            "app.services.ingestion_service.generate_and_store_embeddings",
            return_value={
                "chunks_found": 1,
                "embeddings_created": 1,
            },
        ),
        patch.object(
            db,
            "scalar",
            side_effect=[document, 0],
        ),
        patch(
            "app.services.ingestion_service.mark_removed_documents",
            return_value=0,
        ),
    ):
        report = ingest_sitemap(
            SITEMAP_URL,
            client,
            db,
            user_agent="TestCrawler/1.0",
            max_pages=0,
            delay_seconds=0,
            progress_callback=checkpoint_callback,
            resume_after_url=article_b,
        )

    assert len(report.pages) == 1
    assert str(report.pages[0].url) == new_url

    mock_fetch.assert_called_once()
    assert mock_fetch.call_args.args[0] == [new_url]

    print("PASS: New article before checkpoint was not missed.")

def test_unchanged_articles_do_not_consume_batch_limit():
    """Unchanged articles must not consume the crawl limit."""

    old_url = ARTICLE_URL.replace("test-article", "old-article")
    new_url = ARTICLE_URL.replace("test-article", "new-article")

    entries = [
        SitemapEntry(loc=old_url, lastmod="2026-12-10"),
        SitemapEntry(loc=new_url, lastmod="2026-12-12"),
    ]

    db = MagicMock()
    client = MagicMock(spec=httpx.Client)

    failed_result = FetchResult(
        url=new_url,
        status_code=503,
        error="HTTP 503",
        html=None,
    )

    with (
        patch(
            "app.services.ingestion_service.load_sitemap",
            return_value=entries,
        ),
        patch(
            "app.services.ingestion_service.is_unchanged_and_indexed",
            side_effect=lambda db, entry: str(entry.loc) == old_url,
        ),
        patch(
            "app.services.ingestion_service.fetch_urls",
            return_value=[failed_result],
        ) as mock_fetch,
        patch(
            "app.services.ingestion_service.mark_removed_documents"
        ) as mock_remove,
    ):
        report = ingest_sitemap(
            SITEMAP_URL,
            client,
            db,
            user_agent="TestCrawler/1.0",
            max_pages=1,
            delay_seconds=0,
            respect_robots=False,
        )

    assert report.selected == 1
    assert len(report.failures) == 1

    mock_fetch.assert_called_once()
    assert mock_fetch.call_args.args[0] == [new_url]

    mock_remove.assert_not_called()
    
if __name__ == "__main__":
    test_failed_article_does_not_advance_checkpoint()
    test_successful_article_advances_checkpoint()
    test_new_article_before_checkpoint_is_not_missed()

    print("\nAll ingestion service tests passed.")
