
"""Compare Claude models using identical retrieved evidence."""

import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(".env")

from app.database.connection import get_db
from app.rag.retriever import retrieve_chunks
from app.rag.generator import (
    generate_answer_with_metrics,
    GENERATOR_PROMPT_VERSION,
)
from app.api.routes.query import CONFIDENCE_THRESHOLD
from evaluation.metrics import keyword_coverage


BASE_DIR = Path(__file__).resolve().parent

DATASET_PATH = BASE_DIR / "dataset.json"
REPORT_PATH = BASE_DIR / "model_comparison_report.json"
EVIDENCE_PATH = BASE_DIR / "model_comparison_evidence.json"


def positive_number(name):
    value = float(os.environ[name])

    if not 0 < value < float("inf"):
        raise ValueError(f"Invalid configuration: {name}")

    return value


MODELS = [
    {
        "name": os.environ["EVAL_MODEL_A"],
        "input_price": positive_number(
            "EVAL_MODEL_A_INPUT_PRICE"
        ),
        "output_price": positive_number(
            "EVAL_MODEL_A_OUTPUT_PRICE"
        ),
    },
    {
        "name": os.environ["EVAL_MODEL_B"],
        "input_price": positive_number(
            "EVAL_MODEL_B_INPUT_PRICE"
        ),
        "output_price": positive_number(
            "EVAL_MODEL_B_OUTPUT_PRICE"
        ),
    },
]

BUDGET = positive_number("EVAL_BUDGET_INR")

CASE_LIMIT = int(
    positive_number("EVAL_CASE_LIMIT")
)

RETRIEVAL_DELAY = max(
    22,
    positive_number("EVAL_RETRIEVAL_DELAY_SECONDS"),
)

TOP_K = 5

RESUME = os.getenv("EVAL_RESUME", "false").lower() == "true"

RESULTS = []
EVIDENCE = {}

TOTAL_COST = 0.0
UNKNOWN_COST_RESERVE = 0.0
STOPPED_REASON = None

DATASET_HASH = ""
SELECTED_IDS = []


def save_json(path, data):
    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary.replace(path)


def average(rows, key):
    values = [
        row[key]
        for row in rows
        if row.get(key) is not None
    ]

    if not values:
        return None

    return round(sum(values) / len(values), 4)


def percentage(numerator, denominator):
    if not denominator:
        return None

    return round(numerator / denominator * 100, 2)


def configuration():
    return {
        "dataset_hash": DATASET_HASH,
        "selected_ids": SELECTED_IDS,
        "prompt_version": GENERATOR_PROMPT_VERSION,
        "models": MODELS,
        "top_k": TOP_K,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
    }


