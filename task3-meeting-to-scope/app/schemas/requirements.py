
from pydantic import BaseModel, ConfigDict


class TranscriptRequirements(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    project_name: str

    client_goals: list[str]

    functional_requirements: list[str]

    non_functional_requirements: list[str]

    constraints: list[str]

    assumptions: list[str]

    open_questions: list[str]

    conflicting_requirements: list[str]

    budget: str | int | float | dict | None

    deadline: str | dict | None
