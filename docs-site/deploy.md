# Put it online

[All docs](index.md)

This puts the app on an address of its own, for free, in about five minutes.
[Vercel](https://vercel.com) runs the app and [Neon](https://neon.com) holds the
database. You need an account on both, and this repository on GitHub. The limits on this
page were checked in December 2026.

## 1. Create the database

1. Open [console.neon.tech](https://console.neon.tech) and create a project. The name
   does not matter. As the region, choose **AWS US East 1 (N. Virginia)**, because Vercel
   runs new projects there as well.
2. Press **Connect** and copy the connection string. It starts with `postgresql://`.

## 2. Create the site

1. Open [the import page for this repository](https://vercel.com/new/import?s=https%3A%2F%2Fgithub.com%2Fclmpnn%2FApplicationTracker&env=DATABASE_URL).
   If Vercel asks for access to the repository first, allow it.
2. Under **Environment Variables**, paste the connection string as the value of
   `DATABASE_URL`. If that key is not there yet, enter it as well.
3. Press **Deploy**.

If the link does not work, open [vercel.com/new](https://vercel.com/new) and press
**Import** next to the repository.

That is all. The build creates the tables, and a minute or two later the app is online.
Open its address and sign up. Use an email address that you can read, because a link for a
forgotten password goes there.

## 3. Close sign-up (optional)

Anyone who finds the address can create an account. They get an
empty log of their own and never see yours, but their files take up space in your
database. The sign-in page also offers a demo with made-up jobs. Every visitor gets one of
their own, and it is deleted after a day.

To stop both, create your own account first. Then go to **Settings > Environment
Variables** and add `SIGN_UP` with the value `closed`. Settings only count from the next
deploy on, so open **Deployments** and choose **Redeploy** for the newest one.

## 4. Turn on password emails (optional)

People who forget their password can get a link by email to choose a new one.
[Brevo](https://www.brevo.com) sends these emails for free. Until it is set up, the sign-in
page does not offer this.

1. In Brevo, open **Settings > Senders, Domains, IPs > Senders**. If your email address is
   not in the list, press **Add a sender**, enter it, and then enter the code that Brevo
   sends there.
2. Open [**Settings > SMTP & API**](https://app.brevo.com/settings/keys/smtp) and press
   **Generate a new SMTP key**. Brevo asks for a code and for a name. Choose **Standard** and
   **No expiration**, and press **Generate**. Copy the key right away, because Brevo shows it
   only once.
3. In Vercel, go to **Settings > Environment Variables** and add these three:

   | Key | Value |
   | --- | --- |
   | `SMTP_USER` | The **Login** on that page in Brevo, such as `7a1b2c001@smtp-brevo.com` |
   | `SMTP_PASSWORD` | The SMTP key. An API key does not work. |
   | `MAIL_FROM` | Your email address from step 1 |

4. Open **Deployments** and choose **Redeploy** for the newest one.

To try it, sign out, press **Forgot your password?** and enter the address of your own
account. If nothing arrives, look at
[Troubleshooting](troubleshooting.md#the-password-email-does-not-arrive).

Brevo changes two things in the emails:

- **The link** leads to an address of Brevo first, which counts the click, and from there to
  your site. The free plan has no way to turn this off.
- **The sender** becomes an address of Brevo if yours is a free one, for example at
  gmail.com. Such emails end up in the spam folder more often. An address at a domain of your
  own stays as it is, once the domain is authenticated in Brevo.

Another mail provider works too, if apps can sign in there with a user name and a password.
Add its mail server as `SMTP_HOST`, and its port as `SMTP_PORT` if that is not 465.

## Updates

Push to `main`, and Vercel puts the new version online by itself. Every build updates the
tables first. If anything goes wrong in the build, the version before stays online.

Another branch gets a preview address of its own. It uses the same database, but its build
leaves the tables alone.

## What is different from your own machine

| | On your machine | On Vercel |
| --- | --- | --- |
| Resume files | In the folder `storage` | In the database, because Vercel has no disk that lasts |
| Largest file | 5 MB | 4 MB, because Vercel refuses requests of more than 4.5 MB |
| Tables | You run `alembic upgrade head` | Every build does |
| Password emails | Shown in the terminal | Sent, once they are [turned on](#4-turn-on-password-emails-optional) |

The app finds out by itself where it runs. Only the emails need settings.

## What the free plans allow

- **Neon stores 1 GB per project.** That is room for thousands of resumes. When it is
  full, new files are refused. Nothing is deleted, and nothing is charged.
- **Neon's database goes to sleep after five minutes without a visit.** The next page
  then takes a moment longer.
- **Neon can go back six hours**, and no further. Keep a copy of your resumes somewhere
  else as well.
- **Vercel's free plan is for personal use only**, not for a business.
- **Brevo sends 300 emails a day**, and switches an SMTP key off after 90 days without one. It
  writes to you a week before. To switch the key on again, select it under **SMTP & API** and
  press **Activate SMTP key**.

## If you are far from the US

The app and the database should always be in the same region. If they are not, every page
waits for the trip between them, several times over.

For a faster site in Asia, for example, choose **AWS Asia Pacific 1 (Singapore)** when you
create the Neon project, because its region cannot be changed later. In Vercel, go to
**Settings > Functions**, change the region to Singapore as well, and redeploy.

## A copy for someone else

This button copies the repository to another GitHub account, creates the database and puts
the app online, all in one go:

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fclmpnn%2FApplicationTracker&project-name=application-tracker&repository-name=application-tracker&stores=%5B%7B%22type%22%3A%22integration%22%2C%22integrationSlug%22%3A%22neon%22%2C%22productSlug%22%3A%22neon%22%2C%22protocol%22%3A%22storage%22%7D%5D)

## On another host

Any host with Python 3.11 or newer and a PostgreSQL database will do.

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| `DATABASE_URL` | The address of the database |
| `STORAGE` | `database`, if the host starts with an empty disk after every deploy |
| `STORAGE_DIR` | Only for a host with a disk that lasts: a folder on it |
| `APP_URL` | Only for password emails: the address of the site, as in `https://jobs.example.com` |

Some free plans block the ports for email, 465 and 587. There you need a mail provider that
offers another one.

Next: [Endpoints](endpoints.md)
