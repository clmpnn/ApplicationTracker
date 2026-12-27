"""The four tables: users, resumes, jobs and status_events."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    validates,
)

from app.links import normalize

ONE_JOB_PER_LINK = "uq_jobs_user_id_apply_url_normalized"
UNIQUE_EMAIL = "uq_users_email"


class JobStatus(StrEnum):
    DRAFT = "draft"
    APPLIED = "applied"
    REPLIED = "replied"
    REJECTED = "rejected"
    CLOSED = "closed"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name=UNIQUE_EMAIL),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))  # always stored in lower case
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # When this account was last sent a link for a new password
    link_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Resume(Base):
    """One file in the library. It is never replaced: a new upload is a new row."""

    __tablename__ = "resumes"
    __table_args__ = (
        UniqueConstraint("storage_path", name="uq_resumes_storage_path"),
        # Lets a job point to "this user's resume", see Job below.
        UniqueConstraint("user_id", "id", name="uq_resumes_user_id_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    label: Mapped[str] = mapped_column(String(100))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    storage_path: Mapped[str] = mapped_column(Text)  # below the storage folder
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # The file itself, if it is kept here and not on the disk. It is only loaded when
    # it is used, so a list of resumes stays light.
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)

    # Every job that was sent with this file, whatever became of it since.
    applied_jobs: Mapped[list["Job"]] = relationship(
        primaryjoin="and_(Resume.id == foreign(Job.resume_id), Job.status != 'draft')",
        order_by="Job.applied_at.desc()",
        viewonly=True,
    )
    drafts: Mapped[list["Job"]] = relationship(
        primaryjoin="and_(Resume.id == foreign(Job.resume_id), Job.status == 'draft')",
        viewonly=True,
    )


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        # One job per link. PostgreSQL enforces it, so two requests at the same
        # moment cannot both save the same one.
        Index(
            ONE_JOB_PER_LINK,
            "user_id",
            "apply_url_normalized",
            unique=True,
            postgresql_where=text("apply_url IS NOT NULL"),
        ),
        Index("ix_jobs_user_id_created_at", "user_id", "created_at"),
        Index("ix_jobs_user_id_resume_id", "user_id", "resume_id"),
        # Both columns together: a job can only hold a resume of its own user. It
        # also means that a resume in use cannot be deleted.
        ForeignKeyConstraint(
            ["user_id", "resume_id"],
            ["resumes.user_id", "resumes.id"],
            name="fk_jobs_user_id_resume_id",
        ),
        CheckConstraint(
            "status IN ('draft', 'applied', 'replied', 'rejected', 'closed')",
            name="ck_jobs_status",
        ),
        CheckConstraint("btrim(company) <> ''", name="ck_jobs_company"),
        CheckConstraint("btrim(role) <> ''", name="ck_jobs_role"),
        CheckConstraint("starts_with(apply_url, 'https://')", name="ck_jobs_apply_url"),
        CheckConstraint(
            "(apply_url IS NULL) = (apply_url_normalized IS NULL)",
            name="ck_jobs_apply_url_normalized",
        ),
        # The product rule. Whatever is no longer a draft has a link and a resume...
        CheckConstraint(
            "status = 'draft' OR (apply_url IS NOT NULL AND resume_id IS NOT NULL)",
            name="ck_jobs_receipt_is_complete",
        ),
        # ...and the moment it was sent. A draft has none.
        CheckConstraint(
            "(status = 'draft') = (applied_at IS NULL)", name="ck_jobs_applied_at"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    apply_url: Mapped[str | None] = mapped_column(Text)
    apply_url_normalized: Mapped[str | None] = mapped_column(Text)  # for comparing
    resume_id: Mapped[int | None]
    status: Mapped[str] = mapped_column(
        String(10), server_default=text(f"'{JobStatus.DRAFT}'")
    )
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    resume: Mapped[Resume | None] = relationship(
        primaryjoin="Job.resume_id == Resume.id",
        foreign_keys="Job.resume_id",
        lazy="joined",
        viewonly=True,
    )

    @validates("apply_url")
    def compare_by_the_normalized_link(self, _: str, link: str | None) -> str | None:
        self.apply_url_normalized = normalize(link) if link else None
        return link

    @property
    def resume_label(self) -> str | None:
        return self.resume.label if self.resume else None


class StatusEvent(Base):
    """One row for every change of status that went through."""

    __tablename__ = "status_events"
    __table_args__ = (
        Index("ix_status_events_job_id", "job_id"),
        CheckConstraint("from_status <> to_status", name="ck_status_events_change"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    from_status: Mapped[str] = mapped_column(String(10))
    to_status: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    job: Mapped[Job] = relationship()
