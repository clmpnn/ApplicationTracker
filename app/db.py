"""The database connection."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, Request
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.errors import Conflict

READING = ("GET", "HEAD")  # the kinds of requests that never change anything

engine = create_engine(
    settings.database_url,
    # Replaces connections that a hosted database closed while idle.
    pool_pre_ping=True,
    # Hosted databases often sit behind a pooler such as PgBouncer. It can hand every
    # transaction to another connection, which would not know a prepared statement.
    connect_args={"prepare_threshold": None},
)

# Without autoflush nothing is written before commit(). A change that is refused
# halfway therefore never reaches the database.
SessionLocal = sessionmaker(engine, autoflush=False, expire_on_commit=False)

# Most pages read more than once. In a snapshot, everything they read is from the
# same moment, even if a job changes in between.
snapshot = engine.execution_options(isolation_level="REPEATABLE READ")


def get_db(request: Request) -> Iterator[Session]:
    with SessionLocal(bind=snapshot if request.method in READING else engine) as db:
        yield db


# "function" closes the session before the answer is sent and not after it, so a
# slow download does not hold on to a database connection.
Db = Annotated[Session, Depends(get_db, scope="function")]


@contextmanager
def conflict_if_refused(db: Session, constraint: str, detail: str) -> Iterator[None]:
    """Try a write, and raise a Conflict if this constraint or index refuses it."""
    try:
        yield
    except IntegrityError as error:
        db.rollback()
        cause = error.orig
        if (
            isinstance(cause, psycopg.Error)
            and cause.diag.constraint_name == constraint
        ):
            raise Conflict(detail) from error
        raise
