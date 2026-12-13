
from unittest.mock import MagicMock

from app.ingestion.models import SitemapEntry
from app.services.ingestion_service import is_unchanged_and_indexed


def test_unchanged_article_is_detected():
    # Simulate an existing database document.
    document = MagicMock()
    document.id = 10
    document.last_modified = "2026-12-10T10:00:00Z"

    # Simulate database results:
    # 1. Existing document
    # 2. Five existing chunks
    # 3. Zero chunks with missing embeddings
    db = MagicMock()
    db.scalar.side_effect = [document, 5, 0]

    entry = SitemapEntry(
        loc="https://support.brilliantdirectories.com/support/solutions/articles/test-article",
        lastmod="2026-12-10T10:00:00Z",
    )

    result = is_unchanged_and_indexed(db, entry)

    assert result is True
    assert db.scalar.call_count == 3

    print("PASS: Unchanged and indexed article detected.")
    print("PASS: Existing chunks and embeddings verified.")


def test_updated_article_is_not_skipped():
    document = MagicMock()
    document.id = 10
    document.last_modified = "2026-12-09T10:00:00Z"

    db = MagicMock()
    db.scalar.return_value = document

    entry = SitemapEntry(
        loc="https://support.brilliantdirectories.com/support/solutions/articles/test-article",
        lastmod="2026-12-11T10:00:00Z",
    )

    result = is_unchanged_and_indexed(db, entry)

    assert result is False
    assert db.scalar.call_count == 1

    print("PASS: Updated article will not be skipped.")


def test_new_article_is_not_skipped():
    db = MagicMock()
    db.scalar.return_value = None

    entry = SitemapEntry(
        loc="https://support.brilliantdirectories.com/support/solutions/articles/new-article",
        lastmod="2026-12-11T10:00:00Z",
    )

    result = is_unchanged_and_indexed(db, entry)

    assert result is False

    print("PASS: New article will not be skipped.")

if __name__ == "__main__":
    test_unchanged_article_is_detected()
    test_updated_article_is_not_skipped()
    test_new_article_is_not_skipped()

    print("\nAll unchanged article tests passed.")
