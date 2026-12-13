
from evaluation.metrics import (
    keyword_coverage,
    citation_validity,
    retrieval_relevance,
    answer_completeness,
    evaluate_response,
)


def test_keyword_coverage():
    score = keyword_coverage(
        "Email accounts are managed in Domain Manager Mailboxes.",
        ["Domain Manager", "Mailboxes"],
    )

    assert score == 1.0


def test_partial_keyword_coverage():
    score = keyword_coverage(
        "Email accounts are managed in Domain Manager.",
        ["Domain Manager", "Mailboxes"],
    )

    assert score == 0.5


def test_citation_validity():
    citations = [
        {"source": "https://example.com/article"}
    ]

    chunks = [
        {"source_url": "https://example.com/article"}
    ]

    assert citation_validity(citations, chunks) == 1.0


def test_invalid_citation():
    citations = [
        {"source": "https://wrong.com"}
    ]

    chunks = [
        {"source_url": "https://example.com"}
    ]

    assert citation_validity(citations, chunks) == 0.0


def test_retrieval_relevance():
    chunks = [
        {"score": 0.8},
        {"score": 0.5},
        {"score": 0.1},
    ]

    assert retrieval_relevance(chunks) == 2 / 3


def test_answer_completeness():
    score = answer_completeness(
        "Domain Manager and Mailboxes",
        ["Domain Manager", "Mailboxes"],
    )

    assert score == 1.0


def test_empty_answer():
    assert answer_completeness("", ["Mailboxes"]) == 0.0


def test_complete_evaluation():
    result = evaluate_response(
        answer="Domain Manager Mailboxes",
        citations=[
            {"source": "https://example.com/article"}
        ],
        retrieved_chunks=[
            {
                "source_url": "https://example.com/article",
                "score": 0.8,
            }
        ],
        expected_keywords=["Domain Manager", "Mailboxes"],
    )

    assert result["keyword_coverage"] == 1.0
    assert result["citation_validity"] == 1.0
    assert result["retrieval_relevance"] == 1.0
    assert result["answer_completeness"] == 1.0
    assert result["overall_score"] == 1.0
