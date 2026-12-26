<!--
Template: the app refuses something and does not say why.
This is a filled-in example. The bug was found while the app was built, and it is not in
the current version. For a new report, copy this file and replace the text under each
heading.
-->

# BUG-002 "Mark applied" fails without a reason if the only resume was deleted

| | |
| --- | --- |
| **Reported** | December 26, 2026 |
| **Severity** | Medium. Nothing wrong is saved, but the user believes that nothing happened. |
| **How often** | Every time, if it was the only resume in the library |
| **Where** | Add a job and Edit draft |
| **Environment** | Chromium 159, 1280 × 860, two tabs |

## Before you start

Signed in, with exactly one resume in the library. No job uses it.

## Steps

1. Press **Add a job**. Enter a company, a role and an `https://` link, and choose the
   resume. Do not save yet.
2. Open **Resumes** in a second tab. Press **Delete** next to the resume, then **Delete for
   good**.
3. Go back to the first tab and press **Mark applied**.

## Expected

The form comes back and says, next to the resume, that this resume is gone.

## Actual

The form comes back without any error. The resume is back to "None yet", with the usual
hint for an empty library below it: "Your library is empty. Save this draft, then upload a
file under Resumes."

## Evidence

The server did refuse the job. The network tab of the developer tools shows:

```text
POST /new    403 Forbidden
```

With a second resume in the library, the same steps do show the reason in red.

## Likely cause

`draft.html` shows either the error or the hint, and it looks at the library first:

```jinja
{% if library %}
{{ help("resume_id", errors) }}
{% else %}
<p class="hint" id="resume_id-help">Your library is empty. ...</p>
{% endif %}
```

With an empty library, no error of this field is ever shown. The error has to come first.

## Check after the fix

Repeat the steps with one resume in the library, and again with two. Both times a red
message says that the resume is no longer there. With an empty library, a new form still
shows the hint.
