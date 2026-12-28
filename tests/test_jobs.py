"""Drafts, the lock on applied jobs, and the moves from one status to the next."""

import json
from datetime import datetime
from itertools import product

import pytest
from sqlalchemy import text

from tests.helpers import (
    JOB,
    add_applied,
    add_draft,
    add_job_with_status,
    get_job,
    move,
    new_link,
    upload,
)

STATUSES = ["draft", "applied", "replied", "rejected", "closed"]
ALLOWED = {
    ("draft", "applied"),
    ("applied", "replied"),
    ("applied", "rejected"),
    ("applied", "closed"),
    ("replied", "rejected"),
    ("replied", "closed"),
}
EVENTS = text("SELECT from_status, to_status FROM status_events ORDER BY id")


# --- Status ---


@pytest.mark.parametrize(("before", "after"), list(product(STATUSES, STATUSES)))
def test_every_move(user, db, before, after):
    job = add_job_with_status(user, before)
    events = db.execute(EVENTS).all()

    response = move(user, job["id"], after)

    if (before, after) in ALLOWED:
        assert response.status_code == 200
        assert response.json()["status"] == after
        assert db.execute(EVENTS).all() == [*events, (before, after)]
    else:
        assert response.status_code == 409
        assert get_job(user, job["id"]) == job
        assert db.execute(EVENTS).all() == events


def test_applied_at_is_set_once(user):
    draft = add_draft(user, apply_url=new_link(), resume_id=upload(user))
    assert draft["applied_at"] is None

    applied_at = move(user, draft["id"], "applied").json()["applied_at"]
    assert applied_at is not None

    for status in ("replied", "rejected"):
        assert move(user, draft["id"], status).json()["applied_at"] == applied_at


def test_applied_at_is_the_time_of_the_event(user, db):
    job = add_applied(user)

    event = db.execute(text("SELECT created_at FROM status_events")).scalar_one()

    assert datetime.fromisoformat(job["applied_at"]) == event


def test_both_missing_parts_are_named(user):
    response = move(user, add_draft(user)["id"], "applied")

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Cannot mark applied: the link and the resume are missing."
    )
    assert list(response.json()["fields"]) == ["apply_url", "resume_id"]


@pytest.mark.parametrize("body", [{"status": "ghosted"}, {"status": None}, {}, []])
def test_an_unknown_status_is_bad_input(user, body):
    job = add_applied(user)

    assert user.post(f"/jobs/{job['id']}/status", json=body).status_code == 400
    assert get_job(user, job["id"]) == job


# --- Editing ---


def test_a_draft_can_change_completely(user):
    draft = add_draft(user, apply_url=new_link(), resume_id=upload(user), note="old")
    changes = {
        "company": "Bluebird Health",
        "role": "Help Desk Technician",
        "apply_url": new_link(),
        "resume_id": upload(user),
        "note": "new\nin two lines",
    }

    response = user.patch(f"/jobs/{draft['id']}", json=changes)

    assert response.status_code == 200
    assert response.json() == draft | changes


def test_what_is_left_out_of_an_edit_stays(user):
    draft = add_draft(user, apply_url=new_link(), resume_id=upload(user), note="old")

    for changes in ({}, {"role": "Tester"}):
        response = user.patch(f"/jobs/{draft['id']}", json=changes)
        assert response.json() == draft | changes


def test_a_draft_can_give_up_its_link_and_its_resume(user):
    draft = add_draft(user, apply_url=new_link(), resume_id=upload(user))
    nothing = {"apply_url": None, "resume_id": None}

    response = user.patch(f"/jobs/{draft['id']}", json=nothing)

    assert response.json() == draft | nothing | {"resume_label": None}


@pytest.mark.parametrize("status", ["applied", "replied", "rejected", "closed"])
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("company", "Another company"),
        ("role", "Another role"),
        ("apply_url", "https://example.com/another"),
        ("apply_url", None),
        ("resume_id", None),
    ],
)
def test_the_receipt_is_locked(user, status, field, value):
    job = add_job_with_status(user, status)

    response = user.patch(f"/jobs/{job['id']}", json={field: value, "note": "new"})

    assert response.status_code == 409
    assert get_job(user, job["id"]) == job  # the note is not saved either


def test_the_same_link_in_another_spelling_is_a_change_too(user):
    job = add_applied(user, apply_url="https://acme.com/jobs/7")

    response = user.patch(
        f"/jobs/{job['id']}", json={"apply_url": "https://www.acme.com/jobs/7"}
    )

    assert response.status_code == 409


