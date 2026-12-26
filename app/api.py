"""The JSON API. The rules live in jobs.py, resumes.py and auth.py."""

from collections.abc import Sequence
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Request, UploadFile
from fastapi.responses import FileResponse

from app import auth, files, jobs, resumes
from app.auth import CurrentUser
from app.db import Db
from app.models import Job, Resume, User
from app.schemas import (
    ErrorOut,
    IdInPath,
    JobEdit,
    JobIn,
    JobOut,
    LogIn,
    ResumeLabel,
    ResumeOut,
    SignUp,
    StatusIn,
    UserOut,
)

router = APIRouter(
    responses={
        "4XX": {
            "model": ErrorOut,
            "description": "400 bad input, 401 not signed in, 403 not yours, "
            "409 against the rules or already saved",
        }
    }
)


# --- Accounts ---


@router.post("/auth/signup", status_code=201, response_model=UserOut)
def sign_up(data: SignUp, request: Request, db: Db) -> User:
    user = auth.create_user(db, data)
    auth.sign_in(request, user)
    return user


@router.post("/auth/login", response_model=UserOut)
def log_in(data: LogIn, request: Request, db: Db) -> User:
    user = auth.check_login(db, data)
    auth.sign_in(request, user)
    return user


@router.post("/auth/logout", status_code=204)
def log_out(request: Request, user: CurrentUser) -> None:
    auth.sign_out(request)


# --- Resumes ---


@router.post("/resumes", status_code=201, response_model=ResumeOut)
def upload_resume(
    label: Annotated[ResumeLabel, Form()], file: UploadFile, user: CurrentUser, db: Db
) -> Resume:
    """Add a PDF or DOCX file of up to 5 MB to your library."""
    return resumes.add_resume(db, user, label, file)


@router.get("/resumes", response_model=list[ResumeOut])
def list_resumes(user: CurrentUser, db: Db) -> Sequence[Resume]:
    """Your library, newest first, with the applied jobs that use each file."""
    return resumes.list_resumes(db, user)


@router.get(
    "/resumes/{resume_id}/file",
    response_class=FileResponse,
    responses={200: {"description": "The file itself, as an attachment"}},
)
def download_resume(resume_id: IdInPath, user: CurrentUser, db: Db) -> FileResponse:
    resume = resumes.find_resume(db, user, resume_id)
    return FileResponse(
        files.locate(resume.storage_path),
        media_type=resume.content_type,
        filename=files.download_name(resume.original_filename, resume.storage_path),
        headers={
            # Save the file, and never show it or guess what else it might be.
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/resumes/{resume_id}", status_code=204)
def delete_resume(resume_id: IdInPath, user: CurrentUser, db: Db) -> None:
    """Delete a resume that no applied job uses."""
    resumes.delete_resume(db, user, resume_id)


# --- Jobs ---


@router.post("/jobs", status_code=201, response_model=JobOut)
def create_job(data: JobIn, user: CurrentUser, db: Db) -> Job:
    """Save a draft. The link and the resume can wait."""
    return jobs.create_job(db, user, data)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    user: CurrentUser, db: Db, view: Literal["open", "history"] = "open"
) -> Sequence[Job]:
    """Open is draft, applied and replied. History is rejected and closed."""
    return jobs.list_jobs(db, user, jobs.OPEN if view == "open" else jobs.HISTORY)


@router.patch("/jobs/{job_id}", response_model=JobOut)
def edit_job(job_id: IdInPath, data: JobEdit, user: CurrentUser, db: Db) -> Job:
    """Change any field of a draft. Once a job is applied, only its note."""
    return jobs.edit_job(db, user, job_id, data)


@router.post("/jobs/{job_id}/status", response_model=JobOut)
def move_job(job_id: IdInPath, data: StatusIn, user: CurrentUser, db: Db) -> Job:
    """Take a job one step further."""
    return jobs.move_job(db, user, job_id, data.status)
