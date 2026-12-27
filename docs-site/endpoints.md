# Endpoints

[All docs](index.md)

| Route | What it does | Login | Success | Can refuse with |
| --- | --- | --- | --- | --- |
| [`POST /auth/signup`](#post-authsignup) | Create an account and sign in | No | 201 | 400, 403, 409 |
| [`POST /auth/login`](#post-authlogin) | Sign in | No | 200 | 400, 401 |
| [`POST /auth/logout`](#post-authlogout) | Sign out | Yes | 204 | 401 |
| [`POST /auth/forgot-password`](#post-authforgot-password) | Get a link by email to choose a new password | No | 202 | 400, 503 |
| [`POST /auth/reset-password`](#post-authreset-password) | Choose a new password with that link | No | 204 | 400, 403 |
| [`POST /resumes`](#post-resumes) | Add a file to your library | Yes | 201 | 400, 401 |
| [`GET /resumes`](#get-resumes) | Get your library | Yes | 200 | 401 |
| [`GET /resumes/{id}/file`](#get-resumesidfile) | Download a file | Yes | 200 | 400, 401, 403 |
| [`DELETE /resumes/{id}`](#delete-resumesid) | Delete a file that was never sent | Yes | 204 | 400, 401, 403, 409 |
| [`POST /jobs`](#post-jobs) | Save a draft | Yes | 201 | 400, 401, 403, 409 |
| [`PATCH /jobs/{id}`](#patch-jobsid) | Change a draft, or the note of an applied job | Yes | 200 | 400, 401, 403, 409 |
| [`POST /jobs/{id}/status`](#post-jobsidstatus) | Take a job one step further | Yes | 200 | 400, 401, 403, 409 |
| [`GET /jobs?view=open`](#get-jobsviewopen) | Get drafts, applied and replied jobs | Yes | 200 | 400, 401 |
| [`GET /jobs?view=history`](#get-jobsviewhistory) | Get rejected and closed jobs | Yes | 200 | 400, 401 |

Any route that changes something also answers 403 to a request that comes from
[another website](errors.md#403-not-yours).

**Signing in.** Sign-up and login answer with a cookie called `tracker_login`. The routes
with a **Yes** under Login need it. It is signed, so it cannot be edited into someone
else's, and it lasts 14 days. In curl, `-c cookies.txt` saves it and `-b cookies.txt`
sends it.

**About the examples.** They were recorded from one run of the app, on December 27,
2026, and are unchanged apart from layout. The app sends JSON on one line, and here it
is indented. Most headers and the end of the login cookie are left out. This page is
sorted by route, so a few of the examples ran later than the ones below them.

**Times** are in UTC. **Ids** only go up, but they can skip numbers, because a job that
is refused as "already saved" uses one up.

While the app is running, FastAPI's interactive version of this page is at
<http://localhost:8000/docs>.

## POST /auth/signup

Creates an account and signs you in. The password needs 8 to 128 characters.

```bash
curl -i -c cookies.txt -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email": "avery@example.com", "password": "correct horse battery"}'
```

```http
HTTP/1.1 201 Created
set-cookie: tracker_login=eyJ1c2VyX2lk...; path=/; Max-Age=1209600; httponly; samesite=lax

{
  "id": 1,
  "email": "avery@example.com"
}
```

Answers 409 if the email already has an account, and 403 if the site [takes no new
accounts](deploy.md#3-close-sign-up-optional).

## POST /auth/login

Signs you in.

```bash
curl -i -c cookies.txt -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "avery@example.com", "password": "correct horse battery"}'
```

```http
HTTP/1.1 200 OK
set-cookie: tracker_login=eyJ1c2VyX2lk...; path=/; Max-Age=1209600; httponly; samesite=lax

{
  "id": 1,
  "email": "avery@example.com"
}
```

The answer is 401 if the email or the password is wrong. It does not say which one.

## POST /auth/logout

Deletes the login cookie in this browser, or in this cookie file.

```bash
curl -i -b cookies.txt -c cookies.txt -X POST http://localhost:8000/auth/logout
```

```http
HTTP/1.1 204 No Content
```

The app keeps no list of logins. A copy of the cookie that was made before would still
work until it is 14 days old, or until the password is changed.

## POST /auth/forgot-password

Emails a link to choose a new password, if the address has an account. The answer is the
same if it has none.

```bash
curl -i -X POST http://localhost:8000/auth/forgot-password \
  -H "Content-Type: application/json" \
  -d '{"email": "avery@example.com"}'
```

```http
HTTP/1.1 202 Accepted

{
  "detail": "If avery@example.com has an account, a link is now in the terminal where the app runs. It works once, for one hour."
}
```

This is the answer on your own machine, where the email is shown in the terminal. On a site
that [sends emails](deploy.md#4-turn-on-password-emails-optional), it says that the link is
on its way.

An account gets one email every five minutes at most. Asking again earlier gets the same
answer, but no email. The answer is 503 if the site has no mail account, or if the mail
server does not take the email.

## POST /auth/reset-password

Changes the password without the old one. The `token` is the end of the link in the email.

| Field | Required | Accepts |
| --- | --- | --- |
| `token` | Yes | The part of the link after `token=`. It works once, for one hour. |
| `new_password` | Yes | 8 to 128 characters |

```bash
curl -i -X POST http://localhost:8000/auth/reset-password \
  -H "Content-Type: application/json" \
  -d '{"token": "WzEsImI0MGNk...", "new_password": "a new password"}'
```

```http
HTTP/1.1 204 No Content
```

The new password ends every login to the account, in all browsers, so sign in with it next.
The answer is 403 if the link is too old or was already used.

## POST /resumes

Adds a file to your library. Send it as a form, not as JSON.

| Field | Required | Accepts |
| --- | --- | --- |
| `label` | Yes | The name of the resume in your library, up to 100 characters |
| `file` | Yes | A `.pdf` or `.docx` file of up to 5 MB, or 4 MB on Vercel |

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/resumes \
  -F "label=QA, one page" \
  -F "file=@resume.pdf"
```

```http
HTTP/1.1 201 Created

{
  "id": 1,
  "label": "QA, one page",
  "original_filename": "resume.pdf",
  "content_type": "application/pdf",
  "size_bytes": 5835,
  "uploaded_at": "2026-12-27T01:55:41.992744Z",
  "applied_jobs": []
}
```

[Resumes](resumes.md) lists the files that are refused.

## GET /resumes

Your whole library, newest first. `applied_jobs` holds every job that was sent with the
file, whatever its status is by now. As long as there is one, the file cannot be deleted.

```bash
curl -i -b cookies.txt http://localhost:8000/resumes
```

```http
HTTP/1.1 200 OK

[
  {
    "id": 2,
    "label": "Software",
    "original_filename": "software.docx",
    "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "size_bytes": 36425,
    "uploaded_at": "2026-12-27T01:55:42.033493Z",
    "applied_jobs": []
  },
  {
    "id": 1,
    "label": "QA, one page",
    "original_filename": "resume.pdf",
    "content_type": "application/pdf",
    "size_bytes": 5835,
    "uploaded_at": "2026-12-27T01:55:41.992744Z",
    "applied_jobs": [
      {
        "id": 1,
        "company": "Harbor Robotics",
        "role": "QA Analyst",
        "status": "applied"
      }
    ]
  }
]
```

## GET /resumes/{id}/file

The file, byte for byte as you uploaded it. This route is the only way to it. It answers
with an attachment, so a browser saves the file and does not open it.

```bash
curl -i -b cookies.txt http://localhost:8000/resumes/1/file
```

```http
HTTP/1.1 200 OK
content-disposition: attachment; filename="resume.pdf"
x-content-type-options: nosniff
content-security-policy: default-src 'none'; sandbox
cache-control: no-store
content-length: 5835
content-type: application/pdf

(the 5,835 bytes of the file)
```

Use `-OJ` instead of `-i` to save the file under its own name.

## DELETE /resumes/{id}

Deletes a resume and its file. A draft that uses it goes back to having none. Answers
409 if a job was sent with it.

```bash
curl -i -b cookies.txt -X DELETE http://localhost:8000/resumes/2
```

```http
HTTP/1.1 204 No Content
```

## POST /jobs

Saves a new job, always as a draft. Only the company and the role are needed.

| Field | Required | Accepts |
| --- | --- | --- |
| `company` | Yes | Up to 200 characters |
| `role` | Yes | Up to 200 characters |
| `apply_url` | No | A full `https://` link, see [Apply links](apply-links.md) |
| `resume_id` | No | The id of a resume in your library |
| `note` | No | Up to 10,000 characters |

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{"company": "Harbor Robotics", "role": "QA Tester"}'
```

```http
HTTP/1.1 201 Created

{
  "id": 1,
  "company": "Harbor Robotics",
  "role": "QA Tester",
  "apply_url": null,
  "resume_id": null,
  "resume_label": null,
  "status": "draft",
  "note": "",
  "applied_at": null,
  "created_at": "2026-12-27T01:55:42.050024Z"
}
```

Every route that returns a job returns these fields. `resume_label` is the name of the
attached resume. `applied_at` stays `null` until the job is marked applied.

A link that one of your jobs already has gets a 409. A resume that is not yours gets
a 403.

## PATCH /jobs/{id}

Changes a job. Takes the same fields as `POST /jobs`, and only the ones you send
change. Send `null` to take the link or the resume off a draft again.

```bash
curl -i -b cookies.txt -X PATCH http://localhost:8000/jobs/1 \
  -H "Content-Type: application/json" \
  -d '{"role": "QA Analyst", "apply_url": "https://www.example.com/careers/QA-7/", "resume_id": 1}'
```

```http
HTTP/1.1 200 OK

{
  "id": 1,
  "company": "Harbor Robotics",
  "role": "QA Analyst",
  "apply_url": "https://www.example.com/careers/QA-7/",
  "resume_id": 1,
  "resume_label": "QA, one page",
  "status": "draft",
  "note": "",
  "applied_at": null,
  "created_at": "2026-12-27T01:55:42.050024Z"
}
```

Once a job is applied, only its `note` can change. See [Applied
jobs](applied-jobs.md). The status has its own route.

## POST /jobs/{id}/status

Takes a job one step further. [Applied jobs](applied-jobs.md#statuses) has the list of
allowed steps, and any other step is a 409.

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs/1/status \
  -H "Content-Type: application/json" \
  -d '{"status": "applied"}'
```

```http
HTTP/1.1 200 OK

{
  "id": 1,
  "company": "Harbor Robotics",
  "role": "QA Analyst",
  "apply_url": "https://www.example.com/careers/QA-7/",
  "resume_id": 1,
  "resume_label": "QA, one page",
  "status": "applied",
  "note": "",
  "applied_at": "2026-12-27T01:55:42.147069Z",
  "created_at": "2026-12-27T01:55:42.050024Z"
}
```

If the link or the resume is still missing, marking a job applied is a 400.

## GET /jobs?view=open

All drafts, applied and replied jobs. The one you added last comes first. Leaving out
`view` does the same.

```bash
curl -i -b cookies.txt "http://localhost:8000/jobs?view=open"
```

```http
HTTP/1.1 200 OK

[
  {
    "id": 1,
    "company": "Harbor Robotics",
    "role": "QA Analyst",
    "apply_url": "https://www.example.com/careers/QA-7/",
    "resume_id": 1,
    "resume_label": "QA, one page",
    "status": "applied",
    "note": "Recruiter: Sam Ortiz.",
    "applied_at": "2026-12-27T01:55:42.147069Z",
    "created_at": "2026-12-27T01:55:42.050024Z"
  }
]
```

## GET /jobs?view=history

All rejected and closed jobs, in the same order and with the same fields.

```bash
curl -i -b cookies.txt "http://localhost:8000/jobs?view=history"
```

```http
HTTP/1.1 200 OK

[
  {
    "id": 1,
    "company": "Harbor Robotics",
    "role": "QA Analyst",
    "apply_url": "https://www.example.com/careers/QA-7/",
    "resume_id": 1,
    "resume_label": "QA, one page",
    "status": "rejected",
    "note": "Recruiter: Sam Ortiz.",
    "applied_at": "2026-12-27T01:55:42.147069Z",
    "created_at": "2026-12-27T01:55:42.050024Z"
  }
]
```

Next: [Resumes](resumes.md)
