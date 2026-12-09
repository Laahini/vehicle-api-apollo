"""One error type and one JSON error shape for the whole API.

Every error response looks like this
    {"status": 422, "error": "Unprocessable Entity",
     "message": "...", "details": [{"field": "...", "issue": "..."}]}
"""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    """Raise this anywhere to return a clean JSON error."""

    def __init__(
        self,
        status: int,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details or []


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
            "error": HTTPStatus(status).phrase,
            "message": message,
            "details": details or [],
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.message, exc.details)

    @app.exception_handler(ValidationError)
    async def _validation(_: Request, exc: ValidationError) -> JSONResponse:
        # The body was valid JSON, but a field failed a rule in
        # schemas.py. The spec calls for 422 here. We list every
        # bad field so the client can fix them all at once.
        details = [
            {
                # loc is a tuple like ("horse_power",)
                "field": ".".join(str(p) for p in err["loc"]),
                "issue": err["msg"],
            }
            for err in exc.errors()
        ]
        return error_response(422, "Vehicle failed validation", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        # Unknown routes (404) and wrong methods (405) come back
        # in the same JSON shape as our own errors
        return error_response(exc.status_code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception) -> JSONResponse:
        # Never leak stack traces or SQL to the client
        return error_response(500, "Internal server error")
