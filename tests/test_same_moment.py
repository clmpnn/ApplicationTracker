"""Two requests at the same moment. Whatever comes first, the rules hold."""

from collections.abc import Callable
from functools import partial
from threading import Barrier, Thread
from typing import Any

from fastapi.testclient import TestClient

from app import recovery
from app.main import app
from app.models import User
from tests.helpers import (
    JOB,
    add_draft,
    get_job,
    move,
    new_link,
    reset,
    stored_files,
    upload,
)

ROUNDS = 15


def together(client: TestClient, *requests: Callable[[TestClient], Any]) -> list[Any]:
    """Send all requests at once, each from its own window of the same browser."""
    answers: list[Any] = [None] * len(requests)
    barrier = Barrier(len(requests))

    def send(index: int, request: Callable[[TestClient], Any]) -> None:
        window = TestClient(app, cookies=client.cookies, follow_redirects=False)
        barrier.wait()
        answers[index] = request(window)

    threads = [Thread(target=send, args=item) for item in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return answers


def test_only_one_of_many_jobs_with_the_same_link_is_saved(user):
    link = new_link()
    answers = together(
        user, *[lambda c: c.post("/jobs", json=JOB | {"apply_url": link})] * 8
    )

    assert sorted(answer.status_code for answer in answers) == [201] + [409] * 7
    assert len(user.get("/jobs").json()) == 1


def test_an_edit_cannot_slip_into_a_receipt(user):
    resume_id = upload(user)
    for _ in range(ROUNDS):
        job_id = add_draft(user, apply_url=new_link(), resume_id=resume_id)["id"]

        edit, applied = together(
            user,
            lambda c, i=job_id: c.patch(f"/jobs/{i}", json={"company": "Changed"}),
            lambda c, i=job_id: move(c, i, "applied"),
        )

        # Either the edit came first and is part of the receipt, or it is refused.
        assert applied.status_code == 200
        assert edit.status_code in (200, 409)
        company = "Changed" if edit.status_code == 200 else JOB["company"]
        assert applied.json()["company"] == company
        assert get_job(user, job_id)["company"] == company


def test_a_resume_cannot_disappear_while_it_is_being_sent(user):
    for _ in range(ROUNDS):
        resume_id = upload(user)
        job_id = add_draft(user, apply_url=new_link(), resume_id=resume_id)["id"]

        deleted, applied = together(
            user,
            lambda c, i=resume_id: c.delete(f"/resumes/{i}"),
            lambda c, i=job_id: move(c, i, "applied"),
        )

        assert (deleted.status_code, applied.status_code) in ((204, 400), (409, 200))
        used = [job["resume_id"] for job in user.get("/jobs").json()]
        assert (resume_id in used) == (applied.status_code == 200)

    assert len(stored_files()) == len(user.get("/resumes").json())


def test_only_one_of_two_moves_goes_through(user, db):
    resume_id = upload(user)
    for _ in range(ROUNDS):
        job_id = add_draft(user, apply_url=new_link(), resume_id=resume_id)["id"]

        answers = together(user, *[lambda c, i=job_id: move(c, i, "applied")] * 2)

        assert sorted(answer.status_code for answer in answers) == [200, 409]


def test_a_link_cannot_be_used_twice(user, visitor, db):
    for number in range(ROUNDS):
        account = db.get(User, 1, populate_existing=True)
        token = recovery.make_link(account).partition("token=")[2]
        passwords = [f"password {number}{letter}" for letter in "ab"]

        answers = together(
            visitor,
            *[partial(reset, token=token, password=password) for password in passwords],
        )

        assert sorted(answer.status_code for answer in answers) == [204, 403]
        for password, answer in zip(passwords, answers, strict=True):
            login = {"email": "user@example.com", "password": password}
            works = visitor.post("/auth/login", json=login).status_code == 200
            assert works is (answer.status_code == 204)


def test_many_requests_for_a_link_send_one_email(user, visitor, monkeypatch):
    sent = []
    monkeypatch.setattr(recovery.mail, "send", lambda *email: sent.append(email))
    monkeypatch.setattr(type(recovery.settings), "is_local", True)
    body = {"email": "user@example.com"}

    answers = together(
        visitor, *[lambda c: c.post("/auth/forgot-password", json=body)] * 8
    )

    assert [answer.status_code for answer in answers] == [202] * 8
    assert len(sent) == 1
