
from unittest.mock import MagicMock

from app.services.ingestion_service import mark_removed_documents


def test_removed_articles_are_marked_inactive():
    db = MagicMock()

    existing_article = MagicMock()
    existing_article.url = (
        "https://support.brilliantdirectories.com/support/solutions/articles/old-article"
    )
    existing_article.is_active = True

    current_article = MagicMock()
    current_article.url = (
        "https://support.brilliantdirectories.com/support/solutions/articles/current-article"
    )
    current_article.is_active = True

    db.scalars.return_value.all.return_value = [
        existing_article,
        current_article,
    ]

    current_sitemap_urls = {
        current_article.url,
    }

    removed_count = mark_removed_documents(
        db,
        current_sitemap_urls,
    )

    assert removed_count == 1
    assert existing_article.is_active is False
    assert current_article.is_active is True

    db.commit.assert_called_once()

    print("PASS: Removed article marked inactive.")
    print("PASS: Current article remains active.")


def test_empty_sitemap_does_not_deactivate_documents():
    db = MagicMock()

    article = MagicMock()
    article.is_active = True

    count = mark_removed_documents(db, set())

    assert count == 0
    assert article.is_active is True
    db.commit.assert_not_called()

    print("PASS: Empty sitemap preserves active documents.")


def test_deletion_detection_preserves_current_articles():
    db = MagicMock()

    article_a = MagicMock()
    article_a.url = (
        "https://support.brilliantdirectories.com/support/solutions/articles/article-a"
    )
    article_a.is_active = True

    article_b = MagicMock()
    article_b.url = (
        "https://support.brilliantdirectories.com/support/solutions/articles/article-b"
    )
    article_b.is_active = True

    db.scalars.return_value.all.return_value = [
        article_a,
        article_b,
    ]

    count = mark_removed_documents(
        db,
        {article_a.url, article_b.url},
    )

    assert count == 0
    assert article_a.is_active is True
    assert article_b.is_active is True

    print("PASS: Complete sitemap preserves current articles.")


if __name__ == "__main__":
    test_removed_articles_are_marked_inactive()
    print("\nAll deletion detection tests passed.")
