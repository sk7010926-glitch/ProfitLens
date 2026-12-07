"""Structured PII-free JSON logging with local file rotation and cloud stdout."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import sys
from typing import Any


_REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("profitlens_request_id", default=None)

SENSITIVE_KEY_TOKENS = frozenset(
    {
        "password",
        "passwd",
        "passphrase",
        "secret",
        "token",
        "hash",
        "authorization",
        "cookie",
        "set-cookie",
        "email",
        "customer_name",
        "customer name",
        "city",
        "postal_code",
        "postal code",
        "raw_row",
        "database_url",
        "dsn",
    }
)

_DSN_CRED_RE = re.compile(r"(postgresql(?:\+\w+)?://[^:/\s]+:)[^@\s]+(@)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def set_request_id(request_id: str | None) -> Any:
    """Bind current request ID into contextvars and return reset token."""
    return _REQUEST_ID_CTX.set(request_id)


def reset_request_id(token: Any) -> None:
    """Restore previous request ID contextvar token."""
    _REQUEST_ID_CTX.reset(token)


def get_request_id() -> str | None:
    """Return active request correlation ID if inside a request scope."""
    return _REQUEST_ID_CTX.get()


def redact_text(value: str) -> str:
    """Scrub accidental DSN passwords, emails, or bearer tokens from text strings."""
    cleaned = _DSN_CRED_RE.sub(r"\1[REDACTED]\2", value)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


def sanitize_log_value(key: str, value: Any) -> Any:
    """Redact known sensitive or PII fields recursively before serialization."""
    normalized_key = key.strip().lower().replace("-", "_")
    if any(token in normalized_key for token in SENSITIVE_KEY_TOKENS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): sanitize_log_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_log_value(key, item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


class JsonPiiSafeFormatter(logging.Formatter):
    """Formats LogRecord entries into single-line PII-redacted JSON objects."""

    RESERVED_RECORD_FIELDS = frozenset(
        {
            "args",
            "asctime",
            "created",
            "exc_info",
            "exc_text",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "module",
            "msecs",
            "message",
            "msg",
            "name",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "stack_info",
            "thread",
            "threadName",
            "taskName",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
            "request_id": getattr(record, "request_id", None) or get_request_id(),
        }
        for key, value in record.__dict__.items():
            if key in self.RESERVED_RECORD_FIELDS or key.startswith("_"):
                continue
            if key == "request_id":
                continue
            payload[key] = sanitize_log_value(key, value)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(
    *,
    environment: str,
    log_dir: Path,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure root ProfitLens logger writing JSON to stdout and local rotating file."""
    logger = logging.getLogger("profitlens")
    logger.setLevel(level)
    logger.propagate = False

    for existing in list(logger.handlers):
        existing.close()
        logger.removeHandler(existing)

    formatter = JsonPiiSafeFormatter()

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)
    logger.addHandler(stdout_handler)

    if environment != "production":
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_dir / "profitlens-api.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError:
            # Keep stdout logging active if local file creation is unavailable.
            pass

    return logger


def get_logger(name: str = "profitlens") -> logging.Logger:
    """Return a child logger under the configured ProfitLens namespace."""
    return logging.getLogger(name)
