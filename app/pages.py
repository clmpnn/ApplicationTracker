"""The HTML pages. They work without JavaScript and share their rules with the API."""

import hashlib
from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any, NamedTuple, TypeVar

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import auth, demo, jobs, recovery, resumes
from app.auth import CurrentUser, MaybeUser
from app.config import settings
from app.db import Db
from app.errors import (
    AppError,
    BadInput,
    Conflict,
    Forbidden,
    NotSignedIn,
    Unavailable,
)
from app.models import Job, JobStatus, User
from app.schemas import (
    ForgotPassword,
    IdInPath,
    JobEdit,
    JobIn,
    LogIn,
    ResetPassword,
    ResumeLabel,
    SignUp,
    StatusIn,
    field_errors,
)

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
STATIC_FILES = Path(__file__).parent / "static"

PAGE_HEADERS = {
    # Pressing Back after signing out, or after marking a job applied, reloads the
    # page instead of showing an old copy.
    "Cache-Control": "no-store",
    # Load nothing from other sites, run no inline scripts, allow no framing.
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; "
        "img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
}


def utc_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def utc_day(value: datetime) -> str:
    """Show a day as Dec 27, 2026. page.js corrects it for the reader's time zone."""
    value = value.astimezone(UTC)
    return f"{value:%b} {value.day}, {value.year}"


def file_size(size_bytes: int) -> str:
    """Show a size as 412 bytes, 184 KB or 2.4 MB."""
    if size_bytes < 1024:
        return f"{size_bytes} bytes"
    if size_bytes < 1024 * 1024:
        return f"{round(size_bytes / 1024)} KB"
    return f"{size_bytes / 1024 / 1024:.1f} MB"


def static_url(name: str) -> str:
    """Return the address of a static file, with a code that depends on its content.

    Browsers keep these files for a while. A changed one gets a new address, so
    nobody sees a new page with an old stylesheet.
    """
    content = (STATIC_FILES / name).read_bytes()
    return f"/static/{name}?v={hashlib.sha256(content).hexdigest()[:8]}"


templates.env.globals.update(static_url=static_url, max_file_mb=settings.max_file_mb)
templates.env.filters.update(utc_iso=utc_iso, utc_day=utc_day, file_size=file_size)


def render(
    request: Request, template: str, status_code: int = 200, **context: Any
) -> Response:
    """Show a page, with the notice on top that the step before may have left."""
    context.setdefault("notice", request.session.pop("notice", ""))
    return templates.TemplateResponse(
        request, template, context, status_code=status_code, headers=PAGE_HEADERS
    )


def redirect(path: str, request: Request | None = None, notice: str = "") -> Response:
    """Go to another page, and let it say that something worked.

    The notice travels in the signed cookie and not in the address, so nobody can
    send a link to a page that says something untrue.
    """
    if request and notice:
        request.session["notice"] = notice
    return RedirectResponse(path, status_code=303)


ERROR_TITLES = {
    400: "That did not work",
    403: "This is not yours",
    404: "There is no such page",
    409: "This is not possible right now",
    500: "Something is missing",
}


def error_page(request: Request, status_code: int, detail: str) -> Response:
    title = ERROR_TITLES.get(status_code, HTTPStatus(status_code).phrase)
    return render(request, "error.html", status_code, title=title, detail=detail)


async def read_form(request: Request) -> dict[str, str]:
    form = await request.form()
    return {name: value for name, value in form.items() if isinstance(value, str)}


# On every page that changes something, the form comes before Db and CurrentUser.
# It is then read completely before the account is locked, so a slow upload does
# not hold anything up.
FormFields = Annotated[dict[str, str], Depends(read_form)]

Model = TypeVar("Model", bound=BaseModel)


def check_form(
    model: type[Model], form: Mapping[str, Any]
) -> tuple[Model | None, dict[str, str]]:
    """Return the checked data, or None and one message per wrong field."""
    try:
        return model.model_validate(form), {}
    except ValidationError as error:
        return None, field_errors(
            [{**item, "loc": ("body", *item["loc"])} for item in error.errors()]
        )


# --- Sign in / sign up ---


