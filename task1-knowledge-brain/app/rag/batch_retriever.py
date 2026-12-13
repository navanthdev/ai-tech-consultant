
"""Batch retrieval using Voyage AI embeddings."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document
from app.rag.embeddings import generate_embeddings
from app.rag.retriever import cosine_similarity


def retrieve_chunks_batch(
    db: Session,
    questions: list[str],
    top_k: int = 5,
) -> list[list[dict]]:
    """Retrieve chunks for multiple questions in one embedding request."""

    if top_k <= 0:
        raise ValueError("top_k must be greater than zero")

    if any(not question.strip() for question in questions):
        raise ValueError("Questions cannot be empty")

    if not questions:
        return []

    query_vectors = generate_embeddings(
        questions,
        input_type="query",
    )

    if len(query_vectors) != len(questions):
        raise ValueError("Embedding count does not match questions")

    statement = (
        select(Chunk, Document)
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.embedding.is_not(None),
            Document.is_active.is_(True),
        )
    )

    rows = db.execute(statement).all()

    all_results = []

    for query_vector in query_vectors:
        results = []

        for chunk, document in rows:
            score = cosine_similarity(
                query_vector,
                chunk.embedding,
            )

            results.append({
                "chunk_id": chunk.id,
                "content": chunk.content,
                "score": score,
                "source_url": document.url,
                "title": document.title,
            })

        results.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

        all_results.append(results[:top_k])

    return all_results
