# Application Tracker

[![Tests](https://github.com/clmpnn/ApplicationTracker/actions/workflows/tests.yml/badge.svg)](https://github.com/clmpnn/ApplicationTracker/actions/workflows/tests.yml)

Remembers exactly what you sent to every employer. Save a job as a draft, attach the resume
you send, and mark it applied. From then on the job is a receipt: the company, the role, the
link and the exact file stay as they were. The database locks them, so not even a bug in the
app can change them.

**Live app:** https://application-tracker-five-swart.vercel.app. Press **Try the demo** to
look around with made-up jobs, without signing up.

**Documentation:** https://clmpnn.github.io/ApplicationTracker/, with
[troubleshooting](https://clmpnn.github.io/ApplicationTracker/troubleshooting.html) sorted
by the message you see on the screen.

<p>
  <img src="screenshots/open-jobs.png" alt="Open jobs: a list of six jobs. Two drafts say Not sent. Four others carry a violet stamp with the day they were sent. Each row has the company as a link, the role, the status and the resume.">
</p>
<p>
  <img src="screenshots/receipt.png" alt="An applied job: a sealed receipt stamped Sent, Dec 10, 2026, with the company, role, apply link and resume. Next to it are the status, the buttons They rejected it and Close it, and an editable note.">
</p>

If you have two minutes, these show the project best:

- [The 15 behaviours the app must have](tests/test_required.py), each with a test
- [How changes around the app are refused](tests/test_database.py), straight in PostgreSQL
- [The rules for jobs](app/jobs.py), about 150 lines of Python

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
- **There is no cap.** You can save as many jobs and resumes as you like.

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

Open <http://localhost:8000> and sign up, or press **Try the demo**. If something does not work, look at
[Troubleshooting](docs-site/troubleshooting.md).

## Put it online

Free, in about five minutes:

1. Create a database on [Neon](https://console.neon.tech) and copy its connection string.
2. Import this repository on [Vercel](https://vercel.com/new), add the string as
   `DATABASE_URL`, and press **Deploy**.

The build creates the tables, and there is nothing else to set. [Put it
online](docs-site/deploy.md) shows each step and what the free plans allow. It also shows
how to stop strangers from signing up, and how to turn on emails for forgotten passwords
with [Brevo](https://www.brevo.com).

To run a copy of your own, use this button. It does both steps at once:

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fclmpnn%2FApplicationTracker&project-name=application-tracker&repository-name=application-tracker&stores=%5B%7B%22type%22%3A%22integration%22%2C%22integrationSlug%22%3A%22neon%22%2C%22productSlug%22%3A%22neon%22%2C%22protocol%22%3A%22storage%22%7D%5D)

## Run the tests

With PostgreSQL running:

```bash
pytest
```

The tests use a real PostgreSQL, because part of the rules lives there. They drop and
recreate their own database, `tracker_test`, keep their files in a temporary folder, and
never touch your data. GitHub Actions runs all of them on every push.

[`tests/test_required.py`](tests/test_required.py) holds the fifteen behaviours the app
was specified with, in order. The other files cover what could break them: two changes at
the same moment, changes that go around the app, odd links and file names, and what each
page shows.

## What is where

| Path | What it holds |
| --- | --- |
| `app/jobs.py` | The lock, the statuses and the lists. Start reading here. |
| `app/resumes.py`, `app/files.py` | The resume library and its files |
| `app/links.py` | Which links are accepted, and when two of them are the same |
| `app/models.py` | The four tables, with their constraints |
| `app/schemas.py` | Limits and messages for every field |
| `app/config.py` | The settings, of which only the database is needed |
| `app/auth.py` | Accounts and the login cookie |
| `app/demo.py` | The demo with made-up jobs |
| `app/recovery.py`, `app/mail.py` | The link for a forgotten password, and the email with it |
| `app/api.py`, `app/pages.py` | The JSON API and the HTML pages |
| `app/body_limit.py` | Stops an upload that is far too large |
| `migrations/` | The Alembic migrations that create the tables and the triggers |
| `vercel.json` | How Vercel builds the app: it updates the tables first |
| [`docs-site/`](docs-site/index.md) | The documentation |
| [`qa/`](qa/test-cases.md) | Thirteen manual test cases and three example bug reports |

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
- **Files are on the disk, or in the database.** On your own machine they are in
  `STORAGE_DIR`. A host such as Vercel has no disk that lasts, so there PostgreSQL holds
  them. Each file is found where it was put, even if the setting changes later.
- **The key that signs the login cookie comes from `DATABASE_URL`**, unless you set a
  `SECRET_KEY`. On a host that address holds a password, so it is a secret already.
- **The link for a forgotten password is not stored anywhere.** It is signed, and it holds
  a code that depends on the password. A new password changes that code, so a link works
  once. After one hour it ends in any case. This is the only email the app sends.
- **The checks on a file are not a virus scan.** They only look at its ending, first bytes
  and size. This is why the app never opens a file, and only ever sends it as a download.
- **Every demo is a real account of its own.** It follows the same rules as any other, so
  there is no second version of the app to keep in step. It is deleted after a day.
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
2. **Check the email address at sign-up.** After a typing mistake there, the link for a
   forgotten password would go to someone else.
3. **A checksum for every file.** PostgreSQL keeps receipts from changing, but not the
   files on a disk. A checksum would show if one was changed.
4. **Load the lists in pages.** Each list loads all of its jobs at once.
