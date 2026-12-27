"""Forgotten passwords: the link in the email, and everything it must not do."""

import re
import smtplib
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import recovery
from app.config import Settings, settings
from app.main import app
from app.models import User
from tests.conftest import PASSWORD
from tests.helpers import Page, add_applied, add_draft, get_job, reset, see

EMAIL = "user@example.com"
NEW_PASSWORD = "a new password"
BAD_LINK = "This link is too old or was already used. Ask for a new one."


@pytest.fixture(autouse=True)
def on_your_own_machine(monkeypatch):
    """Without a mail account, emails are printed there. That is easy to read back."""
    monkeypatch.setattr(Settings, "is_local", True)


@pytest.fixture
def emails(capsys):
    """Return the emails since the last look, as pairs of an address and a token."""

    def read():
        printed = capsys.readouterr().out
        return re.findall(r"To: (\S+)\nSubject: .*?token=(\S+)", printed, re.S)

    return read


@pytest.fixture
def ask(visitor, emails):
    """Ask for a link. Return the token in the email, or None if there is no email."""

    def ask_for(email=EMAIL):
        response = visitor.post("/auth/forgot-password", json={"email": email})
        assert response.status_code == 202, response.text
        sent = emails()
        assert all(to == email for to, _ in sent)
        return sent[0][1] if sent else None

    return ask_for


@pytest.fixture
def let_pass(monkeypatch, db):
    """Let some minutes pass, both for the links and for the pause between emails."""
    real_time, passed = time.time, 0

    def minutes(number):
        nonlocal passed
        passed += number * 60
        monkeypatch.setattr(time, "time", lambda: real_time() + passed)
        earlier = "UPDATE users SET link_sent_at = link_sent_at - interval '1 min' * :n"
        db.execute(text(earlier), {"n": number})
        db.commit()

    return minutes


def log_in(email, password):
    account = {"email": email, "password": password}
    return TestClient(app).post("/auth/login", json=account).status_code


# --- The whole way, on the pages ---


def test_a_forgotten_password_can_be_replaced(user, visitor, emails):
    job = add_applied(user)
    assert see(visitor, "/login").all("a", href="/forgot-password")

    asked = visitor.post("/forgot-password", data={"email": "User@Example.com"})
    assert (asked.status_code, asked.headers["location"]) == (303, "/forgot-password")
    assert f"If {EMAIL} has an account" in see(visitor, "/forgot-password").text

    [(to, token)] = emails()
    assert to == EMAIL
    page = see(visitor, f"/reset-password?token={token}")
    assert EMAIL in page.text
    assert page.form == {"token": token, "new_password": ""}
    page.button("Save password")

    form = page.form | {"new_password": NEW_PASSWORD}
    saved = visitor.post("/reset-password", data=form)
    assert (saved.status_code, saved.headers["location"]) == (303, "/login")
    assert "Password changed. Sign in with the new one." in see(visitor, "/login").text

    account = {"email": EMAIL, "password": NEW_PASSWORD}
    assert log_in(EMAIL, PASSWORD) == 401
    assert visitor.post("/login", data=account).headers["location"] == "/open"
    assert get_job(visitor, job["id"]) == job  # everything is still there


def test_the_email_has_the_whole_link(user, visitor, capsys, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "https://jobs.example.com")

    visitor.post("/auth/forgot-password", json={"email": EMAIL})

    email = capsys.readouterr().out
    link = re.search(r"^https://jobs\.example\.com(/reset-password\S+)$", email, re.M)
    see(visitor, link[1]).button("Save password")


# --- What a link can do, and for how long ---


def test_a_link_works_once(user, visitor, ask):
    token = ask()

    first = reset(visitor, token, NEW_PASSWORD)
    second = reset(visitor, token, "a third password")

    assert (first.status_code, first.content) == (204, b"")
    assert (second.status_code, second.json()) == (403, {"detail": BAD_LINK})
    assert log_in(EMAIL, NEW_PASSWORD) == 200


def test_using_one_link_ends_the_others(user, visitor, ask, let_pass):
    first = ask()
    let_pass(10)
    second = ask()
    assert None not in (first, second)

    assert reset(visitor, second, NEW_PASSWORD).status_code == 204
    assert reset(visitor, first, "a third password").status_code == 403


