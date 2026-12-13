
"""Run the Knowledge Brain evaluation dataset."""

import json
from pathlib import Path

from app.database.connection import SessionLocal
from app.rag.retriever import retrieve_chunks
from app.rag.generator import generate_answer

from evaluation.metrics import evaluate_response

from evaluation.retrieval_metrics import (
    precision_at_k,
    precision_at_returned,
    recall_at_k,
    mean_reciprocal_rank,
)


BASE_DIR = Path(__file__).resolve().parent

DATASET_PATH = BASE_DIR / "dataset.json"
LABELS_PATH = BASE_DIR / "relevance_labels.json"
REPORT_PATH = BASE_DIR / "evaluation_report.json"

TOP_K = 5


def run_evaluation():
    """Evaluate answer quality and retrieval quality."""

    with DATASET_PATH.open("r", encoding="utf-8") as file:
        dataset = json.load(file)

    with LABELS_PATH.open("r", encoding="utf-8") as file:
        labels_data = json.load(file)

    relevance_labels = {
        item["question_id"]: item["relevant_chunk_ids"]
        for item in labels_data
    }

    db = SessionLocal()
    results = []

    try:
        for item in dataset:

            question_id = item["id"]
            question = item["question"]

            print(f"\nEvaluating: {question}")

            # 1. Retrieve relevant chunks.
            retrieved_chunks = retrieve_chunks(
                db=db,
                question=question,
                top_k=TOP_K,
            )

            retrieved_ids = [
                chunk["chunk_id"]
                for chunk in retrieved_chunks
            ]

            # 2. Generate answer.
            if not retrieved_chunks:
                answer = ""
                citations = []
            else:
                generation = generate_answer(
                    question=question,
                    retrieved_chunks=retrieved_chunks,
                )

                answer = generation.get("answer", "")
                citations = generation.get("citations", [])

            # 3. Evaluate answer quality.
            answer_metrics = evaluate_response(
                answer=answer,
                citations=citations,
                retrieved_chunks=retrieved_chunks,
                expected_keywords=item["expected_keywords"],
            )

            # 4. Evaluate retrieval quality.
            relevant_ids = relevance_labels.get(question_id)

            if relevant_ids is not None:
                retrieval_metrics = {
                    "precision_at_5": round(
                        precision_at_k(
                            retrieved_ids,
                            relevant_ids,
                            k=TOP_K,
                        ),
                        4,
                    ),
                    "precision_at_returned": round(
                        precision_at_returned(
                            retrieved_ids,
                            relevant_ids,
                        ),
                        4,
                    ),
                    "recall_at_5": round(
                        recall_at_k(
                            retrieved_ids,
                            relevant_ids,
                            k=TOP_K,
                        ),
                        4,
                    ),
                    "mrr": round(
                        mean_reciprocal_rank(
                            retrieved_ids,
                            relevant_ids,
                        ),
                        4,
                    ),
                }
            else:
                retrieval_metrics = None

            # 5. Store individual results.
            result = {
                "id": question_id,
                "question": question,
                "answer": answer,
                "citations": citations,
                "retrieved_chunk_ids": retrieved_ids,
                "relevant_chunk_ids": relevant_ids,
                "answer_metrics": answer_metrics,
                "retrieval_metrics": retrieval_metrics,
            }

            results.append(result)

            print("Answer metrics:", answer_metrics)
            print("Retrieved IDs:", retrieved_ids)
            print("Retrieval metrics:", retrieval_metrics)

        # 6. Calculate answer metric averages.
        answer_metric_names = [
            "keyword_coverage",
            "citation_validity",
            "retrieval_relevance",
            "answer_completeness",
            "faithfulness_proxy",
            "hallucination_proxy",
            "overall_score",
        ]

        answer_summary = {
            metric: round(
                sum(
                    result["answer_metrics"][metric]
                    for result in results
                ) / len(results),
                4,
            )
            for metric in answer_metric_names
        } if results else {}

        # 7. Calculate retrieval metric averages.
        retrieval_metric_names = [
            "precision_at_5",
            "precision_at_returned",
            "recall_at_5",
            "mrr",
        ]

        evaluated_results = [
            result
            for result in results
            if result["retrieval_metrics"] is not None
        ]

        retrieval_summary = {
            metric: round(
                sum(
                    result["retrieval_metrics"][metric]
                    for result in evaluated_results
                ) / len(evaluated_results),
                4,
            )
            for metric in retrieval_metric_names
        } if evaluated_results else {}

        # 8. Generate evaluation report.
        report = {
            "total_questions": len(dataset),
            "questions_with_relevance_labels": len(
                evaluated_results
            ),
            "summary": {
                **answer_summary,
                **retrieval_summary,
            },
            "results": results,
        }

        with REPORT_PATH.open(
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False,
            )

        print("\nEvaluation completed.")
        print("\nAnswer summary:", answer_summary)
        print("\nRetrieval summary:", retrieval_summary)
        print("\nReport saved:", REPORT_PATH)

        return report

    finally:
        db.close()


if __name__ == "__main__":
    run_evaluation()
