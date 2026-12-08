"""Backend service interfaces and implementations."""

from app.services.auth_service import AuthService, validate_password
from app.services.blob_store import (
    DatasetBlobStore,
    LocalDiskBlobStore,
    R2BlobStore,
    get_blob_store,
)
from app.services.dataset_service import DatasetService
from app.services.email_service import (
    ConsoleEmailService,
    EmailService,
    create_email_service,
)
from app.services.error_report_service import ErrorReportService
from app.services.validation_service import ValidationOutcome, validate_and_stage_csv

__all__ = [
    "AuthService",
    "ConsoleEmailService",
    "DatasetBlobStore",
    "DatasetService",
    "EmailService",
    "ErrorReportService",
    "LocalDiskBlobStore",
    "R2BlobStore",
    "ValidationOutcome",
    "create_email_service",
    "get_blob_store",
    "validate_and_stage_csv",
    "validate_password",
]
