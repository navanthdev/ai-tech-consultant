
from urllib.parse import urlparse

from app.database.connection import SessionLocal
from app.database.models import Document
from app.services.ingestion_service import mark_removed_documents

db = SessionLocal()

try:
    document = db.query(Document).filter(
        Document.is_active == True
    ).first()

    if document is None:
        print("No active document found.")
    else:
        parsed = urlparse(document.url)

        # Keep the same website but simulate a different sitemap article.
        fake_sitemap_url = (
            f"{parsed.scheme}://{parsed.netloc}/"
            "support/solutions/articles/fake-test-article"
        )

        removed_count = mark_removed_documents(
            db,
            sitemap_article_urls={fake_sitemap_url},
        )

        db.refresh(document)

        print("Removed count:", removed_count)
        print("Article active:", document.is_active)

finally:
    db.close()
