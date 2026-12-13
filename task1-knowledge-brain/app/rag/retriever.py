
"""Hybrid retrieval using Voyage AI, BM25, RRF and reranking."""

import math
import re
from functools import lru_cache

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document
from app.rag.embeddings import generate_embeddings


# --------------------------------------------------
# 1. Query embedding cache
# --------------------------------------------------

@lru_cache(maxsize=256)
def cached_query_embedding(question: str) -> tuple:
    """Cache query embeddings to reduce API requests."""

    vector = generate_embeddings(
        [question],
        input_type="query",
    )[0]

    return tuple(vector)


# --------------------------------------------------
# 2. Cosine similarity
# --------------------------------------------------

def cosine_similarity(
    vector_a: list[float],
    vector_b: list[float],
) -> float:
    """Calculate cosine similarity."""

    if len(vector_a) != len(vector_b):
        raise ValueError("Embedding dimensions do not match.")

    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


# --------------------------------------------------
# 3. BM25 tokenization
# --------------------------------------------------

def tokenize(text: str) -> list[str]:
    """Tokenize text for BM25."""

    return re.findall(r"\b\w+\b", text.lower())


# --------------------------------------------------
# 4. Reciprocal Rank Fusion
# --------------------------------------------------

def reciprocal_rank_fusion(
    rankings: list[list[int]],
    k: int = 60,
) -> dict[int, float]:
    """Combine ranked lists using RRF."""

    scores = {}

    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = (
                scores.get(chunk_id, 0.0)
                + 1.0 / (k + rank)
            )

    return scores


# --------------------------------------------------
# 5. Main retrieval function
# --------------------------------------------------

def retrieve_chunks(
    db: Session,
    question: str,
    top_k: int = 5,
    min_score: float = 0.30,
    diversify_documents: bool = False,
    use_hybrid: bool = True,
    use_reranker: bool = False,
    candidate_k: int | None = None,
) -> list[dict]:
    """
    Retrieve relevant chunks using:

    - Voyage AI semantic search
    - BM25 keyword search
    - Reciprocal Rank Fusion
    - Optional cross-encoder reranking
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if top_k <= 0:
        raise ValueError("top_k must be greater than zero.")

    if not 0 <= min_score <= 1:
        raise ValueError("min_score must be between 0 and 1.")

    if candidate_k is None:
        candidate_k = max(top_k * 4, 20)

    if candidate_k < top_k:
        raise ValueError("candidate_k must be >= top_k.")

    # Retrieve embedded chunks from active documents.
    statement = (
        select(Chunk, Document)
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.embedding.is_not(None),
            Document.is_active.is_(True),
        )
    )

    rows = db.execute(statement).all()

    if not rows:
        return []

    # Generate or reuse the query embedding.
    query_vector = list(
        cached_query_embedding(question.strip())
    )

    candidates = []

    for chunk, document in rows:

        semantic_score = cosine_similarity(
            query_vector,
            chunk.embedding,
        )

        candidates.append({
            "chunk_id": chunk.id,
            "document_id": document.id,
            "chunk_index": chunk.chunk_index,
            "chunk_type": chunk.chunk_type,
            "content": chunk.content,
            "score": round(semantic_score, 6),
            "semantic_score": round(semantic_score, 6),
            "source_url": document.url,
            "title": document.title,
        })

    # --------------------------------------------------
    # 6. Semantic retrieval
    # --------------------------------------------------

    semantic_ranked = sorted(
        candidates,
        key=lambda item: item["semantic_score"],
        reverse=True,
    )

    if not use_hybrid:

        results = [
            item
            for item in semantic_ranked
            if item["semantic_score"] >= min_score
        ]

    # --------------------------------------------------
    # 7. Hybrid retrieval: Semantic + BM25 + RRF
    # --------------------------------------------------

    else:

        tokenized_corpus = [
            tokenize(item["content"])
            for item in candidates
        ]

        bm25 = BM25Okapi(tokenized_corpus)

        query_tokens = tokenize(question)

        bm25_scores = bm25.get_scores(query_tokens)

        bm25_score_map = {
            item["chunk_id"]: float(score)
            for item, score in zip(candidates, bm25_scores)
        }

        keyword_ranked = sorted(
            zip(candidates, bm25_scores),
            key=lambda item: item[1],
            reverse=True,
        )

        semantic_ids = [
            item["chunk_id"]
            for item in semantic_ranked
        ]

        keyword_ids = [
            item["chunk_id"]
            for item, score in keyword_ranked
            if score > 0
        ]

        fused_scores = reciprocal_rank_fusion(
            [semantic_ids, keyword_ids]
        )

        results = []

        for item in candidates:

            item = item.copy()

            item["bm25_score"] = bm25_score_map[
                item["chunk_id"]
            ]

            item["score"] = fused_scores.get(
                item["chunk_id"],
                0.0,
            )

            results.append(item)

        # Keep candidates with meaningful semantic
        # or keyword evidence.
        results = [
            item
            for item in results
            if (
                item["semantic_score"] >= min_score
                or item["bm25_score"] > 0
            )
        ]

        results.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

    # --------------------------------------------------
    # 8. Optional cross-encoder reranking
    # --------------------------------------------------

    if use_reranker and results:

        from app.rag.reranker import rerank_chunks

        # Pass more candidates to the reranker than
        # the final number of requested chunks.
        reranking_candidates = results[:candidate_k]

        results = rerank_chunks(
            question=question,
            chunks=reranking_candidates,
            top_k=top_k,
        )

    else:
        results = results[:candidate_k if use_hybrid else top_k]

    # --------------------------------------------------
    # 9. Optional document diversification
    # --------------------------------------------------

    if diversify_documents:

        selected = []
        selected_documents = set()

        for item in results:

            if item["document_id"] not in selected_documents:

                selected.append(item)

                selected_documents.add(
                    item["document_id"]
                )

                if len(selected) == top_k:
                    break

        selected_ids = {
            item["chunk_id"]
            for item in selected
        }

        for item in results:

            if item["chunk_id"] not in selected_ids:

                selected.append(item)

                if len(selected) == top_k:
                    break

        results = selected

    return results[:top_k]
