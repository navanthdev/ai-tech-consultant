import json
import math
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "datasets"

results = []


def load(name):
    return json.loads(
        (DATA / name).read_text(encoding="utf-8")
    )


def check(name, condition):
    passed = bool(condition)

    results.append({
        "test": name,
        "passed": passed,
    })

    print(f"{'PASS' if passed else 'FAIL'}: {name}")


def contains(data, *words):
    text = json.dumps(data).lower()
    return all(word.lower() in text for word in words)


def valid_hours(estimate):
    tasks = estimate["tasks"]

    return bool(tasks) and all(
        isinstance(t.get("estimated_hours"), (int, float))
        and not isinstance(t["estimated_hours"], bool)
        and math.isfinite(t["estimated_hours"])
        and t["estimated_hours"] > 0
        for t in tasks
    )


def correct_total(estimate):
    return math.isclose(
        sum(t["estimated_hours"] for t in estimate["tasks"]),
        estimate["total_estimated_hours"],
        abs_tol=0.01,
    )


def correct_buffer(estimate):
    total = estimate["total_estimated_hours"]
    buffer = estimate["buffer_hours"]
    percentage = estimate["buffer_percentage"]

    return (
        math.isclose(
            buffer,
            total * percentage / 100,
            abs_tol=0.01,
        )
        and math.isclose(
            total + buffer,
            estimate["total_hours_with_buffer"],
            abs_tol=0.01,
        )
    )


a = load("meeting-a-result.json")
b = load("meeting-b-result.json")
c = load("meeting-c-full-result.json")
long = load("long-transcript-result.json")


# Meeting A: 8 checks

check(
    "A01 - Project identified",
    contains(a["requirements"]["project_name"], "Northwind"),
)

check(
    "A02 - Functional requirements extracted",
    len(a["requirements"]["functional_requirements"]) > 0,
)

check(
    "A03 - Order history and invoices included",
    contains(a["scope"]["in_scope"], "order", "invoice"),
)

check(
    "A04 - Mobile application excluded",
    contains(a["scope"]["out_of_scope"], "mobile"),
)

check(
    "A05 - Positive developer task estimates",
    valid_hours(a["estimate"]),
)

check(
    "A06 - Correct total estimated hours",
    correct_total(a["estimate"]),
)

check(
    "A07 - Correct estimation buffer",
    correct_buffer(a["estimate"]),
)

check(
    "A08 - Human approval required",
    a["approval_status"] == "pending_approval"
    and a["proposal"]["approval_status"] == "pending_approval",
)


# Meeting B: 5 checks

check(
    "B01 - Clinic project identified",
    contains(b["requirements"]["project_name"], "Harbor"),
)

check(
    "B02 - Appointment reminders included",
    contains(b["scope"]["in_scope"], "reminder"),
)

check(
    "B03 - Staff scheduling included",
    contains(b["scope"]["in_scope"], "schedule"),
)

check(
    "B04 - Positive and consistent estimates",
    valid_hours(b["estimate"])
    and correct_total(b["estimate"])
    and correct_buffer(b["estimate"]),
)

check(
    "B05 - Proposal requires human approval",
    b["proposal"]["approval_status"] == "pending_approval",
)


# Follow-up meeting: 5 checks

check(
    "C01 - CSV export detected as new requirement",
    contains(c["comparison"]["new_requirements"], "csv"),
)

check(
    "C02 - Support feature removal detected",
    contains(c["comparison"]["removed_requirements"], "support"),
)

check(
    "C03 - Revised scope version incremented",
    c["revised_scope"]["version"] >= 2,
)

check(
    "C04 - Revised estimates are consistent",
    valid_hours(c["estimate"])
    and correct_total(c["estimate"])
    and correct_buffer(c["estimate"]),
)

check(
    "C05 - Revised proposal requires approval",
    c["proposal"]["approval_status"] == "pending_approval",
)


# Long transcript: 2 checks

check(
    "L01 - Long transcript project identified",
    contains(long["project_name"], "Northwind"),
)

check(
    "L02 - Long transcript requirements extracted",
    bool(long["functional_requirements"])
    and contains(long["functional_requirements"], "invoice"),
)


passed = sum(r["passed"] for r in results)
total = len(results)

report = {
    "evaluation_type": "Saved-output deterministic checks",
    "total_checks": total,
    "passed": passed,
    "failed": total - passed,
    "pass_rate": round(passed / total, 4),
    "limitations": [
        "Checks reuse existing generated meeting outputs.",
        "These are not 20 independent meeting scenarios.",
        "Keyword checks do not establish semantic accuracy.",
        "No new model latency or cost measurements.",
    ],
    "results": results,
}

path = BASE / "evaluation_report.json"

path.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8",
)

print("\n========== TASK 3 EVALUATION ==========")
print(f"Passed: {passed}/{total}")
print(f"Failed: {total - passed}/{total}")
print(f"Pass rate: {passed / total:.2%}")
print("Report saved:", path)
