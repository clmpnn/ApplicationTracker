"""The resume library: what is accepted, where it is kept, and how it comes back."""

import re

import pytest
from sqlalchemy import text

from app import files, resumes
from app.config import settings
from tests.helpers import (
    DOCX,
    PDF,
    add_applied,
    add_draft,
    add_job_with_status,
    files_in_database,
    files_on_disk,
    get_job,
    new_link,
    send_file,
    stored_files,
    upload,
)

# --- Uploading ---


def test_a_resume_is_listed_with_its_details(user):
    first = send_file(user, "resume.pdf", PDF, label="  QA, two pages ").json()
    second = send_file(user, "Résumé.docx", DOCX, label="Word").json()

    assert user.get("/resumes").json() == [second, first]  # newest first
    assert first["label"] == "QA, two pages"
    assert first["original_filename"] == "resume.pdf"
    assert first["size_bytes"] == len(PDF)
    assert first["applied_jobs"] == []
    assert second["original_filename"] == "Résumé.docx"
    assert "storage_path" not in first


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("resume.pdf", DOCX),
        ("resume.docx", PDF),
        ("resume.docx", b"MZ\x90\x00"),
        ("resume.exe", PDF),
        ("resume.pdf.exe", PDF),
        ("resume.html", b"<!doctype html>"),
        ("resume.js", b"alert(1)"),
        ("resume.doc", b"\xd0\xcf\x11\xe0"),
        ("resume", PDF),
        (".pdf", PDF),
        ("resume.pdf/", PDF),
    ],
)
def test_files_that_are_refused(user, name, content):
    response = send_file(user, name, content)

    assert response.status_code == 400
    assert list(response.json()["fields"]) == ["file"]
    assert user.get("/resumes").json() == []
    assert stored_files() == []


@pytest.mark.parametrize("label", ["", "  ", "x" * 101, "two\nlines"])
def test_a_resume_needs_a_name(user, label):
    response = send_file(user, "resume.pdf", PDF, label=label)

    assert response.status_code == 400
    assert list(response.json()["fields"]) == ["label"]
    assert stored_files() == []


def test_an_upload_without_a_file_is_refused(user):
    response = user.post("/resumes", data={"label": "QA", "file": "resume.pdf"})

    assert response.status_code == 400
    assert response.json()["fields"] == {
        "file": "Choose a .pdf or .docx file of up to 5 MB."
    }


@pytest.mark.parametrize("name", ["RESUME.PDF", "my.resume.v2.pdf", "履歴書.pdf"])
def test_file_names_that_are_fine(user, name):
    assert send_file(user, name, PDF).json()["original_filename"] == name


def test_a_request_far_over_the_limit_is_cut_off(user):
    """The size counts while the request comes in, whatever its headers say."""

    def endless():
        for _ in range(9):
            yield b"x" * 1024 * 1024

    response = user.post(
        "/resumes",
        content=endless(),
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": files.TOO_LARGE,
        "fields": {"file": files.TOO_LARGE},
    }


# --- Storing ---


@pytest.mark.parametrize(
    "name",
    [
        "resume.pdf",
        "../../evil.pdf",
        "..\\..\\evil.pdf",
        "/etc/passwd.pdf",
        "a\x00.pdf",
    ],
)
def test_the_path_is_the_user_and_a_random_name(user, db, name):
    upload(user, name)

    path = db.execute(text("SELECT storage_path FROM resumes")).scalar_one()
    assert re.fullmatch(r"1/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\.pdf", path)
    assert (settings.storage_dir / path).read_bytes() == PDF


def test_a_file_is_kept_in_one_place(user, storage):
    upload(user)

    places = {"disk": files_on_disk(), "database": files_in_database()}
    assert places.pop(storage) == [PDF]
    assert places.popitem()[1] == []


