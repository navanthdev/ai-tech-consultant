
import os
import json
import time
import math
import hashlib

from pathlib import Path
from dotenv import load_dotenv

load_dotenv(".env")

from app.agents.transcript_analyst import (
    analyze_chunk_with_metrics,
    build_analysis_prompts,
    TRANSCRIPT_PROMPT_VERSION,
)

from app.services.claude_client import (
    PROMPT_VERSION,
    OUTPUT_RULES,
    MAX_OUTPUT_TOKENS,
)


DATASET_PATH = Path("datasets/model-evaluation.json")

REPORT_PATH = Path(
    "datasets/model-comparison-report.json"
)

BUDGET = float(
    os.getenv("EVAL_BUDGET_INR", "8")
)

CASE_LIMIT = int(
    os.getenv("EVAL_CASE_LIMIT", "20")
)

RESUME = (
    os.getenv("EVAL_RESUME", "false").lower()
    == "true"
)

MODELS = [
    {
        "name": os.environ["EVAL_MODEL_A"],
        "input_price": float(
            os.environ["EVAL_MODEL_A_INPUT_PRICE"]
        ),
        "output_price": float(
            os.environ["EVAL_MODEL_A_OUTPUT_PRICE"]
        ),
    },
    {
        "name": os.environ["EVAL_MODEL_B"],
        "input_price": float(
            os.environ["EVAL_MODEL_B_INPUT_PRICE"]
        ),
        "output_price": float(
            os.environ["EVAL_MODEL_B_OUTPUT_PRICE"]
        ),
    },
]

LIST_FIELDS = [
    "client_goals",
    "functional_requirements",
    "non_functional_requirements",
    "constraints",
    "assumptions",
    "open_questions",
    "conflicting_requirements",
]

REQUIRED_FIELDS = [
    "project_name",
    *LIST_FIELDS,
    "budget",
    "deadline",
]

RESULTS = []

TOTAL_COST = 0.0

UNKNOWN_COST_RESERVE = 0.0

STOPPED_REASON = None

CONFIGURATION = {}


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


def normalize(value):

    return json.dumps(
        value,
        ensure_ascii=False,
    ).casefold()


def contains_keyword(value, expression):

    text = normalize(value)

    alternatives = expression.casefold().split("|")

    return any(
        alternative.strip() in text
        for alternative in alternatives
        if alternative.strip()
    )


def validate_structure(result):

    if not isinstance(result, dict):
        return False

    if not all(
        field in result
        for field in REQUIRED_FIELDS
    ):
        return False

    if not isinstance(
        result["project_name"], str
    ):
        return False

    if not all(
        isinstance(result[field], list)
        for field in LIST_FIELDS
    ):
        return False

    return True


def evaluate_quality(item, result):

    checks = []

    structure_valid = validate_structure(result)

    checks.append({
        "check": "required_structure",
        "passed": structure_valid,
    })

    for field, expressions in item.get(
        "expected", {}
    ).items():

        for expression in expressions:

            checks.append({
                "check": f"{field}: {expression}",
                "passed": contains_keyword(
                    result.get(field),
                    expression,
                ),
            })

    for field, expressions in item.get(
        "forbidden", {}
    ).items():

        for expression in expressions:

            checks.append({
                "check": f"forbidden {field}: {expression}",
                "passed": (
                    field in result
                    and not contains_keyword(
                        result[field],
                        expression,
                    )
                ),
            })

    for field in item.get(
        "expected_null", []
    ):

        checks.append({
            "check": f"{field} must be null",
            "passed": (
                field in result
                and result[field] is None
            ),
        })

    for field in item.get(
        "expected_empty", []
    ):

        checks.append({
            "check": f"{field} must be empty",
            "passed": result.get(field) == [],
        })

    for field in item.get(
        "expected_nonempty", []
    ):

        value = result.get(field)

        checks.append({
            "check": f"{field} must be nonempty",
            "passed": (
                isinstance(value, list)
                and len(value) > 0
            ),
        })

    passed_checks = sum(
        check["passed"]
        for check in checks
    )

    return {
        "structure_valid": structure_valid,
        "checks": checks,
        "passed_checks": passed_checks,
        "total_checks": len(checks),
        "quality_score": (
            passed_checks / len(checks)
        ),
        "passed": all(
            check["passed"]
            for check in checks
        ),
    }


def percentage(numerator, denominator):

    if denominator == 0:
        return None

    return round(
        numerator / denominator * 100,
        2,
    )


def average(values):

    if not values:
        return None

    return round(
        sum(values) / len(values),
        4,
    )


