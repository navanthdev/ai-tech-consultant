from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import BackgroundTasks, HTTPException

import app.api.routes.ingestion as route


SITEMAP_URL = "https://example.com/sitemap.xml"

ARTICLE_A = "https://example.com/articles/article-a"
ARTICLE_B = "https://example.com/articles/article-b"


def test_job_recovery():

    response = route.ingest(
        route.IngestRequest(
            sitemap_url=SITEMAP_URL,
            max_pages=2,
        ),
        BackgroundTasks(),
    )

    job_id = response.job_id

    try:
        # 1. Verify initial job status.

        status = route.get_ingestion_status(job_id)

        assert status["status"] == "pending"
        assert status["processed"] == 0
        assert status["checkpoint_url"] is None

        print("PASS: Job created successfully")

        # 2. Simulate successful article followed by failure.

        def first_run(*args, **kwargs):

            assert kwargs["resume_after_url"] is None

            kwargs["progress_callback"](ARTICLE_A, 2)

            return SimpleNamespace(
                discovered=2,
                failures=[
                    SimpleNamespace(error="HTTP 503")
                ],
            )

        with patch.object(
            route,
            "ingest_sitemap",
            side_effect=first_run,
        ):
            route.run_ingestion_job(
                job_id,
                SITEMAP_URL,
                2,
            )

        status = route.get_ingestion_status(job_id)

        assert status["status"] == "completed_with_errors"
        assert status["processed"] == 1
        assert status["failed"] == 1
        assert status["checkpoint_url"] == ARTICLE_A

        print("PASS: Failure recorded correctly")
        print("PASS: Checkpoint persisted")

        # 3. Resume the same job.

        response = route.resume_ingestion(
            job_id,
            BackgroundTasks(),
            route.IngestRequest(
                sitemap_url=SITEMAP_URL,
                max_pages=2,
            ),
        )

        assert response.job_id == job_id
        assert response.status == "pending"

        status = route.get_ingestion_status(job_id)

        assert status["processed"] == 1
        assert status["checkpoint_url"] == ARTICLE_A

        print("PASS: Resume preserved previous progress")

        # 4. Prevent duplicate resume requests.

        with pytest.raises(HTTPException) as error:

            route.resume_ingestion(
                job_id,
                BackgroundTasks(),
            )

        assert error.value.status_code == 409

        print("PASS: Duplicate resume prevented")

        # 5. Simulate successful resumed ingestion.

        def second_run(*args, **kwargs):

            assert kwargs["resume_after_url"] == ARTICLE_A

            kwargs["progress_callback"](ARTICLE_B, 2)

            return SimpleNamespace(
                discovered=2,
                failures=[],
            )

        with patch.object(
            route,
            "ingest_sitemap",
            side_effect=second_run,
        ):
            route.run_ingestion_job(
                job_id,
                SITEMAP_URL,
                2,
            )

        status = route.get_ingestion_status(job_id)

        assert status["status"] == "completed"
        assert status["processed"] == 2
        assert status["checkpoint_url"] == ARTICLE_B
        assert status["error_message"] is None
        assert status["failed"] == 1

        print("PASS: Resumed job completed")
        print("PASS: Total processed count preserved")

        # 6. Prevent duplicate worker execution.

        with patch.object(
            route,
            "ingest_sitemap",
        ) as mock_ingestion:

            route.run_ingestion_job(
                job_id,
                SITEMAP_URL,
                2,
            )

            mock_ingestion.assert_not_called()

        print("PASS: Duplicate execution prevented")

    finally:

        # Delete only the temporary test job.

        db = route.SessionLocal()

        try:
            db.query(route.IngestionJob).filter(
                route.IngestionJob.job_id == job_id
            ).delete()

            db.commit()

        finally:
            db.close()

        print("PASS: Temporary test record cleaned up")