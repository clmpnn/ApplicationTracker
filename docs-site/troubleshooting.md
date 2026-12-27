# Troubleshooting

[All docs](index.md)

## I cannot mark a job applied

**This means the link or the resume is missing.** On the page, **Mark applied** stays
grey. The API answers 400 and says which one it is:

```json
{
  "detail": "Cannot mark applied: the resume is missing.",
  "fields": {
    "resume_id": "Attach the resume you sent."
  }
}
```

- **The link** has to start with `https://`. A link that starts with `http://` does not
  count, and neither does `example.com/jobs/7`. Copy the whole address from the browser.
- **The resume** has to be chosen in the form. If the list is empty, save the draft,
  upload a file under **Resumes**, and come back.
- **If your browser blocks scripts**, the button cannot follow what you type. Save the
  draft with both first, then open it again.

If the answer is a 409 and not a 400, the job is already applied, or it is past that.

## "already saved"

One of your jobs has this link. On the page, the message links to it. With the API, look
in both `GET /jobs?view=open` and `GET /jobs?view=history`. The two links may be spelled
differently, see [When two links are the
same](apply-links.md#when-two-links-are-the-same).

Two openings that really share one address, for example a general careers page, cannot
both be saved with it. Use the address of the single job, or write the second one into the
note of the first.

## I cannot change a job

It is applied, so its company, role, link and resume are [locked for
good](applied-jobs.md). The note is still yours to edit. If something in the receipt is
wrong, write the correction there.

## I marked the wrong job applied

This cannot be undone. Open the job, say in the note what happened, and press **Close
it**. It moves to History and stays there.

Its link stays taken, so a second job with the same link is refused.

## There is no Delete next to a resume

A job was sent with it, and that job may be in History. Next to the resume, **Sent with**
lists every job that uses it. A resume like this [stays for
good](resumes.md#deleting-a-resume).

## My file is refused

- **"This file ends in .pdf, but it is not a PDF."** The file was only renamed. Open it in
  the program that made it, and export or save it as PDF.
- **"Only .pdf and .docx files are accepted."** This includes the older `.doc`. Open it in
  Word and save it as `.docx` or as PDF.
- **"The file is larger than 5 MB."** Large pictures are the usual reason. Make them
  smaller, or export the PDF again in a smaller size. On Vercel, the limit is 4 MB.

## "This file is missing from the storage folder of the app"

The database knows the resume, but the file is not in the storage folder. That happens
when the project was moved without the folder `storage`, when `STORAGE_DIR` was changed,
or when only the database was restored from a backup. Put the folder back. The log of the
app names the file it was looking for.

## Signing in brings me back to the sign-in page

The browser is refusing the login cookie. This happens when `COOKIE_SECURE` is on and
the app is opened over plain http. For local use, check that `.env` has this line, then
restart the app:

```text
COOKIE_SECURE=false
```

## pip says "No matching distribution found"

Your Python is older than 3.11, which is common on macOS. Check with
`python3 --version`. Install a newer Python, delete the `.venv` folder, and create it
again with the new version, for example `python3.13 -m venv .venv`.

## PowerShell says "running scripts is disabled on this system"

Windows blocks the script that activates the virtual environment. Use the Command Prompt
instead of PowerShell, where `.venv\Scripts\activate` works.

## "DATABASE_URL is missing"

On your own machine, the settings file is missing. Run `cp .env.example .env` in the
project folder.

On Vercel, the build stops with this message if the address of the database was left out.
Go to **Settings > Environment Variables**, add `DATABASE_URL` as [the
guide](deploy.md#2-create-the-site) says, and redeploy.

## "Connection refused" from PostgreSQL

The database is not running. Start it with `docker compose up -d --wait`. On Windows and
macOS, Docker Desktop has to be open first.

If the command fails because port 5433 is already in use, change the port in two places,
for example to 5434:

- in `docker-compose.yml`: `"127.0.0.1:5434:5432"`
- in `.env`: `DATABASE_URL=postgresql://tracker:tracker@127.0.0.1:5434/tracker`

The tests follow `DATABASE_URL`, so they need no change.

## The page only says "Internal Server Error"

The reason is in the terminal where the app runs, near the end:

- **`relation "users" does not exist`**, or a column that does not exist: the tables have
  not been created, or they are from an older version. Run `alembic upgrade head`.
- **`Connection refused`**: PostgreSQL is not running. See
  [above](#connection-refused-from-postgresql).

On Vercel, open **Logs** in the project instead of the terminal.

## The live site is slow

If only the first page is slow, the database was asleep. Neon wakes it with the first
visit.

If every page is slow, the app and the database are probably in different parts of the
world. [Put both in the same region](deploy.md#if-you-are-far-from-the-us).

## Everybody was signed out of the live site

The address of the database was changed. Unless you set a `SECRET_KEY`, the app makes the
key for the login cookies from that address. Sign in again. Nothing is lost.
