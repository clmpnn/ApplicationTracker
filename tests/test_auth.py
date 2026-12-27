"""Accounts, the login cookie, and requests from other websites."""

from base64 import b64decode, b64encode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import auth
from app.config import settings
from app.main import app
from app.models import User
from tests.conftest import PASSWORD
from tests.helpers import PDF, add_draft, upload

ACCOUNT = {"email": "user@example.com", "password": PASSWORD}


def test_every_route_that_is_not_for_visitors_needs_a_login(user, visitor):
    """Goes through the routes the app really has, so a new one cannot be forgotten."""
    upload(user)
    add_draft(user)
    paths = app.openapi()["paths"]
    routes = [(method, path) for path, item in paths.items() for method in item]
    public = {
        ("post", "/auth/signup"),
        ("post", "/auth/login"),
        ("post", "/auth/forgot-password"),
        ("post", "/auth/reset-password"),
    }
    assert public < set(routes)
    assert len(routes) == 13

    for method, path in set(routes) - public:
        path = path.format(resume_id=1, job_id=1)
        form = {"data": {"label": "QA"}, "files": {"file": ("a.pdf", PDF)}}
        json = {"json": {"company": "a", "role": "b"} if path == "/jobs" else {}}
        if path.endswith("/status"):
            json = {"json": {"status": "applied"}}
        body = form if (method, path) == ("post", "/resumes") else json
        body = body if method in ("post", "patch") else {}
        response = visitor.request(method, path, **body)
        assert response.status_code == 401, (method, path, response.text)
        assert response.json() == {"detail": "Sign in first."}


@pytest.mark.parametrize("path", ["/open", "/history", "/new", "/job/1", "/library"])
def test_pages_send_visitors_to_the_login(visitor, path):
    for response in (
        visitor.get(path),
        visitor.post(path) if path != "/open" else None,
    ):
        if response is not None and response.status_code != 405:
            assert response.status_code == 303
            assert response.headers["location"] == "/login"


def test_sign_up_then_sign_out_then_sign_in(visitor):
    assert visitor.post("/auth/signup", json=ACCOUNT).json() == {
        "id": 1,
        "email": "user@example.com",
    }
    assert visitor.get("/jobs").status_code == 200

    assert visitor.post("/auth/logout").status_code == 204
    assert visitor.get("/jobs").status_code == 401

    assert visitor.post("/auth/login", json=ACCOUNT).status_code == 200
    assert visitor.get("/jobs").status_code == 200


def test_the_email_ignores_upper_and_lower_case(user, visitor):
    shouted = ACCOUNT | {"email": "USER@Example.com"}

    assert visitor.post("/auth/signup", json=shouted).status_code == 409
    assert visitor.post("/auth/login", json=shouted).status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(user, visitor):
    wrong = visitor.post("/auth/login", json=ACCOUNT | {"password": "wrong password"})
    unknown = visitor.post("/auth/login", json=ACCOUNT | {"email": "no@example.com"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Wrong email or password."}


@pytest.mark.parametrize(
    ("field", "value"),
    [("email", "not an email"), ("password", "short"), ("password", "x" * 129)],
)
def test_sign_up_checks_its_fields(visitor, field, value):
    response = visitor.post("/auth/signup", json=ACCOUNT | {field: value})

    assert response.status_code == 400
    assert list(response.json()["fields"]) == [field]


def test_the_password_is_stored_as_an_argon2_hash(user, db):
    stored = db.execute(text("SELECT password_hash FROM users")).scalar_one()

    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


def test_the_cookie_is_signed_and_hidden_from_scripts(visitor):
    response = visitor.post("/auth/signup", json=ACCOUNT)

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_a_cookie_cannot_be_rewritten_for_another_user(user, other_user):
    payload, dot, signature = user.cookies["tracker_login"].partition(".")
    content = b64decode(payload)
    assert b'"user_id": 1' in content
    forged = b64encode(content.replace(b'"user_id": 1', b'"user_id": 2')).decode()

    thief = TestClient(app, cookies={"tracker_login": forged + dot + signature})

    assert thief.get("/jobs").status_code == 401


def test_an_old_cookie_does_not_open_a_new_account_with_the_same_id(user, db, sign_up):
    """This happens when the database is set up again."""
    db.execute(text("TRUNCATE users, resumes, jobs, status_events RESTART IDENTITY"))
    db.commit()
    newcomer = sign_up("newcomer@example.com")
    assert db.get(User, 1).email == "newcomer@example.com"

    assert user.get("/jobs").status_code == 401
    assert newcomer.get("/jobs").status_code == 200


def test_the_login_key_belongs_to_one_password():
    one, two = (User(password_hash=auth.hasher.hash(PASSWORD)) for _ in range(2))

    assert auth.login_key(one) == auth.login_key(one) != auth.login_key(two)


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
    ],
)
def test_another_website_cannot_act_with_the_login(user, headers):
    job = add_draft(user)

    answers = [
        user.post("/jobs", json={"company": "a", "role": "b"}, headers=headers),
        user.patch(f"/jobs/{job['id']}", json={"note": "x"}, headers=headers),
        user.post("/new", data={"company": "a", "role": "b"}, headers=headers),
    ]

    assert [answer.status_code for answer in answers] == [403] * 3
    assert user.get("/jobs").json() == [job]


@pytest.mark.parametrize(
    "headers", [{"Sec-Fetch-Site": "same-origin"}, {"Origin": "http://testserver"}]
)
def test_the_app_itself_can(user, headers):
    response = user.post("/jobs", json={"company": "a", "role": "b"}, headers=headers)

    assert response.status_code == 201


def test_sign_up_can_be_closed(user, visitor, monkeypatch):
    monkeypatch.setattr(settings, "sign_up", "closed")
    account = {"email": "new@example.com", "password": PASSWORD}

    refused = visitor.post("/auth/signup", json=account)

    assert refused.status_code == 403
    assert refused.json() == {"detail": "This site takes no new accounts."}
    assert visitor.post("/auth/login", json=account).status_code == 401
    # Everyone who has an account keeps it.
    account["email"] = "user@example.com"
    assert visitor.post("/auth/login", json=account).status_code == 200
    assert user.get("/jobs").status_code == 200