@pytest.mark.parametrize(("minutes", "status_code"), [(59, 204), (61, 403)])
def test_a_link_works_for_one_hour(user, visitor, ask, let_pass, minutes, status_code):
    token = ask()
    let_pass(minutes)

    assert reset(visitor, token, NEW_PASSWORD).status_code == status_code


def test_a_link_does_not_open_a_new_account_with_the_same_id(user, db, sign_up, ask):
    """This happens when the database is set up again."""
    token = ask()
    db.execute(text("TRUNCATE users, resumes, jobs, status_events RESTART IDENTITY"))
    db.commit()
    assert reset(user, token, NEW_PASSWORD).status_code == 403

    newcomer = sign_up("newcomer@example.com")
    assert db.get(User, 1).email == "newcomer@example.com"
    assert reset(user, token, NEW_PASSWORD).status_code == 403
    assert newcomer.get("/jobs").status_code == 200


def test_a_reset_ends_every_login_to_the_account(user, other_user, visitor, ask):
    """Whoever knew the old password is out, also in a browser that was signed in."""
    reset(visitor, ask(), NEW_PASSWORD)

    assert user.get("/jobs").status_code == 401
    assert other_user.get("/jobs").status_code == 200
    assert log_in("other@example.com", PASSWORD) == 200


@pytest.mark.parametrize(
    ("path", "send"), [("/auth/reset-password", "json"), ("/reset-password", "data")]
)
def test_a_link_signs_out_whoever_uses_it(user, other_user, ask, path, send):
    """Otherwise a shared browser would go on in the wrong account."""
    body = {"token": ask(), "new_password": NEW_PASSWORD}

    assert other_user.post(path, **{send: body}).status_code in (204, 303)

    assert other_user.get("/jobs").status_code == 401


def test_only_the_app_can_make_a_token(user, visitor, ask):
    token = ask()
    user_id, code = recovery.tokens.loads(token)
    made_up = [
        "",
        "nonsense",
        "ü",
        token[:-1],
        ("B" if token[0] == "A" else "A") + token[1:],
        user.cookies["tracker_login"],  # signed too, but for something else
        recovery.tokens.dumps([user_id, "another code"]),
        recovery.tokens.dumps([user_id + 1, code]),
    ]

    for wrong in made_up:
        page = visitor.get("/reset-password", params={"token": wrong})
        assert (
            page.status_code == reset(visitor, wrong, NEW_PASSWORD).status_code == 403
        ), wrong
    assert reset(visitor, token, NEW_PASSWORD).status_code == 204


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"new_password": NEW_PASSWORD}, "token"),
        ({"token": "x"}, "new_password"),
        ({"token": "x", "new_password": "7 chars"}, "new_password"),
        ({"token": "x", "new_password": "x" * 129}, "new_password"),
    ],
)
def test_the_api_names_what_is_wrong(visitor, body, field):
    response = visitor.post("/auth/reset-password", json=body)

    assert response.status_code == 400
    assert list(response.json()["fields"]) == [field]


def test_a_bad_new_password_does_not_use_up_the_link(user, visitor, ask):
    token = ask()
    form = {"token": token, "new_password": "7 chars"}

    response = visitor.post("/reset-password", data=form)

    page = Page(response.text)
    assert response.status_code == 400
    assert "Enter a password of 8 to 128 characters." in page.text
    assert page.form == {"token": token, "new_password": ""}
    assert "7 chars" not in response.text
    assert reset(visitor, token, NEW_PASSWORD).status_code == 204


def test_a_link_that_is_no_good_leads_to_a_new_one(user, visitor, ask):
    form = {"token": ask(), "new_password": NEW_PASSWORD}
    visitor.post("/reset-password", data=form)

    for response in (
        visitor.get("/reset-password", params={"token": form["token"]}),
        visitor.post("/reset-password", data=form),
        visitor.get("/reset-password"),
    ):
        page = Page(response.text)
        assert response.status_code == 403
        assert BAD_LINK in page.text
        page.button("Send link")


def test_a_link_can_be_opened_from_another_website(user, visitor, ask):
    """Such as Gmail in the browser, or the one where Brevo counts the clicks."""
    path = f"/reset-password?token={ask()}"

    page = visitor.get(path, headers={"Sec-Fetch-Site": "cross-site"})

    assert page.status_code == 200


