"""For people who forgot their password: a link by email to choose a new one.

A link is not stored anywhere. It holds a signed token with the id of the account and
a code that depends on its password. A new password changes that code, so a link works
once, and all other links to the account end with it.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from html import escape

from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, mail
from app.config import settings
from app.errors import Forbidden, Unavailable
from app.models import User

# The texts below say "one hour" and "five minutes" too.
LIFETIME = 60 * 60  # seconds
PAUSE = timedelta(minutes=5)  # between two emails to the same account

NO_MAIL = "This site cannot send email yet."
BAD_LINK = "This link is too old or was already used. Ask for a new one."

SUBJECT = "Choose a new password for Application Tracker"
TEXT = """\
Someone asked for a new password for your Application Tracker account. If that was
you, open this link and choose one:

{link}

The link works once, for one hour.

If it was not you, you do not have to do anything. Your password stays the same.
"""
# The same with a short link. Brevo puts a long address of its own behind every link, to
# count the clicks, and here nobody has to see it.
HTML = """\
<!doctype html>
<html lang="en">
<body>
<p>Someone asked for a new password for your Application Tracker account. If that was
you, open this link and choose one:</p>
<p><a href="{link}">Choose a new password</a></p>
<p>The link works once, for one hour.</p>
<p>If it was not you, you do not have to do anything. Your password stays the same.</p>
</body>
</html>
"""

tokens = URLSafeTimedSerializer(settings.secret_key, salt="password link")


def password_code(user: User) -> str:
    text = f"password link {user.password_hash}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def make_link(user: User) -> str:
    address = settings.app_url or "http://localhost:8000"
    token = tokens.dumps([user.id, password_code(user)])
    return f"{address}/reset-password?token={token}"


def send_link(db: Session, email: str) -> str:
    """Email a link to this address if it has an account, and return what to say.

    That is the same either way, so the answer does not give away who has an account.
    """
    if not settings.can_send_mail:
        raise Unavailable(NO_MAIL)
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    # Without a pause, anyone could fill someone's mailbox from here.
    if user and (user.link_sent_at is None or now - user.link_sent_at > PAUSE):
        user.link_sent_at = now
        db.commit()  # so that nobody has to wait for the mail server too
        link = make_link(user)
        text, html = TEXT.format(link=link), HTML.format(link=escape(link))
        try:
            mail.send(user.email, SUBJECT, text, html)
        except Unavailable:
            user.link_sent_at = None  # nothing was sent, so asking again is fine
            db.commit()
            raise

    if not settings.has_mail_account:
        return (
            f"If {email} has an account, a link is now in the terminal where the app "
            "runs. It works once, for one hour."
        )
    return (
        f"If {email} has an account, a link is on its way. It works once, for one "
        "hour. If it does not arrive, look in the spam folder, or ask again after "
        "five minutes."
    )


def find_user(db: Session, token: str, lock: bool = False) -> User:
    """Return the user that a link is for, if the link is still good."""
    try:
        user_id, code = tokens.loads(token, max_age=LIFETIME)
    except BadData:
        raise Forbidden(BAD_LINK) from None
    user = db.get(User, user_id, with_for_update=lock)
    if user is None or code != password_code(user):
        raise Forbidden(BAD_LINK)
    return user


def reset_password(db: Session, token: str, new_password: str) -> None:
    """Change the password without the old one. The link is the proof instead.

    This also ends every login, because the login cookie depends on the password.
    """
    user = find_user(db, token, lock=True)
    user.password_hash = auth.hasher.hash(new_password)
    db.commit()
