
"""Deterministic evaluation metrics for Knowledge Brain RAG."""

import re
from typing import Any


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def keyword_coverage(answer: str, expected_keywords: list[str]) -> float:
    if not expected_keywords:
        return 1.0

    normalized = normalize_text(answer)

    matched = sum(
        normalize_text(keyword) in normalized
        for keyword in expected_keywords
    )

    return matched / len(expected_keywords)


def citation_validity(citations: list[dict], retrieved_chunks: list[dict]) -> float:
    if not citations:
        return 0.0

    valid_sources = {
        chunk.get("source_url")
        for chunk in retrieved_chunks
        if chunk.get("source_url")
    }

    valid = sum(
        citation.get("source") in valid_sources
        for citation in citations
    )

    return valid / len(citations)


def retrieval_relevance(
    retrieved_chunks: list[dict],
    threshold: float = 0.30,
) -> float:
    if not retrieved_chunks:
        return 0.0

    relevant = sum(
        float(chunk.get("score", 0.0)) >= threshold
        for chunk in retrieved_chunks
    )

    return relevant / len(retrieved_chunks)


def answer_completeness(answer: str, expected_keywords: list[str]) -> float:
    if not answer or not answer.strip():
        return 0.0

    return keyword_coverage(answer, expected_keywords)


def evidence_coverage(answer: str, retrieved_chunks: list[dict]) -> float:
    """Measure lexical overlap with retrieved evidence."""

    if not answer or not answer.strip() or not retrieved_chunks:
        return 0.0

    evidence = normalize_text(
        " ".join(
            chunk.get("content", "")
            for chunk in retrieved_chunks
        )
    )

    stop_words = {
        "the", "a", "an", "is", "are", "was", "were",
        "to", "of", "in", "on", "and", "or", "for",
        "it", "this", "that", "with", "by", "from",
        "you", "your", "can", "be", "as", "at",
    }

    words = [
        word
        for word in re.findall(
            r"\b\w+\b",
            normalize_text(answer),
        )
        if word not in stop_words
    ]

    if not words:
        return 1.0

    matched = sum(word in evidence for word in words)

    return matched / len(words)


def faithfulness_proxy(answer: str, retrieved_chunks: list[dict]) -> float:
    """Lexical evidence overlap; not semantic entailment."""

    return evidence_coverage(answer, retrieved_chunks)


def hallucination_proxy(answer: str, retrieved_chunks: list[dict]) -> float:
    """Estimate unsupported lexical content."""

    return 1.0 - faithfulness_proxy(answer, retrieved_chunks)


def evaluate_response(
    answer: str,
    citations: list[dict],
    retrieved_chunks: list[dict],
    expected_keywords: list[str],
) -> dict[str, Any]:

    faithfulness = faithfulness_proxy(
        answer,
        retrieved_chunks,
    )

    metrics = {
        "keyword_coverage": keyword_coverage(answer, expected_keywords),
        "citation_validity": citation_validity(citations, retrieved_chunks),
        "retrieval_relevance": retrieval_relevance(retrieved_chunks),
        "answer_completeness": answer_completeness(answer, expected_keywords),
        "faithfulness_proxy": faithfulness,
        "hallucination_proxy": 1.0 - faithfulness,
    }

    # Preserve the original overall-score calculation.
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
