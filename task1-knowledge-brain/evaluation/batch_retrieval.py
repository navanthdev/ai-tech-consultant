
"""Batch retrieval diagnostics using Voyage AI."""

from app.database.connection import SessionLocal
from app.database.models import Chunk, Document
from app.rag.embeddings import generate_embeddings
from app.rag.retriever import cosine_similarity

from sqlalchemy import select


QUESTIONS = [
    "How do I import members using a CSV file?",
    "How do I import categories using CSV?",
    "Where can I configure social media settings?",
    "How do I configure email forwarding?",
    "How can I override default CSS stylesheets?",
]


def run_batch_retrieval():
    """Generate query embeddings in one API request."""

    print("Generating batch query embeddings...")

    query_vectors = generate_embeddings(
        QUESTIONS,
        input_type="query",
    )

    if len(query_vectors) != len(QUESTIONS):
        raise ValueError("Embedding count does not match questions.")

    print("Generated embeddings:", len(query_vectors))

    db = SessionLocal()

    try:
        statement = (
            select(Chunk, Document)
            .join(
                Document,
                Chunk.document_id == Document.id,
            )
            .where(
                Chunk.embedding.is_not(None),
                Document.is_active.is_(True),
            )
        )

        rows = db.execute(statement).all()

        print("Available embedded chunks:", len(rows))

        for question, query_vector in zip(
            QUESTIONS,
            query_vectors,
        ):
            results = []

            for chunk, document in rows:
                score = cosine_similarity(
                    query_vector,
                    chunk.embedding,
                )

                results.append({
                    "chunk_id": chunk.id,
                    "title": document.title,
                    "score": score,
                    "source_url": document.url,
                })

            results.sort(
                key=lambda item: item["score"],
                reverse=True,
            )

            print("\n" + "=" * 65)
            print("QUESTION:", question)
            print("=" * 65)

            for rank, result in enumerate(
                results[:3],
                start=1,
            ):
                print(
                    f"\nRank: {rank}"
                    f"\nScore: {result['score']:.4f}"
                    f"\nArticle: {result['title']}"
                    f"\nChunk: {result['chunk_id']}"
                )

    finally:
        db.close()


if __name__ == "__main__":
    run_batch_retrieval()