def test_a_file_is_found_where_it_was_put(user, monkeypatch):
    """Changing the setting later must not lose any file."""
    on_disk = upload(user, "disk.pdf", PDF)
    monkeypatch.setattr(settings, "storage", "database")
    in_database = upload(user, "database.docx", DOCX)

    for _ in range(2):
        assert user.get(f"/resumes/{on_disk}/file").content == PDF
        assert user.get(f"/resumes/{in_database}/file").content == DOCX
        monkeypatch.setattr(settings, "storage", "disk")

    assert user.delete(f"/resumes/{on_disk}").status_code == 204
    assert user.delete(f"/resumes/{in_database}").status_code == 204
    assert stored_files() == []


def test_a_list_does_not_load_the_files(user, monkeypatch, caplog):
    """They can be 5 MB each, and the list only shows their names."""
    monkeypatch.setattr(settings, "storage", "database")
    add_applied(user)

    with caplog.at_level("INFO", logger="sqlalchemy.engine"):
        user.get("/resumes")
        user.get("/library")
        user.get("/jobs")

    assert re.search(r"resumes\.storage_path\b", caplog.text)
    assert not re.search(r"resumes\.content\b", caplog.text)


def test_every_upload_is_a_new_file(user, storage):
    job = add_applied(user, resume_id=upload(user, "resume.pdf", PDF))

    upload(user, "resume.pdf", PDF + b"a newer version")

    assert len(stored_files()) == 2
    assert get_job(user, job["id"]) == job
    assert user.get(f"/resumes/{job['resume_id']}/file").content == PDF


def test_a_file_never_replaces_another(user, db):
    upload(user)
    path = db.execute(text("SELECT storage_path FROM resumes")).scalar_one()

    with pytest.raises(FileExistsError):
        files.write(path, b"%PDF other")

    assert stored_files() == [PDF]


def test_no_file_is_left_behind_when_saving_fails(user, monkeypatch):
    # Two uploads that get the same path: the second one breaks a rule of the database.
    monkeypatch.setattr(files, "new_path", lambda *_: "1/same.pdf")
    upload(user)
    monkeypatch.setattr(files, "write", lambda *_: None)
    monkeypatch.setattr(files, "remove", removed := [].append)

    with pytest.raises(Exception, match="uq_resumes_storage_path"):
        send_file(user, "resume.pdf", PDF)

    assert removed.__self__ == ["1/same.pdf"]


# --- Downloading ---


def test_a_download_is_an_attachment_with_its_own_name(user, storage):
    resume_id = upload(user, "Resume QA.docx", DOCX)

    response = user.get(f"/resumes/{resume_id}/file")

    assert response.status_code == 200
    assert response.content == DOCX
    assert response.headers["content-type"] == files.FILE_TYPES[".docx"].content_type
    assert response.headers["content-disposition"] == (
        "attachment; filename*=utf-8''Resume%20QA.docx"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("original", "download"),
    [
        ("resume.pdf", "resume.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\me\\resume.pdf", "resume.pdf"),
        ('a"; filename="evil.exe.pdf', "a_; filename=_evil.exe.pdf"),
        ("a\r\nSet-Cookie: x=1.pdf", "aSet-Cookie_ x=1.pdf"),
        ("resume\u202efdp.exe", "resumefdp.pdf"),  # shows as resumeexe.pdf
        ("...pdf", "resume.pdf"),
        ("", "resume.pdf"),
        ("resume.exe", "resume.pdf"),
        ("x" * 500 + ".pdf", "x" * 150 + ".pdf"),
    ],
)
def test_the_name_of_a_download_is_safe(original, download):
    assert files.download_name(original, "1/abc.pdf") == download


@pytest.mark.parametrize(
    "path", ["../secret.pdf", "/etc/hostname", "1/../../secret.pdf"]
)
def test_no_path_leads_out_of_the_storage_folder(user, db, path):
    resume_id = upload(user)
    secret = settings.storage_dir.parent / "secret.pdf"
    secret.write_bytes(b"%PDF secret")
    db.execute(text("UPDATE resumes SET storage_path = :path"), {"path": path})
    db.commit()

    try:
        response = user.get(f"/resumes/{resume_id}/file")
    finally:
        secret.unlink()

    assert response.status_code == 500
    assert response.json() == {
        "detail": "This file is missing from the storage folder of the app."
    }


