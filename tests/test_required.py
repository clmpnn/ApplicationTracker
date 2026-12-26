"""The fifteen behaviours this app was specified with, in the order they were listed."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from tests.helpers import (
    DOCX,
    JOB,
    PDF,
    add_applied,
    add_draft,
    get_job,
    move,
    new_link,
    send_file,
    stored_files,
    upload,
)


def test_a_user_can_mark_more_than_8_jobs_applied_in_one_week(user):
    resume_id = upload(user)

    for _ in range(20):
        add_applied(user, resume_id=resume_id)

    jobs = user.get("/jobs?view=open").json()
    sent = [datetime.fromisoformat(job["applied_at"]) for job in jobs]
    assert [job["status"] for job in jobs] == ["applied"] * 20
    assert max(sent) - min(sent) < timedelta(days=7)


def test_applied_without_an_https_url_returns_400(user):
    job = add_draft(user, resume_id=upload(user))

    response = move(user, job["id"], "applied")

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Cannot mark applied: the link is missing.",
        "fields": {"apply_url": "Add the https:// link where you applied."},
    }
    assert get_job(user, job["id"]) == job


@pytest.mark.parametrize("link", ["http://example.com/jobs/1", "javascript:alert(1)"])
def test_http_and_javascript_urls_return_400(user, link):
    saved = add_draft(user, apply_url=new_link())

    new = user.post("/jobs", json=JOB | {"apply_url": link})
    edit = user.patch(f"/jobs/{saved['id']}", json={"apply_url": link})

    assert (new.status_code, edit.status_code) == (400, 400)
    assert list(new.json()["fields"]) == ["apply_url"]
    assert user.get("/jobs").json() == [saved]


def test_applied_without_a_resume_returns_400(user):
    job = add_draft(user, apply_url=new_link())

    response = move(user, job["id"], "applied")

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Cannot mark applied: the resume is missing.",
        "fields": {"resume_id": "Attach the resume you sent."},
    }
    assert get_job(user, job["id"]) == job


def test_a_draft_can_be_saved_with_no_url_and_no_resume(user):
    response = user.post("/jobs", json=JOB)

    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "draft"
    assert (job["apply_url"], job["resume_id"], job["applied_at"]) == (None, None, None)


def test_a_second_job_with_the_same_normalized_url_returns_409(user):
    add_draft(user, apply_url="https://www.Example.com/Jobs/7/")

    response = user.post(
        "/jobs", json=JOB | {"apply_url": "https://example.com/Jobs/7"}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "already saved"}
    assert len(user.get("/jobs").json()) == 1


def test_a_pdf_that_starts_with_the_pdf_signature_is_accepted(user):
    response = send_file(user, "resume.pdf", PDF)

    assert response.status_code == 201
    assert response.json()["content_type"] == "application/pdf"
    assert [path.read_bytes() for path in stored_files()] == [PDF]


@pytest.mark.parametrize(
    "content",
    [b"MZ\x90\x00 an executable", b"<!doctype html>", b"alert(1)", DOCX, b"", b" %PDF"],
)
def test_resume_pdf_whose_bytes_are_not_a_pdf_is_rejected(user, content):
    response = send_file(user, "resume.pdf", content)

    assert response.status_code == 400
    assert list(response.json()["fields"]) == ["file"]
    assert user.get("/resumes").json() == []
    assert stored_files() == []


def test_a_docx_that_starts_with_pk_is_accepted(user):
    response = send_file(user, "resume.docx", DOCX)

    assert response.status_code == 201
    assert response.json()["content_type"] == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert [path.read_bytes() for path in stored_files()] == [DOCX]


def test_a_file_over_5_mb_is_rejected(user):
    five_mb = 5 * 1024 * 1024

    just_fits = send_file(user, "resume.pdf", PDF.ljust(five_mb, b"\n"))
    too_large = send_file(user, "resume.pdf", PDF.ljust(five_mb + 1, b"\n"))

    assert just_fits.status_code == 201
    assert just_fits.json()["size_bytes"] == five_mb
    assert too_large.status_code == 400
    assert too_large.json()["detail"] == "The file is larger than 5 MB."
    assert len(stored_files()) == 1


def test_user_a_cannot_download_user_bs_resume(user, other_user):
    resume_id = upload(other_user)

    assert user.get(f"/resumes/{resume_id}/file").status_code == 403
    assert other_user.get(f"/resumes/{resume_id}/file").content == PDF


def test_after_applied_changing_the_resume_id_returns_409(user):
    job = add_applied(user)
    another = upload(user, "another.docx", DOCX)

    for resume_id in (another, None):
        response = user.patch(f"/jobs/{job['id']}", json={"resume_id": resume_id})
        assert response.status_code == 409

    assert get_job(user, job["id"]) == job


def test_deleting_a_resume_attached_to_an_applied_job_returns_409(user):
    job = add_applied(user)

    response = user.delete(f"/resumes/{job['resume_id']}")

    assert response.status_code == 409
    assert user.get(f"/resumes/{job['resume_id']}/file").content == PDF


def test_an_illegal_status_move_returns_409(user):
    draft = add_draft(user, apply_url=new_link(), resume_id=upload(user))

    # tests/test_jobs.py goes through every other pair of statuses.
    assert move(user, draft["id"], "replied").status_code == 409
    assert get_job(user, draft["id"]) == draft


def test_a_successful_status_change_writes_one_status_events_row(user, db):
    job = add_draft(user)
    events = text("SELECT job_id, user_id, from_status, to_status FROM status_events")

    assert move(user, job["id"], "applied").status_code == 400
    assert move(user, job["id"], "closed").status_code == 409
    assert db.execute(events).all() == []

    user.patch(
        f"/jobs/{job['id']}", json={"apply_url": new_link(), "resume_id": upload(user)}
    )
    assert move(user, job["id"], "applied").status_code == 200
    assert db.execute(events).all() == [(job["id"], 1, "draft", "applied")]
