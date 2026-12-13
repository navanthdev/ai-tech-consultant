
"""Start, monitor and resume sitemap ingestion jobs."""

import logging
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import SessionLocal
from app.database.models import IngestionJob
from app.services.ingestion_service import ingest_sitemap

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ingestion"])


class IngestRequest(BaseModel):
    sitemap_url: str | None = None
    max_pages: int | None = Field(default=None, ge=0)


class IngestResponse(BaseModel):
    job_id: str
    status: str


def run_ingestion_job(
    job_id: str,
    sitemap_url: str,
    max_pages: int | None = None,
) -> None:
    """Execute ingestion and persist successful checkpoints."""

    db: Session = SessionLocal()

    try:
        # -------------------------------------------------
        # ACQUIRE JOB
        # -------------------------------------------------

        job = (
            db.query(IngestionJob)
            .filter(IngestionJob.job_id == job_id)
            .with_for_update()
            .first()
        )

        if job is None:
            logger.error("Ingestion job not found: %s", job_id)
            return

        # Prevent duplicate background execution.
        if job.status != "pending":
            logger.warning(
                "Job %s cannot start from status %s",
                job_id,
                job.status,
            )
            return

        job.status = "running"
        db.commit()

        # -------------------------------------------------
        # RECOVER CHECKPOINT
        # -------------------------------------------------

        db.refresh(job)
        resume_after_url = job.checkpoint_url

        logger.info(
            "Starting job=%s checkpoint=%s",
            job_id,
            resume_after_url or "BEGINNING",
        )

        processed_this_run = 0

        # -------------------------------------------------
        # SAVE CHECKPOINT
        # -------------------------------------------------

        def save_checkpoint(
            url: str,
            processed_in_this_run: int,
        ) -> None:
            """Persist progress after successful indexing."""

            nonlocal processed_this_run

            current_job = (
                db.query(IngestionJob)
                .filter(IngestionJob.job_id == job_id)
                .with_for_update()
                .first()
            )

            if current_job is None:
                raise RuntimeError(
                    "Ingestion job disappeared"
                )

            if current_job.status != "running":
                raise RuntimeError(
                    "Ingestion job is no longer running"
                )

            current_job.checkpoint_url = url

            current_job.processed += 1
            processed_this_run += 1

            db.commit()

            logger.info(
                "Checkpoint saved: job=%s processed_total=%s "
                "processed_this_run=%s url=%s",
                job_id,
                current_job.processed,
                processed_this_run,
                url,
            )

        # -------------------------------------------------
        # EXECUTE INGESTION
        # -------------------------------------------------

        effective_max_pages = (
            settings.crawl_max_pages
            if max_pages is None
            else max_pages
        )

        with httpx.Client(
            timeout=settings.crawl_timeout_seconds,
            follow_redirects=True,
        ) as client:

            report = ingest_sitemap(
                sitemap_url,
                client,
                db,
                user_agent=settings.user_agent,
                max_pages=effective_max_pages,
                delay_seconds=settings.crawl_delay_seconds,
                max_retries=settings.crawl_max_retries,
                progress_callback=save_checkpoint,
                resume_after_url=resume_after_url,
            )

        # -------------------------------------------------
        # FINALIZE JOB
        # -------------------------------------------------

        job = (
            db.query(IngestionJob)
            .filter(IngestionJob.job_id == job_id)
            .with_for_update()
            .first()
        )

        if job is None:
            raise RuntimeError(
                "Ingestion job disappeared during finalization"
            )

        job.discovered = report.discovered
        job.failed += len(report.failures)

        if report.failures:
            job.status = "completed_with_errors"
            job.error_message = report.failures[0].error
        else:
            job.status = "completed"
            job.error_message = None

        db.commit()

        logger.info(
            "Job completed: id=%s status=%s processed_this_run=%s",
            job_id,
            job.status,
            processed_this_run,
        )

    except Exception as error:
        db.rollback()

        try:
            job = (
                db.query(IngestionJob)
                .filter(IngestionJob.job_id == job_id)
                .with_for_update()
                .first()
            )

            if job and job.status == "running":
                job.status = "failed"
                job.error_message = str(error)
                db.commit()

        except Exception:
            db.rollback()
            logger.exception(
                "Could not update failed job status: %s",
                job_id,
            )

        logger.exception(
            "Ingestion job failed: %s",
            job_id,
        )

    finally:
        db.close()


