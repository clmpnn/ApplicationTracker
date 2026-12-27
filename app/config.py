"""Settings, read from environment variables or a local .env file."""

import hashlib
import os
from pathlib import Path
from typing import Literal, Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Only DATABASE_URL is needed. Everything else has a default that works."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        extra="ignore",
        env_ignore_empty=True,  # an empty variable counts as not set
    )

    database_url: str = ""
    secret_key: str = ""  # signs the login cookie
    cookie_secure: bool = True  # send the login cookie over https only
    sign_up: Literal["open", "closed"] = "open"

    # Where resume files are kept: as files in STORAGE_DIR, or in the database.
    storage: Literal["disk", "database"] | None = None
    storage_dir: Path = Path("storage")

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
    def max_file_mb(self) -> int:
        """Vercel takes requests of up to 4.5 MB, which leaves 4 MB for a file."""
        return 4 if self.vercel else 5


settings = Settings()
