from typing import Any, Optional
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.utils.responses import error_response


class AppError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        code: str = "INTERNAL_ERROR",
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError):
        return error_response(exc.code, exc.message, exc.status_code, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError):
        errors = exc.errors()
        is_json_decode_error = any(err.get("type") == "json_invalid" for err in errors)
        if is_json_decode_error:
            return error_response("INVALID_JSON", "Malformed JSON request body", 400)
        return error_response("VALIDATION_ERROR", "Request validation failed", 400, errors)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return error_response(
                "NOT_FOUND",
                f"Route not found: {request.method} {request.url.path}",
                404,
            )
        return error_response("HTTP_ERROR", str(exc.detail), exc.status_code)

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, _exc: IntegrityError):
        return error_response(
            "CONFLICT",
            "Database integrity constraint violated",
            409,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception):
        print(f"Unhandled backend error: {exc}")
        return error_response(
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal server error occurred",
            500,
        )
