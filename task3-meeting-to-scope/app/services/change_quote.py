
import os
import math

from decimal import Decimal, ROUND_HALF_UP

from app.agents import estimation_agent


QUOTE_VERSION = "2.0.0"


def generate_change_quote(comparison: dict) -> dict:

    features = []
    seen_ids = set()

    for requirement in comparison.get(
        "new_requirements", []
    ):

        if requirement.get("request_status") != "requested":
            continue

        request_id = requirement["request_id"]

        if request_id in seen_ids:
            raise ValueError("Duplicate change request ID")

        seen_ids.add(request_id)

        features.append({
            "id": request_id,
            "feature": requirement["feature"],
            "description": requirement["description"],
            "implementation_type": "needs_verification",
            "priority": "pending_confirmation",
            "acceptance_criteria": [],
            "citations": []
        })
    
    changed_feature_ids = set()

    for change in comparison.get(
        "changed_requirements", []
    ):

        change_type = change.get("change_type")

        if change_type not in (
            "expansion",
            "replacement",
        ):
            continue

        original_id = change.get("feature_id")

        if (
            not isinstance(original_id, str)
            or not original_id.strip()
        ):
            raise ValueError("Invalid changed feature ID")

        if original_id in changed_feature_ids:
            raise ValueError("Duplicate changed feature")

        changed_feature_ids.add(original_id)

        description = change.get(
            "additional_work_description"
        )

        if (
            not isinstance(description, str)
            or not description.strip()
        ):
            raise ValueError(
                "Missing incremental work description"
            )

        request_id = f"CHANGE-{original_id}"

        if request_id in seen_ids:
            raise ValueError("Duplicate quotation ID")

        seen_ids.add(request_id)

        features.append({
            "id": request_id,
            "original_feature_id": original_id,
            "feature": f"Modification to {original_id}",
            "description": description,
            "change_type": change_type,
            "implementation_type": "needs_verification",
            "priority": "pending_confirmation",
            "acceptance_criteria": [],
            "citations": []
        })


    result = {
        "quote_version": QUOTE_VERSION,
        "currency": "INR",
        "approval_status": "pending_approval",
        "features": features,
        "tasks": [],
        "total_estimated_hours": 0,
        "buffer_hours": 0,
        "total_hours_with_buffer": 0,
        "hourly_rate": None,
        "estimated_amount": None,
        "pricing_status": "rate_required",
        "assumptions": [
            "Additional work is not approved.",
            "Unchanged existing work is excluded from this quote.",
            "Modified features include incremental effort only.",
            "Modification estimates may overlap revised project hours.",
            "Do not add quotation hours to revised project totals automatically.",
            "Exploratory requests are excluded.",
            "Estimates require human verification."
        ]
    }

    if not features:

        result["pricing_status"] = "no_new_work"
        result["estimated_amount"] = 0

        return result

    rate_value = os.getenv(
        "PROJECT_HOURLY_RATE_INR", ""
    ).strip()

    rate = None

    if rate_value:

        rate = Decimal(rate_value)

        if not rate.is_finite() or rate <= 0:
            raise ValueError("Invalid hourly rate")

    additional_scope = {
        "project_name": comparison.get(
            "project_name", ""
        ),
        "project_objective": (
            "Estimate new features and incremental modifications only"
        ),
        "in_scope": features,
        "constraints": [],
        "assumptions": result["assumptions"],
        "dependencies": comparison.get(
            "new_dependencies", []
        ),
        "risks": comparison.get("risks", [])
    }

    estimate = estimation_agent.estimate(
        additional_scope
    )

    tasks = estimate.get("tasks", [])

    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Additional work has no estimated tasks")

    estimated_feature_ids = set()
    task_ids = set()
    total_hours = Decimal("0")

    for task in tasks:

        feature_id = task.get("feature_id")
        task_id = task.get("task_id")
        hours = task.get("estimated_hours")

        if feature_id not in seen_ids:
            raise ValueError("Task references unrelated feature")

        if (
            not isinstance(task_id, str)
            or not task_id.strip()
            or task_id in task_ids
        ):
            raise ValueError("Invalid or duplicate task ID")

        if (
            isinstance(hours, bool)
            or not isinstance(hours, (int, float))
            or not math.isfinite(hours)
            or hours <= 0
        ):
            raise ValueError("Invalid additional work hours")

        task_ids.add(task_id)
        estimated_feature_ids.add(feature_id)

        total_hours += Decimal(str(hours))

    if estimated_feature_ids != seen_ids:
        raise ValueError("Some requested features were not estimated")

    buffer_hours = (
        total_hours * Decimal("0.20")
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    final_hours = total_hours + buffer_hours

    result.update({
        "tasks": tasks,
        "total_estimated_hours": float(total_hours),
        "buffer_percentage": 20,
        "buffer_hours": float(buffer_hours),
        "total_hours_with_buffer": float(final_hours)
    })

    if rate is not None:

        amount = (
            final_hours * rate
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        result["hourly_rate"] = float(rate)
        result["estimated_amount"] = float(amount)
        result["pricing_status"] = "estimated"

    return result
