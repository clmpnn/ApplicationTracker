"""The demo: a real account with made-up jobs, for one visitor and one day."""

import re

import pytest
from sqlalchemy import func, select, text

from app import demo
from app.config import settings
from app.db import SessionLocal
from app.models import Job, Resume, StatusEvent, User
from tests.helpers import add_draft, files_on_disk, upload

MAKE_OLD = text("UPDATE users SET created_at = now() - interval '25 hours'")


@pytest.fixture
def guest(visitor):
    """A visitor who pressed "Try the demo"."""
    response = visitor.post("/demo")
    assert (response.status_code, response.headers["location"]) == (303, "/open")
    return visitor


def jobs(client, view="open"):
    return client.get("/jobs", params={"view": view}).json()


def test_the_sign_in_page_offers_the_demo(visitor, monkeypatch):
    """So does the preview that LinkedIn and others make of a link to the app."""
    monkeypatch.setattr(settings, "app_url", "https://jobs.example")
    page = visitor.get("/login").text
    preview = dict(re.findall(r'property="og:(\w+)" content="([^"]+)"', page))
    site, picture = preview["image"].split("/static/")

    assert 'method="post" action="/demo"' in page
    assert "Try the demo" in preview["description"]
    assert site == "https://jobs.example"
    assert visitor.get(f"/static/{picture}").headers["content-type"] == "image/png"


def test_the_demo_shows_every_kind_of_job(guest):
    page = guest.get("/open").text

    assert "This demo is yours alone" in page
    assert [job["status"] for job in jobs(guest)] == [
        *("draft", "draft"),
        *("applied", "applied", "replied"),
    ]
    assert [job["status"] for job in jobs(guest, "history")] == ["rejected", "closed"]


def test_every_sample_can_be_opened(guest):
    for job in jobs(guest) + jobs(guest, "history"):
        assert guest.get(f"/job/{job['id']}").status_code == 200, job


def test_the_history_of_a_sample_leads_to_its_status(guest, db):
    """Written without the rules in jobs.py, so check that they would agree."""
    for job in jobs(guest) + jobs(guest, "history"):
        steps = db.execute(
            select(StatusEvent.from_status, StatusEvent.to_status)
            .where(StatusEvent.job_id == job["id"])
            .order_by(StatusEvent.created_at)
        ).all()
        path = ["draft", *(after for _, after in steps)]

        assert [before for before, _ in steps] == path[:-1]
        assert path[-1] == job["status"]


def test_a_sample_is_as_locked_as_any_other_job(guest):
    applied = next(job for job in jobs(guest) if job["status"] == "applied")

    edit = guest.patch(f"/jobs/{applied['id']}", json={"role": "Something else"})

    assert edit.status_code == 409


def test_the_sample_resume_can_be_downloaded(guest):
    resume = guest.get("/resumes").json()[0]
    file = guest.get(f"/resumes/{resume['id']}/file")

    assert file.content == demo.SAMPLE_FILE
    assert resume["size_bytes"] == len(file.content)


def test_every_visitor_gets_a_demo_of_their_own(guest, user):
    user.post("/logout")
    user.post("/demo")

    mine, theirs = jobs(guest)[0]["id"], jobs(user)[0]["id"]

    assert mine != theirs
    assert user.get(f"/job/{mine}").status_code == 403


def test_a_demo_is_gone_after_a_day_and_a_normal_account_is_not(guest, user, db):
    add_draft(user)
    upload(user)
    upload(guest, content=b"%PDF of the guest")
    assert len(files_on_disk()) == 2
    db.execute(MAKE_OLD)
    db.commit()

    new_guest = demo.start_demo(db)

    accounts = db.scalars(select(User.email).order_by(User.id)).all()
    assert accounts == ["user@example.com", new_guest.email]
    assert db.scalar(select(func.count(Job.id))) == 1 + len(demo.SAMPLES)
    assert db.scalar(select(func.count(Resume.id))) == 1 + 2
    assert len(files_on_disk()) == 1
    assert guest.get("/open").headers["location"] == "/login"


def test_a_demo_in_use_at_that_moment_is_left_alone(guest, db):
    db.execute(MAKE_OLD)
    db.commit()

    with SessionLocal() as busy:  # as in a request that is still changing something
        busy.scalar(select(User).with_for_update())
        demo.delete_old_demos(db)

    assert guest.get("/open").status_code == 200


def test_there_is_a_limit_to_how_many_run_at_once(guest, user, monkeypatch):
    monkeypatch.setattr(demo, "LIMIT", 1)
    user.post("/logout")

    response = user.post("/demo")

    assert response.status_code == 503
    assert "Too many people are trying the demo" in response.text
    assert user.get("/open").headers["location"] == "/login"


def test_another_website_cannot_start_a_demo(visitor):
    response = visitor.post("/demo", headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403


def test_a_site_that_takes_no_accounts_has_no_demo_either(visitor, monkeypatch):
    monkeypatch.setattr(settings, "sign_up", "closed")

    assert "/demo" not in visitor.get("/login").text
    assert visitor.post("/demo").status_code == 403
