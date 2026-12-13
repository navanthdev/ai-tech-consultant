
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import query as query_route
from app.database.connection import get_db


app = FastAPI()
app.include_router(query_route.router)


def override_get_db():
    yield MagicMock()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


def test_empty_retrieval_creates_escalation():

    with patch.object(
        query_route,
        "retrieve_chunks",
        return_value=[],
    ):
        response = client.post(
            "/query",
            json={
                "question": "How do I configure email?",
                "top_k": 5,
            },
        )

    assert response.status_code == 200

    data = response.json()

    assert data["escalate"] is True
    assert data["confidence"] == 0.0

    print("PASS: Empty retrieval triggers escalation")


def test_low_confidence_creates_escalation():

    chunks = [
        {
            "score": 0.15,
            "content": "Unrelated information",
            "source_url": "https://example.com",
            "title": "Test",
        }
    ]

    with patch.object(
        query_route,
        "retrieve_chunks",
        return_value=chunks,
    ):
        response = client.post(
            "/query",
            json={
                "question": "How do I configure email?",
                "top_k": 5,
            },
        )

    assert response.status_code == 200
    assert response.json()["escalate"] is True

    print("PASS: Low confidence triggers escalation")


def test_missing_citations_creates_escalation():

    chunks = [
        {
            "score": 0.85,
            "content": "Email configuration instructions",
            "source_url": "https://example.com",
            "title": "Email configuration",
        }
    ]

    with (
        patch.object(
            query_route,
            "retrieve_chunks",
            return_value=chunks,
        ),
        patch.object(
            query_route,
            "generate_answer",
            return_value={
                "answer": "Configure your email settings.",
                "citations": [],
            },
        ),
    ):
        response = client.post(
            "/query",
            json={
                "question": "How do I configure email?",
                "top_k": 5,
            },
        )

    assert response.status_code == 200
    assert response.json()["escalate"] is True

    print("PASS: Missing citations trigger escalation")
