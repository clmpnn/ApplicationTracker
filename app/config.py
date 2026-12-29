"""Settings, read from environment variables or a local .env file."""

import hashlib
import os
from pathlib import Path
from typing import Literal, Self

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class Settings(BaseSettings):
    """Only DATABASE_URL is needed. Everything else has a default that works."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        extra="ignore",
        env_ignore_empty=True,  # an empty variable counts as not set
        str_strip_whitespace=True,  # a space or a line break is easily pasted along
    )

    database_url: str = ""
    secret_key: str = ""  # signs the login cookie
    cookie_secure: bool = True  # send the login cookie over https only
    sign_up: Literal["open", "closed"] = "open"

    # Where resume files are kept: as files in STORAGE_DIR, or in the database.
    storage: Literal["disk", "database"] | None = None
    storage_dir: Path = Path("storage")

    # The mail account that sends links to people who forgot their password. With Brevo,
    # the first three are enough. The sender has to be set, because Brevo does not
    # deliver emails that come from the login.
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    smtp_host: str = "smtp-relay.brevo.com"
    smtp_port: int = 465

    # Where those links lead, and where other sites find the picture for a link to the
    # app. It is never taken from a request, because then a visitor could make the app
    # send out links to another website. Vercel and Render set the other two by
    # themselves.
    app_url: str = Field(
        default="",
        validation_alias=AliasChoices(
            "APP_URL", "VERCEL_PROJECT_PRODUCTION_URL", "RENDER_EXTERNAL_URL"
        ),
    )

    vercel: bool = False  # Vercel sets this one itself

    @field_validator("database_url")
    @classmethod
    def check_the_address(cls, url: str) -> str:
        if not url:
            raise ValueError(
                "DATABASE_URL is missing. On your own machine, copy .env.example to "
                ".env. On a host, add it to the environment variables of the project."
            )
        # Some hosts hand out postgres://, which SQLAlchemy does not know.
        return url.replace("postgres://", "postgresql://", 1)

    @field_validator("secret_key")
    @classmethod
    def refuse_a_short_key(cls, key: str) -> str:
        if key and len(key) < 32:
            raise ValueError("SECRET_KEY needs 32 characters or more. Or leave it out.")
        return key

    @field_validator("storage_dir")
    @classmethod
    def start_at_the_project(cls, path: Path) -> Path:
        """Let a relative path start here, wherever the app is started from."""
        return (ROOT / path).resolve()

    @field_validator("app_url")
    @classmethod
    def complete_the_address(cls, address: str) -> str:
        """Vercel leaves out the https://."""
        if address and "://" not in address:
            address = f"https://{address}"
        return address.rstrip("/")

    @model_validator(mode="after")
    def make_a_key(self) -> Self:
        """Without SECRET_KEY, make one from DATABASE_URL.

        On a host, that holds the password of the database. It is as secret as a key
        has to be, and there is one thing less to set up.
        """
        if not self.secret_key:
            text = f"login cookie {self.database_url}"
            self.secret_key = hashlib.sha256(text.encode()).hexdigest()
        return self

    @model_validator(mode="after")
    def choose_a_storage(self) -> Self:
        """Without STORAGE, use the disk if there is one. Vercel has none."""
        if self.storage is None:
            folders = [self.storage_dir, *self.storage_dir.parents]
            nearest = next(folder for folder in folders if folder.exists())
            self.storage = "disk" if os.access(nearest, os.W_OK) else "database"
        return self

    @property
    def is_local(self) -> bool:
        """Your own machine: plain http, and the database right there."""
        host = make_url(self.database_url).host
        return not self.cookie_secure and host in LOCAL_HOSTS

    @property
    def has_mail_account(self) -> bool:
        return bool(self.smtp_user and self.smtp_password and self.mail_from)

    @property
    def can_send_mail(self) -> bool:
        """On your own machine, an email without a mail account goes to the terminal.

        A live site must never do that. Its log would hold links that open an account.
        """
        return self.is_local or (self.has_mail_account and bool(self.app_url))

    @property
    def max_file_mb(self) -> int:
        """Vercel takes requests of up to 4.5 MB, which leaves 4 MB for a file."""
        return 4 if self.vercel else 5


settings = Settings()
