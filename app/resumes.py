"""The rules for the resume library.

A file is saved once and never changed. A better version of a resume is a new
upload with its own row, so a job always keeps the file it was sent with.
"""

from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload
from starlette.datastructures import UploadFile

from app import files
from app.config import settings
from app.errors import Conflict, Forbidden
from app.models import Job, JobStatus, Resume, User


def list_resumes(db: Session, user: User) -> Sequence[Resume]:
    """Return the whole library, newest first, with the jobs that use each file."""
    return db.scalars(
        select(Resume)
        .where(Resume.user_id == user.id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .options(selectinload(Resume.applied_jobs), selectinload(Resume.drafts))
    ).all()


def find_resume(db: Session, user: User, resume_id: int) -> Resume:
    resume = db.get(Resume, resume_id)
    if resume is None or resume.user_id != user.id:
        raise Forbidden("This resume does not exist or is not yours.")
    return resume


def add_resume(db: Session, user: User, label: str, upload: UploadFile) -> Resume:
    filename = files.clean_filename(upload.filename or "")
    content = upload.file.read(files.MAX_BYTES + 1)  # enough to see that it is too big
    suffix = files.check(filename, content)
    resume = Resume(
        user_id=user.id,
        label=label,
        original_filename=filename,
        content_type=files.FILE_TYPES[suffix].content_type,
        size_bytes=len(content),
        storage_path=files.new_path(user.id, suffix),
    )
    db.add(resume)
    if settings.storage == "database":
        resume.content = content
        db.commit()
        return resume
    try:
        # The file comes first, so that no row ever points to a file that is not there.
        files.write(resume.storage_path, content)
        db.commit()
    except Exception:
        files.remove(resume.storage_path)
        raise
    return resume


def read_resume(resume: Resume) -> bytes:
    """Return the file, from where it was put when it was uploaded."""
    if resume.content is not None:
        return resume.content
    return files.read(resume.storage_path)


def delete_resume(db: Session, user: User, resume_id: int) -> None:
    """Delete a resume that no applied job uses. Drafts simply lose it."""
    resume = find_resume(db, user, resume_id)
    if resume.applied_jobs:
        raise Conflict(
            "This resume is part of an applied job, so it cannot be deleted."
        )
    db.execute(
        update(Job)
        .where(Job.resume_id == resume.id, Job.status == JobStatus.DRAFT)
        .values(resume_id=None)
    )
    db.delete(resume)
    db.commit()
    files.remove(resume.storage_path)  # does nothing if it was in the database
