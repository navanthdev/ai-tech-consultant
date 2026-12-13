
import os
import json
import hashlib

from pathlib import Path

from app.agents import (
    scope_comparison,
    scope_revision,
    estimation_agent,
    proposal_agent,
)

from app.services.claude_client import (
    MODEL,
    PROMPT_VERSION,
)

from app.services.change_quote import (
    generate_change_quote,
    QUOTE_VERSION,
)

from app.workflows.scope_workflow import save_checkpoint


WORKFLOW_VERSION = "2.3.0"

CHECKPOINT_DIR = Path("checkpoints")
CHECKPOINT_DIR.mkdir(exist_ok=True)


def build_checkpoint_id(
    original_scope: dict,
    followup_transcript: str,
) -> str:

    configuration = {
        "original_scope": original_scope,
        "followup_transcript": followup_transcript,
        "workflow_version": WORKFLOW_VERSION,
        "comparison_prompt_version": (
            scope_comparison.COMPARISON_PROMPT_VERSION
        ),
        "estimation_prompt_version": (
            estimation_agent.ESTIMATION_PROMPT_VERSION
        ),
        "client_prompt_version": PROMPT_VERSION,
        "quote_version": QUOTE_VERSION,
        "model": MODEL,
        "hourly_rate": os.getenv(
            "PROJECT_HOURLY_RATE_INR", ""
        ),
    }

    payload = json.dumps(
        configuration,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()

def run(
    original_scope: dict,
    followup_transcript: str,
) -> dict:

    if not isinstance(original_scope, dict):
        raise ValueError("Invalid original scope")

    if not isinstance(original_scope.get("in_scope"), list):
        raise ValueError("Original scope has no feature list")

    if (
        not isinstance(followup_transcript, str)
        or not followup_transcript.strip()
    ):
        raise ValueError("Follow-up transcript is empty")

    meeting_id = build_checkpoint_id(
        original_scope,
        followup_transcript,
    )

    checkpoint_file = (
        CHECKPOINT_DIR / f"followup-{meeting_id}.json"
    )

    if checkpoint_file.exists():

        data = json.loads(
            checkpoint_file.read_text(
                encoding="utf-8"
            )
        )

        if not isinstance(data, dict):
            raise ValueError("Invalid checkpoint")

        if data.get("checkpoint_id") != meeting_id:
            raise ValueError("Checkpoint identity mismatch")

        if data.get("workflow_version") != WORKFLOW_VERSION:
            raise ValueError("Checkpoint version mismatch")

    else:

        data = {
            "checkpoint_id": meeting_id,
            "workflow_version": WORKFLOW_VERSION,
        }

    def execute_step(key, function, *args):

        if key in data:

            if not isinstance(data[key], dict):
                raise ValueError(
                    f"Invalid cached result: {key}"
                )

            print(f"Restored checkpoint: {key}")

            return data[key]

        print(f"Executing: {key}")

        result = function(*args)

        if not isinstance(result, dict):
            raise ValueError(
                f"Invalid result from {key}"
            )

        data[key] = result

        save_checkpoint(
            checkpoint_file,
            data,
        )

        print(f"Checkpoint saved: {key}")

        return result

    comparison = execute_step(
        "comparison",
        scope_comparison.compare,
        original_scope,
        followup_transcript,
    )

    revised_scope = execute_step(
        "revised_scope",
        scope_revision.revise,
        original_scope,
        comparison,
    )

    original_feature_ids = {
        feature["id"]
        for feature in original_scope["in_scope"]
    }

    revised_features = revised_scope.get("in_scope")

    if not isinstance(revised_features, list):
        raise ValueError("Invalid revised feature list")

    revised_feature_ids = set()

    for feature in revised_features:

        feature_id = feature.get("id")

        if feature_id not in original_feature_ids:
            raise ValueError(
                f"Unapproved new feature in revised scope: "
                f"{feature_id}"
            )

        if feature_id in revised_feature_ids:
            raise ValueError(
                f"Duplicate revised feature: {feature_id}"
            )

        revised_feature_ids.add(feature_id)

    estimate = execute_step(
        "estimate",
        estimation_agent.estimate,
        revised_scope,
    )

    change_quote = execute_step(
        "change_quote",
        generate_change_quote,
        comparison,
    )

    proposal = execute_step(
        "proposal",
        proposal_agent.propose,
        revised_scope,
        estimate,
    )

    final_proposal = {
        **proposal,
        "additional_work_quote": change_quote,
        "approval_status": "pending_approval",
    }

    print(
        "Follow-up workflow completed successfully."
    )

    return {
        "original_scope": original_scope,
        "comparison": comparison,
        "revised_scope": revised_scope,
        "estimate": estimate,
        "additional_work_quote": change_quote,
        "proposal": final_proposal,
        "approval_status": "pending_approval",
    }
