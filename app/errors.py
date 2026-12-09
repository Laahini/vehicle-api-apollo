"""One error format for the whole API.

Every error response, whatever caused it, looks like this:
    {
      "status": 422,
      "error": "Unprocessable Entity",
      "message": "Vehicle failed validation",
      "details": [{"field": "horse_power", "issue": "..."}]
    }
A client only ever has to handle this one shape.
"""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    """An error we raise on purpose, with the status code to send.

    Anywhere in the code can do raise ApiError(404, "...") instead of
    building a response by hand. The handler below turns it into JSON.
    """

    def __init__(
        self,
        status: int,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details or []  # avoid None, always a list


def error_response(
    status: int,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    """Build the shared JSON error shape."""
    return JSONResponse(
        status_code=status,
        content={
            "status": status,
            # Standard name for the code, e.g. 404 -> "Not Found".
            "error": HTTPStatus(status).phrase,
            "message": message,
            "details": details or [],
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    """Tell FastAPI which function handles which kind of error.

    When a route raises an exception, FastAPI finds the matching
    handler here and returns whatever that handler returns.
    """

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        # Our own errors: 400 bad body, 404 not found, 422 duplicate
        # VIN or VIN mismatch. They already carry their status code.
        return error_response(exc.status, exc.message, exc.details)

    @app.exception_handler(ValidationError)
    async def _validation(_: Request, exc: ValidationError) -> JSONResponse:
        # Gate 2 failed: the body was valid JSON but a field broke a
        # rule in schemas.py. The spec calls for 422. We list every bad
        # field so the client can fix them all in one go.
        details = [
            {
                # loc says where the error is, e.g. ("horse_power",)
                "field": ".".join(str(p) for p in err["loc"]),
                "issue": err["msg"],  # e.g. "Field required"
            }
            for err in exc.errors()
        ]
        return error_response(422, "Vehicle failed validation", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        # Errors the framework raises itself: an unknown URL (404) or
        # a method the route does not support (405). Same JSON shape.
        return error_response(exc.status_code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception) -> JSONResponse:
        # Anything we did not plan for. Never send the stack trace or
        # SQL to the client: it can reveal how the system works.
        return error_response(500, "Internal server error")
