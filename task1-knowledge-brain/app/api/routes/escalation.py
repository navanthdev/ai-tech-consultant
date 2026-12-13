
"""Record questions for human review and add corrections to RAG."""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import Escalation, Document
from app.services.document_services import calculate_hash
from app.services.chunk_services import rebuild_chunks_for_documents
from app.services.embedding_service import generate_and_store_embeddings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["escalation"])


class EscalationRequest(BaseModel):
    question: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    draft_answer: str | None = None


class EscalationResponse(BaseModel):
    id: str
    status: str


class ResolveRequest(BaseModel):
    corrected_answer: str = Field(min_length=1)


@router.post("/escalations", response_model=EscalationResponse)
def create_escalation(
    body: EscalationRequest,
    db: Session = Depends(get_db),
) -> EscalationResponse:

    escalation_id = str(uuid4())

    escalation = Escalation(
        escalation_id=escalation_id,
        question=body.question,
        reason=body.reason,
        draft_answer=body.draft_answer,
        status="pending",
    )

    try:
        db.add(escalation)
        db.commit()

        return EscalationResponse(
            id=escalation_id,
            status="pending",
        )

    except Exception:
        db.rollback()
        logger.exception("Failed to create escalation")
        raise HTTPException(
            status_code=500,
            detail="Could not save escalation.",
        )


@router.patch(
    "/escalations/{escalation_id}/resolve",
    response_model=EscalationResponse,
)

@router.patch(
    "/escalations/{escalation_id}/resolve",
    response_model=EscalationResponse,
)
def resolve_escalation(
    escalation_id: str,
    body: ResolveRequest,
    db: Session = Depends(get_db),
) -> EscalationResponse:

    escalation = db.scalar(
        select(Escalation).where(
            Escalation.escalation_id == escalation_id
        )
    )

    if escalation is None:
        raise HTTPException(
            status_code=404,
            detail="Escalation not found.",
        )

    corrected_answer = body.corrected_answer.strip()

    if not corrected_answer:
        raise HTTPException(
            status_code=400,
            detail="Corrected answer cannot be empty.",
        )

    if escalation.status == "resolved":
        raise HTTPException(
            status_code=409,
            detail="Escalation is already resolved.",
        )

    try:
        # 1. Preserve human correction for retry.
        escalation.corrected_answer = corrected_answer
        escalation.status = "pending"
        escalation.resolved_at = None

        document_url = (
            f"https://knowledge.local/human-feedback/"
            f"{escalation_id}"
        )

        url_hash = calculate_hash(document_url)

        document = db.scalar(
            select(Document).where(
                Document.url_hash == url_hash
            )
        )

        content = (
            f"Human-verified support question:\n"
            f"{escalation.question}\n\n"
            f"Human-corrected answer:\n"
            f"{corrected_answer}"
        )

        content_hash = calculate_hash(content)

        # 2. Save document as inactive until indexing succeeds.
        if document is None:
            document = Document(
                url=document_url,
                url_hash=url_hash,
                title=(
                    f"Human-verified answer: "
                    f"{escalation.question[:150]}"
                ),
                content=content,
                content_hash=content_hash,
                last_modified=None,
                page_metadata={
                    "source": "human_feedback",
                    "escalation_id": escalation_id,
                },
                images=[],
                is_active=False,
                crawled_at=datetime.now(timezone.utc),
            )

            db.add(document)

        else:
            document.content = content
            document.content_hash = content_hash
            document.is_active = False
            document.crawled_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(document)

        # 3. Rebuild knowledge chunks.
        rebuild_chunks_for_documents(
            db,
            [document.id],
            include_inactive=True,
        )
        # 4. Generate embeddings.
        embedding_result = generate_and_store_embeddings(
            db,
            document_ids=[document.id],
        )

        # 5. Verify that all chunks have embeddings.
        from app.database.models import Chunk

        chunks = db.scalars(
            select(Chunk).where(
                Chunk.document_id == document.id
            )
        ).all()

        if not chunks or any(
            not chunk.embedding for chunk in chunks
        ):
            raise RuntimeError(
                "Knowledge indexing is incomplete."
            )

        # 6. Activate knowledge only after successful indexing.
        document.is_active = True

        escalation.status = "resolved"
        escalation.resolved_at = datetime.now(timezone.utc)

        db.commit()

        logger.info(
            "Human correction indexed: %s, embeddings: %s",
            escalation_id,
            embedding_result["embeddings_created"],
        )

        return EscalationResponse(
            id=escalation_id,
            status="resolved",
        )

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Failed to index human correction: %s",
            escalation_id,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Could not complete correction indexing. "
                "Check the escalation status and retry."
            ),
        ) from exc


@router.get("/escalations")
def list_escalations(
    status: str = "pending",
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """List questions requiring human review."""

    if status not in {"pending", "resolved", "all"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid escalation status.",
        )

    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 100.",
        )

    statement = select(Escalation)

    if status != "all":
        statement = statement.where(
            Escalation.status == status
        )

    statement = statement.order_by(
        Escalation.created_at.desc()
    ).limit(limit)

    escalations = db.scalars(statement).all()

    return {
        "count": len(escalations),
        "escalations": [
            {
                "id": item.escalation_id,
                "question": item.question,
                "reason": item.reason,
                "draft_answer": item.draft_answer,
                "corrected_answer": item.corrected_answer,
                "status": item.status,
                "created_at": item.created_at,
                "resolved_at": item.resolved_at,
            }
            for item in escalations
        ],
    }


@router.get("/escalations/{escalation_id}")
def get_escalation(
    escalation_id: str,
    db: Session = Depends(get_db),
):
    """Retrieve an individual escalation."""

    item = db.scalar(
        select(Escalation).where(
            Escalation.escalation_id == escalation_id
        )
    )

    if item is None:
        raise HTTPException(
            status_code=404,
            detail="Escalation not found.",
        )

    return {
        "id": item.escalation_id,
        "question": item.question,
        "reason": item.reason,
        "draft_answer": item.draft_answer,
        "corrected_answer": item.corrected_answer,
        "status": item.status,
        "created_at": item.created_at,
        "resolved_at": item.resolved_at,
    }
