"""Request-level proxy-secret, trusted-IP, and CSRF header security helpers."""

import hmac
from urllib.parse import urlparse

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import ForbiddenError

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CLIENT_HEADER_NAME = "X-ProfitLens-Client"
CLIENT_HEADER_VALUE = "1"
PROXY_SECRET_HEADER = "X-Proxy-Secret"


def is_proxy_secret_valid(request: Request, cfg: Settings) -> bool:
    """Compare incoming X-Proxy-Secret header safely using constant-time digest."""
    if not cfg.trusted_proxy_secret:
        return False
    provided = request.headers.get(PROXY_SECRET_HEADER, "")
    return hmac.compare_digest(provided, cfg.trusted_proxy_secret)


def verify_proxy_secret(request: Request, cfg: Settings) -> None:
    """Enforce X-Proxy-Secret when REQUIRE_PROXY_SECRET is enabled."""
    if not cfg.require_proxy_secret:
        return
    if not is_proxy_secret_valid(request, cfg):
        raise ForbiddenError(
            code="PROXY_VERIFICATION_FAILED",
            message="Untrusted proxy request rejected.",
        )


def extract_client_ip(request: Request, cfg: Settings) -> str:
    """Extract client IP, trusting forwarding headers only from verified proxies."""
    if cfg.require_proxy_secret and is_proxy_secret_valid(request, cfg):
        cf_ip = request.headers.get("CF-Connecting-IP", "").strip()
        if cf_ip:
            return cf_ip
        forwarded = request.headers.get("X-Forwarded-For", "").strip()
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _normalize_origin(raw_url: str) -> str:
    """Extract normalized scheme://host[:port] from Origin or Referer URL."""
    parsed = urlparse(raw_url.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def verify_csrf_headers(request: Request, cfg: Settings) -> None:
    """Verify Origin/Referer allowlist and X-ProfitLens-Client header on mutations."""
    if request.method.upper() in SAFE_HTTP_METHODS:
        return

    client_header = request.headers.get(CLIENT_HEADER_NAME, "").strip()
    if client_header != CLIENT_HEADER_VALUE:
        raise ForbiddenError(
            code="CSRF_CHECK_FAILED",
            message="Missing or invalid client security header.",
        )

    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")
    candidate = _normalize_origin(origin) if origin else (
        _normalize_origin(referer) if referer else ""
    )
    allowed = {o.lower() for o in cfg.cors_origins}
    if not candidate or candidate not in allowed:
        raise ForbiddenError(
            code="CSRF_CHECK_FAILED",
            message="Cross-origin mutation rejected.",
        )
