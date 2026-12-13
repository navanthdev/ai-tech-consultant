
"""Deterministic evaluation metrics for Knowledge Brain RAG."""

import re
from typing import Any


def normalize_text(text: str) -> str:
    """Normalize text for comparison."""

    return re.sub(
        r"\s+",
        " ",
        text.lower().strip(),
    )


def keyword_coverage(
    answer: str,
    expected_keywords: list[str],
) -> float:
    """Calculate percentage of expected keywords found."""

    if not expected_keywords:
        return 1.0

    normalized_answer = normalize_text(answer)

    matched = sum(
        1
        for keyword in expected_keywords
        if normalize_text(keyword) in normalized_answer
    )

    return matched / len(expected_keywords)


def citation_validity(
    citations: list[dict],
    retrieved_chunks: list[dict],
) -> float:
    """Check whether citations reference retrieved sources."""

    if not citations:
        return 0.0

    valid_sources = {
        chunk.get("source_url")
        for chunk in retrieved_chunks
        if chunk.get("source_url")
    }

    valid_count = sum(
        1
        for citation in citations
        if citation.get("source") in valid_sources
    )

    return valid_count / len(citations)


def retrieval_relevance(
    retrieved_chunks: list[dict],
    threshold: float = 0.30,
) -> float:
    """Measure proportion of retrieved chunks above threshold."""

    if not retrieved_chunks:
        return 0.0

    relevant = sum(
        1
        for chunk in retrieved_chunks
        if float(
            chunk.get("semantic_score", chunk.get("score", 0.0))
        ) >= threshold
    )

    return relevant / len(retrieved_chunks)


def answer_completeness(
    answer: str,
    expected_keywords: list[str],
) -> float:
    """Estimate completeness using expected keyword coverage."""

    if not answer or not answer.strip():
        return 0.0

    return keyword_coverage(
        answer,
        expected_keywords,
    )


def evidence_coverage(
    answer: str,
    retrieved_chunks: list[dict],
) -> float:
    """
    Estimate lexical evidence coverage.

    This is a simple overlap heuristic, not semantic faithfulness.
    """

    if not answer or not answer.strip():
        return 0.0

    if not retrieved_chunks:
        return 0.0

    evidence = normalize_text(
        " ".join(
            chunk.get("content", "")
            for chunk in retrieved_chunks
        )
    )

    words = re.findall(r"\b\w+\b", normalize_text(answer))

    # Ignore common language words.
    stop_words = {
        "the", "a", "an", "is", "are", "was", "were",
        "to", "of", "in", "on", "and", "or", "for",
        "it", "this", "that", "with", "by", "from",
        "you", "your", "can", "be", "as", "at",
    }

    meaningful_words = [
        word for word in words
        if word not in stop_words
    ]

    if not meaningful_words:
        return 1.0

    matched = sum(
        1 for word in meaningful_words
        if word in evidence
    )

    return matched / len(meaningful_words)


def faithfulness_proxy(
    answer: str,
    retrieved_chunks: list[dict],
) -> float:
    """Return lexical evidence coverage as a faithfulness proxy."""

    return evidence_coverage(
        answer,
        retrieved_chunks,
    )


def hallucination_proxy(
    answer: str,
    retrieved_chunks: list[dict],
) -> float:
    """Estimate unsupported lexical content."""

    return 1.0 - faithfulness_proxy(
        answer,
        retrieved_chunks,
    )


def evaluate_response(
    answer: str,
    citations: list[dict],
    retrieved_chunks: list[dict],
    expected_keywords: list[str],
) -> dict[str, Any]:
    """Calculate deterministic RAG evaluation metrics."""

    faithfulness = faithfulness_proxy(
        answer,
        retrieved_chunks,
    )

    metrics = {
        "keyword_coverage": keyword_coverage(
            answer,
            expected_keywords,
        ),
        "citation_validity": citation_validity(
            citations,
            retrieved_chunks,
        ),
        "retrieval_relevance": retrieval_relevance(
            retrieved_chunks,
        ),
        "answer_completeness": answer_completeness(
            answer,
            expected_keywords,
        ),
        "faithfulness_proxy": faithfulness,
        "hallucination_proxy": 1.0 - faithfulness,
    }

    # Equal weighting of the four original quality metrics.
    # New diagnostic metrics are reported separately.
    metrics["overall_score"] = round(
        sum(
            metrics[key]
            for key in [
                "keyword_coverage",
                "citation_validity",
                "retrieval_relevance",
                "answer_completeness",
            ]
        ) / 4,
        4,
    )

    return {
        key: round(value, 4)
        for key, value in metrics.items()
    }
