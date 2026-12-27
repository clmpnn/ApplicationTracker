"""The five screens, used through their forms the way a browser would."""

import pytest

from app.config import settings
from tests.conftest import PASSWORD
from tests.helpers import (
    DOCX,
    PDF,
    Page,
    add_applied,
    add_draft,
    add_job_with_status,
    get_job,
    move,
    new_link,
    see,
    stored_files,
    upload,
)

DRAFT = {
    "company": "Harbor Robotics",
    "role": "QA Analyst",
    "apply_url": "",
    "resume_id": "",
    "note": "",
}


# --- Sign in and sign up ---


def test_sign_up_and_sign_in_through_the_pages(visitor):
    account = {"email": "user@example.com", "password": PASSWORD}

    assert visitor.post("/signup", data=account).headers["location"] == "/open"
    assert "No open jobs" in see(visitor, "/open").text
    assert visitor.get("/login").headers["location"] == "/open"  # already signed in

    assert visitor.post("/logout").headers["location"] == "/login"
    assert visitor.post("/login", data=account).headers["location"] == "/open"


def test_a_site_that_takes_no_new_accounts_says_so(visitor, monkeypatch):
    assert see(visitor, "/login").all("a", href="/signup")
    monkeypatch.setattr(settings, "sign_up", "closed")
    account = {"email": "user@example.com", "password": PASSWORD}

    for method in ("GET", "POST"):
        answer = visitor.request(method, "/signup", data=account)
        assert answer.headers["location"] == "/login"
        page = see(visitor, "/login")
        assert "This site takes no new accounts." in page.text
        assert not page.all("a", href="/signup")

    assert visitor.post("/login", data=account).status_code == 401


def test_a_failed_sign_in_keeps_the_email_but_not_the_password(user, visitor):
    response = visitor.post(
        "/login", data={"email": "user@example.com", "password": "wrong password"}
    )

    page = Page(response.text)
    assert response.status_code == 401
    assert "Wrong email or password." in page.text
    assert page.form == {"email": "user@example.com", "password": ""}
    assert "wrong password" not in response.text


def test_sign_up_with_a_taken_email(user, visitor):
    response = visitor.post(
        "/signup", data={"email": "user@example.com", "password": PASSWORD}
    )

    assert response.status_code == 409
    assert "An account with this email already exists." in Page(response.text).text


# --- Open jobs and history ---


@pytest.mark.parametrize("path", ["/open", "/history"])
def test_a_row_shows_the_company_as_the_apply_link(user, path):
    status = "applied" if path == "/open" else "rejected"
    job = add_job_with_status(user, status)

    page = see(user, path)

    [link] = [item for item in page.all("a") if item["href"] == job["apply_url"]]
    assert link.text.startswith("Harbor Robotics")
    assert (link["target"], link["rel"]) == ("_blank", "noopener noreferrer")
    [row] = page.all("li")
    for shown in ("QA Analyst", status.capitalize(), job["resume_label"], "Sent"):
        assert shown in row.text


def test_open_and_history_show_their_own_jobs_newest_first(user):
    for status in ("draft", "applied", "replied", "rejected", "closed"):
        job_id = add_job_with_status(user, status)["id"]
        assert get_job(user, job_id)["status"] == status

    def statuses(path):
        return [row["class"].split()[1] for row in see(user, path).all("li")]

    assert statuses("/open") == ["replied", "applied", "draft"]
    assert statuses("/history") == ["closed", "rejected"]


def test_a_draft_without_a_link_shows_the_company_as_text(user):
    add_draft(user)

    page = see(user, "/open")

    assert page.all("h2")[0].text == "Harbor Robotics"
    assert "No resume yet" in page.text
    assert page.all("a", target="_blank") == []


# --- Drafts ---


def test_a_new_draft_can_be_saved_with_only_the_company_and_the_role(user):
    assert "disabled" in see(user, "/new").button("Mark applied")

    response = user.post("/new", data=DRAFT)

    assert response.headers["location"] == "/open"
    assert "Draft saved: QA Analyst at Harbor Robotics." in see(user, "/open").text
    [job] = user.get("/jobs").json()
    assert (job["status"], job["apply_url"], job["resume_id"]) == ("draft", None, None)