def save_report():
    summary = []

    for model in MODELS:
        rows = [
            row for row in RESULTS
            if row["model"] == model["name"]
        ]

        called = [
            row for row in rows
            if row.get("model_called")
        ]

        completed = [
            row for row in rows
            if row["status"] == "completed"
        ]

        answerable = [
            row for row in completed
            if not row["expected_escalation"]
        ]

        unsupported = [
            row for row in rows
            if row["expected_escalation"]
        ]

        valid_generations = [
            row for row in called
            if row.get("generation_status") in (
                "completed",
                "no_citations",
            )
        ]

        latencies = sorted(
            row["generation_latency_ms"]
            for row in called
            if row.get("generation_latency_ms") is not None
        )

        p95 = (
            latencies[
                max(
                    0,
                    __import__("math").ceil(
                        len(latencies) * 0.95
                    ) - 1,
                )
            ]
            if latencies
            else None
        )

        cost = sum(
            row.get("estimated_cost_inr", 0)
            for row in rows
        )

        summary.append({
            "model": model["name"],
            "planned_questions": len(SELECTED_IDS),
            "attempted_questions": len(rows),
            "completed_questions": len(completed),
            "failed_questions": len(rows) - len(completed),

            "model_calls": len(called),

            "retrieval_only_escalations": sum(
                row.get("generation_status") == "skipped"
                for row in rows
            ),

            "valid_generations": len(valid_generations),

            "generation_reliability_percent": percentage(
                len(valid_generations),
                len(called),
            ),

            "heuristic_pass_percent": percentage(
                sum(bool(row.get("passed")) for row in rows),
                len(rows),
            ),

            "keyword_coverage": average(
                answerable, "keyword_coverage"
            ),

            "citation_presence": average(
                answerable, "citation_presence"
            ),

            "escalation_accuracy_percent": percentage(
                sum(
                    bool(row.get("escalation_correct"))
                    for row in rows
                ),
                len(rows),
            ),

            "unsupported_escalation_percent": percentage(
                sum(
                    bool(row.get("escalation_correct"))
                    for row in unsupported
                ),
                len(unsupported),
            ),

            "average_generation_latency_ms": average(
                called, "generation_latency_ms"
            ),

            "p95_generation_latency_ms": p95,

            "average_retrieval_latency_ms": average(
                completed, "retrieval_latency_ms"
            ),

            "input_tokens": sum(
                row.get("input_tokens", 0)
                for row in rows
            ),

            "output_tokens": sum(
                row.get("output_tokens", 0)
                for row in rows
            ),

            "estimated_cost_inr": round(cost, 6),

            "average_cost_per_model_call": (
                round(cost / len(called), 6)
                if called else None
            ),

            "unknown_cost_failures": sum(
                bool(row.get("unknown_cost"))
                for row in rows
            ),
        })

    report = {
        "configuration": configuration(),
        "budget_inr": BUDGET,
        "estimated_total_cost_inr": round(TOTAL_COST, 6),
        "unknown_cost_reserve_inr": round(
            UNKNOWN_COST_RESERVE, 6
        ),
        "stopped_reason": STOPPED_REASON,

        "complete": (
            len(RESULTS)
            == len(SELECTED_IDS) * len(MODELS)
        ),

        "limitations": [
            "Keyword coverage is a heuristic, not factual accuracy.",
            "Citation validation does not prove factual entailment.",
            "Both models receive identical retrieved evidence.",
            "Retrieval-only escalations are not model generations.",
            "Claude costs exclude embedding and infrastructure costs.",
            "Failed requests and SDK retries may incur extra charges.",
            "Budget protection is estimated, not a hard billing cap.",
            "Evaluation bypasses API escalation database writes.",
            "Existing dataset is not an independent held-out benchmark.",
        ],

        "summary": summary,
        "results": RESULTS,
    }

    save_json(REPORT_PATH, report)

    return summary


def retrieve_evidence(question):
    db_generator = get_db()
    db = next(db_generator)

    started = time.perf_counter()

    try:
        chunks = retrieve_chunks(
            db=db,
            question=question,
            top_k=TOP_K,
            use_hybrid=True,
            use_reranker=True,
            candidate_k=max(TOP_K * 4, 20),
        )

        confidence = 0.0

        if chunks:
            confidence = float(
                chunks[0].get(
                    "semantic_score",
                    chunks[0].get("score", 0.0),
                )
            )

            confidence = max(
                0.0, min(1.0, confidence)
            )

        # Keep only the fields required for generation.
        serializable_chunks = [
            {
                "content": str(chunk["content"]),
                "source_url": str(chunk["source_url"]),
                "title": str(chunk["title"]),
                "chunk_id": (
                    int(chunk["chunk_id"])
                    if chunk.get("chunk_id") is not None
                    else None
                ),
                "chunk_type": str(
                    chunk.get("chunk_type", "article_text")
                ),
            }
            for chunk in chunks
        ]

        return {
            "chunks": serializable_chunks,
            "confidence": confidence,
            "retrieval_latency_ms": round(
                (time.perf_counter() - started) * 1000,
                2,
            ),
        }

    finally:
        db_generator.close()


def get_evidence(item):
    key = str(item["id"])

    if key in EVIDENCE:
        return EVIDENCE[key]

    # Respect the Voyage API rate limit.
    if EVIDENCE:
        time.sleep(RETRIEVAL_DELAY)

    evidence = retrieve_evidence(item["question"])

    EVIDENCE[key] = evidence

    save_json(
        EVIDENCE_PATH,
        {
            "configuration": configuration(),
            "evidence": EVIDENCE,
        },
    )

    return evidence


