"""Puts the app together. Start it with: uvicorn app.main:app --reload"""

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import api, pages
from app.auth import refuse_other_sites
from app.body_limit import BodyLimit, TooLarge
from app.config import settings
from app.errors import AppError, BadInput, NotSignedIn
from app.schemas import field_errors

app = FastAPI(
    title="Application Tracker",
    redoc_url=None,
    dependencies=[Depends(refuse_other_sites)],
)
app.add_middleware(BodyLimit)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="tracker_login",
    max_age=14 * 24 * 60 * 60,  # 14 days
    same_site="lax",
    https_only=settings.cookie_secure,
)
app.include_router(api.router)
app.include_router(pages.router)
app.mount("/static", StaticFiles(directory=pages.STATIC_FILES))


# Errors: JSON for the API, a page for everything else.


def wants_json(request: Request) -> bool:
    is_api = request.url.path.startswith(("/jobs", "/resumes", "/auth/"))
    # The download links lead a browser to the API. If that goes wrong, the person
    # who clicked should still get a page.
    is_click = request.method == "GET" and "text/html" in request.headers.get(
        "accept", ""
    )
    return is_api and not is_click


@app.exception_handler(AppError)
def answer_refusal(request: Request, error: AppError) -> Response:
    if wants_json(request):
        body: dict[str, object] = {"detail": error.detail}
        if error.fields:
            body["fields"] = error.fields
        return JSONResponse(body, error.status_code)
    if isinstance(error, NotSignedIn):
        return pages.redirect("/login")
    return pages.error_page(request, error.status_code, error.detail)


@app.exception_handler(TooLarge)
def answer_too_large(request: Request, error: TooLarge) -> Response:
    """The same answer as for a file that is only a little too large."""
    return answer_refusal(request, BadInput(error.detail, {"file": error.detail}))


@app.exception_handler(RequestValidationError)
def answer_bad_input(request: Request, error: RequestValidationError) -> Response:
    """Bad input is a 400 in this app. FastAPI's own default would be 422."""
    if wants_json(request):
        body = {
            "detail": "Some input is not valid.",
            "fields": field_errors(error.errors()),
        }
        return JSONResponse(body, 400)
    return pages.error_page(request, 400, "This address is not valid.")


@app.exception_handler(HTTPException)
def answer_http_error(request: Request, error: HTTPException) -> Response:
    """Unknown addresses, wrong methods, and requests that are too large."""
    if wants_json(request):
        return JSONResponse({"detail": error.detail}, error.status_code, error.headers)
    detail = "Check the address." if error.status_code == 404 else error.detail
    return pages.error_page(request, error.status_code, detail)
