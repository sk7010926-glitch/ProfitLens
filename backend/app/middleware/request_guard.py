"""Request correlation ID, PII-free audit logging, proxy-secret, and CSRF middleware."""

from collections.abc import Awaitable, Callable
import time
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.exceptions import AppError, build_error_payload
from app.core.logging import get_logger, reset_request_id, set_request_id
from app.core.security import extract_client_ip, verify_csrf_headers, verify_proxy_secret

PUBLIC_PROBE_PATHS = frozenset({"/api/health", "/api/ready"})
logger = get_logger("profitlens.http")


def register_request_middleware(app: FastAPI, cfg: Settings) -> None:
    """Register outer request correlation, logging, proxy-secret, and CSRF checks."""

    @app.middleware("http")
    async def request_context_and_security_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_req_id = request.headers.get("X-Request-ID", "").strip()
        request_id = raw_req_id if raw_req_id and len(raw_req_id) <= 64 else uuid.uuid4().hex
        token = set_request_id(request_id)
        start = time.perf_counter()
        status_code = 500
        client_ip = extract_client_ip(request, cfg)

        try:
            if request.url.path not in PUBLIC_PROBE_PATHS and request.method.upper() != "OPTIONS":
                verify_proxy_secret(request, cfg)
            if request.url.path.startswith("/api/"):
                verify_csrf_headers(request, cfg)
            response = await call_next(request)
            status_code = response.status_code
        except AppError as exc:
            status_code = exc.status_code
            response = JSONResponse(
                status_code=exc.status_code,
                headers=exc.headers,
                content=build_error_payload(
                    code=exc.code,
                    message=exc.message,
                    details=exc.details,
                    request_id=request_id,
                ),
            )
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "HTTP request completed",
                extra={
                    "event": "HTTP_REQUEST",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                    "request_id": request_id,
                },
            )
            reset_request_id(token)

        response.headers["X-Request-ID"] = request_id
        return response