# --- Asking for a link ---


def test_asking_for_a_link_changes_nothing(user, ask):
    """Anyone can type in someone else's address."""
    assert ask()

    assert user.get("/jobs").status_code == 200
    assert log_in(EMAIL, PASSWORD) == 200


def test_the_answer_does_not_say_who_has_an_account(user, visitor, emails):
    known, unknown = (
        visitor.post("/auth/forgot-password", json={"email": email})
        for email in (EMAIL, "nobody@example.com")
    )

    assert known.status_code == unknown.status_code == 202
    same = unknown.text.replace("nobody@example.com", EMAIL)
    assert known.text == same
    assert [to for to, _ in emails()] == [EMAIL]


def test_an_account_gets_one_email_every_five_minutes(user, other_user, ask, let_pass):
    assert ask() is not None
    assert ask() is None

    assert ask("other@example.com") is not None  # it is a limit for each account
    let_pass(4)
    assert ask() is None
    let_pass(1)
    assert ask() is not None


@pytest.mark.parametrize("email", ["", "nope", "<b>@example.com"])
def test_a_bad_address_is_pointed_out(visitor, email):
    message = "Enter a valid email address."

    response = visitor.post("/forgot-password", data={"email": email})
    api = visitor.post("/auth/forgot-password", json={"email": email})

    page = Page(response.text)
    assert response.status_code == api.status_code == 400
    assert message in page.text
    assert page.form == {"email": email}
    assert api.json()["fields"] == {"email": message}


def test_the_link_leads_to_this_app_whatever_the_request_says(user, capsys):
    """A made-up Host must not send the token to someone else's website."""
    evil = TestClient(app, base_url="https://evil.example")
    headers = {"X-Forwarded-Host": "evil.example"}

    evil.post("/auth/forgot-password", json={"email": EMAIL}, headers=headers)

    email = capsys.readouterr().out
    assert "\nhttp://localhost:8000/reset-password?token=" in email
    assert "evil" not in email


@pytest.mark.parametrize("path", ["/forgot-password", "/reset-password"])
def test_other_websites_cannot_use_the_forms(user, visitor, emails, path):
    headers = {"Sec-Fetch-Site": "cross-site"}

    response = visitor.post(path, data={"email": EMAIL}, headers=headers)

    assert response.status_code == 403
    assert "another website" in response.text
    assert emails() == []


def test_a_site_that_takes_no_new_accounts_still_helps(user, ask, monkeypatch):
    monkeypatch.setattr(settings, "sign_up", "closed")

    assert reset(user, ask(), NEW_PASSWORD).status_code == 204


# --- The mail server ---


class MailServer:
    """Stands in for smtplib and remembers what it was asked to do."""

    log: list = []
    failure: Exception | None = None

    def __init__(self, host, port, timeout, context=None):
        assert timeout == 10
        assert context is None or context.check_hostname
        self.log.append(("connect", host, port, "encrypted" if context else "plain"))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.log.append(("close",))

    def starttls(self, context):
        assert context.check_hostname
        self.log.append(("encrypt",))

    def login(self, user, password):
        if self.failure:
            raise self.failure
        self.log.append(("login", user, password))

    def send_message(self, message):
        self.log.append(("send", message))


@pytest.fixture
def mail_server(monkeypatch):
    """A live site with a mail account."""
    monkeypatch.setattr(MailServer, "log", [])
    monkeypatch.setattr(MailServer, "failure", None)
    monkeypatch.setattr(smtplib, "SMTP", MailServer)
    monkeypatch.setattr(smtplib, "SMTP_SSL", MailServer)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "login@example.com")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    monkeypatch.setattr(settings, "mail_from", "jobs@example.com")
    monkeypatch.setattr(settings, "app_url", "https://jobs.example.com")
    monkeypatch.setattr(Settings, "is_local", False)
    return MailServer


