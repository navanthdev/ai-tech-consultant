
"""Run sitemap discovery, crawling and RAG indexing with checkpoints."""

import logging
import time
from collections.abc import Callable
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document
from app.ingestion.crawler import fetch_urls, load_robots
from app.ingestion.image_processor import describe_image
from app.ingestion.models import FetchFailure, IngestReport, SitemapEntry
from app.ingestion.parser import parse_html
from app.ingestion.sitemap import load_sitemap
from app.services.chunk_services import rebuild_chunks_for_documents
from app.services.document_services import (
    calculate_hash,
    save_documents,
)
from app.services.embedding_service import generate_and_store_embeddings

logger = logging.getLogger(__name__)


def select_article_entries(
    entries: list[SitemapEntry],
    max_pages: int,
) -> list[SitemapEntry]:
    """Select support articles from sitemap entries."""

    articles = [
        entry
        for entry in entries
        if "/articles/" in urlparse(str(entry.loc)).path
    ]

    return articles if max_pages <= 0 else articles[:max_pages]


def is_unchanged_and_indexed(
    db: Session,
    entry: SitemapEntry,
) -> bool:
    """Check whether an article can safely skip downloading."""

    if not entry.lastmod:
        return False

    url_hash = calculate_hash(str(entry.loc))

    document = db.scalar(
        select(Document).where(
            Document.url_hash == url_hash,
            Document.is_active.is_(True),
        )
    )

    if document is None:
        return False

    if document.last_modified != entry.lastmod:
        return False

    chunk_count = db.scalar(
        select(func.count(Chunk.id)).where(
            Chunk.document_id == document.id
        )
    ) or 0

    pending_embeddings = db.scalar(
        select(func.count(Chunk.id)).where(
            Chunk.document_id == document.id,
            Chunk.embedding.is_(None),
        )
    ) or 0

    return chunk_count > 0 and pending_embeddings == 0


def mark_removed_documents(
    db: Session,
    sitemap_article_urls: set[str],
) -> int:
    """Mark articles missing from the complete sitemap inactive."""

    if not sitemap_article_urls:
        return 0

    documents = db.scalars(
        select(Document).where(
            Document.is_active.is_(True)
        )
    ).all()

    sitemap_hosts = {
        urlparse(url).netloc.lower()
        for url in sitemap_article_urls
    }

    removed_count = 0

    try:
        for document in documents:
            parsed_url = urlparse(document.url)

            if (
                parsed_url.netloc.lower() in sitemap_hosts
                and "/articles/" in parsed_url.path
                and document.url not in sitemap_article_urls
            ):
                document.is_active = False
                removed_count += 1

        db.commit()

    except Exception:
        db.rollback()
        raise

    return removed_count


