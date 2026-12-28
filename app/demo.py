"""A demo with made-up jobs, for people who only want to look around.

Every visitor gets an account of their own, so nobody sees what someone else typed. It
follows the same rules as any other account, and it is deleted after a day.
"""

import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import auth, files
from app.errors import Unavailable
from app.models import Job, JobStatus, Resume, StatusEvent, User
from app.schemas import SignUp

LIFETIME = timedelta(days=1)
LIMIT = 200  # demos at the same time, so that nobody can fill up the database

# Nobody owns example.com, so an email to such an address reaches no one.
IS_DEMO = User.email.regexp_match(r"^demo-[0-9a-f]{12}@example\.com$")

SAMPLE_FILE = Path(__file__).with_name("sample-resume.pdf").read_bytes()
QA, IT = "QA, two pages", "IT support"


class Sample(NamedTuple):
    company: str
    role: str
    saved: int  # days ago
    steps: tuple[tuple[JobStatus, int], ...] = ()  # and how many days ago each one was
    resume: str | None = None
    has_link: bool = True
    note: str = ""


APPLIED, REPLIED = JobStatus.APPLIED, JobStatus.REPLIED
REJECTED, CLOSED = JobStatus.REJECTED, JobStatus.CLOSED
SAMPLES = [
    Sample("Marlin Games", "QA Tester", 31, ((APPLIED, 31), (CLOSED, 20)), QA),
    Sample(
        "Juniper Rail", "Help Desk Analyst", 25, ((APPLIED, 25), (REJECTED, 16)), IT
    ),
    Sample(
        "Harbor Robotics",
        "QA Analyst",
        18,
        ((APPLIED, 18), (REPLIED, 12)),
        QA,
        note="Good phone call with Sam Ortiz. Ask how large the test team is.",
    ),
    Sample("Bluebird Health", "Help Desk Technician", 11, ((APPLIED, 11),), IT),
    Sample("Cascade Audio", "Test Engineer", 7, ((APPLIED, 7),), QA),
    Sample("Tidewater Bank", "Data Analyst", 2),
    Sample("Osprey Labs", "Support Engineer", 1, resume=IT, has_link=False),
]


def start_demo(db: Session) -> User:
    """Create an account with made-up jobs in it."""
    delete_old_demos(db)
    if (db.scalar(select(func.count(User.id)).where(IS_DEMO)) or 0) >= LIMIT:
        raise Unavailable("Too many people are trying the demo. Come back tomorrow.")

    # Nobody needs the password. The visitor is signed in to the demo right away.
    email = f"demo-{secrets.token_hex(6)}@example.com"
    user = auth.create_user(db, SignUp(email=email, password=secrets.token_hex()))
    resumes = {label: add_resume(db, user, label) for label in (QA, IT)}
    db.flush()
    for sample in SAMPLES:
        add_job(db, user, sample, resumes)
    db.commit()
    return user


def add_resume(db: Session, user: User, label: str) -> Resume:
    resume = Resume(
        user_id=user.id,
        label=label,
        original_filename=f"Sam_Sample_{label.split(',')[0].replace(' ', '_')}.pdf",
        content_type=files.FILE_TYPES[".pdf"].content_type,
        size_bytes=len(SAMPLE_FILE),
        storage_path=files.new_path(user.id, ".pdf"),
        uploaded_at=datetime.now(UTC) - timedelta(days=SAMPLES[0].saved),
        content=SAMPLE_FILE,  # in the database, so that it is deleted with the demo
    )
    db.add(resume)
    return resume


def add_job(
    db: Session, user: User, sample: Sample, resumes: dict[str, Resume]
) -> None:
    """Save a job with its past, which the app itself cannot do.

    There, every step happens now. The rules in the database still check the result.
    """
    now = datetime.now(UTC)
    when = {status: now - timedelta(days=days) for status, days in sample.steps}
    page = sample.company.lower().replace(" ", "-")
    job = Job(
        user_id=user.id,
        company=sample.company,
        role=sample.role,
        apply_url=f"https://example.com/careers/{page}" if sample.has_link else None,
        resume_id=resumes[sample.resume].id if sample.resume else None,
        status=sample.steps[-1][0] if sample.steps else JobStatus.DRAFT,
        note=sample.note,
        applied_at=when.get(APPLIED),
        created_at=now - timedelta(days=sample.saved),
    )
    db.add(job)
    before = JobStatus.DRAFT
    for status, created_at in when.items():
        db.add(
            StatusEvent(
                job=job,
                user_id=user.id,
                from_status=before,
                to_status=status,
                created_at=created_at,
            )
        )
        before = status


def delete_old_demos(db: Session) -> None:
    """Delete the demos that are over, with everything in them.

    A demo that is being changed at this very moment is locked. It is left for the next
    time, because that change could fail if its account were gone.
    """
    is_over = User.created_at < func.now() - LIFETIME
    ids = db.scalars(
        select(User.id).where(IS_DEMO, is_over).with_for_update(skip_locked=True)
    ).all()
    uploads = db.scalars(
        select(Resume.storage_path).where(Resume.user_id.in_(ids))
    ).all()
    for table in (StatusEvent, Job, Resume):
        db.execute(delete(table).where(table.user_id.in_(ids)))
    db.execute(delete(User).where(User.id.in_(ids)))
    db.commit()
    for storage_path in uploads:
        files.remove(storage_path)
