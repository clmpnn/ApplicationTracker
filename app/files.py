"""Resume files: which ones are accepted, how they are named, and the storage folder.

The app never opens a resume to read it. It looks at the ending of the name, the
first bytes and the size, and nothing else.
"""

import logging
import re
import uuid
from pathlib import PurePosixPath
from typing import NamedTuple
from urllib.parse import quote

from app.config import settings
from app.errors import BadInput, FileMissing

# A safety limit for one file, not for how many there are.
MAX_BYTES = settings.max_file_mb * 1024 * 1024

TOO_LARGE = f"The file is larger than {settings.max_file_mb} MB."

log = logging.getLogger(__name__)


class FileType(NamedTuple):
    name: str
    content_type: str
    first_bytes: bytes


FILE_TYPES = {
    ".pdf": FileType("PDF", "application/pdf", b"%PDF"),
    ".docx": FileType(
        "Word file",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        b"PK",
    ),
}


def clean_filename(name: str) -> str:
    """Make a file name safe to store, to show and to send in a header.

    Drops any folders, characters that cannot be seen, and the ones that Windows
    does not allow in a name.
    """
    name = re.split(r"[/\\]", name)[-1]
    name = "".join(char for char in name if char.isprintable()).strip()
    stem, suffix = PurePosixPath(name).stem, PurePosixPath(name).suffix
    stem = re.sub(r'[<>:"|?*]', "_", stem).strip(". ")[:150]
    return f"{stem or 'resume'}{suffix[:20]}"


def check(filename: str, content: bytes) -> str:
    """Return the ending of a file that is fine, .pdf or .docx, or refuse it."""
    suffix = PurePosixPath(filename).suffix.lower()
    file_type = FILE_TYPES.get(suffix)
    if file_type is None:
        problem = "Only .pdf and .docx files are accepted."
    elif len(content) > MAX_BYTES:
        problem = TOO_LARGE
    elif not content.startswith(file_type.first_bytes):
        problem = f"This file ends in {suffix}, but it is not a {file_type.name}."
    else:
        return suffix
    raise BadInput(problem, {"file": problem})


def new_path(user_id: int, suffix: str) -> str:
    """Return where to keep a new file: {user_id}/{uuid}.pdf or .docx.

    Nothing that a user typed ends up in the path.
    """
    return f"{user_id}/{uuid.uuid4()}{suffix}"


def write(storage_path: str, content: bytes) -> None:
    path = settings.storage_dir / storage_path
    path.parent.mkdir(parents=True, exist_ok=True)
    # "x" never writes over a file that is already there.
    with path.open("xb") as file:
        file.write(content)


def read(storage_path: str) -> bytes:
    """Return a stored file, and never anything outside the storage folder."""
    path = (settings.storage_dir / storage_path).resolve()
    if not path.is_relative_to(settings.storage_dir) or not path.is_file():
        log.error("No resume file at %r in %s", storage_path, settings.storage_dir)
        raise FileMissing("This file is missing from the storage folder of the app.")
    return path.read_bytes()


def remove(storage_path: str) -> None:
    """Delete a file that no row points to. If that fails, it only wastes space."""
    try:
        (settings.storage_dir / storage_path).unlink(missing_ok=True)
    except OSError:
        log.exception("Could not delete the resume file %r", storage_path)


def download_name(original_filename: str, storage_path: str) -> str:
    """Return the name to save a download under, with the ending of its real type."""
    stem = PurePosixPath(clean_filename(original_filename)).stem
    return stem + PurePosixPath(storage_path).suffix


def attachment(filename: str) -> str:
    """Return the header that makes a browser save a file, and never open it."""
    quoted = quote(filename)
    if quoted == filename:
        return f'attachment; filename="{filename}"'
    return f"attachment; filename*=utf-8''{quoted}"