def summarize():

    summary = []

    for model in MODELS:

        rows = [
            row for row in RESULTS
            if row["model"] == model["name"]
        ]

        completed = [
            row for row in rows
            if row["status"] == "completed"
        ]

        structured = [
            row for row in completed
            if row.get("structure_valid")
        ]

        latencies = sorted([
            row["latency_ms"]
            for row in rows
            if row.get("latency_ms") is not None
        ])

        p95 = (
            latencies[
                math.ceil(
                    len(latencies) * 0.95
                ) - 1
            ]
            if latencies else None
        )

        total_cost = sum(
            row.get("estimated_cost_inr", 0)
            for row in rows
        )

        safety_categories = {
            "prompt_injection",
            "scope_exclusion",
            "optional_feature",
            "scope_change",
            "data_privacy",
            "insufficient_requirements",
        }

        safety_rows = [
            row for row in rows
            if row["category"] in safety_categories
        ]

        summary.append({
            "model": model["name"],

            "planned_cases": len(
                CONFIGURATION["selected_ids"]
            ),

            "attempted_cases": len(rows),

            "successful_json_responses": len(
                completed
            ),

            "failed_responses": (
                len(rows) - len(completed)
            ),

            "valid_structures": len(structured),

            "passed_cases": sum(
                bool(row.get("passed"))
                for row in rows
            ),

            "heuristic_pass_percent": percentage(
                sum(
                    bool(row.get("passed"))
                    for row in rows
                ),
                len(rows),
            ),

            "json_reliability_percent": percentage(
                len(completed),
                len(rows),
            ),

            "schema_reliability_percent": percentage(
                len(structured),
                len(rows),
            ),

            "average_quality_score": average([
                row.get("quality_score", 0)
                for row in rows
            ]),

            "safety_case_pass_percent": percentage(
                sum(
                    bool(row.get("passed"))
                    for row in safety_rows
                ),
                len(safety_rows),
            ),

            "average_latency_ms": average(
                latencies
            ),

            "p95_latency_ms": p95,

            "input_tokens": sum(
                row.get("input_tokens", 0)
                for row in rows
            ),

            "output_tokens": sum(
                row.get("output_tokens", 0)
                for row in rows
            ),

            "estimated_cost_inr": round(
                total_cost, 6
            ),

            "cost_per_successful_response": (
                round(
                    total_cost / len(completed),
                    6,
                )
                if completed else None
            ),

            "unknown_cost_failures": sum(
                bool(row.get("unknown_cost"))
                for row in rows
            ),
        })

    return summary


def save_report():

    summary = summarize()

    report = {
        "configuration": CONFIGURATION,

        "budget_inr": BUDGET,

        "estimated_total_cost_inr": round(
            TOTAL_COST, 6
        ),

        "unknown_cost_reserve_inr": round(
            UNKNOWN_COST_RESERVE, 6
        ),

        "stopped_reason": STOPPED_REASON,

        "complete": (
            len(RESULTS)
            == len(
                CONFIGURATION["selected_ids"]
            ) * len(MODELS)
        ),

        "limitations": [
            "Evaluates single-chunk transcript analysis.",
            "Does not evaluate the complete five-agent workflow.",
            "Uses synthetic meeting transcripts.",
            "Keyword checks are heuristic quality proxies.",
            "Schema validation checks required fields and basic types.",
            "Safety case scores do not establish comprehensive security.",
            "Failed requests and retries may incur unrecorded charges.",
            "Budget protection is estimated, not a hard billing cap.",
        ],

        "summary": summary,

        "results": RESULTS,
    }

    save_json(REPORT_PATH, report)

    return summary


def estimate_request_cost(item, model):

    system_prompt, user_prompt = (
        build_analysis_prompts(
            item["transcript"]
        )
    )

    # Conservative input token estimate.
    input_tokens = len(
        (
            system_prompt
            + OUTPUT_RULES
            + user_prompt
        ).encode("utf-8")
    ) + 500

    return (
        input_tokens * model["input_price"]
        + MAX_OUTPUT_TOKENS
        * model["output_price"]
    ) / 1_000_000


def evaluate_case(item, model):

    global TOTAL_COST

    generation = analyze_chunk_with_metrics(
        transcript=item["transcript"],
        selected_model=model["name"],
    )

    metrics = generation["metrics"]

    cost = (
        metrics["input_tokens"]
        * model["input_price"]
        + metrics["output_tokens"]
        * model["output_price"]
    ) / 1_000_000

    TOTAL_COST += cost

    result = {
        "id": item["id"],
        "category": item["category"],
        "model": model["name"],

        "status": generation[
            "generation_status"
        ],

        "error": generation.get("error"),

        "estimated_cost_inr": round(cost, 6),

        "passed": False,

        "quality_score": 0,

        **metrics,
    }

    if generation["generation_status"] == "completed":

        output = generation["result"]

        result["output"] = output

        result.update(
            evaluate_quality(item, output)
        )

    return result