@pytest.mark.parametrize("has_link", [True, False])
@pytest.mark.parametrize("has_resume", [True, False])
def test_mark_applied_needs_the_link_and_the_resume(user, has_link, has_resume):
    job = add_draft(
        user,
        apply_url=new_link() if has_link else None,
        resume_id=upload(user) if has_resume else None,
    )

    button = see(user, f"/job/{job['id']}").button("Mark applied")

    assert ("disabled" in button) == (not (has_link and has_resume))


def test_a_draft_comes_back_as_it_was_saved(user):
    draft = DRAFT | {
        "apply_url": "https://example.com/jobs/7",
        "resume_id": str(upload(user)),
        "note": '\n<b>First line</b> & "second"\nthird',
    }
    user.post("/new", data=draft)

    assert see(user, "/job/1").form == draft


def test_enter_saves_a_draft_and_does_not_mark_it_applied(user):
    """Browsers press the first button of a form when someone hits Enter."""
    page = see(user, "/new")

    buttons = [item.text for item in page.all("button") if "Sign out" not in item.text]
    assert buttons == ["Save draft", "Mark applied"]


def test_mark_applied_saves_the_form_and_locks_it(user):
    resume_id = upload(user)
    job = add_draft(user)
    form = DRAFT | {
        "role": "Senior QA Analyst",
        "apply_url": "https://example.com/jobs/7",
        "resume_id": str(resume_id),
        "apply": "yes",
    }

    response = user.post(f"/job/{job['id']}", data=form)

    assert response.headers["location"] == f"/job/{job['id']}"
    saved = get_job(user, job["id"])
    assert (saved["status"], saved["role"]) == ("applied", "Senior QA Analyst")


def test_a_new_job_can_be_marked_applied_right_away(user):
    form = DRAFT | {"apply_url": new_link(), "resume_id": str(upload(user))}

    response = user.post("/new", data=form | {"apply": "yes"})

    assert response.headers["location"] == "/job/1"
    assert get_job(user, 1)["status"] == "applied"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"company": " "}, "Enter the company, in up to 200 characters."),
        ({"role": ""}, "Enter the role, in up to 200 characters."),
        ({"apply_url": "http://a.com"}, "Use a full link that starts with https://."),
        ({"apply": "yes"}, "Attach the resume you sent."),
        ({"apply": "yes"}, "Add the https:// link where you applied."),
    ],
)
@pytest.mark.parametrize("is_new", [True, False])
def test_a_refused_form_keeps_what_was_typed(user, changes, message, is_new):
    path = "/new" if is_new else f"/job/{add_draft(user)['id']}"
    before = user.get("/jobs").json()
    form = DRAFT | {"note": "typed a lot here"} | changes

    response = user.post(path, data=form)

    page = Page(response.text)
    assert response.status_code == 400
    assert message in page.text
    assert page.form.items() <= form.items()
    assert user.get("/jobs").json() == before


@pytest.mark.parametrize("is_new", [True, False])
def test_a_link_that_is_already_saved_leads_to_its_job(user, is_new):
    first = add_draft(user, apply_url="https://acme.com/jobs/7", company="Acme")
    path = "/new" if is_new else f"/job/{add_draft(user)['id']}"

    response = user.post(
        path, data=DRAFT | {"apply_url": "https://WWW.acme.com/jobs/7/"}
    )

    page = Page(response.text)
    assert response.status_code == 409
    assert "already saved: QA Analyst at Acme" in page.text
    assert page.all("a", href=f"/job/{first['id']}")
    assert page.form["apply_url"] == "https://WWW.acme.com/jobs/7/"