def ingest_sitemap(
    sitemap_url: str,
    client: httpx.Client,
    db: Session,
    *,
    user_agent: str,
    max_pages: int = 20,
    delay_seconds: float = 1.0,
    max_retries: int = 2,
    respect_robots: bool = True,
    progress_callback: Callable[[str, int], None] | None = None,
    resume_after_url: str | None = None,
) -> IngestReport:
    """Process articles individually and save successful checkpoints."""

    entries = load_sitemap(sitemap_url, client)

    # Discover all support articles.
    all_articles = [
        entry
        for entry in entries
        if "/articles/" in urlparse(str(entry.loc)).path
    ]

    # Preserve the complete sitemap for deletion detection.
    sitemap_article_urls = {
        str(entry.loc)
        for entry in all_articles
    }

    # -------------------------------------------------
    # CHECKPOINT RECOVERY
    # -------------------------------------------------

    start_index = 0
    checkpoint_index = None

    if resume_after_url:
        checkpoint_index = next(
            (
                index
                for index, entry in enumerate(all_articles)
                if str(entry.loc) == resume_after_url
            ),
            None,
        )

        if checkpoint_index is None:
            logger.warning(
                "Checkpoint URL not found. Starting from beginning: %s",
                resume_after_url,
            )
        else:
            start_index = checkpoint_index + 1

            logger.info(
                "Resuming after checkpoint: %s",
                resume_after_url,
            )

    # Verify articles before the checkpoint.
    earlier_articles = all_articles[:start_index]

    for entry in earlier_articles:
        if not is_unchanged_and_indexed(db, entry):
            logger.info(
                "Earlier article is missing or changed: %s",
                entry.loc,
            )

            start_index = 0
            break

    remaining_articles = all_articles[start_index:]

    # -------------------------------------------------
    # INCREMENTAL SELECTION
    # -------------------------------------------------

    # Remove unchanged articles before applying max_pages.
    eligible_articles = [
        entry
        for entry in remaining_articles
        if not is_unchanged_and_indexed(db, entry)
    ]

    # Apply batch limit only to articles requiring processing.
    selected = (
        eligible_articles
        if max_pages <= 0
        else eligible_articles[:max_pages]
    )

    logger.info(
        "Discovered=%s, remaining=%s, unchanged=%s, selected=%s",
        len(all_articles),
        len(remaining_articles),
        len(remaining_articles) - len(eligible_articles),
        len(selected),
    )

    # -------------------------------------------------
    # ROBOTS.TXT
    # -------------------------------------------------

    robots = None
    robots_warning = None

    if respect_robots and selected:
        parsed = urlparse(str(selected[0].loc))

        robots_url = (
            f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        )

        robots, robots_warning = load_robots(
            robots_url,
            client,
        )

    # -------------------------------------------------
    # ARTICLE PROCESSING
    # -------------------------------------------------

    pages = []
    failures: list[FetchFailure] = []
    request_started = False

    for entry in selected:
        url = str(entry.loc)

        if request_started and delay_seconds > 0:
            time.sleep(delay_seconds)

        request_started = True

        fetched = fetch_urls(
            [url],
            client,
            user_agent=user_agent,
            delay_seconds=0,
            max_retries=max_retries,
            robots=robots,
        )

        result = fetched[0]

        # Handle HTTP and crawler failures.
        if not result.ok or result.html is None:
            failures.append(
                FetchFailure(
                    url=url,
                    status_code=result.status_code,
                    error=result.error or "Empty response",
                )
            )

            logger.error(
                "Stopping at failed article: %s",
                url,
            )

            break

        try:
            # Parse article content.
            page = parse_html(
                result.html,
                result.url,
                lastmod=entry.lastmod,
            )

            # -------------------------------------------------
            # IMAGE PROCESSING
            # -------------------------------------------------

            # Process images separately from article text.
            processed_images = []

            for image in page.images[:3]:
                description = describe_image(image)

                processed_images.append(
                    image.model_copy(
                        update={
                            "description": description,
                        }
                    )
                )

            page.images = processed_images

            logger.info(
                "Processed %s images for: %s",
                sum(bool(image.description) for image in processed_images),
                url,
)

            # Validate article.
            if page.page_type != "article" or not page.text.strip():
                raise ValueError("No article body found")

            # -------------------------------------------------
            # DOCUMENT STORAGE
            # -------------------------------------------------

            save_result = save_documents(
                db,
                [page],
            )

            document_ids = save_result["rebuild_document_ids"]

            document = db.scalar(
                select(Document).where(
                    Document.url_hash == calculate_hash(url)
                )
            )

            if document is None:
                raise RuntimeError(
                    "Saved document could not be found"
                )

            logger.info(
                "Document save result: %s",
                save_result,
            )

            # -------------------------------------------------
            # CHUNK REBUILDING
            # -------------------------------------------------

            chunk_count = db.scalar(
                select(func.count(Chunk.id)).where(
                    Chunk.document_id == document.id
                )
            ) or 0

            if document_ids or chunk_count == 0:
                chunk_result = rebuild_chunks_for_documents(
                    db,
                    [document.id],
                )

                logger.info(
                    "Chunk result: %s",
                    chunk_result,
                )

            # -------------------------------------------------
            # EMBEDDING GENERATION
            # -------------------------------------------------

            embedding_result = generate_and_store_embeddings(
                db,
                document_ids=[document.id],
            )

            logger.info(
                "Embedding result: %s",
                embedding_result,
            )

            # -------------------------------------------------
            # CHECKPOINT
            # -------------------------------------------------

            # Checkpoint only after successful indexing.
            pages.append(page)

            if progress_callback:
                progress_callback(
                    url,
                    len(entries),
                )

            logger.info(
                "Successfully indexed: %s",
                url,
            )

        except Exception as error:
            db.rollback()

            logger.exception(
                "Article processing failed: %s",
                url,
            )

            failures.append(
                FetchFailure(
                    url=url,
                    status_code=result.status_code,
                    error=str(error) or "Article processing failed",
                )
            )

            # Stop after failure to preserve checkpoint order.
            break

    # -------------------------------------------------
    # DELETED ARTICLE DETECTION
    # -------------------------------------------------

    # Use the complete sitemap, never the limited batch.
    # Never perform deletion detection after a failed batch.
    if sitemap_article_urls and not failures:
        removed_count = mark_removed_documents(
            db,
            sitemap_article_urls,
        )

        logger.info(
            "Removed articles marked inactive: %s",
            removed_count,
        )

    # -------------------------------------------------
    # INGESTION REPORT
    # -------------------------------------------------

    return IngestReport(
        discovered=len(entries),
        selected=len(selected),
        pages=pages,
        failures=failures,
        robots_warning=robots_warning,
    )
