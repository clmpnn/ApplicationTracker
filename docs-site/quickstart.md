# Quickstart

[All docs](index.md)

You need Python 3.11 or newer, and Docker to run PostgreSQL. The app itself does
not run in Docker.

Run everything from the project folder.

**1. Start PostgreSQL.** The command returns once the database accepts connections.

```bash
docker compose up -d --wait
```

**2. Install the app.**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

On Windows, use `python -m venv .venv` and `.venv\Scripts\activate` for the first
two lines.

**3. Create your settings.** The example values work as they are on your own machine.
On Windows, use `copy` instead of `cp`.

```bash
cp .env.example .env
```

**4. Create the tables.**

```bash
alembic upgrade head
```

**5. Start the app.**

```bash
uvicorn app.main:app --reload
```

Open <http://localhost:8000> and sign up. Upload a resume under **Resumes**, press
**Add a job** under **Open jobs**, and fill in the form. **Mark applied** turns the
draft into a receipt.

The app sends no email on your own machine. If you press **Forgot your password?**, the
email with the link appears in the terminal where the app runs.

## Try the rule from a terminal

With the app running, open a second terminal in a folder that has a PDF called
`resume.pdf`. On Windows, use Git Bash or WSL for the `curl` examples. The `-c` and
`-b` options save the login cookie to a file and send it back.

```bash
curl -c cookies.txt -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email": "me@example.com", "password": "correct horse battery"}'

curl -b cookies.txt -X POST http://localhost:8000/resumes \
  -F "label=My resume" \
  -F "file=@resume.pdf"

curl -b cookies.txt -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{"company": "Harbor Robotics", "role": "QA Analyst",
       "apply_url": "https://example.com/careers/7", "resume_id": 1}'

curl -b cookies.txt -X POST http://localhost:8000/jobs/1/status \
  -H "Content-Type: application/json" \
  -d '{"status": "applied"}'

curl -b cookies.txt -X PATCH http://localhost:8000/jobs/1 \
  -H "Content-Type: application/json" \
  -d '{"role": "QA Lead"}'
```

The commands expect a new database, where the first resume and the first job both get
the id 1. If yours are different, use the ids from the answers.

The last request tries to change what was sent. It is refused with 409:

```json
{"detail":"This job is already applied, so its company, role, link and resume are locked."}
```

## Run the tests

The tests need the same PostgreSQL server. They drop and recreate a separate database
called `tracker_test`, keep their files in a temporary folder, and never touch your
own data.

```bash
pytest
```

## Stop

Press Ctrl+C to stop the app. `docker compose down` stops PostgreSQL and keeps your
data. `docker compose down -v` also deletes the data.

Your resumes are not in the database. They are in the folder `storage`.

Next: [Put it online](deploy.md)
