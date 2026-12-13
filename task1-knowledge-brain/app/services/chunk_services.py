
"""Create and store structured retrieval chunks for knowledge documents."""

from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.database.models import Document, Chunk
from app.rag.chunker import chunk


def create_document_chunks(
    db: Session,
    document: Document,
) -> int:
    """Generate article and image-description chunks."""

    # 1. Generate ordinary article text chunks.
    document_data = {
        "url": document.url,
        "title": document.title,
        "text": document.content,
    }

    article_chunks = chunk(document_data)

    generated_chunks = []

    for item in article_chunks:
        generated_chunks.append({
            "chunk_index": len(generated_chunks),
            "content": item["content"],
            "chunk_type": "article_text",
        })

    # 2. Generate separate image-description chunks.
    images = document.images or []

    for image in images:
        if not isinstance(image, dict):
            continue

        description = (image.get("description") or "").strip()
        alt_text = (image.get("alt") or "").strip()
        image_url = (image.get("src") or "").strip()

        # Skip images without useful descriptions or alt text.
        if not description and not alt_text:
            continue

        image_content = (
            "Screenshot information\n"
            f"Image description: {description}\n"
            f"Image alt text: {alt_text}\n"
            f"Image URL: {image_url}"
        )

        image_chunks = chunk({
            "url": document.url,
            "title": document.title,
            "text": image_content,
        })

        for item in image_chunks:
            generated_chunks.append({
                "chunk_index": len(generated_chunks),
                "content": item["content"],
                "chunk_type": "image_description",
            })

    # 3. Remove previous chunks.
    db.execute(
        delete(Chunk).where(
            Chunk.document_id == document.id
        )
    )

    # 4. Insert replacement chunks.
    for item in generated_chunks:
        db.add(
            Chunk(
                document_id=document.id,
                chunk_index=item["chunk_index"],
                content=item["content"],
                chunk_type=item["chunk_type"],
            )
        )

    return len(generated_chunks)


def create_all_chunks(db: Session) -> dict:
    """Generate chunks for all active documents."""

    documents = db.scalars(
        select(Document).where(
            Document.is_active.is_(True)
        )
    ).all()

    total_chunks = 0

    try:
        for document in documents:
            total_chunks += create_document_chunks(
                db,
                document,
            )

        db.commit()

        return {
            "documents_processed": len(documents),
            "chunks_created": total_chunks,
        }

    except Exception:
        db.rollback()
        raise


def rebuild_chunks_for_documents(
    db: Session,
    document_ids: list[int],
    *,
    include_inactive: bool = False,
) -> dict:
    """Rebuild chunks for selected documents."""

    if not document_ids:
        return {
            "documents_processed": 0,
            "chunks_created": 0,
        }

    statement = select(Document).where(
        Document.id.in_(document_ids)
    )

    if not include_inactive:
        statement = statement.where(
            Document.is_active.is_(True)
        )

    documents = db.scalars(statement).all()

    total_chunks = 0

    try:
        for document in documents:
            total_chunks += create_document_chunks(
                db,
                document,
            )

        db.commit()

        return {
            "documents_processed": len(documents),
            "chunks_created": total_chunks,
        }

    except Exception:
        db.rollback()
        raise
