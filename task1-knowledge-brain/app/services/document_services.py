
"""Database operations for crawled knowledge documents."""

import hashlib
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Document
from app.ingestion.models import ParsedPage


def calculate_hash(value: str) -> str:
    """Return a SHA-256 hash for a string."""
    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def save_document(
    db: Session,
    page: ParsedPage,
) -> tuple[Document, bool]:
    """Insert a new document or update an existing one."""

    url = str(page.url)
    url_hash = calculate_hash(url)

    content = page.text.strip()
    content_hash = calculate_hash(content)

    metadata = page.metadata or {}

    last_modified = metadata.get("lastmod") or None

    images = [
        image.model_dump(mode="json")
        for image in page.images
    ]

    document = db.scalar(
        select(Document).where(
            Document.url_hash == url_hash
        )
    )

    if document is None:
        document = Document(
            url=url,
            url_hash=url_hash,
            title=page.title,
            content=content,
            content_hash=content_hash,
            last_modified=last_modified,
            page_metadata=metadata,
            images=images,
            is_active=True,
            crawled_at=datetime.now(timezone.utc),
        )

        db.add(document)
        db.flush()

        return document, True

    # Detect changes in content and image information.
    content_changed = (
        document.content_hash != content_hash
    )

    images_changed = (
        document.images != images
    )

    title_changed = (
        document.title != page.title
    )

    changed = (
        content_changed
        or images_changed
        or title_changed
    )

    document.url = url
    document.title = page.title
    document.last_modified = last_modified
    document.page_metadata = metadata
    document.images = images
    document.is_active = True
    document.crawled_at = datetime.now(timezone.utc)

    if content_changed:
        document.content = content
        document.content_hash = content_hash

    db.flush()

    return document, changed


def save_documents(
    db: Session,
    pages: list[ParsedPage],
) -> dict:
    """Save pages and identify documents needing chunk regeneration."""

    inserted = 0
    updated = 0
    unchanged = 0

    rebuild_document_ids = []

    try:
        for page in pages:
            url_hash = calculate_hash(
                str(page.url)
            )

            existing = db.scalar(
                select(Document).where(
                    Document.url_hash == url_hash
                )
            )

            document, changed = save_document(
                db,
                page,
            )

            if existing is None:
                inserted += 1
                rebuild_document_ids.append(
                    document.id
                )

            elif changed:
                updated += 1
                rebuild_document_ids.append(
                    document.id
                )

            else:
                unchanged += 1

        db.commit()

        return {
            "inserted": inserted,
            "updated": updated,
            "unchanged": unchanged,
            "processed": len(pages),
            "rebuild_document_ids": rebuild_document_ids,
        }

    except Exception:
        db.rollback()
        raise
