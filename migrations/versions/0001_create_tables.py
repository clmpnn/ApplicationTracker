"""Create users, resumes, jobs and status_events.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def now(name: str) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        now("created_at"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "resumes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        now("uploaded_at"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("storage_path", name="uq_resumes_storage_path"),
        sa.UniqueConstraint("user_id", "id", name="uq_resumes_user_id_id"),
    )

    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("company", sa.String(200), nullable=False),
        sa.Column("role", sa.String(200), nullable=False),
        sa.Column("apply_url", sa.Text(), nullable=True),
        sa.Column("apply_url_normalized", sa.Text(), nullable=True),
        sa.Column("resume_id", sa.Integer(), nullable=True),
        sa.Column(
            "status", sa.String(10), server_default=sa.text("'draft'"), nullable=False
        ),
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        now("created_at"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        # Both columns together: a job can only hold a resume of its own user.
        sa.ForeignKeyConstraint(
            ["user_id", "resume_id"],
            ["resumes.user_id", "resumes.id"],
            name="fk_jobs_user_id_resume_id",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'applied', 'replied', 'rejected', 'closed')",
            name="ck_jobs_status",
        ),
        sa.CheckConstraint("btrim(company) <> ''", name="ck_jobs_company"),
        sa.CheckConstraint("btrim(role) <> ''", name="ck_jobs_role"),
        sa.CheckConstraint(
            "starts_with(apply_url, 'https://')", name="ck_jobs_apply_url"
        ),
        sa.CheckConstraint(
            "(apply_url IS NULL) = (apply_url_normalized IS NULL)",
            name="ck_jobs_apply_url_normalized",
        ),
        sa.CheckConstraint(
            "status = 'draft' OR (apply_url IS NOT NULL AND resume_id IS NOT NULL)",
            name="ck_jobs_receipt_is_complete",
        ),
        sa.CheckConstraint(
            "(status = 'draft') = (applied_at IS NULL)", name="ck_jobs_applied_at"
        ),
    )
    op.create_index("ix_jobs_user_id_created_at", "jobs", ["user_id", "created_at"])
    op.create_index("ix_jobs_user_id_resume_id", "jobs", ["user_id", "resume_id"])

    # One job per link. Jobs without a link are not in the index, so there can be
    # any number of those.
    op.create_index(
        "uq_jobs_user_id_apply_url_normalized",
        "jobs",
        ["user_id", "apply_url_normalized"],
        unique=True,
        postgresql_where=sa.text("apply_url IS NOT NULL"),
    )

    # An applied job is a frozen receipt. The app refuses such a change with a 409.
    # This is for everything that goes around the app, and for its future bugs.
    op.execute(
        """
        CREATE FUNCTION keep_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'job % is applied, so its receipt is locked', OLD.id
                USING ERRCODE = 'restrict_violation';
        END
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER keep_receipt BEFORE UPDATE ON jobs FOR EACH ROW
        WHEN (
            OLD.status <> 'draft'
            AND (OLD.company, OLD.role, OLD.apply_url, OLD.resume_id, OLD.applied_at)
                IS DISTINCT FROM
                (NEW.company, NEW.role, NEW.apply_url, NEW.resume_id, NEW.applied_at)
        )
        EXECUTE FUNCTION keep_receipt()
        """
    )

    op.create_table(
        "status_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("from_status", sa.String(10), nullable=False),
        sa.Column("to_status", sa.String(10), nullable=False),
        now("created_at"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.CheckConstraint("from_status <> to_status", name="ck_status_events_change"),
    )
    op.create_index("ix_status_events_job_id", "status_events", ["job_id"])


def downgrade() -> None:
    op.drop_table("status_events")
    op.drop_table("jobs")
    op.execute("DROP FUNCTION keep_receipt()")
    op.drop_table("resumes")
    op.drop_table("users")
