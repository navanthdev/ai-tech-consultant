
from evaluation.retrieval_metrics import (
    precision_at_k,
    recall_at_k,
    mean_reciprocal_rank,
)


def test_precision_at_5():
    assert precision_at_k(
        [3, 1, 4],
        [3],
        k=5,
    ) == 0.2


def test_recall_at_5():
    assert recall_at_k(
        [3, 1, 4],
        [3],
        k=5,
    ) == 1.0


def test_mrr_first_position():
    assert mean_reciprocal_rank(
        [3, 1, 4],
        [3],
    ) == 1.0


def test_mrr_second_position():
    assert mean_reciprocal_rank(
        [1, 3, 4],
        [3],
    ) == 0.5


def test_no_relevant_results():
    assert mean_reciprocal_rank(
        [1, 4],
        [3],
    ) == 0.0


def test_empty_retrieval():
    assert precision_at_k([], [3], 5) == 0.0
    assert recall_at_k([], [3], 5) == 0.0
