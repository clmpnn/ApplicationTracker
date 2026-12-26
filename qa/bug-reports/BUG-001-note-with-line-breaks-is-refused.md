<!--
Template: something goes wrong when a form is saved.
This is a filled-in example. The bug was found while the app was built, and it is not in
the current version. For a new report, copy this file and replace the text under each
heading.
-->

# BUG-001 A long note with line breaks is refused although it fits

| | |
| --- | --- |
| **Reported** | December 26, 2026 |
| **Severity** | Medium. Nothing is lost, but the draft cannot be saved, and the message is wrong. |
| **How often** | Every time, if the note is close to the limit and has line breaks |
| **Where** | Add a job, Edit draft, and the note of an applied job |
| **Environment** | Chromium 159, 1280 × 860 |

## Before you start

Signed in, with a text of exactly 10,000 characters that has line breaks. In Chrome, this
line in the console of the developer tools copies one with 526 line breaks:

```js
copy("Called, no answer.\n".repeat(600).slice(0, 9999) + ".")
```

## Steps

1. Press **Add a job**. Enter the company `Acme` and the role `Tester`.
2. Paste the text into **Note**. The field takes all of it.
3. Press **Save draft**.

## Expected

Open jobs says "Draft saved: Tester at Acme." The limit is 10,000 characters, and the note
has exactly 10,000.

## Actual

The form comes back with "Keep the note under 10,000 characters." The draft is not saved.

## Evidence

The browser and the server count differently:

```text
document.querySelector("#note").value.length    10000
length of "note" in the form that was sent      10526
line breaks in the note                         526
```

One line break is enough. A note of 9,999 letters and one line break is refused as well.

## Likely cause

In a text field, a line break counts as one character. A form sends it as two, a carriage
return and a line feed, and the server counts what was sent. The server should turn the two
into one line break before it counts. The API does not have this bug, because JSON sends a
line break as one character.

## Check after the fix

The same note is saved, and comes back with the same line breaks. A note of 10,001
characters is still refused. The page does not let you type one, so use `POST /jobs`.