def test_a_plain_file_name_needs_no_encoding():
    assert files.attachment("resume.pdf") == 'attachment; filename="resume.pdf"'


def test_a_file_that_is_gone_from_the_storage_folder(user):
    resume_id = upload(user)
    [path] = settings.storage_dir.rglob("*.pdf")
    path.unlink()

    assert user.get(f"/resumes/{resume_id}/file").status_code == 500
    assert len(user.get("/resumes").json()) == 1


# --- Who uses what ---


def test_the_library_shows_every_applied_job_that_uses_a_file(user):
    shared = upload(user)
    first = add_applied(user, resume_id=shared, company="Harbor Robotics")
    second = add_applied(user, resume_id=shared, company="Bluebird Health")
    add_draft(user, resume_id=shared)
    add_applied(user)

    [other, resume] = user.get("/resumes").json()

    fields = ("id", "company", "role", "status")
    assert resume["applied_jobs"] == [
        {name: job[name] for name in fields} for job in (second, first)
    ]
    assert len(other["applied_jobs"]) == 1


# --- Deleting ---


def test_an_unused_resume_can_be_deleted(user, storage):
    resume_id = upload(user)

    assert user.delete(f"/resumes/{resume_id}").status_code == 204
    assert user.get("/resumes").json() == []
    assert stored_files() == []
    assert user.delete(f"/resumes/{resume_id}").status_code == 403


def test_a_draft_loses_a_deleted_resume(user):
    resume_id = upload(user)
    draft = add_draft(user, resume_id=resume_id, apply_url=new_link())

    assert user.delete(f"/resumes/{resume_id}").status_code == 204

    assert get_job(user, draft["id"]) == draft | {
        "resume_id": None,
        "resume_label": None,
    }


@pytest.mark.parametrize("status", ["applied", "replied", "rejected", "closed"])
def test_a_resume_that_was_sent_stays(user, status, storage):
    """Whatever became of the job, the receipt needs its file."""
    job = add_job_with_status(user, status)
    draft = add_draft(user, resume_id=job["resume_id"])

    response = user.delete(f"/resumes/{job['resume_id']}")

    assert response.status_code == 409
    assert get_job(user, job["id"]) == job
    assert get_job(user, draft["id"]) == draft
    assert len(stored_files()) == 1


def test_a_file_that_cannot_be_deleted_does_not_bring_the_resume_back(
    user, monkeypatch, caplog
):
    resume_id = upload(user)

    def in_use(*_, **__):
        raise PermissionError("the file is open in another program")

    monkeypatch.setattr("pathlib.Path.unlink", in_use)
    response = user.delete(f"/resumes/{resume_id}")
    monkeypatch.undo()

    assert response.status_code == 204
    assert user.get("/resumes").json() == []
    assert "Could not delete the resume file" in caplog.text


# --- Other people ---


def test_nobody_can_reach_the_resumes_of_someone_else(user, other_user, storage):
    resume_id = upload(other_user)

    for unknown_id in (resume_id, 999):
        assert user.get(f"/resumes/{unknown_id}/file").status_code == 403
        assert user.delete(f"/resumes/{unknown_id}").status_code == 403
        assert user.post(f"/library/{unknown_id}/delete").status_code == 403

    assert user.get("/resumes").json() == []
    assert len(other_user.get("/resumes").json()) == 1


def test_there_is_no_way_to_change_a_saved_file(user):
    """No route replaces a file, so a receipt cannot change behind its back."""
    resume_id = upload(user)

    for method in ("PUT", "PATCH", "POST"):
        for path in (f"/resumes/{resume_id}", f"/resumes/{resume_id}/file"):
            assert user.request(method, path).status_code in (404, 405)
    assert not hasattr(resumes, "replace_resume")
