"""Accounts, the login cookie, and finding out who is asking."""

import hashlib
import secrets
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import READING, Db, conflict_if_refused
from app.errors import Forbidden, NotSignedIn
from app.models import UNIQUE_EMAIL, User
from app.schemas import LogIn, SignUp

hasher = PasswordHasher()  # Argon2id with the library's recommended settings

# Checked when the email is unknown, so that both kinds of failed login take
# equally long and the answer does not reveal which emails have an account.
UNKNOWN_USER_HASH = hasher.hash(secrets.token_hex())

SIGN_UP_IS_CLOSED = "This site takes no new accounts."


def create_user(db: Session, data: SignUp) -> User:
    if settings.sign_up == "closed":
        raise Forbidden(SIGN_UP_IS_CLOSED)
    user = User(email=data.email, password_hash=hasher.hash(data.password))
    db.add(user)
    with conflict_if_refused(
        db, UNIQUE_EMAIL, "An account with this email already exists."
    ):
        db.commit()
    return user


def check_login(db: Session, data: LogIn) -> User:
    user = db.scalar(select(User).where(User.email == data.email))
    try:
        hasher.verify(user.password_hash if user else UNKNOWN_USER_HASH, data.password)
    except VerifyMismatchError:
        user = None
    if user is None:
        raise NotSignedIn("Wrong email or password.")
    return user


def login_key(user: User) -> str:
    """Return a code that belongs to this account and its password only.

    The login cookie holds it next to the user id. A cookie from before the
    database was set up again does not open the account that has the same id now.
    """
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def sign_in(request: Request, user: User) -> None:
    """Remember the user in the signed login cookie."""
    request.session.clear()
    request.session.update(user_id=user.id, key=login_key(user))


def sign_out(request: Request) -> None:
    request.session.clear()


def find_user(request: Request, db: Db) -> User | None:
    """Return the user who is signed in, if anyone is.

    A request that can change something locks the account until it is finished, so
    the changes to one account take turns. Otherwise an edit could slip into a job
    in the moment it is marked applied, and change the receipt.
    """
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    user = db.get(User, user_id, with_for_update=request.method not in READING)
    if user and request.session.get("key") != login_key(user):
        return None
    return user


def require_user(user: Annotated[User | None, Depends(find_user)]) -> User:
    if user is None:
        raise NotSignedIn("Sign in first.")
    return user


MaybeUser = Annotated[User | None, Depends(find_user)]
CurrentUser = Annotated[User, Depends(require_user)]


def refuse_other_sites(request: Request) -> None:
    """Stop another website from acting here with the reader's login cookie.

    Browsers say in Sec-Fetch-Site whether a request comes from the same site.
    Without it (older browsers, or plain http on a local network) the site named
    in Origin has to match. Scripts such as curl send neither, and they do not
    carry anyone's browser cookies.
    """
    if request.method in READING:
        return  # following a link from another site is fine, and changes nothing
    fetch_site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    if fetch_site:
        is_ours = fetch_site in ("same-origin", "none")
    else:
        is_ours = not origin or origin.partition("://")[2] == request.headers["host"]
    if not is_ours:
        raise Forbidden("This request came from another website.")
