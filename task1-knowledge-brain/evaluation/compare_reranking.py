
"""Compare semantic, hybrid and reranked retrieval."""

from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks
from app.rag.reranker import rerank_chunks

from evaluation.retrieval_metrics import (
    precision_at_k,
    precision_at_returned,
    recall_at_k,
    mean_reciprocal_rank,
)

QUESTIONS = [
    {
        "id": 1,
        "question": "Where are email accounts managed?",
        "relevant_chunk_ids": [29],
    },
    {
        "id": 2,
        "question": "How do I access the Mailboxes tab?",
        "relevant_chunk_ids": [29, 31],
    },
    {
        "id": 3,
        "question": "Can I create a mailbox without a custom domain?",
        "relevant_chunk_ids": [29, 32],
    },
]


def calculate_metrics(results, relevant_ids):
    ids = [item["chunk_id"] for item in results]

    return {
        "precision_at_5": precision_at_k(ids, relevant_ids, 5),
        "precision_at_returned": precision_at_returned(ids, relevant_ids),
        "recall_at_5": recall_at_k(ids, relevant_ids, 5),
        "mrr": mean_reciprocal_rank(ids, relevant_ids),
    }


def evaluate(db, method):
    collected = []

    for item in QUESTIONS:
        question = item["question"]
        relevant = item["relevant_chunk_ids"]

        if method == "semantic":
            results = retrieve_chunks(
                db, question, top_k=5, use_hybrid=False
            )

        elif method == "hybrid":
            results = retrieve_chunks(
                db, question, top_k=5, use_hybrid=True
            )

        else:
            candidates = retrieve_chunks(
                db, question, top_k=10, use_hybrid=True
            )

            results = rerank_chunks(
                question, candidates, top_k=5
            )

        metrics = calculate_metrics(results, relevant)
        collected.append(metrics)

        print(f"\nQuestion: {question}")
        print("Retrieved IDs:", [
            item["chunk_id"] for item in results
        ])
        print("Metrics:", metrics)

    return {
        key: round(
            sum(item[key] for item in collected) / len(collected),
            4,
        )
        for key in collected[0]
    }


def main():
    db = SessionLocal()

    try:
        summaries = {}

        for method in ["semantic", "hybrid", "reranked"]:
            print(f"\n========== {method.upper()} ==========")
            summaries[method] = evaluate(db, method)

        print("\n========== FINAL COMPARISON ==========")

        for method, metrics in summaries.items():
            print(method.upper(), metrics)

    finally:
        db.close()


if __name__ == "__main__":
    main()