@router.get("/")
def home() -> Response:
    return redirect("/open")


@router.get("/signup")
def sign_up_page(request: Request, user: MaybeUser) -> Response:
    if user:
        return redirect("/open")
    if settings.sign_up == "closed":
        return redirect("/login", request, auth.SIGN_UP_IS_CLOSED)
    return render(request, "sign_up.html", form={}, errors={})


@router.post("/signup")
def sign_up(request: Request, form: FormFields, db: Db) -> Response:
    if settings.sign_up == "closed":  # since the page was opened
        return redirect("/login", request, auth.SIGN_UP_IS_CLOSED)
    data, errors = check_form(SignUp, form)
    status_code = 400
    if data:
        try:
            auth.sign_in(request, auth.create_user(db, data))
            return redirect("/open")
        except Conflict as error:
            errors, status_code = {"email": error.detail}, error.status_code
    return render(request, "sign_up.html", status_code, form=form, errors=errors)


def show_log_in(
    request: Request,
    status_code: int = 200,
    *,
    form: Mapping[str, str],
    errors: Mapping[str, str],
) -> Response:
    return render(
        request,
        "log_in.html",
        status_code,
        form=form,
        errors=errors,
        can_sign_up=settings.sign_up == "open",
        can_reset=settings.can_send_mail,
        site_url=settings.app_url,
    )


@router.get("/login")
def log_in_page(request: Request, user: MaybeUser) -> Response:
    if user:
        return redirect("/open")
    return show_log_in(request, form={}, errors={})


@router.post("/login")
def log_in(request: Request, form: FormFields, db: Db) -> Response:
    data, errors = check_form(LogIn, form)
    status_code = 400
    if data:
        try:
            auth.sign_in(request, auth.check_login(db, data))
            return redirect("/open")
        except NotSignedIn as error:
            errors, status_code = {"password": error.detail}, error.status_code
    return show_log_in(request, status_code, form=form, errors=errors)


@router.post("/demo")
def try_the_demo(request: Request, db: Db) -> Response:
    auth.sign_in(request, demo.start_demo(db))
    notice = (
        "This demo is yours alone, so change anything you like. It is gone in a day."
    )
    return redirect("/open", request, notice)


# --- Forgot password ---


def show_forgot(
    request: Request,
    status_code: int = 200,
    *,
    form: Mapping[str, str],
    errors: Mapping[str, str],
    **context: Any,
) -> Response:
    context |= {"form": form, "errors": errors}
    return render(request, "forgot_password.html", status_code, **context)


@router.get("/forgot-password")
def forgot_password_page(request: Request) -> Response:
    errors = {} if settings.can_send_mail else {"email": recovery.NO_MAIL}
    return show_forgot(request, form={}, errors=errors)


@router.post("/forgot-password")
def forgot_password(request: Request, form: FormFields, db: Db) -> Response:
    data, errors = check_form(ForgotPassword, form)
    status_code = 400
    if data:
        try:
            told = recovery.send_link(db, data.email)
            return redirect("/forgot-password", request, told)
        except Unavailable as error:
            errors, status_code = {"email": error.detail}, error.status_code
    return show_forgot(request, status_code, form=form, errors=errors)


def show_reset(
    request: Request,
    db: Session,
    token: str,
    status_code: int = 200,
    errors: Mapping[str, str] | None = None,
) -> Response:
    """Show the page that a link leads to, or offer a new link if it is no good."""
    try:
        email = recovery.find_user(db, token).email
    except Forbidden as error:
        return show_forgot(
            request, error.status_code, form={}, errors={}, notice=error.detail
        )
    context = {"token": token, "email": email, "errors": errors or {}}
    return render(request, "reset_password.html", status_code, **context)


@router.get("/reset-password")
def reset_password_page(request: Request, db: Db, token: str = "") -> Response:
    return show_reset(request, db, token)


@router.post("/reset-password")
def reset_password(request: Request, form: FormFields, db: Db) -> Response:
    token = form.get("token", "")
    data, errors = check_form(ResetPassword, {"token": token, **form})
    if data is None:
        return show_reset(request, db, token, 400, errors)
    try:
        recovery.reset_password(db, token, data.new_password)
    except Forbidden:
        return show_reset(request, db, token)
    auth.sign_out(request)
    return redirect("/login", request, "Password changed. Sign in with the new one.")


