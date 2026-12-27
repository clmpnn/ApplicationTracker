"""What PostgreSQL refuses by itself, for everything that goes around the app."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import settings
from tests.helpers import (
    PDF,
    add_applied,
    add_draft,
    files_in_database,
    get_job,
    new_link,
    upload,
)


@pytest.mark.parametrize(
    "change",
    [
        "company = 'Another'",
        "role = 'Another'",
        "apply_url = 'https://a.example', apply_url_normalized = 'https://a.example'",
        "resume_id = 2",
        "applied_at = now() + interval '1 day'",
        "status = 'draft', applied_at = NULL",
    ],
)
def test_a_receipt_cannot_be_changed_with_sql(user, db, change):
    job = add_applied(user)
    upload(user)

    with pytest.raises(IntegrityError, match="job 1 is applied"):
        db.execute(text(f"UPDATE jobs SET {change}"))

    db.rollback()
    assert get_job(user, job["id"]) == job


def test_the_rest_of_an_applied_job_can_be_changed_with_sql(user, db):
    add_applied(user)

    db.execute(text("UPDATE jobs SET note = 'new', status = 'closed'"))


@pytest.mark.parametrize("missing", ["apply_url", "resume_id", "applied_at"])
def test_nothing_counts_as_applied_without_its_receipt(user, db, missing):
    add_draft(user, apply_url=new_link(), resume_id=upload(user))
    values = {"applied_at": "now()", "status": "'applied'", missing: "NULL"}
    if missing == "apply_url":
        values["apply_url_normalized"] = "NULL"
    change = ", ".join(f"{name} = {value}" for name, value in values.items())

    with pytest.raises(IntegrityError, match="ck_jobs_"):
        db.execute(text(f"UPDATE jobs SET {change}"))


def test_a_draft_has_no_date(user, db):
    add_draft(user)

    with pytest.raises(IntegrityError, match="ck_jobs_applied_at"):
        db.execute(text("UPDATE jobs SET applied_at = now()"))


def test_the_same_link_cannot_be_inserted_twice(user, db):
    add_draft(user, apply_url="https://acme.com/jobs/7")
    insert = text(
        "INSERT INTO jobs (user_id, company, role, apply_url, apply_url_normalized) "
        "VALUES (1, 'a', 'b', 'https://www.acme.com/jobs/7', 'https://acme.com/jobs/7')"
    )

    with pytest.raises(IntegrityError, match="uq_jobs_user_id_apply_url_normalized"):
        db.execute(insert)


def test_a_job_cannot_point_to_the_resume_of_another_user(user, other_user, db):
    add_draft(user)
    theirs = upload(other_user)

    with pytest.raises(IntegrityError, match="fk_jobs_user_id_resume_id"):
        db.execute(text("UPDATE jobs SET resume_id = :id"), {"id": theirs})


def test_a_file_in_the_database_cannot_be_changed_with_sql(user, db, monkeypatch):
    monkeypatch.setattr(settings, "storage", "database")
    upload(user)

    db.execute(text("UPDATE resumes SET label = 'new', content = content"))
    for change in ("content = 'x'", "content = NULL"):
        with pytest.raises(IntegrityError, match="file of resume 1 cannot be changed"):
            db.execute(text(f"UPDATE resumes SET {change}"))
        db.rollback()

    assert files_in_database() == [PDF]


def test_no_prepared_statement_stays_on_a_connection(db):
    """Behind a pooler, the next transaction may get another connection."""
    for _ in range(20):
        db.execute(text("SELECT 1"))

    count = db.execute(text("SELECT count(*) FROM pg_prepared_statements"))
    assert count.scalar_one() == 0


def test_a_resume_in_use_cannot_be_deleted_with_sql(user, db):
    add_applied(user)

    with pytest.raises(IntegrityError, match="fk_jobs_user_id_resume_id"):
        db.execute(text("DELETE FROM resumes"))
