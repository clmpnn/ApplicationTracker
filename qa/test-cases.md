# Test cases

Thirteen checks to do by hand in a browser. They cover what a person sees. The rules behind
them are also covered by the automated tests in `tests/`.

**Before you start:** the app is running on <http://localhost:8000>. Use a new account for
each run. Jobs are never deleted, so the links from an earlier run would still be taken.
Each test case begins signed in, on **Open jobs**, with at least one resume in the library,
unless it says otherwise. On a live site, use its address instead. On Vercel, a file can
have 4 MB and not 5 MB, so the message in TC-08 says 4 MB there.

| # | Test case | Type |
| --- | --- | --- |
| [TC-01](#tc-01-upload-a-resume-and-get-it-back) | Upload a resume and get it back | Happy path |
| [TC-02](#tc-02-save-a-draft-then-complete-it) | Save a draft, then complete it | Happy path |
| [TC-03](#tc-03-mark-a-job-applied) | Mark a job applied | Happy path |
| [TC-04](#tc-04-follow-a-job-to-history) | Follow a job to History | Happy path |
| [TC-05](#tc-05-apply-to-more-than-8-jobs-in-a-week) | Apply to more than 8 jobs in a week | Boundary |
| [TC-06](#tc-06-enter-links-that-are-not-https) | Enter links that are not https | Bad input |
| [TC-07](#tc-07-save-the-same-link-twice) | Save the same link twice | Bad input |
| [TC-08](#tc-08-upload-files-that-are-not-resumes) | Upload files that are not resumes | Bad input |
| [TC-09](#tc-09-change-a-receipt-from-an-old-tab) | Change a receipt from an old tab | Boundary |
| [TC-10](#tc-10-open-someone-elses-job-and-resume) | Open someone else's job and resume | Bad input |
| [TC-11](#tc-11-replace-a-forgotten-password) | Replace a forgotten password | Happy path |
| [TC-12](#tc-12-use-a-password-link-twice) | Use a password link twice | Boundary |
| [TC-13](#tc-13-look-around-in-the-demo) | Look around in the demo | Happy path |

## TC-01 Upload a resume and get it back

**Type:** Happy path

**You need:** a PDF or DOCX file of up to 5 MB.

1. Open **Resumes**. Under "Upload a resume", enter the name `QA, two pages`, choose the
   file and press **Upload**.
   - The page says "Saved QA, two pages."
   - The resume is at the top of the list, with the name of the file, its size and today's
     date. It says "Not sent yet".
2. Press **Download** next to it.
   - The browser saves the file under its original name. It does not open it in a tab.
3. Compare the download with the file you uploaded.
   - They are the same.

## TC-02 Save a draft, then complete it

**Type:** Happy path

1. Press **Add a job**. Enter the company `Harbor Robotics` and the role `QA Analyst`.
   - **Mark applied** is grey and cannot be pressed.
2. Press **Save draft**.
   - Open jobs says "Draft saved: QA Analyst at Harbor Robotics."
   - The job is at the top, with "Not sent", "Draft" and "No resume yet". The company is
     not a link.
3. Press **Edit** next to it and enter the apply link `https://example.com/careers/tc-02`.
   - **Mark applied** is still grey.
4. Choose a resume.
   - **Mark applied** can be pressed now.
5. Press **Save draft**.
   - The job is still a draft. The company is a link now, and the name of the resume is
     next to it.

## TC-03 Mark a job applied

**Type:** Happy path

**You need:** a draft with a link and a resume.

1. Press **Edit** next to the draft, then **Mark applied**.
   - The page shows "What you sent", with the stamp "Sent" and today's date.
   - Company, role, link and resume are plain text. The only field left is the note.
   - It says "Status: Applied".
2. Enter the note `Recruiter: Sam Ortiz.` and press **Save note**.
   - The page says "Note saved." and still shows the note. Nothing else has changed.
3. Open **Resumes**.
   - Next to the resume, "Sent with" lists the job. There is no **Delete**.

## TC-04 Follow a job to History

**Type:** Happy path

**You need:** a job with the status Applied.

1. Press **View** next to the job, then **They replied**.
   - It says "Status: Replied". The list below shows Applied and Replied, each with a date.
   - **They replied** is gone. **They rejected it** and **Close it** are left.
2. Press **They rejected it**.
   - The page says "Moved to History." and "Status: Rejected".
   - There is no button left to change the status.
3. Open **Open jobs**.
   - The job is not there.
4. Open **History**.
   - The job is there, with its stamp, "Rejected" and the name of the resume.
5. Press the name of the company.
   - The apply link opens in a new tab. The app stays open in the old one.

## TC-05 Apply to more than 8 jobs in a week

**Type:** Boundary

1. Press **Add a job**, fill in a company, a role, a link and a resume, and press **Mark
   applied**. Do this nine times, with a different link each time, for example
   `https://example.com/careers/tc-05-1` to `https://example.com/careers/tc-05-9`.
   - Every one is accepted. No page mentions a limit.
2. Open **Open jobs**.
   - All nine are there with today's date, and the last one is at the top.

## TC-06 Enter links that are not https

**Type:** Bad input

1. Press **Add a job**. Fill in a company and a role, and choose a resume. Enter the link
   `http://example.com/careers/tc-06`.
   - **Mark applied** stays grey.
2. Press **Save draft**.
   - The form is still there, with everything you entered. Under the link it says "Use a
     full link that starts with https://."
3. Do the same with `javascript:alert(1)`, `data:text/html,hi` and
   `example.com/careers/tc-06`.
   - The message is the same each time. No alert appears.
4. Clear the link and press **Save draft**.
   - The draft is saved, without a link.

## TC-07 Save the same link twice

**Type:** Bad input

1. Save a draft with the link `https://www.example.com/careers/TC-07/`.
   - It is saved.
2. Press **Add a job**. Enter another company and role, and the link
   `https://EXAMPLE.com/careers/TC-07`. Press **Save draft**.
   - It is not saved. Under the link it says "already saved:", followed by a link to the
     first job. Everything you entered is still there.
3. Change the link to `https://example.com/careers/tc-07` and press **Save draft**.
   - It is saved. After the host, upper and lower case make a difference.

## TC-08 Upload files that are not resumes

**Type:** Bad input

**You need:** three files. These commands make them:

| File | macOS, Linux | Windows, Command Prompt |
| --- | --- | --- |
| A text file that ends in .pdf | `echo hello > fake.pdf` | `echo hello > fake.pdf` |
| A picture, or any file that ends in .png | `echo hello > photo.png` | `echo hello > photo.png` |
| A file that is too large | `head -c 6000000 /dev/zero > big.pdf` | `fsutil file createnew big.pdf 6000000` |

1. Open **Resumes**, enter a name, and choose `photo.png`.
   - "Only .pdf and .docx files are accepted." appears at once. **Upload** is grey.
2. Choose `big.pdf` instead.
   - "The file is larger than 5 MB." appears at once. **Upload** is grey.
3. Choose `fake.pdf` instead and press **Upload**.
   - The page says "This file ends in .pdf, but it is not a PDF." The name you entered is
     still there.
4. Look at the list of resumes.
   - None of the three files is in it.

## TC-09 Change a receipt from an old tab

**Type:** Boundary

**You need:** a draft with a link and a resume.

1. Open the draft in two tabs.
2. In the first tab, press **Mark applied**.
   - It shows what you sent.
3. In the second tab, the form is still there. Change the role to `QA Lead` and press
   **Save draft**.
   - The page shows the receipt and says "This job is already applied, so its company,
     role, link and resume are locked."
   - The role is the one that was sent, not `QA Lead`.
4. Reload the first tab.
   - Nothing has changed.

## TC-10 Open someone else's job and resume

**Type:** Bad input

**You need:** an applied job, and an email address that has no account yet.

1. Open the job and copy its address. Also copy the address of the **Download** link in it.
2. Open a private window and sign up there with the other email address. Open both
   addresses.
   - Both show "This is not yours". Nothing about the job or the file appears.
3. In the private window, open <http://localhost:8000/job/999999>, a job that does not
   exist.
   - The page is the same, so nobody can find out which jobs exist.
4. Press **Go to your open jobs**, then **Sign out**. Open the address of the job again.
   - The sign-in page appears.

## TC-11 Replace a forgotten password

**Type:** Happy path

**You need:** an applied job, and a view of the terminal where the app runs. On your own
machine, emails are shown there. On a live site, look in the mailbox of your account.

1. Press **Sign out**, then **Forgot your password?** Enter the email address of your account
   and press **Send link**.
   - The page says where the link is now, if this address has an account.
   - The terminal shows an email to your address, with a link.
2. Open the link.
   - The page names your email address and asks for a new password.
3. Enter `short` and press **Save password**.
   - The field says "Enter a password of 8 to 128 characters."
4. Enter a new password and press **Save password**.
   - The sign-in page says "Password changed. Sign in with the new one."
5. Try to sign in with the old password.
   - The page says "Wrong email or password."
6. Sign in with the new password.
   - The job is still in the list.

## TC-12 Use a password link twice

**Type:** Boundary

**You need:** a link that has been used, from TC-11. Begin signed out.

1. Open the link again.
   - The page says "This link is too old or was already used. Ask for a new one." The form
     to ask for one is right below.
2. Enter an address that has no account and press **Send link**.
   - The page says the same as in TC-11, but the terminal shows no email.
3. Enter the address of your account and press **Send link**, less than five minutes after
   the email in TC-11.
   - The page says the same again. The terminal still shows no email.
4. Sign in with the password from TC-11.
   - It works.

## TC-13 Look around in the demo

**Type:** Happy path. Begin signed out.

1. Open the sign-in page and press **Try the demo**.
   - Open jobs lists five jobs: two say "Not sent", and three have a stamp with an earlier
     date. A notice says that this demo is yours alone.
2. Press **View** next to Harbor Robotics, then **Close it**.
   - The page says "Moved to History." The company, role, link and resume cannot be changed.
3. Press **Download Sam_Sample_QA.pdf**.
   - The browser saves a PDF. It says that it is a sample.
4. In a private window, open the sign-in page and press **Try the demo**.
   - Harbor Robotics is still among the open jobs there. The two demos are separate.