@pytest.mark.parametrize(
    ("port", "first_steps"),
    [
        (465, [("connect", "smtp.example.com", 465, "encrypted")]),
        (587, [("connect", "smtp.example.com", 587, "plain"), ("encrypt",)]),
    ],
)
def test_the_email_goes_out_over_an_encrypted_connection(
    user, visitor, mail_server, monkeypatch, capsys, port, first_steps
):
    monkeypatch.setattr(settings, "smtp_port", port)

    response = visitor.post("/auth/forgot-password", json={"email": EMAIL})

    assert response.status_code == 202
    assert "on its way" in response.json()["detail"]
    *steps, (_, message), closed = mail_server.log
    assert steps == [*first_steps, ("login", "login@example.com", "secret")]
    assert closed == ("close",)
    assert message["To"] == EMAIL
    assert message["Date"]
    assert message["Message-ID"]
    assert "token=" in message.as_string()
    assert capsys.readouterr().out == ""  # printed only without a mail account


@pytest.mark.parametrize(
    ("mail_from", "sender"),
    [
        ("jobs@example.com", "Application Tracker <jobs@example.com>"),
        ("Avery <avery@example.com>", "Avery <avery@example.com>"),
    ],
)
def test_the_sender_comes_from_the_settings(
    user, visitor, mail_server, monkeypatch, mail_from, sender
):
    monkeypatch.setattr(settings, "mail_from", mail_from)

    visitor.post("/auth/forgot-password", json={"email": EMAIL})

    assert mail_server.log[-2][1]["From"] == sender


def test_the_email_has_the_same_link_as_text_and_as_html(user, visitor, mail_server):
    """Mail programs show one of the two."""
    visitor.post("/auth/forgot-password", json={"email": EMAIL})

    text, html = (part.get_content() for part in mail_server.log[-2][1].iter_parts())
    link = r"^https://jobs\.example\.com/reset-password\?token=(\S+)$"
    found = re.search(link, text, re.M)
    [anchor] = Page(html).all("a")
    assert anchor["href"] == found[0]
    assert anchor.text == "Choose a new password"
    assert "works once, for one hour" in text
    assert "works once, for one hour" in html
    assert reset(visitor, found[1], NEW_PASSWORD).status_code == 204


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError("timed out"),
        ConnectionRefusedError("refused"),
        smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed"),
        smtplib.SMTPAuthenticationError(525, b"5.7.1 Unauthorized IP address"),
        smtplib.SMTPSenderRefused(450, b"Your SMTP account is not yet activated", ""),
        UnicodeEncodeError("ascii", "\xa0", 0, 1, "ordinal not in range(128)"),
    ],
)
def test_a_failed_email_is_admitted_and_can_be_tried_again(
    user, visitor, mail_server, failure
):
    mail_server.failure = failure
    message = "The email could not be sent. Try again later."

    api = visitor.post("/auth/forgot-password", json={"email": EMAIL})
    response = visitor.post("/forgot-password", data={"email": EMAIL})

    page = Page(response.text)
    assert (api.status_code, api.json()) == (503, {"detail": message})
    assert response.status_code == 503
    assert message in page.text
    assert page.form == {"email": EMAIL}
    mail_server.failure = None
    api = visitor.post("/auth/forgot-password", json={"email": EMAIL})
    assert api.status_code == 202
    assert mail_server.log[-2][0] == "send"  # without waiting for five minutes


def test_nobody_waits_for_the_mail_server(user, visitor, mail_server, monkeypatch, db):
    """Sending takes a second or more. The account can be used in the meantime."""

    def send_message(server, message):
        db.execute(text("SELECT id FROM users FOR UPDATE NOWAIT"))
        db.rollback()
        server.log.append(("send", add_draft(user)))

    monkeypatch.setattr(mail_server, "send_message", send_message)

    api = visitor.post("/auth/forgot-password", json={"email": EMAIL})

    assert api.status_code == 202
    assert user.get("/jobs").json() == [mail_server.log[-2][1]]


def test_a_live_site_without_a_mail_account_does_not_offer_it(
    user, visitor, monkeypatch, capsys
):
    monkeypatch.setattr(Settings, "is_local", False)
    message = "This site cannot send email yet."

    assert not see(visitor, "/login").all("a", href="/forgot-password")
    assert message in see(visitor, "/forgot-password").text
    api = visitor.post("/auth/forgot-password", json={"email": EMAIL})

    assert (api.status_code, api.json()) == (503, {"detail": message})
    assert capsys.readouterr().out == ""  # a link never ends up in the log of a site