def test_a_resume_that_was_deleted_in_another_tab(user):
    resume_id = upload(user)
    user.delete(f"/resumes/{resume_id}")

    response = user.post("/new", data=DRAFT | {"resume_id": str(resume_id)})

    page = Page(response.text)
    assert response.status_code == 403
    assert (
        "This resume is no longer here. Choose another, or upload it again."
        in page.text
    )
    assert page.form["company"] == "Harbor Robotics"


# --- Applied jobs ---


@pytest.mark.parametrize(
    ("status", "buttons"),
    [
        ("applied", ["They replied", "They rejected it", "Close it"]),
        ("replied", ["They rejected it", "Close it"]),
        ("rejected", []),
        ("closed", []),
    ],
)
def test_a_receipt_only_offers_the_note_and_the_next_status(user, status, buttons):
    job = add_job_with_status(user, status)

    page = see(user, f"/job/{job['id']}")

    assert list(page.form) == ["note"]  # nothing else can be typed into
    names = [item.text for item in page.all("button")]
    assert names == ["Sign out", *buttons, "Save note"]
    for shown in (job["company"], job["role"], job["apply_url"], job["resume_label"]):
        assert shown in page.text
    assert page.all("a", href=f"/resumes/{job['resume_id']}/file")


def test_saving_a_note(user):
    job = add_applied(user)

    response = user.post(f"/job/{job['id']}", data={"note": "one\r\ntwo"})

    assert response.headers["location"] == f"/job/{job['id']}"
    assert get_job(user, job["id"]) == job | {"note": "one\ntwo"}
    assert "Note saved." in see(user, f"/job/{job['id']}").text


def test_line_breaks_count_as_one_character(user):
    """The browser counts them as one, but sends two."""
    note = "a\n" * 5_000

    user.post("/new", data=DRAFT | {"note": note.replace("\n", "\r\n")})

    assert get_job(user, 1)["note"] == note


def test_a_note_that_is_too_long_is_not_lost(user):
    job = add_applied(user)

    response = user.post(f"/job/{job['id']}", data={"note": "x" * 10_001})

    page = Page(response.text)
    assert response.status_code == 400
    assert "Keep the note under 10,000 characters." in page.text
    assert page.form == {"note": "x" * 10_001}


def test_moving_a_job_through_its_page(user):
    job = add_applied(user)
    path = f"/job/{job['id']}"

    user.post(f"{path}/status", data={"status": "replied"})
    assert "Status: Replied" in see(user, path).text
    user.post(f"{path}/status", data={"status": "rejected"})

    page = see(user, path)
    assert "Moved to History." in page.text
    assert [item.text.split()[-1] for item in page.all("li")] == [
        "Applied",
        "Replied",
        "Rejected",
    ]


def test_an_old_tab_cannot_change_a_receipt(user):
    """The form was opened while the job was still a draft."""
    job = add_draft(user, apply_url=new_link(), resume_id=upload(user))
    old_form = see(user, f"/job/{job['id']}").form
    applied = move(user, job["id"], "applied").json()

    changed = user.post(f"/job/{job['id']}", data=old_form | {"role": "Another"})
    again = user.post(f"/job/{job['id']}", data=old_form | {"apply": "yes"})
    skipped = user.post(f"/job/{job['id']}/status", data={"status": "applied"})

    assert [answer.status_code for answer in (changed, again, skipped)] == [409] * 3
    assert "locked" in Page(changed.text).text
    assert "This job is already applied." in Page(again.text).text
    assert get_job(user, job["id"]) == applied


@pytest.mark.parametrize("form", [{}, {"status": "ghosted"}])
def test_an_unknown_status_from_a_form(user, form):
    job = add_applied(user)

    assert user.post(f"/job/{job['id']}/status", data=form).status_code == 400


# --- Resumes ---


def test_uploading_through_the_page(user):
    response = user.post(
        "/library", data={"label": "QA"}, files={"file": ("resume.docx", DOCX)}
    )

    assert response.headers["location"] == "/library"
    page = see(user, "/library")
    assert "Saved QA." in page.text
    assert "resume.docx" in page.text
    assert "Not sent yet" in page.text