@router.post(
    "/ingest",
    response_model=IngestResponse,
)
def ingest(
    body: IngestRequest,
    background_tasks: BackgroundTasks,
) -> IngestResponse:
    """Create a new ingestion job."""

    sitemap_url = (
        body.sitemap_url or settings.sitemap_url
    )

    if not sitemap_url:
        raise HTTPException(
            status_code=400,
            detail="Sitemap URL is required",
        )

    job_id = str(uuid4())

    db = SessionLocal()

    try:
        job = IngestionJob(
            job_id=job_id,
            status="pending",
            discovered=0,
            processed=0,
            failed=0,
            checkpoint_url=None,
        )

        db.add(job)
        db.commit()

        background_tasks.add_task(
            run_ingestion_job,
            job_id,
            sitemap_url,
            body.max_pages,
        )

        return IngestResponse(
            job_id=job_id,
            status="pending",
        )

    except Exception as error:
        db.rollback()

        logger.exception(
            "Could not create ingestion job"
        )

        raise HTTPException(
            status_code=500,
            detail="Could not start ingestion job",
        ) from error

    finally:
        db.close()


@router.get("/ingest/{job_id}")
def get_ingestion_status(job_id: str):
    """Get ingestion progress and checkpoint."""

    db = SessionLocal()

    try:
        job = (
            db.query(IngestionJob)
            .filter(IngestionJob.job_id == job_id)
            .first()
        )

        if job is None:
            raise HTTPException(
                status_code=404,
                detail="Ingestion job not found",
            )

        return {
            "job_id": job.job_id,
            "status": job.status,
            "discovered": job.discovered,
            "processed": job.processed,
            "failed": job.failed,
            "checkpoint_url": job.checkpoint_url,
            "error_message": job.error_message,
        }

    finally:
        db.close()


@router.post(
    "/ingest/{job_id}/resume",
    response_model=IngestResponse,
)
def resume_ingestion(
    job_id: str,
    background_tasks: BackgroundTasks,
    body: IngestRequest | None = None,
) -> IngestResponse:
    """Resume a failed or completed ingestion job."""

    db = SessionLocal()

    try:
        job = (
            db.query(IngestionJob)
            .filter(IngestionJob.job_id == job_id)
            .with_for_update()
            .first()
        )

        if job is None:
            raise HTTPException(
                status_code=404,
                detail="Ingestion job not found",
            )

        if job.status in {"running", "pending"}:
            raise HTTPException(
                status_code=409,
                detail="Ingestion job is already running or queued",
            )

        if job.status not in {
            "failed",
            "completed_with_errors",
            "completed",
        }:
            raise HTTPException(
                status_code=409,
                detail="Ingestion job cannot be resumed",
            )

        sitemap_url = settings.sitemap_url
        max_pages = None

        if body is not None:

            if body.sitemap_url:
                supplied_url = body.sitemap_url.strip()

                if supplied_url.lower() == "string":
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid sitemap URL",
                    )

                sitemap_url = supplied_url

            max_pages = body.max_pages

        if not sitemap_url:
            raise HTTPException(
                status_code=400,
                detail="Sitemap URL is required",
            )

        # Preserve processed count and checkpoint.
        job.status = "pending"
        job.error_message = None

        db.commit()

        background_tasks.add_task(
            run_ingestion_job,
            job_id,
            sitemap_url,
            max_pages,
        )

        return IngestResponse(
            job_id=job_id,
            status="pending",
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception as error:
        db.rollback()

        logger.exception(
            "Could not resume ingestion job"
        )

        raise HTTPException(
            status_code=500,
            detail="Could not resume ingestion job",
        ) from error

    finally:
        db.close()
