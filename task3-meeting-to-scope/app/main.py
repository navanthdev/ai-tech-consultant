from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.workflows.scope_workflow import run as run_scope
from app.workflows.followup_workflow import run as run_followup
from app.services import project_store as store


app = FastAPI(
    title="Meeting to Scope Agent",
    version="1.0.0"
)


class MeetingRequest(BaseModel):
    transcript: str = Field(min_length=1)


class FollowupRequest(BaseModel):
    project_id: str
    transcript: str = Field(min_length=1)


class ApprovalRequest(BaseModel):
    approved_by: str = Field(min_length=1)


@app.get("/health")
def health():

    return {
        "status": "ok",
        "service": "meeting-to-scope"
    }


@app.post("/projects")
def create_project(request: MeetingRequest):

    if not request.transcript.strip():
        raise HTTPException(400, "Transcript is empty")

    result = run_scope(request.transcript)

    project_id = store.save_project(result)

    return {
        "project_id": project_id,
        "approval_status": "pending_approval"
    }


@app.get("/projects/{project_id}")
def get_project(project_id: str):

    try:
        return store.get_project(project_id)

    except ValueError as exc:
        raise HTTPException(404, str(exc))


@app.post("/followup")
def followup(request: FollowupRequest):

    if not request.transcript.strip():
        raise HTTPException(400, "Transcript is empty")

    try:
        original = store.get_project(request.project_id)

    except ValueError as exc:
        raise HTTPException(404, str(exc))

    original_result = original["result"]

    original_scope = original_result.get(
        "revised_scope",
        original_result.get("scope")
    )

    if not original_scope:
        raise HTTPException(400, "Original scope not found")

    result = run_followup(
        original_scope,
        request.transcript
    )

    result["parent_project_id"] = request.project_id

    project_id = store.save_project(result)

    return {
        "project_id": project_id,
        "parent_project_id": request.project_id,
        "approval_status": "pending_approval"
    }


@app.post("/projects/{project_id}/approve")
def approve(project_id: str, request: ApprovalRequest):

    try:
        return store.approve_project(
            project_id,
            request.approved_by
        )

    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/projects/{project_id}/reject")
def reject(project_id: str):

    try:
        return store.reject_project(project_id)

    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/projects/{project_id}/proposal")
def get_proposal(project_id: str):

    try:
        return store.get_client_proposal(project_id)

    except PermissionError as exc:
        raise HTTPException(403, str(exc))

    except ValueError as exc:
        raise HTTPException(404, str(exc))