import os
import json
import uuid
import mysql.connector

from datetime import datetime, timezone
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()


@contextmanager
def get_connection():

    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME", "meeting_to_scope")
    )

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def initialize_db():

    with get_connection() as conn:

        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id VARCHAR(36) PRIMARY KEY,
                project_name VARCHAR(255) NOT NULL,
                result_json JSON NOT NULL,
                approval_status VARCHAR(30) NOT NULL
                    DEFAULT 'pending_approval',
                created_at VARCHAR(40) NOT NULL,
                approved_at VARCHAR(40),
                approved_by VARCHAR(255)
            )
        """)

        cursor.close()


def save_project(result: dict) -> str:

    initialize_db()

    project_id = str(uuid.uuid4())

    scope = result.get(
        "revised_scope",
        result.get("scope", {})
    )

    project_name = scope.get(
        "project_name",
        "Untitled Project"
    )

    created_at = datetime.now(
        timezone.utc
    ).isoformat()

    with get_connection() as conn:

        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO projects (
                id,
                project_name,
                result_json,
                approval_status,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s)
        """, (
            project_id,
            project_name,
            json.dumps(result),
            "pending_approval",
            created_at
        ))

        cursor.close()

    return project_id


def get_project(project_id: str) -> dict:

    initialize_db()

    with get_connection() as conn:

        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM projects WHERE id = %s",
            (project_id,)
        )

        project = cursor.fetchone()

        cursor.close()

    if project is None:
        raise ValueError("Project not found")

    project["result"] = json.loads(
        project.pop("result_json")
    )

    return project


def approve_project(
    project_id: str,
    approved_by: str
) -> dict:

    initialize_db()

    if not approved_by.strip():
        raise ValueError("Reviewer name is required")

    approved_at = datetime.now(
        timezone.utc
    ).isoformat()

    with get_connection() as conn:

        cursor = conn.cursor()

        cursor.execute("""
            UPDATE projects
            SET approval_status = 'approved',
                approved_at = %s,
                approved_by = %s
            WHERE id = %s
            AND approval_status = 'pending_approval'
        """, (
            approved_at,
            approved_by.strip(),
            project_id
        ))

        updated = cursor.rowcount

        cursor.close()

        if updated == 0:
            raise ValueError(
                "Project not found or already reviewed"
            )

    return get_project(project_id)


def reject_project(project_id: str) -> dict:

    initialize_db()

    with get_connection() as conn:

        cursor = conn.cursor()

        cursor.execute("""
            UPDATE projects
            SET approval_status = 'rejected'
            WHERE id = %s
            AND approval_status = 'pending_approval'
        """, (project_id,))

        updated = cursor.rowcount

        cursor.close()

        if updated == 0:
            raise ValueError(
                "Project not found or already reviewed"
            )

    return get_project(project_id)


def get_client_proposal(project_id: str) -> dict:

    project = get_project(project_id)

    if project["approval_status"] != "approved":
        raise PermissionError(
            "Human approval is required before "
            "releasing the client proposal"
        )

    proposal = dict(project["result"]["proposal"])

    proposal["approval_status"] = "approved"
    proposal["approved_by"] = project["approved_by"]
    proposal["approved_at"] = project["approved_at"]

    return proposal