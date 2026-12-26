# Application Tracker

A private log of the jobs one person applied to. Save a job as a draft, attach the resume
you send, and mark it applied. From then on the job is a receipt: it keeps the company,
the role, the link and the exact file, as they were when you sent them.

**There is no application cap.** No weekly limit, no daily limit, and no limit on how many
jobs or resumes you save.

<!-- The screenshots use made-up sample data. -->
<p>
  <img src="screenshots/open-jobs.png" alt="Open jobs: a list of six jobs. Two drafts say Not sent. Four others carry a violet stamp with the day they were sent. Each row has the company as a link, the role, the status and the resume.">
</p>
<p>
  <img src="screenshots/receipt.png" alt="An applied job: a sealed receipt stamped Sent, Dec 10, 2026, with the company, role, apply link and resume. Next to it are the status, the buttons They rejected it and Close it, and an editable note.">
</p>

## The lock rule

An applied job is a frozen receipt of what was sent.

- **What it takes.** A job can only be marked applied when it has a company, a role, an
  `https://` link and a resume. If one is missing, the answer is a 400 that says which.
- **What is locked.** From then on, all four stay as they are. Changing one fails with
  409, and so does deleting the resume.
- **New uploads change nothing.** A saved file is never replaced. A better version of a
  resume is a new entry in the library.
- **What still moves.** The note can be edited, and the status goes forward: from applied
  to replied, and from either of them to rejected or closed.
- **Jobs are never deleted.** Rejected and closed ones move to History and keep
  everything.

Nobody can read or change someone else's jobs or files. Trying fails with 403.

PostgreSQL enforces the lock itself, with a trigger:

```sql
CREATE TRIGGER keep_receipt BEFORE UPDATE ON jobs FOR EACH ROW
WHEN (
    OLD.status <> 'draft'
    AND (OLD.company, OLD.role, OLD.apply_url, OLD.resume_id, OLD.applied_at)
        IS DISTINCT FROM
        (NEW.company, NEW.role, NEW.apply_url, NEW.resume_id, NEW.applied_at)
)
EXECUTE FUNCTION keep_receipt();
```

So neither a mistake in the app nor an `UPDATE` typed by hand can change what was sent.
[Applied jobs](docs-site/applied-jobs.md) has all the details.

## Setup

You need Python 3.11 or newer, and Docker for PostgreSQL. The app itself runs on your
machine.

```bash
docker compose up -d --wait        # start PostgreSQL
python3 -m venv .venv              # Windows: python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
alembic upgrade head               # create the tables
uvicorn app.main:app --reload      # start the app
```

Open <http://localhost:8000> and sign up. If something does not work, look at
[Troubleshooting](docs-site/troubleshooting.md).

## Run the tests

With PostgreSQL running:

```bash
pytest
```

The tests use a real PostgreSQL, because part of the rules lives there. They drop and
recreate their own database, `tracker_test`, keep their files in a temporary folder, and
never touch your data.

[`tests/test_required.py`](tests/test_required.py) holds the fifteen behaviours the app
was specified with, in order. The other files cover what could break them: two changes at
the same moment, changes that go around the app, odd links and file names, and what each
page shows.

## What is where

| Path | What it holds |
| --- | --- |
| `app/jobs.py` | The lock, the statuses and the lists. Start reading here. |
| `app/resumes.py`, `app/files.py` | The resume library, and its files on the disk |
| `app/links.py` | Which links are accepted, and when two of them are the same |
| `app/models.py` | The four tables, with their constraints |
| `app/schemas.py` | Limits and messages for every field |
| `app/auth.py` | Accounts and the login cookie |
| `app/api.py`, `app/pages.py` | The JSON API and the HTML pages |
| `app/body_limit.py` | Stops an upload that is far too large |
| `migrations/` | The Alembic migration that creates the tables and the trigger |
| [`docs-site/`](docs-site/index.md) | The documentation |
| [`qa/`](qa/test-cases.md) | Ten manual test cases and three example bug reports |

The font is Instrument Sans. Its license is in `app/static/fonts/OFL.txt`.

## Decisions

- **"Applied" includes everything after it.** A replied, rejected or closed job is still
  a receipt. It is locked in the same way, and its resume cannot be deleted either.
- **A draft cannot be closed or deleted.** Jobs are never deleted, and a draft can only
  become applied. A draft you no longer need can be changed into the next one.
- **A refused request leaves no trace.** `status_events` only holds changes that went
  through.
- **Bad input is a 400.** FastAPI's own answer would be 422.
- **A job or a resume that does not exist answers 403**, the same as someone else's. A 404
  would let anyone find out which ids are in use.
- **Links are compared in a column of their own**, `apply_url_normalized`. The job keeps
  the link you saved.
- **The files are on the disk of the app**, in `STORAGE_DIR`. That folder has to last. On
  a host that starts every deploy with an empty disk, put it on a volume.
- **The checks on a file are not a virus scan.** They only look at its ending, first bytes
  and size. This is why the app never opens a file, and only ever sends it as a download.
- **Changes to one account take turns.** Every request that changes something locks the
  account first. An edit cannot slip into a job in the moment it is marked applied.
- **The pages work without JavaScript.** A small script shows days in your time zone,
  enables **Mark applied** while you type, checks a file before it is sent, and stops a
  double click from saving a job twice.

## What I would fix next

**A follow-up date.** An applied job should have a day on which to ask again, and Open jobs
should show which ones are due. It is a reminder, not a cap.

After that:

1. **Limit login attempts.** Nothing slows down password guessing yet.
2. **Close sign-up after the first account.** This is a log for one person, but anyone who
   finds the address can create an account.
3. **A way back in after a forgotten password.** There is none yet.
4. **A checksum for every file.** The database keeps receipts from changing, but not the
   files on the disk. A checksum would show if one was changed.
5. **Load the lists in pages.** Each list loads all of its jobs at once.
