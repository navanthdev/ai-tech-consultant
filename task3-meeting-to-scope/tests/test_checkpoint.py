
import json

import pytest

from app.workflows import scope_workflow as workflow


@pytest.fixture
def mock_workflow(monkeypatch, tmp_path):

    monkeypatch.setattr(
        workflow,
        "CHECKPOINT_DIR",
        tmp_path,
    )

    calls = []

    requirements = {
        "project_name": "Test Project",
        "client_goals": [],
        "functional_requirements": ["Email notifications"],
        "non_functional_requirements": [],
        "constraints": [],
        "assumptions": [],
        "open_questions": [],
        "conflicting_requirements": [],
        "budget": None,
        "deadline": None,
    }

    def fake_agent(name, result):

        def execute(*args):

            calls.append(name)

            return result

        return execute

    monkeypatch.setattr(
        workflow.transcript_analyst,
        "analyze",
        fake_agent("requirements", requirements),
    )

    monkeypatch.setattr(
        workflow.feasibility_agent,
        "assess",
        fake_agent("feasibility", {"verified": True}),
    )

    monkeypatch.setattr(
        workflow.scope_agent,
        "write_scope",
        fake_agent("scope", {"in_scope": []}),
    )

    monkeypatch.setattr(
        workflow.estimation_agent,
        "estimate",
        fake_agent("estimate", {"total_hours": 10}),
    )

    monkeypatch.setattr(
        workflow.proposal_agent,
        "propose",
        fake_agent("proposal", {"title": "Test Proposal"}),
    )

    return calls


def test_first_execution(mock_workflow):

    result = workflow.run("Test meeting")

    assert mock_workflow == [
        "requirements",
        "feasibility",
        "scope",
        "estimate",
        "proposal",
    ]

    assert result["approval_status"] == "pending_approval"


def test_checkpoint_reuse(mock_workflow):

    first = workflow.run("Test meeting")

    mock_workflow.clear()

    second = workflow.run("Test meeting")

    assert first == second

    assert mock_workflow == []


def test_prompt_version_invalidation(
    mock_workflow,
    monkeypatch,
):

    workflow.run("Test meeting")

    mock_workflow.clear()

    monkeypatch.setattr(
        workflow.transcript_analyst,
        "TRANSCRIPT_PROMPT_VERSION",
        "test-new-version",
    )

    workflow.run("Test meeting")

    assert len(mock_workflow) == 5


def test_model_change_invalidation(
    mock_workflow,
    monkeypatch,
):

    workflow.run("Test meeting")

    mock_workflow.clear()

    monkeypatch.setattr(
        workflow,
        "MODEL",
        "test-different-model",
    )

    workflow.run("Test meeting")

    assert len(mock_workflow) == 5


def test_invalid_cached_requirements(mock_workflow):

    transcript = "Test meeting"

    workflow.run(transcript)

    checkpoint_id = workflow.build_checkpoint_id(
        transcript
    )

    path = (
        workflow.CHECKPOINT_DIR
        / f"{checkpoint_id}.json"
    )

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    data["requirements"]["project_name"] = None

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    mock_workflow.clear()

    with pytest.raises(ValueError):

        workflow.run(transcript)

    assert mock_workflow == []


def test_resume_after_failure(
    mock_workflow,
    monkeypatch,
):

    original_estimate = (
        workflow.estimation_agent.estimate
    )

    def failing_estimate(*args):

        raise RuntimeError("Simulated API failure")

    monkeypatch.setattr(
        workflow.estimation_agent,
        "estimate",
        failing_estimate,
    )

    with pytest.raises(RuntimeError):

        workflow.run("Recovery meeting")

    assert mock_workflow == [
        "requirements",
        "feasibility",
        "scope",
    ]

    mock_workflow.clear()

    monkeypatch.setattr(
        workflow.estimation_agent,
        "estimate",
        original_estimate,
    )

    result = workflow.run("Recovery meeting")

    assert mock_workflow == [
        "estimate",
        "proposal",
    ]

    assert result["approval_status"] == "pending_approval"


def test_empty_transcript(mock_workflow):

    with pytest.raises(ValueError):

        workflow.run("   ")

    assert mock_workflow == []
