"""What comes in and goes out, with the limits on each field.

The JSON API and the HTML forms validate with the same models, so both apply
the same limits and show the same messages.
"""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Path
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from app.config import settings
from app.links import ApplyUrl
from app.models import JobStatus

# One sentence per field that states the whole rule, whichever part was broken.
# Keep these in step with the limits in the models below.
FIELD_RULES = {
    "email": "Enter a valid email address.",
    "password": "Enter a password of 8 to 128 characters.",
    "new_password": "Enter a password of 8 to 128 characters.",
    "token": "Use the part of the link after token=.",
    "company": "Enter the company, in up to 200 characters.",
    "role": "Enter the role, in up to 200 characters.",
    "apply_url": "Use a full link that starts with https://.",
    "resume_id": "Choose a resume from your library.",
    "note": "Keep the note under 10,000 characters.",
    "status": "Choose draft, applied, replied, rejected or closed.",
    "view": "Choose open or history.",
    "label": "Name the resume, in up to 100 characters.",
    "file": f"Choose a .pdf or .docx file of up to {settings.max_file_mb} MB.",
}
NOT_A_FIELD = "This cannot be set here."
STATUS_ELSEWHERE = "Change the status with POST /jobs/{id}/status."


def field_errors(errors: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Turn Pydantic's error list into one message per field."""
    messages: dict[str, str] = {}
    for error in errors:
        # A location looks like ("body", "company") or ("query", "view"), or just
        # ("body",) when the body as a whole could not be read.
        name = str(error["loc"][-1]) if len(error["loc"]) > 1 else "body"
        rule = FIELD_RULES.get(name, error["msg"])
        if error["type"] == "extra_forbidden":
            rule = STATUS_ELSEWHERE if name == "status" else NOT_A_FIELD
        elif error["type"] == "json_invalid":
            name, rule = "body", "This is not valid JSON."
        messages.setdefault(name, rule)
    return messages


# --- In ---

# PostgreSQL's range for an id
Id = Annotated[int, Field(ge=1, le=2_147_483_647)]
IdInPath = Annotated[int, Path(ge=1, le=2_147_483_647)]

Email = Annotated[EmailStr, AfterValidator(str.lower)]

NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f]*$"
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
        pattern=NO_CONTROL_CHARACTERS,
    ),
]
ResumeLabel = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
        pattern=NO_CONTROL_CHARACTERS,
    ),
]
# Line breaks are fine in a note. PostgreSQL cannot store the character 0.
Note = Annotated[str, StringConstraints(max_length=10_000, pattern=r"^[^\x00]*$")]


class LogIn(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=128)]


NewPassword = Annotated[str, Field(min_length=8, max_length=128)]


class SignUp(BaseModel):
    email: Email
    password: NewPassword


class ForgotPassword(BaseModel):
    email: Email


class ResetPassword(BaseModel):
    token: str
    new_password: NewPassword


class JobIn(BaseModel):
    """A new draft. Only the company and the role are needed to save one."""

    model_config = ConfigDict(extra="forbid")

    company: Name
    role: Name
    apply_url: ApplyUrl | None = None
    resume_id: Id | None = None
    note: Note = ""


class JobEdit(BaseModel):
    """What to change about a job. Anything left out stays as it is.

    A draft can lose its link or its resume again, by sending null.
    """

    model_config = ConfigDict(extra="forbid")

    company: Name | None = None
    role: Name | None = None
    apply_url: ApplyUrl | None = None
    resume_id: Id | None = None
    note: Note | None = None

    @field_validator("company", "role", "note")
    @classmethod
    def refuse_null(cls, value: str | None) -> str | None:
        """Runs only for a field that was sent, so None means it was null."""
        if value is None:
            raise ValueError("cannot be null")
        return value


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: JobStatus


# --- Out ---

UtcDatetime = Annotated[datetime, AfterValidator(lambda value: value.astimezone(UTC))]


class MessageOut(BaseModel):
    detail: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    apply_url: str | None
    resume_id: int | None
    resume_label: str | None
    status: JobStatus
    note: str
    applied_at: UtcDatetime | None
    created_at: UtcDatetime


class AppliedJobOut(BaseModel):
    """A job that was sent with a certain resume."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    status: JobStatus


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    original_filename: str
    content_type: str
    size_bytes: int
    uploaded_at: UtcDatetime
    applied_jobs: list[AppliedJobOut] = Field(
        description="As long as there is one, the resume cannot be deleted."
    )


class ErrorOut(BaseModel):
    detail: str
    fields: dict[str, str] | None = Field(
        default=None, description="Only on 400: one message per field."
    )
