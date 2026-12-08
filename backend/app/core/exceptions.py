"""Centralized ERR-01 structured exceptions and FastAPI exception handlers."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger, get_request_id

logger = get_logger("profitlens.errors")


class AppError(Exception):
    """Base application error serialized into standardized ERR-01 JSON payloads."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details if details is not None else []
        self.headers = headers or {}
        self.extra_payload = extra_payload


class BadRequestError(AppError):
    """400 error for malformed requests or invalid parameters."""

    def __init__(self, code: str = "BAD_REQUEST", message: str = "Invalid request.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, code=code, message=message, details=details)


class AuthenticationError(AppError):
    """401 error for missing, invalid, or expired authentication."""

    def __init__(
        self,
        code: str = "AUTH_REQUIRED",
        message: str = "Authentication required.",
        details: Any = None,
        clear_session_cookie: bool = False,
    ) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=code,
            message=message,
            details=details,
        )
        self.clear_session_cookie = clear_session_cookie


class ForbiddenError(AppError):
    """403 error for CSRF, proxy-secret, email verification, or ownership failures."""

    def __init__(self, code: str = "FORBIDDEN", message: str = "Access denied.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, code=code, message=message, details=details)


class NotFoundError(AppError):
    """404 error for unknown or expired resources."""

    def __init__(self, code: str = "NOT_FOUND", message: str = "Resource not found.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, code=code, message=message, details=details)


class ConflictError(AppError):
    """409 error for duplicate resources or quota conflicts."""

    def __init__(self, code: str = "CONFLICT", message: str = "Request conflicts with existing state.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, code=code, message=message, details=details)


class PayloadTooLargeError(AppError):
    """413 error when uploaded payload exceeds configured tier limits."""

    def __init__(self, code: str = "PAYLOAD_TOO_LARGE", message: str = "Uploaded file exceeds size limit.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_413_CONTENT_TOO_LARGE, code=code, message=message, details=details)


class ValidationAppError(AppError):
    """422 error for semantic or CSV validation failures."""

    def __init__(
        self,
        code: str = "VALIDATION_ERROR",
        message: str = "Validation failed.",
        details: Any = None,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code=code,
            message=message,
            details=details,
            extra_payload=extra_payload,
        )


class RateLimitExceededError(AppError):
    """429 error with Retry-After header when rate limits are triggered."""

    def __init__(
        self,
        *,
        retry_after_seconds: int = 60,
        code: str = "RATE_LIMIT_EXCEEDED",
        message: str = "Too many requests. Please wait before trying again.",
        details: Any = None,
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code=code,
            message=message,
            details=details,
            headers={"Retry-After": str(max(1, retry_after_seconds))},
        )


class ServiceBusyError(AppError):
    """503 error with Retry-After when bounded concurrency slots are saturated."""

    def __init__(
        self,
        *,
        retry_after_seconds: int = 5,
        code: str = "SERVICE_BUSY",
        message: str = "Server is temporarily busy. Please retry shortly.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code=code,
            message=message,
            headers={"Retry-After": str(max(1, retry_after_seconds))},
        )


class ServiceUnavailableError(AppError):
    """503 error when required backing dependencies are unavailable."""

    def __init__(self, code: str = "SERVICE_UNAVAILABLE", message: str = "Service temporarily unavailable.", details: Any = None) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, code=code, message=message, details=details)


def build_error_payload(
    *,
    code: str,
    message: str,
    details: Any = None,
    request_id: str | None = None,
    extra_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build standard ERR-01 JSON error envelope."""
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "details": details if details is not None else [],
        "request_id": request_id or get_request_id(),
    }
    if extra_payload:
        payload.update(extra_payload)
    return payload


def _http_code_from_status(status_code: int) -> str:
    """Map numeric HTTP status to deterministic machine-readable error code."""
    mapping = {
        400: "BAD_REQUEST",
        401: "AUTH_REQUIRED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        413: "PAYLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMIT_EXCEEDED",
        503: "SERVICE_UNAVAILABLE",
    }
    return mapping.get(status_code, "HTTP_ERROR")


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized ERR-01 exception handlers on the FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        response = JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content=build_error_payload(
                code=exc.code,
                message=exc.message,
                details=exc.details,
                extra_payload=exc.extra_payload,
            ),
        )
        if getattr(exc, "clear_session_cookie", False) and hasattr(
            request.app.state, "settings"
        ):
            cfg = request.app.state.settings
            response.delete_cookie(
                key="profitlens_session",
                path="/api",
                httponly=True,
                samesite="lax",
                secure=cfg.cookie_secure,
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_details = [
            {
                "loc": ".".join(str(part) for part in err.get("loc", ())),
                "msg": err.get("msg", "Invalid input."),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                details=sanitized_details,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        detail_msg = (
            exc.detail
            if isinstance(exc.detail, str)
            else "Request could not be completed."
        )
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers or {},
            content=build_error_payload(
                code=_http_code_from_status(exc.status_code),
                message=detail_msg,
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "Unhandled server exception",
            extra={
                "event": "UNHANDLED_ERROR",
                "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "method": request.method,
                "path": request.url.path,
                "error_type": exc.__class__.__name__,
            },
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal server error occurred.",
            ),
        )
