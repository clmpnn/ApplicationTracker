"""The rules for jobs.

An applied job is a frozen receipt of what was sent. Its company, role, link and
resume never change again. The note can still be edited, and the status can only
move forward. No job is ever deleted, and there is no limit on how many there are.
"""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import conflict_if_refused
from app.errors import BadInput, Conflict, Forbidden
from app.links import normalize
from app.models import ONE_JOB_PER_LINK, Job, JobStatus, StatusEvent, User
from app.resumes import find_resume
from app.schemas import JobEdit, JobIn

NEXT_STATUSES: dict[str, tuple[JobStatus, ...]] = {
    JobStatus.DRAFT: (JobStatus.APPLIED,),
    JobStatus.APPLIED: (JobStatus.REPLIED, JobStatus.REJECTED, JobStatus.CLOSED),
    JobStatus.REPLIED: (JobStatus.REJECTED, JobStatus.CLOSED),
    JobStatus.REJECTED: (),
    JobStatus.CLOSED: (),
}

OPEN = (JobStatus.DRAFT, JobStatus.APPLIED, JobStatus.REPLIED)
HISTORY = (JobStatus.REJECTED, JobStatus.CLOSED)

# What was sent. This is what the lock protects.
RECEIPT = {"company", "role", "apply_url", "resume_id"}


def list_jobs(db: Session, user: User, statuses: Sequence[JobStatus]) -> Sequence[Job]:
    """Return all jobs with one of these statuses, newest first."""
    return db.scalars(
        select(Job)
        .where(Job.user_id == user.id, Job.status.in_(statuses))
        .order_by(Job.created_at.desc(), Job.id.desc())
    ).all()


def find_job(db: Session, user: User, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None or job.user_id != user.id:
        raise Forbidden("This job does not exist or is not yours.")
    return job


def find_by_link(db: Session, user: User, link: str) -> Job | None:
    """Return the job that already has this link, however it is spelled."""
    return db.scalar(
        select(Job).where(
            Job.user_id == user.id, Job.apply_url_normalized == normalize(link)
        )
    )


def list_events(db: Session, job: Job) -> Sequence[StatusEvent]:
    """Return every change of status, oldest first."""
    return db.scalars(
        select(StatusEvent).where(StatusEvent.job_id == job.id).order_by(StatusEvent.id)
    ).all()


def create_job(db: Session, user: User, data: JobIn, *, apply: bool = False) -> Job:
    """Save a new draft, or with apply=True mark it applied in the same step."""
    if data.resume_id is not None:
        find_resume(db, user, data.resume_id)
    job = Job(user_id=user.id, status=JobStatus.DRAFT, **data.model_dump())
    db.add(job)
    if apply:
        db.add(change_status(job, JobStatus.APPLIED))
    return save(db, job)


def edit_job(
    db: Session, user: User, job_id: int, data: JobEdit, *, apply: bool = False
) -> Job:
    """Change a job. Either all of it is allowed and saved, or nothing is."""
    job = find_job(db, user, job_id)
    changes = {
        name: value
        for name, value in data.model_dump(exclude_unset=True).items()
        if value != getattr(job, name)
    }
    if job.status != JobStatus.DRAFT and RECEIPT & changes.keys():
        raise Conflict(
            "This job is already applied, so its company, role, link and resume "
            "are locked."
        )
    if changes.get("resume_id") is not None:
        find_resume(db, user, changes["resume_id"])
    for name, value in changes.items():
        setattr(job, name, value)
    if apply:
        db.add(change_status(job, JobStatus.APPLIED))
    return save(db, job)


def move_job(db: Session, user: User, job_id: int, to_status: JobStatus) -> Job:
    job = find_job(db, user, job_id)
    db.add(change_status(job, to_status))
    return save(db, job)


def change_status(job: Job, to_status: JobStatus) -> StatusEvent:
    """Take a job one step further, and return the event that records it.

    A refused step raises an error, so it leaves no event behind.
    """
    if to_status == job.status:
        raise Conflict(f"This job is already {job.status}.")
    if to_status not in NEXT_STATUSES[job.status]:
        raise Conflict(f"This job is {job.status}, so it cannot become {to_status}.")
    if to_status == JobStatus.APPLIED:
        check_receipt(job)
        job.applied_at = func.now()  # only here, and for the samples in demo.py
    event = StatusEvent(
        job=job, user_id=job.user_id, from_status=job.status, to_status=to_status
    )
    job.status = to_status
    return event


def check_receipt(job: Job) -> None:
    """Refuse to mark a job applied while part of its receipt is missing.

    Every job has a company and a role from the start, so only the link and the
    resume can be missing here.
    """
    missing = {}
    if job.apply_url is None:
        missing["apply_url"] = "Add the https:// link where you applied."
    if job.resume_id is None:
        missing["resume_id"] = "Attach the resume you sent."
    if missing:
        names = {"apply_url": "the link", "resume_id": "the resume"}
        parts = " and ".join(names[name] for name in missing)
        verb = "is" if len(missing) == 1 else "are"
        raise BadInput(f"Cannot mark applied: {parts} {verb} missing.", missing)


def save(db: Session, job: Job) -> Job:
    with conflict_if_refused(db, ONE_JOB_PER_LINK, "already saved"):
        db.commit()
    db.refresh(job)
    return job