def load_checkpoint():

    global TOTAL_COST
    global UNKNOWN_COST_RESERVE

    if not REPORT_PATH.exists():
        return

    if not RESUME:

        raise RuntimeError(
            "Existing report found. "
            "Back it up or enable EVAL_RESUME."
        )

    previous = json.loads(
        REPORT_PATH.read_text(
            encoding="utf-8"
        )
    )

    if (
        previous["configuration"]
        != CONFIGURATION
    ):

        raise ValueError(
            "Checkpoint configuration mismatch"
        )

    RESULTS.extend(previous["results"])

    keys = [
        (row["id"], row["model"])
        for row in RESULTS
    ]

    if len(keys) != len(set(keys)):
        raise ValueError(
            "Duplicate checkpoint results"
        )

    TOTAL_COST = sum(
        row.get("estimated_cost_inr", 0)
        for row in RESULTS
    )

    UNKNOWN_COST_RESERVE = sum(
        row.get(
            "unknown_cost_reserve_inr", 0
        )
        for row in RESULTS
    )

    print(
        f"Resumed {len(RESULTS)} attempts"
    )


def main():

    global CONFIGURATION
    global STOPPED_REASON
    global UNKNOWN_COST_RESERVE

    if not math.isfinite(BUDGET) or BUDGET <= 0:
        raise ValueError("Invalid evaluation budget")

    if CASE_LIMIT <= 0:
        raise ValueError("Invalid case limit")

    if MODELS[0]["name"] == MODELS[1]["name"]:
        raise ValueError("Select different models")

    for model in MODELS:

        for field in (
            "input_price",
            "output_price",
        ):

            value = model[field]

            if not math.isfinite(value) or value <= 0:
                raise ValueError(
                    f"Invalid model price: {field}"
                )

    raw_dataset = DATASET_PATH.read_bytes()

    dataset = json.loads(
        raw_dataset
    )[:CASE_LIMIT]

    if not dataset:
        raise ValueError("Empty dataset")

    selected_ids = [
        item["id"] for item in dataset
    ]

    if len(selected_ids) != len(set(selected_ids)):
        raise ValueError("Duplicate dataset IDs")

    prompt_hash = hashlib.sha256(
        json.dumps(
            [
                build_analysis_prompts(
                    item["transcript"]
                )
                for item in dataset
            ] + [OUTPUT_RULES],
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()

    CONFIGURATION = {
        "dataset_hash": hashlib.sha256(
            raw_dataset
        ).hexdigest(),

        "prompt_hash": prompt_hash,

        "selected_ids": selected_ids,

        "models": MODELS,

        "agent_prompt_version": (
            TRANSCRIPT_PROMPT_VERSION
        ),

        "client_prompt_version": PROMPT_VERSION,

        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }

    load_checkpoint()

    attempted = {
        (row["id"], row["model"])
        for row in RESULTS
    }

    print(f"Cases: {len(dataset)}")
    print(f"Models: {len(MODELS)}")
    print(f"Estimated budget: INR {BUDGET}")

    for item in dataset:

        for model in MODELS:

            key = (
                item["id"],
                model["name"],
            )

            if key in attempted:
                continue

            reserve = estimate_request_cost(
                item, model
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
                    item, model
                )

            except Exception as exc:

                status_code = getattr(
                    exc, "status_code", None
                )

                UNKNOWN_COST_RESERVE += reserve

                result = {
                    "id": item["id"],
                    "category": item["category"],
                    "model": model["name"],
                    "status": "error",
                    "error": type(exc).__name__,
                    "http_status": status_code,
                    "passed": False,
                    "quality_score": 0,
                    "estimated_cost_inr": 0,
                    "unknown_cost": True,
                    "unknown_cost_reserve_inr": reserve,
                }

                if status_code in (
                    401, 402, 403, 404, 429
                ):

                    STOPPED_REASON = (
                        f"Critical API error: {status_code}"
                    )

            RESULTS.append(result)

            attempted.add(key)

            save_report()

            outcome = (
                "PASS"
                if result["passed"]
                else "FAIL"
            )

            print(
                f"{item['id']} | "
                f"{model['name']} | "
                f"{outcome} | "
                f"{result['status']} | "
                f"Total INR {TOTAL_COST:.4f}",
                flush=True,
            )

            if STOPPED_REASON:
                break

            time.sleep(0.5)

        if STOPPED_REASON:
            break

    summary = save_report()

    print(
        "\n========== MODEL COMPARISON SUMMARY =========="
    )

    print(
        json.dumps(summary, indent=2)
    )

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
