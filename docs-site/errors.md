# Errors

[All docs](index.md)

| Status | Meaning | What to do |
| --- | --- | --- |
| [400](#400-bad-input) | Something you sent is missing or not valid | Fix the fields it names and send it again |
| [401](#401-not-signed-in) | The app does not know who you are | Sign in and send it again |
| [403](#403-not-yours) | You are signed in, but this is not yours | Check the id and the account |
| [409](#409-against-the-rules) | The input is valid, but it breaks a rule | Look at the job first. Sending it again does not help. |
| [503](#503-no-email) | The app cannot send an email | Try again later |

Every error has a `detail` that says what happened. Only a 400 also has `fields`, with
one message for each field that needs fixing.

## 400: bad input

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{"company": "Harbor Robotics", "apply_url": "http://example.com/careers/QA-7"}'
```

```http
HTTP/1.1 400 Bad Request

{
  "detail": "Some input is not valid.",
  "fields": {
    "role": "Enter the role, in up to 200 characters.",
    "apply_url": "Use a full link that starts with https://."
  }
}
```

Nothing is saved when any field is wrong.

Two other things are a 400 as well: marking a job applied while its link or its resume
[is missing](applied-jobs.md#marking-a-job-applied), and uploading a file that is [not
accepted](resumes.md#which-files-are-accepted).

Two names in `fields` are not fields of the body: `body` means that the JSON could not be
read, and `job_id` means that the id in the address is not a usable number.

FastAPI normally answers bad input with 422. This app uses 400 everywhere.

## 401: not signed in

```bash
curl -i "http://localhost:8000/jobs?view=open"
```

```http
HTTP/1.1 401 Unauthorized

{
  "detail": "Sign in first."
}
```

The login cookie is missing, older than 14 days, or from before the password was changed. A
failed login is also a 401, with "Wrong email or password." On the pages, you get the
sign-in page instead.

## 403: not yours

```bash
curl -i -b cookies-other.txt http://localhost:8000/resumes/1/file
```

```http
HTTP/1.1 403 Forbidden

{
  "detail": "This resume does not exist or is not yours."
}
```

A resume or a job that does not exist gets the same answer. If it were a 404, anyone
could find out which ids are in use.

A 403 with "This site takes no new accounts." means that its owner has [closed
sign-up](deploy.md#3-close-sign-up-optional).

A 403 with "This link is too old or was already used." is about a [link for a new
password](endpoints.md#post-authreset-password). Ask for a new one.

A 403 with "This request came from another website." is a different case. Browsers say
which site a request comes from, and the app only accepts changes that come from its own
pages. Otherwise, another site could use your login behind your back. Scripts such as curl
are not affected.

## 409: against the rules

| `detail` | Meaning |
| --- | --- |
| already saved | One of your jobs already has this [link](apply-links.md#when-two-links-are-the-same) |
| This job is already applied, so its company, role, link and resume are locked. | [Only the note and the status](applied-jobs.md#what-is-locked) can still change |
| This job is rejected, so it cannot become applied. | This is not one of the [allowed moves](applied-jobs.md#statuses) |
| This job is already applied. | It has that status already |
| This resume is part of an applied job, so it cannot be deleted. | A [receipt](resumes.md#deleting-a-resume) needs the file |
| An account with this email already exists. | Sign in instead |

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs/1/status \
  -H "Content-Type: application/json" \
  -d '{"status": "applied"}'
```

```http
HTTP/1.1 409 Conflict

{
  "detail": "This job is rejected, so it cannot become applied."
}
```

## 503: no email

Only `POST /auth/forgot-password` answers 503. "The email could not be sent." means that the
mail server did not take it. "This site cannot send email yet." means that the site has [no
mail account](deploy.md#4-turn-on-password-emails-optional).

## Which error comes first

A request can be wrong in more than one way but gets one answer. The app checks in this
order:

1. Can the request be read, and is it small enough (400)?
2. Does it come from the app's own pages, or from a script (403)?
3. Are you signed in (401)?
4. Are the fields valid (400)?
5. Is the job or the resume in the address yours (403)?
6. Do the rules allow it (409, or 400 if the link or the resume is missing)?

An address that does not exist answers 404, and a method that an address does not have
answers 405. `DELETE /jobs/1` is one of those, because jobs are never deleted.

Next: [Troubleshooting](troubleshooting.md)
