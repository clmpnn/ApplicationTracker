"""The apply link: which ones are accepted, and when two of them are the same."""

import pytest

from app.links import MAX_LENGTH, normalize
from tests.helpers import JOB, add_applied, add_draft, get_job, move


@pytest.mark.parametrize(
    ("link", "normalized"),
    [
        ("https://acme.com/jobs/7", "https://acme.com/jobs/7"),
        ("https://ACME.com/jobs/7", "https://acme.com/jobs/7"),
        ("https://www.acme.com/jobs/7", "https://acme.com/jobs/7"),
        ("https://acme.com/jobs/7/", "https://acme.com/jobs/7"),
        ("https://acme.com/", "https://acme.com"),
        # A trailing slash belongs to the path, also when something follows it.
        ("https://acme.com/jobs/?id=7", "https://acme.com/jobs?id=7"),
        # These can lead to different pages, so they are kept.
        ("https://acme.com/Jobs/7", "https://acme.com/Jobs/7"),
        ("https://acme.com/jobs?id=8", "https://acme.com/jobs?id=8"),
        ("https://acme.com/#/jobs/7", "https://acme.com#/jobs/7"),
        ("https://jobs.www.acme.com/7", "https://jobs.www.acme.com/7"),
        ("https://acme.com:8443/jobs/7", "https://acme.com:8443/jobs/7"),
    ],
)
def test_normalizing_a_link(link, normalized):
    assert normalize(link) == normalized
    assert normalize(normalized) == normalized


@pytest.mark.parametrize(
    "link",
    [
        "",
        "   ",
        "http://acme.com/jobs/7",
        "javascript:alert(1)",
        " JavaScript:alert(1)",
        "java\nscript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://acme.com/jobs/7",
        "acme.com/jobs/7",
        "//acme.com/jobs/7",
        "/jobs/7",
        "https://",
        "https://user:secret@acme.com/jobs/7",
        "https://acme.com/" + "a" * MAX_LENGTH,
        7,
        ["https://acme.com/jobs/7"],
    ],
)
def test_links_that_are_refused(user, link):
    job = add_draft(user)

    new = user.post("/jobs", json=JOB | {"apply_url": link})
    edit = user.patch(f"/jobs/{job['id']}", json={"apply_url": link})

    for response in (new, edit):
        assert response.status_code == 400
        assert response.json()["fields"] == {
            "apply_url": "Use a full link that starts with https://."
        }
    assert user.get("/jobs").json() == [job]


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("https://acme.com/Jobs/7?id=A#top", "https://acme.com/Jobs/7?id=A#top"),
        ("  https://acme.com/jobs/7\n", "https://acme.com/jobs/7"),
        ("HTTPS://WWW.ACME.com/Jobs/7/", "https://www.acme.com/Jobs/7/"),
        ("https://acme.com/QA Analyst", "https://acme.com/QA%20Analyst"),
        # Browsers read a backslash as a slash. Here, the host is acme.com.
        ("https://acme.com\\@evil.example", "https://acme.com/@evil.example"),
    ],
)
def test_a_link_is_saved_the_way_a_browser_understands_it(user, typed, saved):
    assert add_draft(user, apply_url=typed)["apply_url"] == saved


def test_the_longest_link_fits(user):
    link = "https://acme.com/".ljust(MAX_LENGTH, "a")

    assert add_draft(user, apply_url=link)["apply_url"] == link
    assert user.post("/jobs", json=JOB | {"apply_url": link}).status_code == 409


def test_the_same_link_is_refused_in_an_edit_too(user):
    add_draft(user, apply_url="https://acme.com/jobs/7")
    other = add_draft(user, company="Bluebird Health")

    response = user.patch(
        f"/jobs/{other['id']}",
        json={"role": "Tester", "apply_url": "https://WWW.acme.com/jobs/7/"},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "already saved"}
    assert get_job(user, other["id"]) == other  # the new role is not saved either


def test_a_link_stays_taken_after_the_job_is_closed(user):
    job = add_applied(user, apply_url="https://acme.com/jobs/7")
    move(user, job["id"], "closed")

    response = user.post("/jobs", json=JOB | {"apply_url": "https://acme.com/jobs/7"})

    assert response.status_code == 409


def test_a_job_does_not_collide_with_itself(user):
    job = add_draft(user, apply_url="https://acme.com/jobs/7")

    response = user.patch(
        f"/jobs/{job['id']}", json={"apply_url": "https://www.acme.com/jobs/7/"}
    )

    assert response.status_code == 200
    assert response.json()["apply_url"] == "https://www.acme.com/jobs/7/"


def test_a_link_is_free_again_when_a_draft_gives_it_up(user):
    job = add_draft(user, apply_url="https://acme.com/jobs/7")
    user.patch(f"/jobs/{job['id']}", json={"apply_url": None})

    add_draft(user, apply_url="https://acme.com/jobs/7")


def test_any_number_of_drafts_can_have_no_link(user):
    for _ in range(3):
        add_draft(user)

    assert len(user.get("/jobs").json()) == 3


def test_another_user_can_save_the_same_link(user, other_user):
    add_draft(user, apply_url="https://acme.com/jobs/7")
    add_draft(other_user, apply_url="https://acme.com/jobs/7")
