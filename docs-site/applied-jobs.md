# Applied jobs

[All docs](index.md)

**An applied job is a frozen receipt of what was sent.** Months later it still shows the
company, the role, the link and the exact file, as they were when you applied.

## Marking a job applied

This takes a company, a role, an [`https://` link](apply-links.md) and a
[resume](resumes.md). Every job has a company and a role from the start. If the link or
the resume is missing, the answer is a 400 that says so:

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs/1/status \
  -H "Content-Type: application/json" \
  -d '{"status": "applied"}'
```

```http
HTTP/1.1 400 Bad Request

{
  "detail": "Cannot mark applied: the link and the resume are missing.",
  "fields": {
    "apply_url": "Add the https:// link where you applied.",
    "resume_id": "Attach the resume you sent."
  }
}
```

On the page, **Mark applied** stays grey until both are there.

There is no limit on how many jobs you can mark applied, in a day, in a week or in total.

## What is locked

| | Draft | Applied, replied, rejected or closed |
| --- | --- | --- |
| `company`, `role`, `apply_url`, `resume_id` | Can change | **Locked** |
| The file of the resume | Can be deleted | **Cannot be deleted** |
| `applied_at` | Empty | **Set once, never changes** |
| `note` | Can change | Can change |
| `status` | Can become applied | Can move forward |

Changing something that is locked is a 409. The whole request is refused, so a note that
is sent along is not saved either.

```bash
curl -i -b cookies.txt -X PATCH http://localhost:8000/jobs/1 \
  -H "Content-Type: application/json" \
  -d '{"resume_id": 2}'
```

```http
HTTP/1.1 409 Conflict

{
  "detail": "This job is already applied, so its company, role, link and resume are locked."
}
```

Sending a locked field with the value it already has is not a change, and is fine.

## Statuses

| From | Can become |
| --- | --- |
| draft | applied |
| applied | replied, rejected, closed |
| replied | rejected, closed |
| rejected | Nothing. This is the end. |
| closed | Nothing. This is the end. |

Any other move is a 409:

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs/1/status \
  -H "Content-Type: application/json" \
  -d '{"status": "replied"}'
```

```http
HTTP/1.1 409 Conflict

{
  "detail": "This job is draft, so it cannot become replied."
}
```

A status never goes back. If you marked the wrong job, see
[Troubleshooting](troubleshooting.md#i-marked-the-wrong-job-applied).

Every move adds one row to the table `status_events`, with the old status, the new one
and the time. The page of an applied job lists them. A refused move adds nothing.

**Jobs are never deleted.** There is no route for it. Rejected and closed jobs move to
History and keep everything.

## Who enforces it

The app checks first, and answers with a message that helps. PostgreSQL refuses the same
things by itself, so neither a mistake in the app nor an `UPDATE` typed by hand can change
a receipt:

```text
tracker=> UPDATE jobs SET role = 'QA Lead' WHERE id = 1;
ERROR:  job 1 is applied, so its receipt is locked
```

This is a trigger on the table `jobs`. Check constraints make sure that every job that is
past draft has a link, a resume and an `applied_at`. A foreign key keeps the row of its
resume.

The app never changes the file itself. If it is [kept in the
database](resumes.md#where-files-are-kept), PostgreSQL refuses to change it as well. In a
storage folder, anyone who can write to that folder could.

Next: [Errors](errors.md)