# --- Sign out ---


@router.post("/logout")
def log_out(request: Request, user: CurrentUser) -> Response:
    auth.sign_out(request)
    return redirect("/login")


# --- Open jobs and history ---


@router.get("/open")
def open_page(request: Request, db: Db, user: CurrentUser) -> Response:
    return render(request, "open.html", jobs=jobs.list_jobs(db, user, jobs.OPEN))


@router.get("/history")
def history_page(request: Request, db: Db, user: CurrentUser) -> Response:
    return render(request, "history.html", jobs=jobs.list_jobs(db, user, jobs.HISTORY))


# --- One job: a form while it is a draft, a receipt once it is applied ---


def read_job(form: Mapping[str, str]) -> dict[str, str | None]:
    """Take the fields of a job from a form.

    A form sends an empty link or resume as "", which here means "none yet". In the
    API that is null, and "" is a mistake. It also sends every line break in a note
    as two characters.
    """
    fields: dict[str, str | None] = {
        name: form[name].replace("\r\n", "\n")
        for name in JobIn.model_fields
        if name in form
    }
    for name in {"apply_url", "resume_id"} & fields.keys():
        fields[name] = form[name].strip() or None
    return fields


def show_draft(
    request: Request,
    db: Session,
    user: User,
    job: Job | None,
    status_code: int = 200,
    *,
    form: Mapping[str, Any],
    errors: Mapping[str, str] | None = None,
    **context: Any,
) -> Response:
    """Show the form for a draft, a new one if job is None."""
    return render(
        request,
        "draft.html",
        status_code,
        job=job,
        form=form,
        errors=errors or {},
        library=resumes.list_resumes(db, user),
        **context,
    )


def show_refused_draft(
    request: Request,
    db: Session,
    user: User,
    job: Job | None,
    form: Mapping[str, Any],
    data: JobIn | JobEdit,
    error: AppError,
) -> Response:
    """Show the form again, with what was typed and the reason next to its field."""
    errors, same_link = error.fields, None
    if isinstance(error, Forbidden):  # deleted in another tab, most likely
        gone = "This resume is no longer here. Choose another, or upload it again."
        errors = {"resume_id": gone}
    elif isinstance(error, Conflict) and data.apply_url:
        errors = {"apply_url": error.detail}
        same_link = jobs.find_by_link(db, user, data.apply_url)
    return show_draft(
        request,
        db,
        user,
        job,
        error.status_code,
        form=form,
        errors=errors,
        same_link=same_link,
    )


def show_receipt(
    request: Request,
    db: Session,
    job: Job,
    status_code: int = 200,
    *,
    note: str,
    errors: Mapping[str, str],
    **context: Any,
) -> Response:
    return render(
        request,
        "receipt.html",
        status_code,
        job=job,
        note=note,
        errors=errors,
        next_statuses=jobs.NEXT_STATUSES[job.status],
        events=jobs.list_events(db, job),
        **context,
    )


@router.get("/new")
def new_job_page(request: Request, db: Db, user: CurrentUser) -> Response:
    return show_draft(request, db, user, None, form={})


@router.post("/new")
def add_job(request: Request, form: FormFields, db: Db, user: CurrentUser) -> Response:
    data, errors = check_form(JobIn, read_job(form))
    if data is None:
        return show_draft(request, db, user, None, 400, form=form, errors=errors)
    apply = "apply" in form
    try:
        job = jobs.create_job(db, user, data, apply=apply)
    except (BadInput, Conflict, Forbidden) as error:
        return show_refused_draft(request, db, user, None, form, data, error)
    if apply:
        return redirect(f"/job/{job.id}")
    return redirect("/open", request, f"Draft saved: {job.role} at {job.company}.")


@router.get("/job/{job_id}")
def job_page(request: Request, job_id: IdInPath, db: Db, user: CurrentUser) -> Response:
    job = jobs.find_job(db, user, job_id)
    if job.status == JobStatus.DRAFT:
        form = {name: getattr(job, name) or "" for name in JobIn.model_fields}
        return show_draft(request, db, user, job, form=form)
    return show_receipt(request, db, job, note=job.note, errors={})


