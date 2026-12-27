"""The refusals the app makes on purpose."""


class AppError(Exception):
    status_code: int

    def __init__(self, detail: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.fields = fields or {}  # one message for each field that needs fixing


class BadInput(AppError):
    status_code = 400


class NotSignedIn(AppError):
    status_code = 401


class Forbidden(AppError):
    status_code = 403


class Conflict(AppError):
    status_code = 409


class Unavailable(AppError):
    """Something outside the app did not work, such as the mail server."""

    status_code = 503


class FileMissing(AppError):
    """The database knows the file, but the storage folder does not have it."""

    status_code = 500
