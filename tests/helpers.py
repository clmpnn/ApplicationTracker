"""Small steps that many tests share."""

from html.parser import HTMLParser
from itertools import count
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.db import engine

PDF = b"%PDF-1.7\nA made-up resume.\n%%EOF\n"
DOCX = b"PK\x03\x04 and the rest of a made-up Word file"
JOB = {"company": "Harbor Robotics", "role": "QA Analyst"}

number = count(1)


def new_link() -> str:
    return f"https://careers.example.com/jobs/{next(number)}"


def send_file(client: TestClient, name: str, content: bytes, label: str = "QA") -> Any:
    return client.post(
        "/resumes", data={"label": label}, files={"file": (name, content)}
    )


def upload(client: TestClient, name: str = "resume.pdf", content: bytes = PDF) -> int:
    response = send_file(client, name, content)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_draft(client: TestClient, **changes: Any) -> dict[str, Any]:
    response = client.post("/jobs", json=JOB | changes)
    assert response.status_code == 201, response.text
    return response.json()


def move(client: TestClient, job_id: int, status: str) -> Any:
    return client.post(f"/jobs/{job_id}/status", json={"status": status})


def add_applied(client: TestClient, **changes: Any) -> dict[str, Any]:
    """Save a job with a link and a resume, and mark it applied."""
    if "resume_id" not in changes:
        changes["resume_id"] = upload(client)
    job = add_draft(client, **{"apply_url": new_link()} | changes)
    response = move(client, job["id"], "applied")
    assert response.status_code == 200, response.text
    return response.json()


def add_job_with_status(client: TestClient, status: str) -> dict[str, Any]:
    if status == "draft":
        return add_draft(client, apply_url=new_link(), resume_id=upload(client))
    job = add_applied(client)
    if status != "applied":
        job = move(client, job["id"], status).json()
    assert job["status"] == status
    return job


def reset(client: TestClient, token: str, password: str) -> Any:
    """Choose a new password with the token from an email."""
    body = {"token": token, "new_password": password}
    return client.post("/auth/reset-password", json=body)


def get_job(client: TestClient, job_id: int) -> dict[str, Any]:
    for view in ("open", "history"):
        for job in client.get("/jobs", params={"view": view}).json():
            if job["id"] == job_id:
                return job
    raise AssertionError(f"job {job_id} is in no view")


def files_on_disk() -> list[bytes]:
    paths = settings.storage_dir.rglob("*")
    return [path.read_bytes() for path in paths if path.is_file()]


def files_in_database() -> list[bytes]:
    query = text("SELECT content FROM resumes WHERE content IS NOT NULL ORDER BY id")
    with engine.connect() as connection:
        return list(connection.scalars(query))


def stored_files() -> list[bytes]:
    """The content of every file that the app keeps, wherever it is."""
    return files_on_disk() + files_in_database()


class Element(dict[str, str]):
    """An element of a page: its attributes, its tag and all text inside it."""

    def __init__(self, tag: str, attributes: dict[str, str]) -> None:
        super().__init__(attributes)
        self.tag, self.text = tag, ""


class Page(HTMLParser):
    """A page, read well enough to see what a person would find on it."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.elements: list[Element] = []
        self.open: list[Element] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = Element(tag, {name: value or "" for name, value in attrs})
        self.elements.append(element)
        if tag not in ("input", "meta", "link", "br"):
            self.open.append(element)

    def handle_endtag(self, tag: str) -> None:
        assert self.open.pop().tag == tag, f"{tag} is closed in the wrong place"

    def handle_data(self, data: str) -> None:
        for element in self.open:
            element.text += data

    def all(self, tag: str, **attributes: str) -> list[Element]:
        return [
            element
            for element in self.elements
            if element.tag == tag and attributes.items() <= element.items()
        ]

    @property
    def text(self) -> str:
        return " ".join(self.all("main")[0].text.split())

    def button(self, text: str) -> Element:
        [button] = [item for item in self.all("button") if item.text.strip() == text]
        return button

    @property
    def form(self) -> dict[str, str]:
        """What a browser would send for the fields of the page as they are."""
        inputs = [item for item in self.all("input") if "name" in item]
        fields = {item["name"]: item.get("value", "") for item in inputs}
        fields |= {item["name"]: item.text[1:] for item in self.all("textarea")}
        for select in self.all("select"):
            chosen = [item for item in self.all("option") if "selected" in item]
            fields[select["name"]] = chosen[0]["value"] if chosen else ""
        return fields


def see(client: TestClient, path: str) -> Page:
    response = client.get(path)
    assert response.status_code == 200, response.text
    return Page(response.text)