def estimated_request_cost(model, item, evidence):
    # Conservative estimate for context, prompt and output.
    context_bytes = sum(
        len(
            json.dumps(
                chunk,
                ensure_ascii=False,
            ).encode("utf-8")
        )
        for chunk in evidence["chunks"]
    )

    question_bytes = len(
        item["question"].encode("utf-8")
    )

    estimated_input = (
        context_bytes + question_bytes + 2000
    )

    estimated_output = 2000

    return (
        estimated_input * model["input_price"]
        + estimated_output * model["output_price"]
    ) / 1_000_000


def evaluate_case(item, model, evidence):
    global TOTAL_COST

    expected_escalation = bool(
        item.get("expected_escalation", False)
    )

    confidence = evidence["confidence"]

    result = {
        "id": item["id"],
        "question": item["question"],
        "model": model["name"],
        "expected_answer": item["expected_answer"],
        "expected_escalation": expected_escalation,
        "confidence": confidence,
        "retrieval_latency_ms": evidence[
            "retrieval_latency_ms"
        ],
        "model_called": False,
        "estimated_cost_inr": 0.0,
    }

    if (
        not evidence["chunks"]
        or confidence < CONFIDENCE_THRESHOLD
    ):
        answer = "Human review is required."
        citations = []
        generation_status = "skipped"

    else:
        result["model_called"] = True

        generation = generate_answer_with_metrics(
            question=item["question"],
            retrieved_chunks=evidence["chunks"],
            selected_model=model["name"],
        )

        answer = generation["answer"].strip()

        citations = [
            citation
            for citation in generation["citations"]
            if citation.get("source")
            and citation.get("excerpt")
        ]

        generation_status = generation[
            "generation_status"
        ]

        metrics = generation["metrics"]

        if metrics:
            cost = (
                metrics["input_tokens"]
                * model["input_price"]
                + metrics["output_tokens"]
                * model["output_price"]
            ) / 1_000_000

            TOTAL_COST += cost

            result.update({
                "returned_model": metrics["returned_model"],
                "input_tokens": metrics["input_tokens"],
                "output_tokens": metrics["output_tokens"],
                "generation_latency_ms": metrics["latency_ms"],
                "stop_reason": metrics["stop_reason"],
                "estimated_cost_inr": round(cost, 6),
            })

    escalate = not answer or not citations

    coverage = keyword_coverage(
        answer,
        item["expected_keywords"],
    )

    citation_presence = int(bool(citations))

    escalation_correct = (
        escalate == expected_escalation
    )

    generation_failed = generation_status in (
        "invalid_citations",
        "incomplete_response",
        "empty_response",
    )

    if expected_escalation:
        passed = escalate and not citations
    else:
        passed = (
            not escalate
            and citation_presence
            and coverage >= 0.8
        )

    result.update({
        "answer": answer,
        "citations": citations,
        "generation_status": generation_status,
        "actual_escalation": escalate,
        "escalation_correct": escalation_correct,
        "keyword_coverage": round(coverage, 4),
        "citation_presence": citation_presence,
        "passed": bool(passed and not generation_failed),
        "status": (
            "error" if generation_failed else "completed"
        ),
    })

    return result


def load_checkpoint():
    global TOTAL_COST, UNKNOWN_COST_RESERVE

    if not RESUME:
        if REPORT_PATH.exists() or EVIDENCE_PATH.exists():
            raise RuntimeError(
                "Existing evaluation files found. "
                "Enable EVAL_RESUME or back them up."
            )

        return

    if EVIDENCE_PATH.exists():
        saved = json.loads(
            EVIDENCE_PATH.read_text(encoding="utf-8")
        )

        if saved["configuration"] != configuration():
            raise ValueError(
                "Evidence checkpoint configuration changed."
            )

        EVIDENCE.update(saved["evidence"])

    if REPORT_PATH.exists():
        saved = json.loads(
            REPORT_PATH.read_text(encoding="utf-8")
        )

        if saved["configuration"] != configuration():
            raise ValueError(
                "Report checkpoint configuration changed."
            )

        RESULTS.extend(saved["results"])

        keys = [
            (str(row["id"]), row["model"])
            for row in RESULTS
        ]

        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate checkpoint results")

        TOTAL_COST = sum(
            row.get("estimated_cost_inr", 0)
            for row in RESULTS
        )

        UNKNOWN_COST_RESERVE = sum(
            row.get("unknown_cost_reserve_inr", 0)
            for row in RESULTS
        )

    print(
        f"Resumed {len(RESULTS)} attempts "
        f"and {len(EVIDENCE)} evidence sets."
    )


