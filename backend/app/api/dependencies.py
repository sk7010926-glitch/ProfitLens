"""Shared FastAPI dependencies for auth, ownership, DB, storage, and limits."""

import uuid

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.concurrency import ConcurrencyGuards
from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.core.security import extract_client_ip
from app.db.database import get_db
from app.db.models import AuthSession, DatasetSession, User, ValidationErrorReport
from app.services.auth_service import SESSION_COOKIE_NAME, AuthService
from app.services.blob_store import DatasetBlobStore
from app.services.dataset_service import DatasetService
from app.services.error_report_service import ErrorReportService
from app.services.session_store import SessionStore

logger = get_logger("profitlens.authz")


def get_app_settings(request: Request) -> Settings:
    """Return validated Settings instance bound to application state."""
    return request.app.state.settings


def get_blob_store_dep(request: Request) -> DatasetBlobStore:
    """Return configured DatasetBlobStore instance bound to application state."""
    return request.app.state.blob_store


def get_concurrency_guards(request: Request) -> ConcurrencyGuards:
    """Return bounded ConcurrencyGuards bound to application state."""
    return request.app.state.concurrency


def get_auth_service(request: Request) -> AuthService:
    """Return AuthService bound to application state."""
    return request.app.state.auth_service


def get_dataset_service(request: Request) -> DatasetService:
    """Return DatasetService bound to application state."""
    return request.app.state.dataset_service


def get_error_report_service(request: Request) -> ErrorReportService:
    """Return ErrorReportService bound to application state."""
    return request.app.state.error_report_service


def get_session_store(request: Request) -> SessionStore:
    """Return SessionStore LRU DataFrame cache bound to application state."""
    return request.app.state.session_store


def get_client_ip(request: Request) -> str:
    """Resolve client IP using trusted-proxy header rules."""
    return extract_client_ip(request, request.app.state.settings)


def get_current_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> tuple[AuthSession, User]:
    """Authenticate caller from host-only profitlens_session cookie."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    return auth_service.validate_session_token(db, raw_token=raw_token)


def get_current_user(
    auth_ctx: tuple[AuthSession, User] = Depends(get_current_auth_context),
) -> User:
    """Return authenticated active User (401 on missing/expired session)."""
    return auth_ctx[1]


def get_optional_user(
    request: Request,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> User | None:
    """Return authenticated User when a valid session cookie is present, else None."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return None
    try:
        _, user = auth_service.validate_session_token(db, raw_token=raw_token)
        return user
    except AuthenticationError:
        return None


def require_verified_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Enforce verified email address before dataset load or upload actions."""
    if not current_user.email_verified:
        raise ForbiddenError(
            code="EMAIL_NOT_VERIFIED",
            message="Please verify your email address before loading or uploading datasets.",
        )
    return current_user


def require_owned_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetSession:
    """Enforce strict server-side dataset ownership (403 IDOR, 404 missing/inactive)."""
    dataset = db.get(DatasetSession, dataset_id)
    if dataset is None:
        raise NotFoundError(
            code="SESSION_NOT_FOUND",
            message="Dataset session was not found or has expired.",
        )
    if dataset.owner_user_id != current_user.id:
        logger.warning(
            "Cross-user dataset access denied",
            extra={
                "event": "FORBIDDEN_ACCESS",
                "user_id": str(current_user.id),
                "dataset_id": str(dataset_id),
            },
        )
        raise ForbiddenError(
            code="DATASET_ACCESS_DENIED",
            message="You do not have permission to access this dataset.",
        )
    if dataset.status != "active":
        raise NotFoundError(
            code="SESSION_NOT_FOUND",
            message="Dataset session is no longer active.",
        )
    return dataset


def require_owned_error_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ValidationErrorReport:
    """Enforce server-side ownership on validation error reports (403 IDOR, 404 missing)."""
    report = db.get(ValidationErrorReport, report_id)
    if report is None:
        raise NotFoundError(
            code="REPORT_NOT_FOUND",
            message="Validation error report was not found or has expired.",
        )
    if report.owner_user_id != current_user.id:
        logger.warning(
            "Cross-user validation error report access denied",
            extra={
                "event": "FORBIDDEN_ACCESS",
                "user_id": str(current_user.id),
                "report_id": str(report_id),
            },
        )
        raise ForbiddenError(
            code="DATASET_ACCESS_DENIED",
            message="You do not have permission to access this validation error report.",
        )
    if report.status != "active":
        raise NotFoundError(
            code="REPORT_NOT_FOUND",
            message="Validation error report is no longer active.",
        )
    return report


__all__ = [
    "get_app_settings",
    "get_auth_service",
    "get_blob_store_dep",
    "get_client_ip",
    "get_concurrency_guards",
    "get_current_auth_context",
    "get_current_user",
    "get_dataset_service",
    "get_db",
    "get_error_report_service",
    "get_optional_user",
    "get_session_store",
    "require_owned_dataset",
    "require_owned_error_report",
    "require_verified_user",
]