@pytest.mark.parametrize(
    ("label", "file", "message"),
    [
        ("QA", ("resume.exe", PDF), "Only .pdf and .docx files are accepted."),
        ("QA", ("resume.pdf", DOCX), "This file ends in .pdf, but it is not a PDF."),
        ("QA", ("a.docx", PDF), "This file ends in .docx, but it is not a Word file."),
        ("QA", ("", b""), "Choose a .pdf or .docx file."),
        (" ", ("resume.pdf", PDF), "Name the resume, in up to 100 characters."),
        ("QA", ("resume.pdf", PDF * 200_000), "The file is larger than 5 MB."),
    ],
)
def test_a_refused_upload_says_why(user, label, file, message):
    response = user.post("/library", data={"label": label}, files={"file": file})

    assert response.status_code == 400
    assert message in Page(response.text).text
    assert stored_files() == []


def test_the_library_names_the_jobs_and_hides_delete_for_a_file_that_was_sent(user):
    sent = add_applied(user)
    unused = upload(user, "unused.pdf")
    add_draft(user, resume_id=unused)

    page = see(user, "/library")

    [unused_row, sent_row] = page.all("li", **{"class": "resume"})
    assert "QA Analyst at Harbor Robotics" in sent_row.text
    assert page.all("a", href=f"/job/{sent['id']}")
    assert "Delete" not in sent_row.text
    assert "Delete for good" in unused_row.text
    assert "1 draft will lose this resume." in unused_row.text
    delete_forms = [
        item["action"] for item in page.all("form") if "/delete" in item["action"]
    ]
    assert delete_forms == [f"/library/{unused}/delete"]


def test_deleting_through_the_page(user):
    resume_id = upload(user)

    response = user.post(f"/library/{resume_id}/delete")

    assert response.headers["location"] == "/library"
    assert "Resume deleted." in see(user, "/library").text
    assert stored_files() == []


def test_deleting_a_resume_that_was_sent_since_the_page_was_opened(user):
    job = add_applied(user)

    response = user.post(f"/library/{job['resume_id']}/delete")

    assert response.status_code == 409
    assert "part of an applied job" in Page(response.text).text


# --- Safety ---


def test_nothing_that_is_typed_becomes_code(user):
    attack = '"><script>alert(1)</script>'
    resume_id = upload(user, f"{attack}.pdf")
    link = "https://example.com/?q=" + attack
    job = add_applied(
        user,
        company=attack,
        role=attack,
        note=attack,
        apply_url=link,
        resume_id=resume_id,
    )
    add_draft(user, company=attack, role=attack, note=f"</textarea>{attack}")

    for path in ("/open", f"/job/{job['id']}", "/job/2", "/library", "/new"):
        html = user.get(path).text
        assert "<script>alert" not in html, path
        [script] = Page(html).all("script")
        assert script["src"].startswith("/static/page.js")


def test_pages_may_not_be_framed_cached_or_run_other_scripts(user):
    for path in ("/open", "/history", "/new", "/library"):
        headers = user.get(path).headers
        assert headers["cache-control"] == "no-store"
        policy = headers["content-security-policy"]
        for rule in (
            "default-src 'none'",
            "script-src 'self'",
            "frame-ancestors 'none'",
        ):
            assert rule in policy


def test_errors_are_pages_for_people_and_json_for_programs(user, visitor):
    browser = {"Accept": "text/html,application/xhtml+xml"}

    missing_page = user.get("/no-such-page")
    assert missing_page.status_code == 404
    assert "There is no such page" in Page(missing_page.text).text
    assert user.get("/job/abc").status_code == 400

    clicked = user.get("/resumes/9/file", headers=browser)
    assert clicked.status_code == 403
    assert "This is not yours" in Page(clicked.text).text
    assert (
        visitor.get("/resumes/9/file", headers=browser).headers["location"] == "/login"
    )
    assert user.get("/resumes/9/file").json() == {
        "detail": "This resume does not exist or is not yours."
    }
    assert user.get("/jobs/1/unknown").json() == {"detail": "Not Found"}
