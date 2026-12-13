"""Schedule periodic knowledge-base ingestion."""

import logging
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import SessionLocal
from app.database.models import IngestionJob
from app.api.routes.ingestion import run_ingestion_job

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


def run_scheduled_ingestion() -> None:
    """Create and execute a daily ingestion job."""

    db: Session = SessionLocal()
    job_id = str(uuid4())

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

        logger.info(
            "Daily ingestion job created: %s",
            job_id,
        )

    except Exception:
        db.rollback()
        logger.exception(
            "Could not create scheduled ingestion job"
        )
        return

    finally:
        db.close()

    try:
        logger.info(
            "Starting scheduled ingestion: job=%s max_pages=%s",
            job_id,
            settings.scheduled_crawl_max_pages,
        )

        run_ingestion_job(
            job_id,
            settings.sitemap_url,
            settings.scheduled_crawl_max_pages,
        )

        logger.info(
            "Scheduled ingestion execution finished: %s",
            job_id,
        )

    except Exception:
        logger.exception(
            "Scheduled ingestion execution failed: %s",
            job_id,
        )


def start() -> None:
    """Start the daily ingestion scheduler."""

    if scheduler.running:
        logger.info("Scheduler is already running")
        return

    scheduler.add_job(
        run_scheduled_ingestion,
        trigger="cron",
        hour=2,
        minute=0,
        id="daily_knowledge_ingestion",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )

    scheduler.start()

    job = scheduler.get_job(
        "daily_knowledge_ingestion"
    )

    logger.info(
        "Daily scheduler started. Next execution: %s",
        job.next_run_time,
    )


def stop() -> None:
    """Stop the scheduler."""

    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")