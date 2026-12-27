"""The settings. A live site needs only one of them, so the others have to be right."""

import json
import os
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from tests.conftest import ROOT

LIVE = "postgresql://owner:npg_abc@ep-cool-sun-1.us-east-1.aws.neon.tech/neondb"


@pytest.fixture(autouse=True)
def nothing_set(monkeypatch):
    """Start without the settings that the other tests use."""
    names = [name.upper() for name in Settings.model_fields]
    for name in [*names, "VERCEL_PROJECT_PRODUCTION_URL", "RENDER_EXTERNAL_URL"]:
        monkeypatch.delenv(name, raising=False)


def read(**values):
    return Settings(_env_file=None, **values)


def test_only_the_database_is_needed():
    live = read(database_url=LIVE)

    assert live.cookie_secure is True
    assert live.sign_up == "open"
    assert live.storage == "disk"
    assert live.max_file_mb == 5


@pytest.mark.parametrize("values", [{}, {"database_url": ""}])
def test_a_missing_database_says_what_to_do(values):
    with pytest.raises(ValidationError, match=r"copy \.env\.example to \.env"):
        read(**values)


def test_the_short_name_of_postgresql_works_too():
    assert read(database_url=LIVE.replace("ql://", "://")).database_url == LIVE


def test_spaces_and_line_breaks_around_a_value_are_dropped():
    assert read(database_url=f" {LIVE}\n").database_url == LIVE


# --- The key that signs the login cookie ---


def test_the_key_comes_from_the_database_address():
    key = read(database_url=LIVE).secret_key

    assert len(key) == 64
    assert "npg_abc" not in key
    assert read(database_url=LIVE).secret_key == key
    assert read(database_url=LIVE.replace("npg_abc", "npg_abd")).secret_key != key


def test_a_key_of_your_own_comes_first():
    key = "a real key that is long enough to use"

    assert read(database_url=LIVE, secret_key=key).secret_key == key
    with pytest.raises(ValidationError, match="needs 32 characters or more"):
        read(database_url=LIVE, secret_key="short")


# --- Where the files go ---


def test_without_a_disk_the_files_go_to_the_database(monkeypatch):
    monkeypatch.setattr("app.config.os.access", lambda *_: False)

    assert read(database_url=LIVE).storage == "database"
    assert read(database_url=LIVE, storage="disk").storage == "disk"


def test_a_folder_that_does_not_exist_yet_counts_as_disk(tmp_path):
    folder = tmp_path / "not" / "there" / "yet"

    assert read(database_url=LIVE, storage_dir=folder).storage == "disk"
    assert not folder.exists()


# --- Emails for a forgotten password ---

LOCAL = "postgresql://tracker:tracker@127.0.0.1:5433/tracker"
MAIL_ACCOUNT = {
    "smtp_user": "7a1b2c001@smtp-brevo.com",
    "smtp_password": "an SMTP key",
    "mail_from": "you@example.com",
}


def test_brevo_needs_only_three_settings():
    live = read(database_url=LIVE, **MAIL_ACCOUNT)

    assert live.has_mail_account
    assert (live.smtp_host, live.smtp_port) == ("smtp-relay.brevo.com", 465)


@pytest.mark.parametrize("missing", MAIL_ACCOUNT)
def test_a_mail_account_with_a_gap_counts_as_none(missing):
    """Without a sender that it knows, Brevo takes an email but does not deliver it."""
    account = MAIL_ACCOUNT | {missing: " "}

    assert not read(database_url=LIVE, **account).has_mail_account


@pytest.mark.parametrize(
    ("variables", "address"),
    [
        ({"APP_URL": "https://jobs.example.com/"}, "https://jobs.example.com"),
        ({"VERCEL_PROJECT_PRODUCTION_URL": "x.vercel.app"}, "https://x.vercel.app"),
        ({"RENDER_EXTERNAL_URL": "https://x.onrender.com"}, "https://x.onrender.com"),
        (
            {"APP_URL": "https://a.example", "VERCEL_PROJECT_PRODUCTION_URL": "b.app"},
            "https://a.example",
        ),
        (
            {"APP_URL": "", "VERCEL_PROJECT_PRODUCTION_URL": "x.vercel.app"},
            "https://x.vercel.app",
        ),
        ({}, ""),
    ],
)
def test_a_live_site_sends_links_when_it_knows_its_address(
    monkeypatch, variables, address
):
    for name, value in variables.items():
        monkeypatch.setenv(name, value)

    live = read(database_url=LIVE, **MAIL_ACCOUNT)

    assert live.app_url == address
    assert live.can_send_mail is bool(address)
    assert not read(database_url=LIVE).can_send_mail  # without a mail account


@pytest.mark.parametrize(
    ("values", "is_local"),
    [
        ({"database_url": LOCAL, "cookie_secure": False}, True),
        ({"database_url": LIVE, "cookie_secure": False}, False),
        ({"database_url": LOCAL, "cookie_secure": True}, False),
    ],
)
def test_only_your_own_machine_does_without_a_mail_account(values, is_local):
    """Anywhere else, the link would end up in the log of the site."""
    assert read(**values).can_send_mail is is_local


# --- Vercel ---

UPLOADS = """
import json, re
from fastapi.testclient import TestClient
from app import files
from app.main import app

user = TestClient(app)
user.post("/auth/signup", json={"email": "a@example.com", "password": "12345678"})
answers = []
for size in (4, 4.05, 4.3):
    file = ("resume.pdf", b"%PDF".ljust(int(size * 1024 * 1024)))
    answers.append(user.post("/resumes", data={"label": "a"}, files={"file": file}))
page = user.get("/library").text
print(json.dumps({
    "status": [answer.status_code for answer in answers],
    "detail": [answer.json().get("detail") for answer in answers],
    "page": re.findall("up to . MB|data-max-mb=.*?>", page),
    "no file": user.post("/resumes", data={"label": "a"}).json()["fields"]["file"],
}))
"""


def test_a_file_on_vercel_can_have_4_mb():
    """Requests there end at 4.5 MB, so the app has to stop earlier and say why.

    The limit is read when the app starts, so this needs an app of its own.
    """
    env = os.environ | {
        "DATABASE_URL": settings.database_url,
        "COOKIE_SECURE": "false",
        "SIGN_UP": "open",
        "STORAGE": "database",
        "VERCEL": "1",
    }
    run = [sys.executable, "-c", UPLOADS]

    result = subprocess.run(run, cwd=ROOT, env=env, capture_output=True, check=True)

    too_large = "The file is larger than 4 MB."
    assert json.loads(result.stdout) == {
        "status": [201, 400, 400],
        "detail": [None, too_large, too_large],
        "page": ['data-max-mb="4">', "up to 4 MB"],
        "no file": "Choose a .pdf or .docx file of up to 4 MB.",
    }