def main():
    global DATASET_HASH
    global SELECTED_IDS
    global STOPPED_REASON
    global UNKNOWN_COST_RESERVE

    if MODELS[0]["name"] == MODELS[1]["name"]:
        raise ValueError("Select two different models")

    raw_dataset = DATASET_PATH.read_bytes()

    DATASET_HASH = hashlib.sha256(
        raw_dataset
    ).hexdigest()

    dataset = json.loads(raw_dataset)[:CASE_LIMIT]

    if not dataset:
        raise ValueError("Empty evaluation dataset")

    SELECTED_IDS = [
        str(item["id"]) for item in dataset
    ]

    if len(SELECTED_IDS) != len(set(SELECTED_IDS)):
        raise ValueError("Duplicate question IDs")

    load_checkpoint()

    attempted = {
        (str(row["id"]), row["model"])
        for row in RESULTS
    }

    print(f"Questions: {len(dataset)}")
    print(f"Models: {len(MODELS)}")
    print(f"Estimated budget: INR {BUDGET}")

    for item in dataset:

        pending_models = [
            model for model in MODELS
            if (
                str(item["id"]),
                model["name"],
            ) not in attempted
        ]

        if not pending_models:
            continue

        try:
            evidence = get_evidence(item)

        except Exception as exc:
            STOPPED_REASON = (
                f"Retrieval failure: {type(exc).__name__}"
            )
            break

        for model in pending_models:

            will_call = bool(
                evidence["chunks"]
                and evidence["confidence"]
                >= CONFIDENCE_THRESHOLD
            )

            reserve = (
                estimated_request_cost(
                    model, item, evidence
                )
                if will_call else 0.0
            )

            if (
                TOTAL_COST
                + UNKNOWN_COST_RESERVE
                + reserve
                > BUDGET
            ):
                STOPPED_REASON = (
                    "Estimated budget limit reached"
                )
                break

            try:
                result = evaluate_case(
                    item, model, evidence
                )

            except Exception as exc:
                http_status = getattr(
                    exc, "status_code", None
                )

                UNKNOWN_COST_RESERVE += reserve

                result = {
                    "id": item["id"],
                    "question": item["question"],
                    "model": model["name"],
                    "expected_escalation": bool(
                        item.get(
                            "expected_escalation",
                            False,
                        )
                    ),
                    "model_called": will_call,
                    "status": "error",
                    "generation_status": "error",
                    "error": type(exc).__name__,
                    "http_status": http_status,
                    "passed": False,
                    "escalation_correct": False,
                    "unknown_cost": will_call,
                    "unknown_cost_reserve_inr": reserve,
                    "estimated_cost_inr": 0.0,
                }

                if http_status in (
                    401, 402, 403, 404, 429
                ):
                    STOPPED_REASON = (
                        f"Critical API error: {http_status}"
                    )

            RESULTS.append(result)

            attempted.add(
                (str(item["id"]), model["name"])
            )

            save_report()

            outcome = (
                "PASS" if result["passed"] else "FAIL"
            )

            print(
                f"{item['id']} | {model['name']} | "
                f"{outcome} | "
                f"{result.get('generation_status')} | "
                f"Total INR {TOTAL_COST:.4f}",
                flush=True,
            )

            if STOPPED_REASON:
                break

            time.sleep(0.5)

        if STOPPED_REASON:
            break

    summary = save_report()

    print("\n========== MODEL COMPARISON SUMMARY ==========")

    print(json.dumps(summary, indent=2))

    print(
        f"Estimated total cost: INR {TOTAL_COST:.4f}"
    )

    print(
        f"Unknown-cost reserve: INR "
        f"{UNKNOWN_COST_RESERVE:.4f}"
    )

    print(
        f"Total attempted: {len(RESULTS)}/"
        f"{len(dataset) * len(MODELS)}"
    )

    print("Report:", REPORT_PATH)

    if STOPPED_REASON:
        print("Stopped:", STOPPED_REASON)
        raise SystemExit(1)

    print("Evaluation completed.")


if __name__ == "__main__":
    main()
