
"""Information retrieval evaluation metrics."""


def precision_at_k(retrieved_ids, relevant_ids, k=5):
    if k <= 0:
        raise ValueError("k must be greater than zero")

    retrieved = retrieved_ids[:k]

    if not retrieved:
        return 0.0

    relevant = set(relevant_ids)

    return sum(
        1 for item in retrieved if item in relevant
    ) / k


def recall_at_k(retrieved_ids, relevant_ids, k=5):
    if k <= 0:
        raise ValueError("k must be greater than zero")

    relevant = set(relevant_ids)

    if not relevant:
        return 0.0

    retrieved = set(retrieved_ids[:k])

    return len(retrieved & relevant) / len(relevant)


def mean_reciprocal_rank(retrieved_ids, relevant_ids):
    relevant = set(relevant_ids)

    for rank, chunk_id in enumerate(retrieved_ids, start=1):
        if chunk_id in relevant:
            return 1.0 / rank

    return 0.0


def precision_at_returned(
    retrieved_ids,
    relevant_ids,
):
    """Calculate precision using the actual result count."""

    if not retrieved_ids:
        return 0.0

    relevant = set(relevant_ids)

    return sum(
        1 for item in retrieved_ids
        if item in relevant
    ) / len(retrieved_ids)

