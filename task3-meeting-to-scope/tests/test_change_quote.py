
import pytest

from app.services import change_quote


@pytest.fixture
def comparison():

    return {
        "project_name": "Test Project",
        "new_requirements": [
            {
                "request_id": "NEW-01",
                "feature": "CSV Export",
                "description": "Export orders as CSV",
                "request_status": "requested",
            }
        ],
        "out_of_scope_requests": [
            {
                "request_id": "NEW-01",
                "request": "CSV Export",
            }
        ],
        "new_dependencies": [],
        "risks": [],
    }


@pytest.fixture
def mock_estimator(monkeypatch):

    calls = []

    def estimate(scope):

        calls.append(scope)

        return {
            "tasks": [
                {
                    "task_id": "TASK-01",
                    "feature_id": "NEW-01",
                    "estimated_hours": 40,
                }
            ]
        }

    monkeypatch.setattr(
        change_quote.estimation_agent,
        "estimate",
        estimate,
    )

    return calls


def test_quote_calculation(
    comparison,
    mock_estimator,
    monkeypatch,
):

    monkeypatch.setenv(
        "PROJECT_HOURLY_RATE_INR",
        "1000",
    )

    result = change_quote.generate_change_quote(
        comparison
    )

    assert result["total_estimated_hours"] == 40
    assert result["buffer_hours"] == 8
    assert result["total_hours_with_buffer"] == 48
    assert result["estimated_amount"] == 48000
    assert result["pricing_status"] == "estimated"
    assert result["approval_status"] == "pending_approval"


def test_missing_hourly_rate(
    comparison,
    mock_estimator,
    monkeypatch,
):

    monkeypatch.delenv(
        "PROJECT_HOURLY_RATE_INR",
        raising=False,
    )

    result = change_quote.generate_change_quote(
        comparison
    )

    assert result["total_hours_with_buffer"] == 48
    assert result["estimated_amount"] is None
    assert result["pricing_status"] == "rate_required"


def test_exploratory_request_excluded(
    comparison,
    mock_estimator,
):

    comparison["new_requirements"][0][
        "request_status"
    ] = "exploratory"

    result = change_quote.generate_change_quote(
        comparison
    )

    assert result["features"] == []
    assert result["tasks"] == []
    assert result["pricing_status"] == "no_new_work"
    assert mock_estimator == []


def test_no_duplicate_out_of_scope_quote(
    comparison,
    mock_estimator,
    monkeypatch,
):

    monkeypatch.setenv(
        "PROJECT_HOURLY_RATE_INR",
        "1000",
    )

    result = change_quote.generate_change_quote(
        comparison
    )

    assert len(result["features"]) == 1
    assert len(mock_estimator) == 1
    assert result["estimated_amount"] == 48000


def test_duplicate_request_rejected(
    comparison,
    mock_estimator,
):

    comparison["new_requirements"].append(
        comparison["new_requirements"][0].copy()
    )

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )

    assert mock_estimator == []


@pytest.mark.parametrize(
    "hours",
    [0, -10, True, float("nan"), float("inf"), "40"],
)
def test_invalid_hours(
    comparison,
    monkeypatch,
    hours,
):

    monkeypatch.delenv(
        "PROJECT_HOURLY_RATE_INR",
        raising=False,
    )

    def invalid_estimate(scope):

        return {
            "tasks": [
                {
                    "task_id": "TASK-01",
                    "feature_id": "NEW-01",
                    "estimated_hours": hours,
                }
            ]
        }

    monkeypatch.setattr(
        change_quote.estimation_agent,
        "estimate",
        invalid_estimate,
    )

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )


def test_unrelated_feature_rejected(
    comparison,
    monkeypatch,
):

    monkeypatch.delenv(
        "PROJECT_HOURLY_RATE_INR",
        raising=False,
    )

    def invalid_estimate(scope):

        return {
            "tasks": [
                {
                    "task_id": "TASK-01",
                    "feature_id": "OLD-01",
                    "estimated_hours": 40,
                }
            ]
        }

    monkeypatch.setattr(
        change_quote.estimation_agent,
        "estimate",
        invalid_estimate,
    )

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )


def test_missing_feature_estimate(
    comparison,
    mock_estimator,
    monkeypatch,
):

    monkeypatch.delenv(
        "PROJECT_HOURLY_RATE_INR",
        raising=False,
    )

    comparison["new_requirements"].append({
        "request_id": "NEW-02",
        "feature": "PDF Export",
        "description": "Export invoices as PDF",
        "request_status": "requested",
    })

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )


def test_invalid_hourly_rate(
    comparison,
    mock_estimator,
    monkeypatch,
):

    monkeypatch.setenv(
        "PROJECT_HOURLY_RATE_INR",
        "-1000",
    )

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )

    assert mock_estimator == []


@pytest.mark.parametrize(
    "change_type",
    ["expansion", "replacement"],
)
def test_incremental_quote(
    monkeypatch,
    change_type,
):

    monkeypatch.setenv(
        "PROJECT_HOURLY_RATE_INR", "1000"
    )

    comparison = {
        "new_requirements": [],
        "changed_requirements": [
            {
                "feature_id": "IS-01",
                "change_type": change_type,
                "additional_work_description": (
                    "Add CRM write-back functionality"
                ),
            }
        ],
    }

    def estimate(scope):

        assert len(scope["in_scope"]) == 1

        feature = scope["in_scope"][0]

        assert feature["id"] == "CHANGE-IS-01"
        assert feature["original_feature_id"] == "IS-01"

        assert feature["description"] == (
            "Add CRM write-back functionality"
        )

        return {
            "tasks": [
                {
                    "task_id": "TASK-01",
                    "feature_id": "CHANGE-IS-01",
                    "estimated_hours": 20,
                }
            ]
        }

    monkeypatch.setattr(
        change_quote.estimation_agent,
        "estimate",
        estimate,
    )

    result = change_quote.generate_change_quote(
        comparison
    )

    assert result["total_estimated_hours"] == 20
    assert result["buffer_hours"] == 4
    assert result["total_hours_with_buffer"] == 24
    assert result["estimated_amount"] == 24000
    assert result["approval_status"] == "pending_approval"


@pytest.mark.parametrize(
    "change_type",
    ["clarification", "reduction"],
)
def test_non_billable_change_excluded(
    mock_estimator,
    change_type,
):

    comparison = {
        "new_requirements": [],
        "changed_requirements": [
            {
                "feature_id": "IS-01",
                "change_type": change_type,
                "additional_work_description": "",
            }
        ],
    }

    result = change_quote.generate_change_quote(
        comparison
    )

    assert result["features"] == []
    assert result["total_hours_with_buffer"] == 0
    assert result["pricing_status"] == "no_new_work"
    assert mock_estimator == []


def test_duplicate_incremental_change(
    mock_estimator,
):

    change = {
        "feature_id": "IS-01",
        "change_type": "expansion",
        "additional_work_description": "Add CRM write-back",
    }

    comparison = {
        "new_requirements": [],
        "changed_requirements": [
            change,
            change.copy(),
        ],
    }

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )

    assert mock_estimator == []


def test_missing_incremental_description(
    mock_estimator,
):

    comparison = {
        "new_requirements": [],
        "changed_requirements": [
            {
                "feature_id": "IS-01",
                "change_type": "expansion",
                "additional_work_description": "",
            }
        ],
    }

    with pytest.raises(ValueError):

        change_quote.generate_change_quote(
            comparison
        )

    assert mock_estimator == []
