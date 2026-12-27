# Resumes

[All docs](index.md)

Resumes are a library. Upload each version once, give it a name, and attach it to as
many jobs as you like. A job has one resume. There is no limit on how many files you
can keep.

## Which files are accepted

A file has to pass three checks:

| Check | PDF | Word |
| --- | --- | --- |
| Its name ends in | `.pdf` | `.docx` |
| Its first bytes are | `%PDF` | `PK` |
| Its size is | up to 5 MB | up to 5 MB |

5 MB is 5,242,880 bytes. [On Vercel](deploy.md#what-is-different-from-your-own-machine),
the limit is 4 MB. Capital letters in the ending are fine.

Any other file gets a 400 that says what is wrong with it:

| You send | The app answers |
| --- | --- |
| `photo.png`, `resume.doc`, or a name without an ending | Only .pdf and .docx files are accepted. |
| A program, a web page or a script renamed to `resume.pdf` | This file ends in .pdf, but it is not a PDF. |
| The same, renamed to `resume.docx` | This file ends in .docx, but it is not a Word file. |
| More than 5 MB | The file is larger than 5 MB. |

```bash
printf 'MZ' > fake.pdf
curl -i -b cookies.txt -X POST http://localhost:8000/resumes \
  -F "label=Fake" \
  -F "file=@fake.pdf"
```

```http
HTTP/1.1 400 Bad Request

{
  "detail": "This file ends in .pdf, but it is not a PDF.",
  "fields": {
    "file": "This file ends in .pdf, but it is not a PDF."
  }
}
```

**What these checks cannot do.** They look at the first bytes of a file, not at the
rest. A Word file is a ZIP archive inside, so any ZIP archive that is renamed to `.docx`
passes. They are not a virus scan either. This is why the app never opens, converts or
shows a file. It stores the bytes and gives the same bytes back.

## Where files are kept

In the storage folder of the app, below the id of the user, under a random name:

```text
storage/1/4d161c46-189f-4088-84ac-ab37a2474e30.pdf
```

The setting `STORAGE_DIR` says where that folder is. The name of the file you uploaded
is only saved in the database. It never becomes part of the path, so a name such as
`../../app/main.py` leads nowhere. A backup needs both the database and the storage folder.

Some hosts have no disk that lasts. There, the files are kept in the database, next to
their rows. The app chooses this by itself when it has no disk to write to, as on Vercel.
`STORAGE=database` chooses it anywhere else. A file stays where it was put when the setting
changes later, and the app still finds it.

## Downloads

[`GET /resumes/{id}/file`](endpoints.md#get-resumesidfile) is the only way to a file.
The app checks that you are signed in and that the resume is yours. The file is then
sent as an attachment, so a browser saves it and does not open it.

A download has the name of the file you uploaded, made safe: without folders, without
characters that cannot be seen, and with `_` in place of the ones that Windows does not
allow.

## A saved file never changes

There is no way to replace a file. A better version of your resume is a new upload, even
if the file has the same name as before. A job therefore keeps the exact file it was sent
with, whatever you upload later.

## Deleting a resume

You can delete a resume that was never sent. Drafts that use it go back to having none.

A resume that belongs to an applied job stays. That includes jobs that are replied,
rejected or closed by now, because their receipts need the file too. The page shows no
**Delete** for it, and the API answers 409:

```bash
curl -i -b cookies.txt -X DELETE http://localhost:8000/resumes/1
```

```http
HTTP/1.1 409 Conflict

{
  "detail": "This resume is part of an applied job, so it cannot be deleted."
}
```

Next: [Apply links](apply-links.md)
