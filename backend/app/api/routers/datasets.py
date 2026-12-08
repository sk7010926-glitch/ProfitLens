"""Dataset loading, streaming CSV upload, validation summary, and lifecycle routes."""

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_app_settings,
    get_current_user,
    get_dataset_service,
    get_db,
    get_error_report_service,
    require_owned_dataset,
    require_owned_error_report,
    require_verified_user,
)
from app.api.schemas.datasets import (
    DatasetDeleteResponse,
    DatasetDetailResponse,
    DatasetListResponse,
    ErrorReportDeleteResponse,
    ErrorReportListResponse,
    PaginatedErrorReportResponse,
)
from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.db.models import DatasetSession, User, ValidationErrorReport
from app.services.dataset_service import DatasetService
from app.services.error_report_service import ErrorReportService
from app.services.validation_service import validate_file_gate

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
_UPLOAD_STREAM_CHUNK_BYTES = 64 * 1024


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    dataset_service: DatasetService = Depends(get_dataset_service),
) -> DatasetListResponse:
    """List active datasets and storage quota usage owned by current_user."""
    payload = dataset_service.list_datasets(db, user_id=current_user.id)
    return DatasetListResponse(**payload)


@router.post(
    "/builtin",
    response_model=DatasetDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def load_builtin_dataset(
    verified_user: User = Depends(require_verified_user),
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    dataset_service: DatasetService = Depends(get_dataset_service),
) -> DatasetDetailResponse:
    """Validate and load a user-owned session of the read-only Superstore dataset."""
    if not cfg.dataset_path.is_file():
        raise NotFoundError(
            code="BUILTIN_DATASET_NOT_FOUND",
            message="Built-in reference dataset file is unavailable.",
        )

    payload = dataset_service.ingest_from_path(
        db,
        user=verified_user,
        source_path=cfg.dataset_path,
        source_type="builtin",
        original_filename=cfg.dataset_path.name,
        enforce_upload_rate_limit=False,
    )
    return DatasetDetailResponse(**payload)


@router.post(
    "/upload",
    response_model=DatasetDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset(
    file: UploadFile = File(...),
    verified_user: User = Depends(require_verified_user),
    cfg: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    dataset_service: DatasetService = Depends(get_dataset_service),
) -> DatasetDetailResponse:
    """Stream CSV upload to bounded staging, validate schema/rules, and persist."""
    filename = file.filename or ""
    # Extension gate before streaming bytes
    validate_file_gate(
        filename=filename,
        file_size_bytes=1,
        max_upload_size_mb=cfg.max_upload_size_mb,
    )

    dataset_service.staging_dir.mkdir(parents=True, exist_ok=True)
    staged_raw = dataset_service.staging_dir / f"raw_{uuid.uuid4().hex}.csv"
    max_bytes = cfg.max_upload_size_mb * 1024 * 1024
    total_bytes = 0

    try:
        with staged_raw.open("wb") as out_fh:
            while True:
                chunk = await file.read(_UPLOAD_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    validate_file_gate(
                        filename=filename,
                        file_size_bytes=total_bytes,
                        max_upload_size_mb=cfg.max_upload_size_mb,
                    )
                out_fh.write(chunk)

        validate_file_gate(
            filename=filename,
            file_size_bytes=total_bytes,
            max_upload_size_mb=cfg.max_upload_size_mb,
        )

        payload = await run_in_threadpool(
            dataset_service.ingest_from_path,
            db,
            user=verified_user,
            source_path=staged_raw,
            source_type="upload",
            original_filename=filename,
            enforce_upload_rate_limit=True,
        )
        return DatasetDetailResponse(**payload)
    finally:
        await file.close()
        staged_raw.unlink(missing_ok=True)


@router.get("/error-reports", response_model=ErrorReportListResponse)
def list_error_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    error_report_service: ErrorReportService = Depends(get_error_report_service),
) -> ErrorReportListResponse:
    """List active validation error reports owned by current_user."""
    payload = error_report_service.list_reports(db, user_id=current_user.id)
    return ErrorReportListResponse(**payload)


@router.get(
    "/error-reports/{report_id}",
    response_model=PaginatedErrorReportResponse,
)
def get_error_report(
    page: int = Query(default=1, ge=1, le=10_000),
    page_size: int = Query(default=50, ge=1, le=100),
    column: str | None = Query(default=None, max_length=64),
    error_type: str | None = Query(default=None, max_length=64),
    report: ValidationErrorReport = Depends(require_owned_error_report),
    db: Session = Depends(get_db),
    error_report_service: ErrorReportService = Depends(get_error_report_service),
) -> PaginatedErrorReportResponse:
    """Return summary counts and paginated validation errors (50/page default)."""
    payload = error_report_service.get_paginated_report(
        db,
        report=report,
        page=page,
        page_size=page_size,
        column=column,
        error_type=error_type,
    )
    return PaginatedErrorReportResponse(**payload)


@router.get("/error-reports/{report_id}/download")
def download_error_report_csv(
    report: ValidationErrorReport = Depends(require_owned_error_report),
    db: Session = Depends(get_db),
    error_report_service: ErrorReportService = Depends(get_error_report_service),
) -> StreamingResponse:
    """Stream complete formula-safe CSV validation error report."""
    stream = error_report_service.stream_report_csv(db, report=report)
    filename = f"validation_error_report_{report.report_id}.csv"
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.delete(
    "/error-reports/{report_id}",
    response_model=ErrorReportDeleteResponse,
)
def delete_error_report(
    report: ValidationErrorReport = Depends(require_owned_error_report),
    db: Session = Depends(get_db),
    error_report_service: ErrorReportService = Depends(get_error_report_service),
) -> ErrorReportDeleteResponse:
    """Safely delete an owned validation error report and its stored blobs."""
    report_id = report.report_id
    outcome = error_report_service.delete_report(db, report=report)
    return ErrorReportDeleteResponse(
        report_id=report_id,
        status=outcome,
        message=(
            "Validation error report deleted successfully."
            if outcome == "deleted"
            else "Validation error report marked for removal; blob cleanup scheduled for retry."
        ),
    )


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset(
    dataset: DatasetSession = Depends(require_owned_dataset),
    db: Session = Depends(get_db),
    dataset_service: DatasetService = Depends(get_dataset_service),
) -> DatasetDetailResponse:
    """Return metadata, validation summary, warnings, and bounds for an owned dataset."""
    payload = dataset_service.get_dataset_detail(db, dataset=dataset)
    return DatasetDetailResponse(**payload)


@router.delete("/{dataset_id}", response_model=DatasetDeleteResponse)
def delete_dataset(
    dataset: DatasetSession = Depends(require_owned_dataset),
    db: Session = Depends(get_db),
    dataset_service: DatasetService = Depends(get_dataset_service),
) -> DatasetDeleteResponse:
    """Safely delete an owned dataset session and its stored blob artifacts."""
    dataset_id = dataset.dataset_id
    outcome = dataset_service.delete_dataset(db, dataset=dataset)
    return DatasetDeleteResponse(
        dataset_id=dataset_id,
        status=outcome,
        message=(
            "Dataset deleted successfully."
            if outcome == "deleted"
            else "Dataset marked for removal; blob cleanup scheduled for retry."
        ),
    )
