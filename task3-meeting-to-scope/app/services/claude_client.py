
import os
import json
import time

from typing import Any

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

client = Anthropic(
    api_key=os.getenv("ANTHROPIC_API_KEY"),
    base_url=os.getenv("ANTHROPIC_BASE_URL"),
    timeout=90.0,
    max_retries=2,
)

MODEL = os.getenv(
    "CLAUDE_MODEL",
    "anthropic/claude-haiku-5.5"
)

PROMPT_VERSION = "1.0.0"

MAX_OUTPUT_TOKENS = 8192

OUTPUT_RULES = """

    Additional output rules:
    - Keep the output concise.
    - Avoid repeating requirements.
    - Limit descriptions to two sentences.
    - Include only essential acceptance criteria.
    - Do not include lengthy explanations.
    - Return only valid JSON.
    """


def generate_json_with_metrics(
    system_prompt: str,
    user_prompt: str,
    selected_model: str | None = None,
) -> dict[str, Any]:

    model = selected_model or MODEL

    if not system_prompt.strip():
        raise ValueError("System prompt cannot be empty")

    if not user_prompt.strip():
        raise ValueError("User prompt cannot be empty")

    start = time.perf_counter()

    response = client.messages.create(
        model=model,
        max_tokens=MAX_OUTPUT_TOKENS,
        system=system_prompt + OUTPUT_RULES,
        messages=[
            {
                "role": "user",
                "content": user_prompt,
            }
        ],
    )

    latency_ms = round(
        (time.perf_counter() - start) * 1000,
        2,
    )

    metrics = {
        "requested_model": model,
        "returned_model": response.model,
        "prompt_version": PROMPT_VERSION,
        "latency_ms": latency_ms,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "stop_reason": response.stop_reason,
    }

    print(
        json.dumps({
            "event": "claude_generation",
            **metrics,
        })
    )

    def failure(status: str, error: str) -> dict:

        return {
            "result": None,
            "generation_status": status,
            "error": error,
            "metrics": metrics,
        }

    if response.stop_reason != "end_turn":

        return failure(
            "incomplete_response",
            f"Unexpected stop reason: {response.stop_reason}",
        )

    text = "".join(
        block.text
        for block in response.content
        if block.type == "text"
    ).strip()

    if not text:

        return failure(
            "empty_response",
            "Claude returned an empty response",
        )

    if text.startswith("```"):

        lines = text.splitlines()

        if len(lines) < 3 or lines[-1].strip() != "```":

            return failure(
                "invalid_json",
                "Malformed Markdown JSON wrapper",
            )

        text = "\n".join(lines[1:-1]).strip()

    try:

        def reject_constant(value: str):

            raise ValueError(
                f"Invalid JSON constant: {value}"
            )

        result = json.loads(
            text,
            parse_constant=reject_constant,
        )

    except (json.JSONDecodeError, ValueError):

        return failure(
            "invalid_json",
            "Claude returned invalid JSON",
        )

    if not isinstance(result, dict):

        return failure(
            "invalid_structure",
            "Expected a JSON object",
        )

    return {
        "result": result,
        "generation_status": "completed",
        "error": None,
        "metrics": metrics,
    }


def generate_json(
    system_prompt: str,
    user_prompt: str,
) -> dict:

    generation = generate_json_with_metrics(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )

    if generation["generation_status"] != "completed":

        raise RuntimeError(
            generation["error"]
            or "Claude generation failed"
        )

    return generation["result"]