@pytest.mark.parametrize("status", STATUSES)
def test_the_note_can_always_be_edited(user, status):
    job = add_job_with_status(user, status)

    response = user.patch(f"/jobs/{job['id']}", json={"note": "Call back on Monday."})

    assert response.status_code == 200
    assert response.json() == job | {"note": "Call back on Monday."}


def test_sending_a_receipt_back_unchanged_is_fine(user):
    job = add_applied(user)
    same = {name: job[name] for name in ("company", "role", "apply_url", "resume_id")}

    response = user.patch(f"/jobs/{job['id']}", json=same | {"note": "new"})

    assert response.status_code == 200
    assert response.json() == job | {"note": "new"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("company", ""),
        ("company", "   "),
        ("company", None),
        ("company", "x" * 201),
        ("company", "two\nlines"),
        ("company", "\x00"),
        ("company", "\ud800"),
        ("role", ""),
        ("role", None),
        ("role", 7),
        ("resume_id", 0),
        ("resume_id", 2**31),
        ("resume_id", "first"),
        ("note", None),
        ("note", "x" * 10_001),
        ("note", "a\x00b"),
        ("note", "\udfff"),
        ("status", "applied"),
        ("applied_at", "2026-01-01T00:00:00Z"),
        ("user_id", 2),
    ],
)
def test_bad_fields_are_named_and_nothing_is_saved(user, field, value):
    job = add_draft(user)
    json_type = {"Content-Type": "application/json"}
    # json.dumps escapes half a character like \ud800, so it can really be sent.
    body = json.dumps(JOB | {field: value})
    new = user.post("/jobs", content=body, headers=json_type)
    body = json.dumps({field: value})
    edit = user.patch(f"/jobs/{job['id']}", content=body, headers=json_type)

    for response in (new, edit):
        assert response.status_code == 400, response.text
        assert list(response.json()["fields"]) == [field]
    assert user.get("/jobs").json() == [job]


def test_the_longest_values_fit(user):
    longest = {"company": "é" * 200, "role": "r" * 200, "note": "n" * 10_000}

    assert add_draft(user, **longest).items() >= longest.items()


@pytest.mark.parametrize("body", [b"", b"{", b"null", b"[]", b'{"company": "Acme"}'])
def test_a_body_that_is_not_a_job(user, body):
    json_type = {"Content-Type": "application/json"}

    assert user.post("/jobs", content=body, headers=json_type).status_code == 400
    assert user.get("/jobs").json() == []


# --- Lists ---


def test_open_and_history_split_the_jobs_and_show_the_newest_first(user):
    jobs = [add_job_with_status(user, status) for status in STATUSES]
    draft, applied, replied, rejected, closed = jobs

    assert user.get("/jobs?view=open").json() == [replied, applied, draft]
    assert user.get("/jobs?view=history").json() == [closed, rejected]
    assert user.get("/jobs").json() == [replied, applied, draft]
    assert user.get("/jobs?view=all").status_code == 400


def test_jobs_cannot_be_deleted(user):
    job = add_draft(user)

    assert user.delete(f"/jobs/{job['id']}").status_code == 405
    assert user.delete("/jobs").status_code == 405
    assert get_job(user, job["id"]) == job


# --- Other people ---


def test_nobody_can_read_or_change_the_jobs_of_someone_else(user, other_user):
    job = add_draft(other_user, apply_url=new_link(), resume_id=upload(other_user))

    for job_id in (job["id"], 999):  # one that is not mine, and one that is not there
        answers = [
            user.patch(f"/jobs/{job_id}", json={"note": "mine now"}),
            move(user, job_id, "applied"),
            user.get(f"/job/{job_id}"),
            user.post(f"/job/{job_id}", data={"note": "mine now"}),
            user.post(f"/job/{job_id}/status", data={"status": "applied"}),
        ]
        assert [answer.status_code for answer in answers] == [403] * 5

    assert user.get("/jobs?view=open").json() == []
    assert other_user.get("/jobs?view=open").json() == [job]


def test_a_job_cannot_use_the_resume_of_someone_else(user, other_user):
    theirs = upload(other_user)
    job = add_draft(user)

    for resume_id in (theirs, 999):
        new = user.post("/jobs", json=JOB | {"resume_id": resume_id})
        edit = user.patch(f"/jobs/{job['id']}", json={"resume_id": resume_id})
        assert (new.status_code, edit.status_code) == (403, 403)

    assert user.get("/jobs").json() == [job]
