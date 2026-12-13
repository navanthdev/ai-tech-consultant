
"""Tests for human correction indexing and recovery."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.routes import escalation as route
from app.database.models import Chunk


ESCALATION_ID = "test-escalation-123"


def make_escalation():
    """Create a mocked pending escalation."""

    item = MagicMock()

    item.escalation_id = ESCALATION_ID
    item.question = "How do I configure email?"
    item.status = "pending"
    item.corrected_answer = None
    item.resolved_at = None

    return item


def make_document():
    """Create a mocked inactive knowledge document."""

    document = MagicMock()

    document.id = 100
    document.is_active = False

    return document


def make_chunk():
    """Create a mocked chunk using the real SQLAlchemy model spec."""

    chunk = MagicMock(spec=Chunk)
    chunk.embedding = [0.1, 0.2, 0.3]

    return chunk


def test_successful_correction():
    """Verify successful correction and indexing."""

    db = MagicMock()

    escalation = make_escalation()
    document = make_document()
    chunk = make_chunk()

    db.scalar.side_effect = [
        escalation,
        document,
    ]

    db.scalars.return_value.all.return_value = [chunk]

    with (
        patch.object(
            route,
            "rebuild_chunks_for_documents",
            return_value={
                "documents_processed": 1,
                "chunks_created": 1,
            },
        ) as mock_rebuild,
        patch.object(
            route,
            "generate_and_store_embeddings",
            return_value={
                "chunks_found": 1,
                "embeddings_created": 1,
            },
        ) as mock_embeddings,
    ):

        response = route.resolve_escalation(
            ESCALATION_ID,
            route.ResolveRequest(
                corrected_answer=(
                    "Configure email in Domain Manager."
                )
            ),
            db,
        )

    assert response.status == "resolved"
    assert response.id == ESCALATION_ID

    assert escalation.status == "resolved"
    assert escalation.corrected_answer == (
        "Configure email in Domain Manager."
    )

    assert document.is_active is True

    mock_rebuild.assert_called_once_with(
        db,
        [document.id],
        include_inactive=True,
    )

    mock_embeddings.assert_called_once_with(
        db,
        document_ids=[document.id],
    )

    assert db.commit.call_count >= 2

    print("PASS: Successful correction and indexing")


def test_embedding_failure_does_not_resolve():
    """Verify embedding failures trigger rollback."""

    db = MagicMock()

    escalation = make_escalation()
    document = make_document()

    db.scalar.side_effect = [
        escalation,
        document,
    ]

    with (
        patch.object(
            route,
            "rebuild_chunks_for_documents",
            return_value={
                "documents_processed": 1,
                "chunks_created": 1,
            },
        ),
        patch.object(
            route,
            "generate_and_store_embeddings",
            side_effect=RuntimeError(
                "Embedding API failed"
            ),
        ),
    ):

        with pytest.raises(HTTPException) as error:
            route.resolve_escalation(
                ESCALATION_ID,
                route.ResolveRequest(
                    corrected_answer=(
                        "Corrected email instructions."
                    )
                ),
                db,
            )

    assert error.value.status_code == 500

    db.rollback.assert_called()

    print("PASS: Embedding failure handled")


def test_already_resolved_escalation_rejected():
    """Prevent duplicate resolution."""

    db = MagicMock()

    escalation = make_escalation()
    escalation.status = "resolved"

    db.scalar.return_value = escalation

    with pytest.raises(HTTPException) as error:
        route.resolve_escalation(
            ESCALATION_ID,
            route.ResolveRequest(
                corrected_answer="Another correction."
            ),
            db,
        )

    assert error.value.status_code == 409

    print("PASS: Duplicate resolution rejected")


def test_empty_corrected_answer_rejected():
    """Reject empty human corrections."""

    db = MagicMock()

    escalation = make_escalation()
    db.scalar.return_value = escalation

    with pytest.raises(HTTPException) as error:
        route.resolve_escalation(
            ESCALATION_ID,
            route.ResolveRequest(
                corrected_answer="   "
            ),
            db,
        )

    assert error.value.status_code == 400

    print("PASS: Empty correction rejected")


def test_missing_escalation_returns_404():
    """Handle unknown escalation IDs."""

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(HTTPException) as error:
        route.resolve_escalation(
            ESCALATION_ID,
            route.ResolveRequest(
                corrected_answer="Corrected answer."
            ),
            db,
        )

    assert error.value.status_code == 404

    print("PASS: Missing escalation handled")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