@router.post("/job/{job_id}")
def edit_job(
    request: Request, job_id: IdInPath, form: FormFields, db: Db, user: CurrentUser
) -> Response:
    """Save a draft, or the note of an applied job."""
    job = jobs.find_job(db, user, job_id)
    was_draft = job.status == JobStatus.DRAFT
    data, errors = check_form(JobEdit, read_job(form))
    if data is None and was_draft:
        return show_draft(request, db, user, job, 400, form=form, errors=errors)
    if data is None:
        note = form.get("note", "")
        return show_receipt(request, db, job, 400, note=note, errors=errors)
    apply = "apply" in form
    try:
        job = jobs.edit_job(db, user, job_id, data, apply=apply)
    except (BadInput, Conflict, Forbidden) as error:
        if was_draft:
            return show_refused_draft(request, db, user, job, form, data, error)
        return show_receipt(
            request,
            db,
            job,
            error.status_code,
            note=form.get("note", job.note),
            errors={},
            notice=error.detail,
        )
    if apply:
        return redirect(f"/job/{job.id}")
    if was_draft:
        return redirect("/open", request, f"Draft saved: {job.role} at {job.company}.")
    return redirect(f"/job/{job.id}", request, "Note saved.")


@router.post("/job/{job_id}/status")
def move_job(
    request: Request, job_id: IdInPath, form: FormFields, db: Db, user: CurrentUser
) -> Response:
    data, errors = check_form(StatusIn, {"status": form.get("status", "")})
    if data is None:
        raise BadInput(errors["status"])
    job = jobs.move_job(db, user, job_id, data.status)
    notice = "Moved to History." if job.status in jobs.HISTORY else ""
    return redirect(f"/job/{job.id}", request, notice)


# --- Resumes ---


class Upload(NamedTuple):
    label: str
    file: UploadFile | None
    problem: str = ""  # why the request was not read to its end


async def read_upload(request: Request) -> AsyncIterator[Upload]:
    try:
        form = await request.form()
    except HTTPException as error:
        yield Upload(label="", file=None, problem=error.detail)
        return
    label, file = form.get("label"), form.get("file")
    try:
        yield Upload(
            label=label if isinstance(label, str) else "",
            # A browser sends a file without a name when none was chosen.
            file=file if isinstance(file, UploadFile) and file.filename else None,
        )
    finally:
        await form.close()


class LabelForm(BaseModel):
    label: ResumeLabel


def show_library(
    request: Request,
    db: Session,
    user: User,
    status_code: int = 200,
    *,
    label: str = "",
    errors: Mapping[str, str] | None = None,
) -> Response:
    return render(
        request,
        "library.html",
        status_code,
        library=resumes.list_resumes(db, user),
        form={"label": label},
        errors=errors or {},
    )


@router.get("/library")
def library_page(request: Request, db: Db, user: CurrentUser) -> Response:
    return show_library(request, db, user)


@router.post("/library")
def upload_resume(
    request: Request,
    upload: Annotated[Upload, Depends(read_upload)],
    db: Db,
    user: CurrentUser,
) -> Response:
    if upload.problem:
        return show_library(request, db, user, 400, errors={"file": upload.problem})
    data, errors = check_form(LabelForm, {"label": upload.label})
    if upload.file is None:
        errors["file"] = "Choose a .pdf or .docx file."
    if data is None or upload.file is None:
        return show_library(request, db, user, 400, label=upload.label, errors=errors)
    try:
        resume = resumes.add_resume(db, user, data.label, upload.file)
    except BadInput as error:
        return show_library(
            request, db, user, 400, label=upload.label, errors=error.fields
        )
    return redirect("/library", request, f"Saved {resume.label}.")


@router.post("/library/{resume_id}/delete")
def delete_resume(
    request: Request, resume_id: IdInPath, db: Db, user: CurrentUser
) -> Response:
    resumes.delete_resume(db, user, resume_id)
    return redirect("/library", request, "Resume deleted.")
