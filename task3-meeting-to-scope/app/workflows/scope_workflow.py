
import json
import hashlib

from pathlib import Path
from uuid import uuid4

from app.agents import (
    transcript_analyst,
    feasibility_agent,
    scope_agent,
    estimation_agent,
    proposal_agent,
)

from app.schemas.requirements import (
    TranscriptRequirements,
)

from app.services.claude_client import (
    MODEL,
    PROMPT_VERSION,
)


WORKFLOW_VERSION = "2.1.0"

CHECKPOINT_DIR = Path("checkpoints")
CHECKPOINT_DIR.mkdir(exist_ok=True)


def build_checkpoint_id(transcript: str) -> str:

    configuration = {
        "transcript": transcript,
        "workflow_version": WORKFLOW_VERSION,
        "transcript_prompt_version": (
            transcript_analyst.TRANSCRIPT_PROMPT_VERSION
        ),
        "client_prompt_version": PROMPT_VERSION,
        "model": MODEL,
    }

    payload = json.dumps(
        configuration,
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def save_checkpoint(path: Path, data: dict):

    temp_file = path.with_name(
        f"{path.stem}.{uuid4().hex}.tmp"
    )

    try:

        temp_file.write_text(
            json.dumps(
                data,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        temp_file.replace(path)

    finally:

        temp_file.unlink(missing_ok=True)


def run(transcript: str) -> dict:

    if not isinstance(transcript, str):
        raise ValueError("Transcript must be a string")

    if not transcript.strip():
        raise ValueError("Transcript cannot be empty")

    meeting_id = build_checkpoint_id(
        transcript
    )

    checkpoint_file = (
        CHECKPOINT_DIR / f"{meeting_id}.json"
    )

    if checkpoint_file.exists():

        data = json.loads(
            checkpoint_file.read_text(
                encoding="utf-8"
            )
        )

        if not isinstance(data, dict):
            raise ValueError(
                "Invalid workflow checkpoint"
            )

        if data.get("checkpoint_id") != meeting_id:
            raise ValueError(
                "Checkpoint identity mismatch"
            )

        if data.get("workflow_version") != WORKFLOW_VERSION:
            raise ValueError(
                "Checkpoint version mismatch"
            )

        if "requirements" in data:

            data["requirements"] = (
                TranscriptRequirements.model_validate(
                    data["requirements"]
                ).model_dump()
            )

    else:

        data = {
            "checkpoint_id": meeting_id,
            "workflow_version": WORKFLOW_VERSION,
        }

    def execute_step(key, function, *args):

        if key in data:

            print(
                f"Restored checkpoint: {key}"
            )

            return data[key]

        print(f"Executing: {key}")

        result = function(*args)

        if key == "requirements":

            result = (
                TranscriptRequirements.model_validate(
                    result
                ).model_dump()
            )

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

    requirements = execute_step(
        "requirements",
        transcript_analyst.analyze,
        transcript,
    )

    feasibility = execute_step(
        "feasibility",
        feasibility_agent.assess,
        requirements,
    )

    scope = execute_step(
        "scope",
        scope_agent.write_scope,
        requirements,
        feasibility,
    )

    estimate = execute_step(
        "estimate",
        estimation_agent.estimate,
        scope,
    )

    proposal = execute_step(
        "proposal",
        proposal_agent.propose,
        scope,
        estimate,
    )

    print("Workflow completed successfully.")

    return {
        "requirements": requirements,
        "feasibility": feasibility,
        "scope": scope,
        "estimate": estimate,
        "proposal": proposal,
        "approval_status": "pending_approval",
    }
