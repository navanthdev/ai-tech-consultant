
"""Generate and store embeddings for knowledge chunks."""

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk
from app.rag.embeddings import generate_embeddings


def generate_and_store_embeddings(
    db: Session,
    batch_size: int = 4,
    document_ids: list[int] | None = None,
) -> dict:
    """Generate embeddings for pending chunks."""

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    statement = (
        select(Chunk)
        .where(Chunk.embedding.is_(None))
        .order_by(Chunk.id)
    )

    if document_ids is not None:
        if not document_ids:
            return {
                "chunks_found": 0,
                "embeddings_created": 0,
            }

        statement = statement.where(
            Chunk.document_id.in_(document_ids)
        )

    chunks = db.scalars(statement).all()
    processed = 0

    try:
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]

            texts = [item.content for item in batch]

            vectors = generate_embeddings(
                texts,
                input_type="document",
            )

            if len(vectors) != len(batch):
                raise ValueError(
                    "Embedding count does not match chunk count"
                )

            for item, vector in zip(batch, vectors):
                item.embedding = vector

            # Commit each successful batch.
            db.commit()
            processed += len(batch)

            print(
                f"Embedded {processed}/{len(chunks)} chunks"
            )

            # Stay below the free-tier request limit.
            if start + batch_size < len(chunks):
                time.sleep(22)

        # IMPORTANT: Return only after every batch is processed.
        return {
            "chunks_found": len(chunks),
            "embeddings_created": processed,
        }

    except Exception:
        db.rollback()
        raise
