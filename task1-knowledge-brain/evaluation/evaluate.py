"""End-to-end Knowledge Brain evaluation."""

import json
import time
from pathlib import Path

import httpx

from evaluation.metrics import keyword_coverage


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "dataset.json"
REPORT_PATH = BASE_DIR / "evaluation_report.json"

API_URL = "http://127.0.0.1:8081/query"
TOP_K = 5


def save_report(dataset, results):

    successful = [
        r for r in results
        if r["status"] == "completed"
    ]

    answerable = [
        r for r in successful
        if not r["expected_escalation"]
    ]

    escalation_cases = [
        r for r in successful
        if r["expected_escalation"]
    ]

    def average(rows, key):
        if not rows:
            return None
        return round(
            sum(r[key] for r in rows) / len(rows),
            4,
        )

    report = {
        "total_questions": len(dataset),
        "attempted": len(results),
        "completed": len(successful),
        "failed": len(results) - len(successful),
        "summary": {
            "keyword_coverage": average(
                answerable, "keyword_coverage"
            ),
            "citation_presence": average(
                answerable, "citation_presence"
            ),
            "escalation_accuracy": average(
                successful, "escalation_correct"
            ),
            "unsupported_question_escalation": average(
                escalation_cases, "escalation_correct"
            ),
            "average_latency_seconds": average(
                successful, "latency_seconds"
            ),
            "heuristic_pass_rate": average(
                successful, "passed"
            ),
            "actual_cost": None,
        },
        "results": results,
    }

    REPORT_PATH.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return report


def run_evaluation():

    dataset = json.loads(
        DATASET_PATH.read_text(encoding="utf-8")
    )

    results = []

    with httpx.Client(timeout=180) as client:

        for item in dataset:

            print(
                f"\n[{item['id']}/{len(dataset)}] "
                f"{item['question']}",
                flush=True,
            )

            started = time.perf_counter()

            try:
                response = client.post(
                    API_URL,
                    json={
                        "question": item["question"],
                        "top_k": TOP_K,
                    },
                )

                response.raise_for_status()

                data = response.json()

                latency = round(
                    time.perf_counter() - started, 3
                )

                answer = data.get("answer", "")
                citations = data.get("citations", [])
                escalate = data.get("escalate", False)

                expected_escalation = item.get(
                    "expected_escalation", False
                )

                coverage = keyword_coverage(
                    answer,
                    item["expected_keywords"],
                )

                citation_presence = int(
                    bool(citations)
                    and all(
                        c.get("source") and c.get("excerpt")
                        for c in citations
                    )
                )

                escalation_correct = int(
                    escalate == expected_escalation
                )

                if expected_escalation:
                    passed = bool(
                        escalate and not citations
                    )
                else:
                    passed = bool(
                        not escalate
                        and citation_presence
                        and coverage >= 0.8
                    )

                result = {
                    "id": item["id"],
                    "question": item["question"],
                    "expected_answer": item["expected_answer"],
                    "answer": answer,
                    "citations": citations,
                    "confidence": data.get("confidence"),
                    "expected_escalation": expected_escalation,
                    "actual_escalation": escalate,
                    "escalation_correct": escalation_correct,
                    "keyword_coverage": round(coverage, 4),
                    "citation_presence": citation_presence,
                    "latency_seconds": latency,
                    "passed": passed,
                    "status": "completed",
                }

                print(
                    f"{'PASS' if passed else 'FAIL'} "
                    f"| Latency: {latency}s "
                    f"| Escalate: {escalate}",
                    flush=True,
                )

            except Exception as exc:

                result = {
                    "id": item["id"],
                    "question": item["question"],
                    "status": "error",
                    "error": str(exc),
                    "latency_seconds": round(
                        time.perf_counter() - started, 3
                    ),
                }

                print("ERROR:", exc, flush=True)

            results.append(result)

            save_report(dataset, results)

            # Respect Voyage AI's current 3 RPM limit.
            if len(results) < len(dataset):
                time.sleep(22)

    report = save_report(dataset, results)

    print("\n========== EVALUATION SUMMARY ==========")

    print(json.dumps(report["summary"], indent=4))

    print("Completed:", report["completed"])
    print("Failed requests:", report["failed"])
    print("Report saved:", REPORT_PATH)


if __name__ == "__main__":
    run_evaluation()