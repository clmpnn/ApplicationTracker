"""Stops reading a request that is bigger than any the app can use."""

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.files import MAX_BYTES, TOO_LARGE

LIMIT = MAX_BYTES + 100 * 1024  # one resume, and some room for the rest of the form
READ_ON = 50 * 1024 * 1024


class TooLarge(HTTPException):
    """An HTTPException, because FastAPI replaces any other error that is raised
    while it reads a request.
    """

    def __init__(self) -> None:
        super().__init__(400, TOO_LARGE)


class BodyLimit:
    """Without this, the server would write all of a 10 GB upload to its disk before
    the app gets to see that it is too large.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        size = 0

        async def receive_up_to_the_limit() -> Message:
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size <= LIMIT:
                return message
            # Read on for a while, and drop what comes. A browser that is still
            # sending would show "connection lost" and never see the answer.
            while message.get("more_body") and size < READ_ON:
                message = await receive()
                size += len(message.get("body", b""))
            raise TooLarge

        await self.app(scope, receive_up_to_the_limit, send)
