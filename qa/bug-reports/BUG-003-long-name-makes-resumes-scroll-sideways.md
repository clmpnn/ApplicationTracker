<!--
Template: something looks wrong on a page.
This is a filled-in example. The bug was found while the app was built, and it is not in
the current version. For a new report, copy this file and replace the text under each
heading.
-->

# BUG-003 A long company name makes Resumes scroll sideways on a phone

| | |
| --- | --- |
| **Reported** | December 26, 2026 |
| **Severity** | Low. Everything works, but the name is cut off and the whole page slides sideways. |
| **How often** | Every time a word is wider than the screen |
| **Where** | Resumes, in the list under "Sent with" |
| **Environment** | Chromium 159, phone size (390 × 844) |

## Before you start

Signed in, with one resume in the library.

## Steps

1. Add a job with the company
   `Donaudampfschifffahrtselektrizitätenhauptbetriebswerkbauunterbeamtengesellschaft`, the
   role `Tester`, an `https://` link and the resume. Press **Mark applied**.
2. In the developer tools, set the screen to 390 × 844.
3. Open **Resumes**.

## Expected

The name continues on the next line, as it does in Open jobs.

## Actual

The name runs out of the screen, and the whole page can be moved sideways.

<img src="BUG-003.png" width="390" alt="Resumes on a phone. Under Sent with, the company name is cut off at the right edge of the screen.">

## Evidence

The content is wider than the screen:

```text
document.documentElement.clientWidth    390
document.documentElement.scrollWidth    698
```

## Likely cause

The stylesheet lets long words break in headings and paragraphs
(`overflow-wrap: anywhere`). The entries under "Sent with" are `li` elements, and those are
not in that rule.

## Check after the fix

With the same job, both numbers are the same at 390 and at 320 pixels. Names of a normal
length look as before.
