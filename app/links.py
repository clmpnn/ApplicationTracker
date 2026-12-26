"""The apply link: what counts as one, and when two of them are the same."""

from typing import Annotated
from urllib.parse import urlsplit, urlunsplit

from pydantic import AfterValidator, AnyUrl, TypeAdapter, UrlConstraints

MAX_LENGTH = 2048  # an index in PostgreSQL cannot hold much more

HTTPS_URL = TypeAdapter[AnyUrl](
    Annotated[AnyUrl, UrlConstraints(allowed_schemes=["https"])]
)


def check_link(link: str) -> str:
    """Return the link in the form in which browsers understand it, or refuse it.

    What is checked and saved is therefore exactly what a click will open.
    """
    url = HTTPS_URL.validate_python(link)
    if url.username or url.password:
        raise ValueError("a link must not contain a user name or a password")
    if len(str(url)) > MAX_LENGTH:
        raise ValueError(f"a link can have up to {MAX_LENGTH} characters")
    return str(url)


ApplyUrl = Annotated[str, AfterValidator(check_link)]


def normalize(link: str) -> str:
    """Return what all spellings of the same link have in common.

    https://WWW.Acme.com/Jobs/7/ and https://acme.com/Jobs/7 are the same job.
    Everything after the host is kept as it is: there, upper and lower case can
    make a difference, and the query often holds the number of the job.
    """
    parts = urlsplit(link)
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc.lower().removeprefix("www."),
            parts.path.rstrip("/"),
            parts.query,
            parts.fragment,
        )
    )
