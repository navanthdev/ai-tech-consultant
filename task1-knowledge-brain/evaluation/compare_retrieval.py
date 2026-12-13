
"""Compare semantic and hybrid retrieval."""

from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks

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


def evaluate_method(db, use_hybrid):
    all_metrics = []

    for item in QUESTIONS:
        chunks = retrieve_chunks(
            db,
            item["question"],
            top_k=5,
            use_hybrid=use_hybrid,
        )

        retrieved_ids = [
            chunk["chunk_id"] for chunk in chunks
        ]

        relevant_ids = item["relevant_chunk_ids"]

        metrics = {
            "precision_at_5": precision_at_k(
                retrieved_ids, relevant_ids, 5
            ),
            "precision_at_returned": precision_at_returned(
                retrieved_ids, relevant_ids
            ),
            "recall_at_5": recall_at_k(
                retrieved_ids, relevant_ids, 5
            ),
            "mrr": mean_reciprocal_rank(
                retrieved_ids, relevant_ids
            ),
        }

        all_metrics.append(metrics)

        print(f"\nQuestion: {item['question']}")
        print("Retrieved IDs:", retrieved_ids)
        print("Metrics:", metrics)

    return {
        key: round(
            sum(item[key] for item in all_metrics)
            / len(all_metrics),
            4,
        )
        for key in all_metrics[0]
    }


def main():
    db = SessionLocal()

    try:
        print("\n========== SEMANTIC RETRIEVAL ==========")
        semantic = evaluate_method(db, False)

        print("\n========== HYBRID RETRIEVAL ==========")
        hybrid = evaluate_method(db, True)

        print("\n========== FINAL COMPARISON ==========")
        print("Semantic:", semantic)
        print("Hybrid:", hybrid)

    finally:
        db.close()


if __name__ == "__main__":
    main()
