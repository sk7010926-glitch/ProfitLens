"""Dataset session, quota locking, two-phase persistence, and outbox cleanup service."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.concurrency import ConcurrencyGuards
from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.core.rate_limiter import PostgresRateLimiter
from app.db.models import DatasetSession, PendingBlobDeletion, User, ValidationErrorReport
from app.services.blob_store import DatasetBlobStore
from app.services.cleaning_service import (
    CleaningOutcome,
    clean_and_stage_csv,
    compute_data_health_score,
)
from app.services.error_report_service import ErrorReportService
from app.services.excel_ingestor import detect_excel_format, stream_excel_to_canonical_csv
from app.services.mapping_service import (
    inspect_file_columns_and_sample,
    parse_and_validate_column_mapping,
    rewrite_csv_with_mapping,
)
from app.services.session_store import SessionStore
from app.services.validation_service import ValidationOutcome, validate_and_stage_csv

logger = get_logger("profitlens.datasets")
_STALLED_UPLOAD_TTL = timedelta(minutes=15)
_TOUCH_THROTTLE = timedelta(seconds=60)


def _backoff_seconds(retry_count: int) -> int:
    return int(min(3600, 30 * (2 ** min(max(retry_count, 0), 6))))


def sanitize_display_name(raw_name: str, *, fallback: str = "uploaded.csv") -> str:
    """Strip path segments from client-supplied filenames before display storage."""
    base = Path(raw_name or fallback).name.strip()
    if not base:
        base = fallback
    return base[:255]


def _compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65_536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().upper()


def build_dataset_lineage(
    *,
    dataset_id: str,
    source_type: str,
    display_name: str,
    source_sha256: str | None,
    encoding_used: str,
    validation_status: str,
    row_count: int,
    warnings: list[dict[str, Any]],
    cleaning_summary: dict[str, Any],
    created_at: str,
    file_format: str = "csv",
    sheet_name: str | None = None,
    column_mapping_applied: bool = False,
) -> list[dict[str, Any]]:
    """Build PII-free 4-stage processing lineage: Original -> Validation -> Cleaning -> Analytics."""
    cs = cleaning_summary or {}
    ba = cs.get("before_after") or {}
    return [
        {
            "stage": "original_dataset",
            "label": "Original Dataset",
            "timestamp": created_at,
            "details": {
                "source_type": source_type,
                "display_name": display_name,
                "file_format": file_format,
                "sheet_name": sheet_name,
                "column_mapping_applied": column_mapping_applied,
                "source_sha256": source_sha256,
                "encoding_detected": encoding_used,
                "row_count": row_count,
                "source_modified": False,
            },
        },
        {
            "stage": "validation",
            "label": "Schema & Business Validation",
            "timestamp": created_at,
            "details": {
                "validation_status": validation_status,
                "required_columns": 21,
                "warning_count": len(warnings or []),
                "rows_validated": row_count,
            },
        },
        {
            "stage": "cleaning",
            "label": "Non-Destructive Cleaning & Flagging",
            "timestamp": created_at,
            "details": {
                "rows_before": int(ba.get("rows_before", row_count)),
                "rows_after": int(ba.get("rows_after", row_count)),
                "rows_deleted": int(ba.get("rows_deleted", 0)),
                "whitespace_cells_normalized": int(cs.get("whitespace_cells_normalized", 0)),
                "non_breaking_spaces_replaced": int(cs.get("non_breaking_spaces_replaced", 0)),
                "postal_codes_padded": int(cs.get("postal_codes_padded", 0)),
                "exact_duplicates_flagged": int(cs.get("exact_business_duplicate_rows_flagged", 0)),
            },
        },
        {
            "stage": "analytics",
            "label": "Analytics & Export Ready",
            "timestamp": created_at,
            "details": {
                "dataset_id": dataset_id,
                "artifact": "cleaned.csv.gz",
                "active_rows": int(ba.get("rows_after", row_count)),
            },
        },
    ]


class DatasetService:
    """Manages verified dataset loading, quotas, safe deletion, and cleanup sweeps."""

    def __init__(
        self,
        *,
        cfg: Settings,
        concurrency: ConcurrencyGuards,
        rate_limiter: PostgresRateLimiter,
        blob_store: DatasetBlobStore,
        error_report_service: ErrorReportService | None = None,
        session_store: SessionStore | None = None,
    ) -> None:
        self.cfg = cfg
        self.concurrency = concurrency
        self.rate_limiter = rate_limiter
        self.blob_store = blob_store
        self.error_report_service = error_report_service or ErrorReportService(
            cfg=cfg, rate_limiter=rate_limiter, blob_store=blob_store
        )
        self.session_store = session_store or SessionStore(
            cfg=cfg, blob_store=blob_store
        )
        self.staging_dir = cfg.local_storage_dir / "_staging"

    def _check_user_and_global_quotas(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        additional_bytes: int = 0,
        ignore_dataset_id: uuid.UUID | None = None,
    ) -> None:
        """Lock user row and verify dataset-count, user-byte, and global-byte quotas."""
        db.execute(select(User.id).where(User.id == user_id).with_for_update()).one()

        user_filter = [
            DatasetSession.owner_user_id == user_id,
            DatasetSession.status.in_(("uploading", "active")),
        ]
        if ignore_dataset_id is not None:
            user_filter.append(DatasetSession.dataset_id != ignore_dataset_id)

        user_count, user_bytes = db.execute(
            select(
                func.count(DatasetSession.dataset_id),
                func.coalesce(func.sum(DatasetSession.compressed_size_bytes), 0),
            ).where(*user_filter)
        ).one()

        if ignore_dataset_id is None and int(user_count or 0) >= self.cfg.max_user_datasets:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message=(
                    f"Dataset limit reached ({self.cfg.max_user_datasets} datasets). "
                    "Delete an existing dataset before loading another."
                ),
            )

        report_bytes = db.execute(
            select(func.coalesce(func.sum(ValidationErrorReport.compressed_size_bytes), 0)).where(
                ValidationErrorReport.owner_user_id == user_id,
                ValidationErrorReport.status == "active",
            )
        ).scalar_one()

        max_user_bytes = self.cfg.max_user_storage_mb * 1024 * 1024
        if int(user_bytes or 0) + int(report_bytes or 0) + additional_bytes > max_user_bytes:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message=(
                    f"Storage quota exceeded ({self.cfg.max_user_storage_mb} MB limit). "
                    "Delete an existing dataset or error report to free space."
                ),
            )

        global_bytes = db.execute(
            select(func.coalesce(func.sum(DatasetSession.compressed_size_bytes), 0)).where(
                DatasetSession.status.in_(("uploading", "active"))
            )
        ).scalar_one()
        global_report_bytes = db.execute(
            select(func.coalesce(func.sum(ValidationErrorReport.compressed_size_bytes), 0)).where(
                ValidationErrorReport.status == "active"
            )
        ).scalar_one()
        max_global_bytes = self.cfg.max_global_storage_mb * 1024 * 1024
        if int(global_bytes or 0) + int(global_report_bytes or 0) + additional_bytes > max_global_bytes:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message="Global storage capacity limit reached. Please try again later.",
            )

    def _reserve_uploading_slot(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        source_type: str,
        display_name: str,
    ) -> DatasetSession:
        now = datetime.now(timezone.utc)
        dataset_id = uuid.uuid4()
        blob_key = f"datasets/{user_id}/{dataset_id}"

        self._check_user_and_global_quotas(db, user_id=user_id)

        row = DatasetSession(
            dataset_id=dataset_id,
            owner_user_id=user_id,
            source_type=source_type,
            display_name=display_name,
            encoding_used="utf-8",
            row_count=1,
            compressed_size_bytes=0,
            blob_key=blob_key,
            status="uploading",
            expires_at=now + timedelta(minutes=self.cfg.tmp_ttl_minutes),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    def _rollback_failed_upload(
        self,
        db: Session,
        *,
        dataset_id: uuid.UUID,
        blob_key: str,
    ) -> None:
        try:
            self.blob_store.delete_prefix(blob_key)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Partial blob cleanup failed during rollback",
                extra={
                    "event": "UPLOAD_ROLLBACK_BLOB_FAIL",
                    "dataset_id": str(dataset_id),
                    "error_type": exc.__class__.__name__,
                },
            )
        try:
            db.rollback()
            row = db.get(DatasetSession, dataset_id)
            if row is not None and row.status == "uploading":
                db.delete(row)
                db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                "Failed to purge uploading DB reservation during rollback",
                extra={
                    "event": "UPLOAD_ROLLBACK_DB_FAIL",
                    "dataset_id": str(dataset_id),
                    "error_type": exc.__class__.__name__,
                },
            )

    def ingest_from_path(
        self,
        db: Session,
        *,
        user: User,
        source_path: Path,
        source_type: str,
        original_filename: str,
        enforce_upload_rate_limit: bool,
        sheet_name: str | None = None,
        column_mapping: str | None = None,
        mapping_confirmed: bool = True,
    ) -> dict[str, Any]:
        """Validate CSV or .xlsx (with optional confirmed mapping), persist blobs, and promote active row."""
        if enforce_upload_rate_limit:
            self.rate_limiter.consume(
                db,
                bucket_key=f"upload:hr:{user.id}",
                limit=10,
                window_seconds=3600,
                message="Upload rate limit exceeded (10 uploads/hour). Please wait.",
            )

        display_name = sanitize_display_name(
            original_filename,
            fallback="Sample - Superstore.csv" if source_type == "builtin" else "upload.csv",
        )
        excel_fmt = detect_excel_format(display_name) or detect_excel_format(source_path.name)
        is_excel = excel_fmt is not None
        file_format = excel_fmt or "csv"

        with self.concurrency.acquire("ingestion"):
            reservation = self._reserve_uploading_slot(
                db,
                user_id=user.id,
                source_type=source_type,
                display_name=display_name,
            )
            staged_gz_path: Path | None = None
            staged_cleaned_gz_path: Path | None = None
            staged_errors_gz_path: Path | None = None
            staged_converted_csv: Path | None = None
            selected_sheet: str | None = None
            mapping_applied = False
            try:
                source_sha256 = _compute_file_sha256(source_path)
                validation_input_path = source_path

                if is_excel:
                    assert excel_fmt is not None
                    probe = inspect_file_columns_and_sample(
                        source_path,
                        original_filename=display_name,
                        sheet_name=sheet_name,
                        cfg=self.cfg,
                    )
                    if column_mapping and not mapping_confirmed:
                        raise ValidationAppError(
                            code="MAPPING_CONFIRMATION_REQUIRED",
                            message="Ambiguous or Excel headers require explicit user confirmation before upload.",
                        )
                    if column_mapping:
                        confirmed_map = parse_and_validate_column_mapping(
                            column_mapping,
                            source_columns=probe["source_columns"],
                        )
                        mapping_applied = True
                    elif probe["requires_confirmation"]:
                        raise ValidationAppError(
                            code="MAPPING_CONFIRMATION_REQUIRED",
                            message=(
                                "Excel upload requires worksheet/column mapping confirmation before ingestion."
                            ),
                        )
                    else:
                        confirmed_map = {
                            k: v for k, v in probe["suggested_mapping"].items() if v is not None
                        }

                    staged_converted_csv = self.staging_dir / f"{uuid.uuid4().hex}_{excel_fmt}_norm.csv"
                    conv = stream_excel_to_canonical_csv(
                        source_path,
                        file_format=excel_fmt,
                        output_csv_path=staged_converted_csv,
                        sheet_name=probe["selected_sheet"],
                        column_mapping=confirmed_map,
                        cfg=self.cfg,
                    )
                    selected_sheet = conv["selected_sheet"]
                    validation_input_path = staged_converted_csv
                elif column_mapping is not None:
                    if not mapping_confirmed:
                        raise ValidationAppError(
                            code="MAPPING_CONFIRMATION_REQUIRED",
                            message="Column mapping requires explicit user confirmation before upload.",
                        )
                    probe = inspect_file_columns_and_sample(
                        source_path,
                        original_filename=display_name,
                        sheet_name=None,
                        cfg=self.cfg,
                    )
                    confirmed_map = parse_and_validate_column_mapping(
                        column_mapping,
                        source_columns=probe["source_columns"],
                    )
                    staged_converted_csv = self.staging_dir / f"{uuid.uuid4().hex}_mapped.csv"
                    rewrite_csv_with_mapping(
                        source_path,
                        output_csv_path=staged_converted_csv,
                        column_mapping=confirmed_map,
                        max_rows=self.cfg.max_rows,
                    )
                    mapping_applied = True
                    validation_input_path = staged_converted_csv

                outcome: ValidationOutcome = validate_and_stage_csv(
                    source_path=validation_input_path,
                    original_filename=display_name,
                    staging_dir=self.staging_dir,
                    cfg=self.cfg,
                )
                staged_gz_path = outcome.staged_gz_path
                staged_errors_gz_path = outcome.staged_errors_gz_path

                if outcome.validation_status == "FAIL":
                    self._rollback_failed_upload(
                        db,
                        dataset_id=reservation.dataset_id,
                        blob_key=reservation.blob_key,
                    )
                    report_summary = self.error_report_service.persist_report(
                        db,
                        user=user,
                        source_type=source_type,
                        display_name=display_name,
                        dataset_id=None,
                        outcome=outcome,
                    )
                    missing_cols = [
                        e["column_name"]
                        for e in outcome.first_page_errors
                        if e.get("error_code") == "MISSING_REQUIRED_COLUMN"
                    ]
                    if missing_cols:
                        err_msg = f"Upload rejected: missing required columns [{', '.join(missing_cols)}]."
                    else:
                        err_msg = (
                            f"CSV upload rejected with {outcome.total_errors} validation error(s) "
                            f"across {outcome.affected_rows} row(s)."
                        )
                    raise ValidationAppError(
                        code="VALIDATION_FAILED",
                        message=err_msg,
                        details=outcome.first_page_errors,
                        extra_payload={"error_report": report_summary},
                    )

                assert staged_gz_path is not None
                cleaning_outcome: CleaningOutcome = clean_and_stage_csv(
                    staged_source_gz_path=staged_gz_path,
                    staging_dir=self.staging_dir,
                    cfg=self.cfg,
                )
                staged_cleaned_gz_path = cleaning_outcome.staged_cleaned_gz_path

                now = datetime.now(timezone.utc)
                expires_at = now + timedelta(minutes=self.cfg.tmp_ttl_minutes)
                created_iso = reservation.created_at.isoformat()
                data_health = compute_data_health_score(
                    outcome.validation_summary,
                    cleaning_outcome.cleaning_summary,
                    row_count=outcome.row_count,
                    encoding_used=outcome.encoding_used,
                )
                lineage = build_dataset_lineage(
                    dataset_id=str(reservation.dataset_id),
                    source_type=source_type,
                    display_name=display_name,
                    source_sha256=source_sha256,
                    encoding_used=outcome.encoding_used,
                    validation_status=outcome.validation_status,
                    row_count=outcome.row_count,
                    warnings=outcome.warnings,
                    cleaning_summary=cleaning_outcome.cleaning_summary,
                    created_at=created_iso,
                    file_format=file_format,
                    sheet_name=selected_sheet,
                    column_mapping_applied=mapping_applied,
                )
                metadata_payload: dict[str, Any] = {
                    "dataset_id": str(reservation.dataset_id),
                    "source_type": source_type,
                    "display_name": display_name,
                    "source_sha256": source_sha256,
                    "validation_status": outcome.validation_status,
                    "encoding_used": outcome.encoding_used,
                    "parse_time_ms": outcome.parse_time_ms,
                    "peak_rss_mb": outcome.peak_rss_mb,
                    "row_count": outcome.row_count,
                    "validation_summary": outcome.validation_summary,
                    "cleaning_summary": cleaning_outcome.cleaning_summary,
                    "data_health": data_health,
                    "lineage": lineage,
                    "warnings": outcome.warnings,
                    "filter_bounds": outcome.filter_bounds,
                    "created_at": created_iso,
                    "expires_at": expires_at.isoformat(),
                }
                meta_bytes = json.dumps(metadata_payload, ensure_ascii=False).encode("utf-8")
                gz_bytes = staged_gz_path.read_bytes()
                cleaned_gz_bytes = staged_cleaned_gz_path.read_bytes()
                total_blob_bytes = len(gz_bytes) + len(cleaned_gz_bytes) + len(meta_bytes)

                # Verify storage quota before writing and promoting active state
                self._check_user_and_global_quotas(
                    db,
                    user_id=user.id,
                    additional_bytes=total_blob_bytes + outcome.error_report_compressed_bytes,
                    ignore_dataset_id=reservation.dataset_id,
                )

                report_summary = self.error_report_service.persist_report(
                    db,
                    user=user,
                    source_type=source_type,
                    display_name=display_name,
                    dataset_id=reservation.dataset_id,
                    outcome=outcome,
                )
                try:
                    metadata_payload["error_report_id"] = report_summary["report_id"]
                    metadata_payload["compressed_size_bytes"] = total_blob_bytes
                    meta_bytes = json.dumps(metadata_payload, ensure_ascii=False).encode("utf-8")

                    self.blob_store.put_bytes(
                        f"{reservation.blob_key}/source.csv.gz",
                        gz_bytes,
                        content_type="application/gzip",
                    )
                    self.blob_store.put_bytes(
                        f"{reservation.blob_key}/cleaned.csv.gz",
                        cleaned_gz_bytes,
                        content_type="application/gzip",
                    )
                    self.blob_store.put_bytes(
                        f"{reservation.blob_key}/metadata.json",
                        meta_bytes,
                        content_type="application/json",
                    )

                    reservation.encoding_used = outcome.encoding_used
                    reservation.row_count = outcome.row_count
                    reservation.compressed_size_bytes = total_blob_bytes
                    reservation.status = "active"
                    reservation.last_accessed_at = now
                    reservation.expires_at = expires_at
                    db.commit()
                    db.refresh(reservation)
                except Exception:
                    report_row = db.get(ValidationErrorReport, uuid.UUID(report_summary["report_id"]))
                    if report_row is not None:
                        self.error_report_service.delete_report(db, report=report_row)
                    raise

                logger.info(
                    "Dataset validated and activated",
                    extra={
                        "event": "DATASET_ACTIVATED",
                        "user_id": str(user.id),
                        "dataset_id": str(reservation.dataset_id),
                        "source_type": source_type,
                        "row_count": outcome.row_count,
                        "validation_status": outcome.validation_status,
                    },
                )
                return metadata_payload
            except Exception:
                self._rollback_failed_upload(
                    db,
                    dataset_id=reservation.dataset_id,
                    blob_key=reservation.blob_key,
                )
                raise
            finally:
                if staged_converted_csv is not None:
                    staged_converted_csv.unlink(missing_ok=True)
                if staged_gz_path is not None:
                    staged_gz_path.unlink(missing_ok=True)
                if staged_cleaned_gz_path is not None:
                    staged_cleaned_gz_path.unlink(missing_ok=True)
                if staged_errors_gz_path is not None:
                    staged_errors_gz_path.unlink(missing_ok=True)

    def list_datasets(self, db: Session, *, user_id: uuid.UUID) -> dict[str, Any]:
        """List active datasets and storage quota usage owned by user_id."""
        now = datetime.now(timezone.utc)
        rows = list(
            db.execute(
                select(DatasetSession)
                .where(
                    DatasetSession.owner_user_id == user_id,
                    DatasetSession.status == "active",
                    DatasetSession.expires_at > now,
                )
                .order_by(DatasetSession.last_accessed_at.desc())
            ).scalars()
        )
        used_bytes = sum(int(r.compressed_size_bytes) for r in rows)
        return {
            "datasets": [
                {
                    "dataset_id": r.dataset_id,
                    "source_type": r.source_type,
                    "display_name": r.display_name,
                    "encoding_used": r.encoding_used,
                    "row_count": r.row_count,
                    "compressed_size_bytes": r.compressed_size_bytes,
                    "created_at": r.created_at,
                    "last_accessed_at": r.last_accessed_at,
                    "expires_at": r.expires_at,
                }
                for r in rows
            ],
            "quota": {
                "active_datasets": len(rows),
                "max_datasets": self.cfg.max_user_datasets,
                "storage_used_bytes": used_bytes,
                "max_storage_bytes": self.cfg.max_user_storage_mb * 1024 * 1024,
            },
        }

    def get_dataset_detail(self, db: Session, *, dataset: DatasetSession) -> dict[str, Any]:
        """Load stored validation summary & metadata for an owned active dataset."""
        now = datetime.now(timezone.utc)
        if dataset.expires_at <= now:
            raise NotFoundError(
                code="SESSION_NOT_FOUND",
                message="Dataset session has expired. Please reload or upload again.",
            )

        meta_key = f"{dataset.blob_key}/metadata.json"
        try:
            raw_meta = self.blob_store.get_bytes(meta_key)
        except FileNotFoundError as exc:
            raise NotFoundError(
                code="SESSION_NOT_FOUND",
                message="Dataset storage artifact is unavailable. Please reload or upload again.",
            ) from exc

        payload = json.loads(raw_meta.decode("utf-8"))
        payload["compressed_size_bytes"] = dataset.compressed_size_bytes
        if payload.get("data_health") is None and payload.get("validation_summary"):
            payload["data_health"] = compute_data_health_score(
                payload["validation_summary"],
                payload.get("cleaning_summary"),
                row_count=int(payload.get("row_count", dataset.row_count)),
                encoding_used=str(payload.get("encoding_used", dataset.encoding_used)),
            )
        if not payload.get("lineage"):
            payload["lineage"] = build_dataset_lineage(
                dataset_id=str(dataset.dataset_id),
                source_type=str(payload.get("source_type", dataset.source_type)),
                display_name=str(payload.get("display_name", dataset.display_name)),
                source_sha256=payload.get("source_sha256"),
                encoding_used=str(payload.get("encoding_used", dataset.encoding_used)),
                validation_status=str(payload.get("validation_status", "WARN")),
                row_count=int(payload.get("row_count", dataset.row_count)),
                warnings=payload.get("warnings") or [],
                cleaning_summary=payload.get("cleaning_summary") or {},
                created_at=str(payload.get("created_at", dataset.created_at.isoformat())),
            )

        if now - dataset.last_accessed_at >= _TOUCH_THROTTLE:
            dataset.last_accessed_at = now
            db.commit()

        return payload

    def delete_dataset(self, db: Session, *, dataset: DatasetSession) -> str:
        """Mark pending_delete, remove blobs, and delete DB row (or schedule retry)."""
        dataset_id_str = str(dataset.dataset_id)
        user_id_str = str(dataset.owner_user_id)
        blob_key = dataset.blob_key

        dataset.status = "pending_delete"
        db.commit()
        self.session_store.mark_for_delete(dataset.dataset_id)

        linked_reports = list(
            db.execute(
                select(ValidationErrorReport).where(
                    ValidationErrorReport.dataset_id == dataset.dataset_id,
                    ValidationErrorReport.status == "active",
                )
            ).scalars()
        )
        for rep in linked_reports:
            self.error_report_service.delete_report(db, report=rep)

        try:
            self.blob_store.delete_prefix(blob_key)
            db.delete(dataset)
            db.commit()
            logger.info(
                "Dataset deleted",
                extra={
                    "event": "DATASET_DELETED",
                    "user_id": user_id_str,
                    "dataset_id": dataset_id_str,
                },
            )
            return "deleted"
        except Exception as exc:  # noqa: BLE001
            now = datetime.now(timezone.utc)
            dataset.status = "delete_failed"
            dataset.retry_count = int(dataset.retry_count or 0) + 1
            dataset.next_retry_at = now + timedelta(
                seconds=_backoff_seconds(dataset.retry_count)
            )
            db.commit()
            logger.warning(
                "Dataset blob deletion deferred for retry",
                extra={
                    "event": "DATASET_DELETE_DEFERRED",
                    "user_id": user_id_str,
                    "dataset_id": dataset_id_str,
                    "error_type": exc.__class__.__name__,
                },
            )
            return "pending_retry"

    def run_cleanup_sweep(
        self,
        db: Session,
        *,
        reconcile_ephemeral: bool = False,
    ) -> dict[str, int]:
        """Purge stalled uploads, expired datasets, failed deletes, and outbox rows."""
        now = datetime.now(timezone.utc)
        stats = {
            "stalled_uploads_purged": 0,
            "expired_datasets_cleaned": 0,
            "failed_deletes_resolved": 0,
            "outbox_blobs_resolved": 0,
            "ephemeral_orphans_purged": 0,
            "staging_files_purged": 0,
        }

        # 1. Stalled 'uploading' rows older than 15 minutes
        stalled_cutoff = now - _STALLED_UPLOAD_TTL
        stalled = list(
            db.execute(
                select(DatasetSession).where(
                    DatasetSession.status == "uploading",
                    DatasetSession.created_at <= stalled_cutoff,
                )
            ).scalars()
        )
        for row in stalled:
            try:
                self.blob_store.delete_prefix(row.blob_key)
                db.delete(row)
                db.commit()
                stats["stalled_uploads_purged"] += 1
            except Exception:  # noqa: BLE001
                db.rollback()
                row.status = "delete_failed"
                row.retry_count += 1
                row.next_retry_at = now + timedelta(seconds=_backoff_seconds(row.retry_count))
                db.commit()

        # 2. Expired 'active' dataset sessions
        expired = list(
            db.execute(
                select(DatasetSession).where(
                    DatasetSession.status == "active",
                    DatasetSession.expires_at <= now,
                )
            ).scalars()
        )
        for row in expired:
            outcome = self.delete_dataset(db, dataset=row)
            if outcome == "deleted":
                stats["expired_datasets_cleaned"] += 1

        # 3. Retry 'pending_delete' & 'delete_failed' dataset sessions
        retry_rows = list(
            db.execute(
                select(DatasetSession).where(
                    DatasetSession.status.in_(("pending_delete", "delete_failed")),
                    (DatasetSession.next_retry_at.is_(None))
                    | (DatasetSession.next_retry_at <= now),
                )
            ).scalars()
        )
        for row in retry_rows:
            try:
                self.blob_store.delete_prefix(row.blob_key)
                db.delete(row)
                db.commit()
                stats["failed_deletes_resolved"] += 1
            except Exception:  # noqa: BLE001
                db.rollback()
                row.status = "delete_failed"
                row.retry_count += 1
                row.next_retry_at = now + timedelta(seconds=_backoff_seconds(row.retry_count))
                db.commit()

        # 4. Retry PendingBlobDeletion outbox rows
        outbox_rows = list(
            db.execute(
                select(PendingBlobDeletion).where(
                    PendingBlobDeletion.next_retry_at <= now
                )
            ).scalars()
        )
        for item in outbox_rows:
            try:
                self.blob_store.delete_prefix(item.blob_key)
                db.delete(item)
                db.commit()
                stats["outbox_blobs_resolved"] += 1
            except Exception:  # noqa: BLE001
                db.rollback()
                item.retry_count += 1
                item.next_retry_at = now + timedelta(seconds=_backoff_seconds(item.retry_count))
                db.commit()

        # 5. Ephemeral storage startup reconciliation (remove DB rows missing local blob)
        if reconcile_ephemeral and self.cfg.storage_backend == "ephemeral":
            active_rows = list(
                db.execute(
                    select(DatasetSession).where(DatasetSession.status == "active")
                ).scalars()
            )
            for row in active_rows:
                if not self.blob_store.exists(f"{row.blob_key}/metadata.json"):
                    db.delete(row)
                    stats["ephemeral_orphans_purged"] += 1
            if stats["ephemeral_orphans_purged"]:
                db.commit()

        # 6. Stale staging temp files (> 15m old)
        if self.staging_dir.is_dir():
            cutoff_epoch = stalled_cutoff.timestamp()
            for entry in self.staging_dir.iterdir():
                try:
                    if entry.is_file() and entry.stat().st_mtime <= cutoff_epoch:
                        entry.unlink(missing_ok=True)
                        stats["staging_files_purged"] += 1
                except OSError:
                    pass

        report_stats = self.error_report_service.run_cleanup_sweep(
            db, reconcile_ephemeral=reconcile_ephemeral
        )
        stats.update(report_stats)

        return stats
