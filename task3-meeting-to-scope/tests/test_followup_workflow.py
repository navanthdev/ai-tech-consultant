
import pytest

from app.workflows import followup_workflow as workflow


@pytest.fixture
def setup_workflow(monkeypatch, tmp_path):

    monkeypatch.setattr(
        workflow, "CHECKPOINT_DIR", tmp_path
    )

    monkeypatch.delenv(
        "PROJECT_HOURLY_RATE_INR",
        raising=False,
    )

    calls = []

    original_scope = {
        "project_name": "Test Project",
        "version": 1,
        "in_scope": [
            {
                "id": "IS-01",
                "feature": "Order History",
            }
        ],
    }

    comparison = {
        "new_requirements": [
            {
                "request_id": "NEW-01",
                "feature": "CSV Export",
                "description": "Export orders",
                "request_status": "requested",
            }
        ]
    }

    revised_scope = {
        "in_scope": [
            {
                "id": "IS-01",
                "feature": "Order History",
            }
        ],
        "version": 2,
    }

    def fake_agent(name, result):

        def execute(*args):

            calls.append(name)

            return result

        return execute

    monkeypatch.setattr(
        workflow.scope_comparison,
        "compare",
        fake_agent("comparison", comparison),
    )

    monkeypatch.setattr(
        workflow.scope_revision,
        "revise",
        fake_agent("revision", revised_scope),
    )

    monkeypatch.setattr(
        workflow.estimation_agent,
        "estimate",
        fake_agent("estimate", {
            "total_hours_with_buffer": 120
        }),
    )

    monkeypatch.setattr(
        workflow,
        "generate_change_quote",
        fake_agent("quote", {
            "total_hours_with_buffer": 48,
            "estimated_amount": None,
            "approval_status": "pending_approval",
        }),
    )

    monkeypatch.setattr(
        workflow.proposal_agent,
        "propose",
        fake_agent("proposal", {
            "title": "Revised Proposal"
        }),
    )

    return original_scope, revised_scope, calls


def test_followup_success(setup_workflow):

    original, revised, calls = setup_workflow

    result = workflow.run(
        original, "Client requests CSV export"
    )

    assert calls == [
        "comparison",
        "revision",
        "estimate",
        "quote",
        "proposal",
    ]

    assert result["estimate"][
        "total_hours_with_buffer"
    ] == 120

    assert result["additional_work_quote"][
        "total_hours_with_buffer"
    ] == 48

    assert result["proposal"][
        "additional_work_quote"
    ] == result["additional_work_quote"]

    assert result["approval_status"] == "pending_approval"

    assert result["proposal"][
        "approval_status"
    ] == "pending_approval"


def test_checkpoint_reuse(setup_workflow):

    original, revised, calls = setup_workflow

    first = workflow.run(original, "Follow-up")

    calls.clear()

    second = workflow.run(original, "Follow-up")

    assert first == second
    assert calls == []


def test_new_feature_in_revised_scope(setup_workflow):

    original, revised, calls = setup_workflow

    revised["in_scope"].append({
        "id": "NEW-01",
        "feature": "CSV Export",
    })

    with pytest.raises(
        ValueError,
        match="Unapproved new feature",
    ):

        workflow.run(original, "Follow-up")

    assert "estimate" not in calls
    assert "quote" not in calls


def test_duplicate_revised_feature(setup_workflow):

    original, revised, calls = setup_workflow

    revised["in_scope"].append(
        revised["in_scope"][0].copy()
    )

    with pytest.raises(
        ValueError,
        match="Duplicate revised feature",
    ):

        workflow.run(original, "Follow-up")

    assert "estimate" not in calls


def test_hourly_rate_invalidation(
    setup_workflow,
    monkeypatch,
):

    original, revised, calls = setup_workflow

    workflow.run(original, "Follow-up")

    calls.clear()

    monkeypatch.setenv(
        "PROJECT_HOURLY_RATE_INR", "1000"
    )

    workflow.run(original, "Follow-up")

    assert len(calls) == 5


def test_recovery_after_quote_failure(
    setup_workflow,
    monkeypatch,
):

    original, revised, calls = setup_workflow

    original_quote = workflow.generate_change_quote

    def failing_quote(*args):

        raise RuntimeError("Simulated quotation failure")

    monkeypatch.setattr(
        workflow,
        "generate_change_quote",
        failing_quote,
    )

    with pytest.raises(RuntimeError):

        workflow.run(original, "Follow-up")

    assert calls == [
        "comparison",
        "revision",
        "estimate",
    ]

    calls.clear()

    monkeypatch.setattr(
        workflow,
        "generate_change_quote",
        original_quote,
    )

    result = workflow.run(original, "Follow-up")

    assert calls == ["quote", "proposal"]

    assert result["approval_status"] == "pending_approval"


def test_empty_followup(setup_workflow):

    original, revised, calls = setup_workflow

    with pytest.raises(ValueError):

        workflow.run(original, "   ")

    assert calls == []
