"""Knowledge Brain query API."""

import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import Escalation
from app.rag.retriever import retrieve_chunks
from app.rag.generator import generate_answer


router = APIRouter(tags=["query"])

logger = logging.getLogger(__name__)

CONFIDENCE_THRESHOLD = 0.30


class QueryRequest(BaseModel):
    question: str = Field(min_length=3)
    top_k: int = Field(default=5, ge=1, le=20)


class Citation(BaseModel):
    source: str
    excerpt: str
    citation_id: int | None = None
    title: str | None = None
    chunk_id: int | None = None
    chunk_type: str | None = None


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    confidence: float
    escalate: bool


def create_escalation(
    db: Session,
    question: str,
    reason: str,
    draft_answer: str | None = None,
):
    escalation = Escalation(
        escalation_id=str(uuid4()),
        question=question,
        reason=reason,
        draft_answer=draft_answer,
        status="pending",
    )

    db.add(escalation)
    db.commit()

    logger.warning(
        "Human escalation created: %s",
        reason,
    )


def escalation_response(
    db: Session,
    question: str,
    reason: str,
    confidence: float = 0.0,
    draft_answer: str | None = None,
) -> QueryResponse:

    create_escalation(
        db=db,
        question=question,
        reason=reason,
        draft_answer=draft_answer,
    )

    return QueryResponse(
        answer=(
            "I couldn't provide a sufficiently supported answer. "
            "Your question has been forwarded for human review."
        ),
        citations=[],
        confidence=confidence,
        escalate=True,
    )


@router.post("/query", response_model=QueryResponse)
def query(
    body: QueryRequest,
    db: Session = Depends(get_db),
):
    try:
        retrieved_chunks = retrieve_chunks(
            db=db,
            question=body.question,
            top_k=body.top_k,
            use_hybrid=True,
            use_reranker=True,
            candidate_k=max(body.top_k * 4, 20),
        )

        if not retrieved_chunks:
            return escalation_response(
                db=db,
                question=body.question,
                reason="No relevant knowledge chunks found.",
                confidence=0.0,
            )

        best_chunk = retrieved_chunks[0]

        best_score = float(
            best_chunk.get(
                "semantic_score",
                best_chunk.get("score", 0.0),
            )
        )

        confidence = max(0.0, min(1.0, best_score))

        if confidence < CONFIDENCE_THRESHOLD:
            return escalation_response(
                db=db,
                question=body.question,
                reason=(
                    f"Low retrieval similarity: {confidence:.4f}"
                ),
                confidence=confidence,
            )

        generation = generate_answer(
            question=body.question,
            retrieved_chunks=retrieved_chunks,
        )

        answer = generation.get("answer", "").strip()

        citations = [
            Citation(**item)
            for item in generation.get("citations", [])
            if item.get("source") and item.get("excerpt")
        ]

        if not answer or not citations:
            return escalation_response(
                db=db,
                question=body.question,
                reason=(
                    "Generated answer is incomplete "
                    "or has no validated citations."
                ),
                confidence=confidence,
                draft_answer=answer or None,
            )

        return QueryResponse(
            answer=answer,
            citations=citations,
            confidence=confidence,
            escalate=False,
        )

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Knowledge Brain query failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Knowledge Brain query failed.",
        ) from exc