# Apply links

[All docs](index.md)

The apply link is the page where you sent the application. Its field is `apply_url`. A
draft can do without one, but a job needs one before it can be marked applied.

The app only saves the link and shows it. It never opens it, so it does not know
whether the page still exists.

## Which links are accepted

Full `https://` links of up to 2,048 characters. Anything else is a 400 with "Use a full
link that starts with https://."

| Refused | Why |
| --- | --- |
| `http://example.com/jobs/7` | Not https |
| `javascript:alert(1)`, `data:text/html,hi` | Not the address of a page. A click could run code. |
| `example.com/jobs/7` | `https://` is missing |
| `https://me:secret@example.com/jobs/7` | Contains a user name and a password |
| `""`, or only spaces | Blank. Leave the field out instead, or send `null`. |

On the page, an empty field is fine. It means that the draft has no link yet.

## How a link is saved

The app saves a link in the form in which browsers understand it, so what you see is what
a click opens. Spaces around it are dropped, the host is written in lower case, and
characters that an address cannot contain are encoded. `HTTPS://EXAMPLE.org/A b` becomes
`https://example.org/A%20b`.

## When two links are the same

You cannot save the same link twice, not even in a draft. Many links lead to the same
page in more than one spelling, so the app normalizes them before it compares:

1. The host is put in lower case.
2. A `www.` at the start of the host is removed.
3. A slash at the end of the path is removed.

Nothing else is changed. If you have a job with `https://example.com/jobs/7`:

| New link | Result |
| --- | --- |
| `https://EXAMPLE.com/jobs/7` | Same |
| `https://www.example.com/jobs/7` | Same |
| `https://example.com/jobs/7/` | Same |
| `https://example.com/Jobs/7` | Different. After the host, upper and lower case can matter. |
| `https://example.com/jobs/7?ref=mail` | Different. The part after `?` often holds the number of a job. |
| `https://example.com/jobs/7#apply` | Different. Some sites put the job after the `#`. |
| `https://careers.example.com/jobs/7` | Different host |

The same link gets a 409. Here, `https://www.example.com/careers/QA-7/` was already
saved:

```bash
curl -i -b cookies.txt -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{"company": "Harbor", "role": "Tester", "apply_url": "https://example.com/careers/QA-7"}'
```

```http
HTTP/1.1 409 Conflict

{
  "detail": "already saved"
}
```

On the page, the message comes with a link to the job that has it.

All of your jobs count, including the ones in History. Other people's jobs do not, so two
users can save the same link.

The normalized form is only used to compare. The job keeps the link you saved.

## On the pages

In Open jobs and History, the company name is the apply link. It opens in a new tab,
with `target="_blank"` and `rel="noopener noreferrer"`. The employer's site gets no
access to the app's tab, and does not learn where the visitor came from.

Next: [Applied jobs](applied-jobs.md)
