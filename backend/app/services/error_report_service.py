"""Owner-scoped validation error report storage, pagination, CSV export, and cleanup."""

from collections.abc import Iterator
import csv
from datetime import datetime, timedelta, timezone
import gzip
from io import StringIO, TextIOWrapper
import json
import math
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.rate_limiter import PostgresRateLimiter
from app.db.models import DatasetSession, User, ValidationErrorReport
from app.services.blob_store import DatasetBlobStore
from app.services.validation_service import DEFAULT_ERROR_PAGE_SIZE, ValidationOutcome

logger = get_logger("profitlens.error_reports")

CSV_EXPORT_COLUMNS = (
    "error_index",
    "csv_row_number",
    "excel_row_number",
    "column_name",
    "invalid_value",
    "error_code",
    "error_type",
    "description",
    "suggested_correction",
)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _backoff_seconds(retry_count: int) -> int:
    return int(min(3600, 30 * (2 ** min(max(retry_count, 0), 6))))


def _is_plain_finite_number(value: str) -> bool:
    try:
        num = float(value)
    except ValueError:
        return False
    return math.isfinite(num)


def neutralize_csv_cell(value: Any) -> str:
    """Neutralize CSV formula injection per SEC-03 while preserving numeric negatives."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES and not _is_plain_finite_number(text):
        return "'" + text
    return text


class ErrorReportService:
    """Persists, paginates, streams CSV downloads, and cleans up validation error reports."""

    def __init__(
        self,
        *,
        cfg: Settings,
        rate_limiter: PostgresRateLimiter,
        blob_store: DatasetBlobStore,
    ) -> None:
        self.cfg = cfg
        self.rate_limiter = rate_limiter
        self.blob_store = blob_store

    def _purge_expired_for_user(self, db: Session, *, user_id: uuid.UUID, now: datetime) -> None:
        expired = list(
            db.execute(
                select(ValidationErrorReport).where(
                    ValidationErrorReport.owner_user_id == user_id,
                    ValidationErrorReport.status == "active",
                    ValidationErrorReport.expires_at <= now,
                )
            ).scalars()
        )
        for row in expired:
            self.delete_report(db, report=row)

    def _enforce_report_quotas(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        additional_bytes: int,
    ) -> None:
        now = datetime.now(timezone.utc)
        db.execute(select(User.id).where(User.id == user_id).with_for_update()).one()
        self._purge_expired_for_user(db, user_id=user_id, now=now)

        report_count, report_bytes = db.execute(
            select(
                func.count(ValidationErrorReport.report_id),
                func.coalesce(func.sum(ValidationErrorReport.compressed_size_bytes), 0),
            ).where(
                ValidationErrorReport.owner_user_id == user_id,
                ValidationErrorReport.status == "active",
            )
        ).one()

        if int(report_count or 0) >= self.cfg.max_user_error_reports:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message=(
                    f"Validation error report limit reached ({self.cfg.max_user_error_reports} active reports). "
                    "Delete an older error report before uploading again."
                ),
            )

        dataset_bytes = db.execute(
            select(func.coalesce(func.sum(DatasetSession.compressed_size_bytes), 0)).where(
                DatasetSession.owner_user_id == user_id,
                DatasetSession.status.in_(("uploading", "active")),
            )
        ).scalar_one()

        max_user_bytes = self.cfg.max_user_storage_mb * 1024 * 1024
        if int(dataset_bytes or 0) + int(report_bytes or 0) + additional_bytes > max_user_bytes:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message=(
                    f"Storage quota exceeded ({self.cfg.max_user_storage_mb} MB limit). "
                    "Delete older datasets or error reports to free space."
                ),
            )

        global_ds = db.execute(
            select(func.coalesce(func.sum(DatasetSession.compressed_size_bytes), 0)).where(
                DatasetSession.status.in_(("uploading", "active"))
            )
        ).scalar_one()
        global_rep = db.execute(
            select(func.coalesce(func.sum(ValidationErrorReport.compressed_size_bytes), 0)).where(
                ValidationErrorReport.status == "active"
            )
        ).scalar_one()
        max_global_bytes = self.cfg.max_global_storage_mb * 1024 * 1024
        if int(global_ds or 0) + int(global_rep or 0) + additional_bytes > max_global_bytes:
            raise ConflictError(
                code="QUOTA_EXCEEDED",
                message="Global storage capacity limit reached. Please try again later.",
            )

    def persist_report(
        self,
        db: Session,
        *,
        user: User,
        source_type: str,
        display_name: str,
        dataset_id: uuid.UUID | None,
        outcome: ValidationOutcome,
    ) -> dict[str, Any]:
        """Store compressed errors.jsonl.gz + summary.json in BlobStore & DB."""
        if outcome.staged_errors_gz_path is None or not outcome.staged_errors_gz_path.is_file():
            raise ValueError("ValidationOutcome missing staged_errors_gz_path")

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=self.cfg.error_report_ttl_minutes)
        report_id = uuid.uuid4()
        blob_key = f"error_reports/{user.id}/{report_id}"

        total_pages = (
            math.ceil(outcome.total_errors / DEFAULT_ERROR_PAGE_SIZE)
            if outcome.total_errors > 0
            else 0
        )
        summary_payload = {
            "report_id": str(report_id),
            "dataset_id": str(dataset_id) if dataset_id is not None else None,
            "source_type": source_type,
            "display_name": display_name,
            "validation_status": outcome.validation_status,
            "validation_incomplete": outcome.validation_incomplete,
            "incomplete_reason": outcome.incomplete_reason,
            "total_errors": outcome.total_errors,
            "affected_rows": outcome.affected_rows,
            "errors_by_column": outcome.errors_by_column,
            "errors_by_type": outcome.errors_by_type,
            "page_size_default": DEFAULT_ERROR_PAGE_SIZE,
            "total_pages": total_pages,
            "created_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
        }
        summary_bytes = json.dumps(summary_payload, ensure_ascii=False).encode("utf-8")
        gz_bytes = outcome.staged_errors_gz_path.read_bytes()
        total_bytes = len(gz_bytes) + len(summary_bytes)

        self._enforce_report_quotas(
            db,
            user_id=user.id,
            additional_bytes=total_bytes,
        )

        try:
            self.blob_store.put_bytes(
                f"{blob_key}/errors.jsonl.gz",
                gz_bytes,
                content_type="application/gzip",
            )
            self.blob_store.put_bytes(
                f"{blob_key}/summary.json",
                summary_bytes,
                content_type="application/json",
            )

            row = ValidationErrorReport(
                report_id=report_id,
                owner_user_id=user.id,
                dataset_id=dataset_id,
                source_type=source_type,
                display_name=display_name,
                validation_status=outcome.validation_status,
                validation_incomplete=outcome.validation_incomplete,
                incomplete_reason=outcome.incomplete_reason,
                total_errors=outcome.total_errors,
                affected_rows=outcome.affected_rows,
                compressed_size_bytes=total_bytes,
                blob_key=blob_key,
                status="active",
                created_at=now,
                expires_at=expires_at,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        except Exception:
            try:
                self.blob_store.delete_prefix(blob_key)
            except Exception:  # noqa: BLE001
                pass
            db.rollback()
            raise

        summary_payload["compressed_size_bytes"] = total_bytes
        logger.info(
            "Validation error report persisted",
            extra={
                "event": "ERROR_REPORT_CREATED",
                "user_id": str(user.id),
                "report_id": str(report_id),
                "validation_status": outcome.validation_status,
                "total_errors": outcome.total_errors,
                "affected_rows": outcome.affected_rows,
                "validation_incomplete": outcome.validation_incomplete,
            },
        )
        return summary_payload

    def list_reports(self, db: Session, *, user_id: uuid.UUID) -> dict[str, Any]:
        """List active non-expired validation error reports owned by user_id."""
        now = datetime.now(timezone.utc)
        rows = list(
            db.execute(
                select(ValidationErrorReport)
                .where(
                    ValidationErrorReport.owner_user_id == user_id,
                    ValidationErrorReport.status == "active",
                    ValidationErrorReport.expires_at > now,
                )
                .order_by(ValidationErrorReport.created_at.desc())
            ).scalars()
        )
        used_bytes = sum(int(r.compressed_size_bytes) for r in rows)
        return {
            "reports": [
                {
                    "report_id": r.report_id,
                    "dataset_id": r.dataset_id,
                    "source_type": r.source_type,
                    "display_name": r.display_name,
                    "validation_status": r.validation_status,
                    "validation_incomplete": r.validation_incomplete,
                    "incomplete_reason": r.incomplete_reason,
                    "total_errors": r.total_errors,
                    "affected_rows": r.affected_rows,
                    "compressed_size_bytes": r.compressed_size_bytes,
                    "created_at": r.created_at,
                    "expires_at": r.expires_at,
                }
                for r in rows
            ],
            "quota": {
                "active_reports": len(rows),
                "max_reports": self.cfg.max_user_error_reports,
                "storage_used_bytes": used_bytes,
            },
        }

    def _load_summary_json(self, *, report: ValidationErrorReport) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        if report.expires_at <= now:
            raise NotFoundError(
                code="REPORT_NOT_FOUND",
                message="Validation error report has expired.",
            )
        try:
            raw = self.blob_store.get_bytes(f"{report.blob_key}/summary.json")
        except FileNotFoundError as exc:
            raise NotFoundError(
                code="REPORT_NOT_FOUND",
                message="Validation error report artifact is unavailable.",
            ) from exc
        return json.loads(raw.decode("utf-8"))

    def _iter_error_entries(self, *, report: ValidationErrorReport) -> Iterator[dict[str, Any]]:
        try:
            bin_stream = self.blob_store.open_binary_stream(f"{report.blob_key}/errors.jsonl.gz")
        except FileNotFoundError as exc:
            raise NotFoundError(
                code="REPORT_NOT_FOUND",
                message="Validation error report artifact is unavailable.",
            ) from exc

        with bin_stream:
            with gzip.GzipFile(fileobj=bin_stream, mode="rb") as gz_stream:
                with TextIOWrapper(gz_stream, encoding="utf-8") as text_stream:
                    for line in text_stream:
                        stripped = line.strip()
                        if stripped:
                            yield json.loads(stripped)

    def get_paginated_report(
        self,
        db: Session,
        *,
        report: ValidationErrorReport,
        page: int = 1,
        page_size: int = DEFAULT_ERROR_PAGE_SIZE,
        column: str | None = None,
        error_type: str | None = None,
    ) -> dict[str, Any]:
        """Stream-paginate validation errors deterministically without loading all items in RAM."""
        self.rate_limiter.consume(
            db,
            bucket_key=f"report:read:{report.owner_user_id}",
            limit=60,
            window_seconds=60,
            message="Too many validation report requests. Please wait a moment.",
        )

        summary = self._load_summary_json(report=report)
        offset = (page - 1) * page_size
        limit_end = offset + page_size

        items: list[dict[str, Any]] = []
        matched_total = 0

        for entry in self._iter_error_entries(report=report):
            if column and entry.get("column_name") != column:
                continue
            if error_type and entry.get("error_type") != error_type:
                continue
            if offset <= matched_total < limit_end:
                items.append(entry)
            matched_total += 1

        total_pages = math.ceil(matched_total / page_size) if matched_total > 0 else 0
        return {
            **summary,
            "compressed_size_bytes": report.compressed_size_bytes,
            "page": page,
            "page_size": page_size,
            "filtered_total_errors": matched_total,
            "total_pages": total_pages,
            "items": items,
        }

    def stream_report_csv(
        self,
        db: Session,
        *,
        report: ValidationErrorReport,
    ) -> Iterator[bytes]:
        """Stream complete formula-safe RFC 4180 CSV error report in O(1) memory."""
        self.rate_limiter.consume(
            db,
            bucket_key=f"report:download:{report.owner_user_id}",
            limit=30,
            window_seconds=60,
            message="Too many report downloads. Please wait a moment.",
        )
        # Verify artifact exists before returning StreamingResponse
        self._load_summary_json(report=report)

        def generate() -> Iterator[bytes]:
            buf = StringIO()
            writer = csv.writer(buf, lineterminator="\r\n")
            writer.writerow(CSV_EXPORT_COLUMNS)
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)

            batch_count = 0
            for entry in self._iter_error_entries(report=report):
                writer.writerow(
                    [
                        entry.get("error_index", ""),
                        entry.get("csv_row_number", ""),
                        "" if entry.get("excel_row_number") is None else entry.get("excel_row_number"),
                        neutralize_csv_cell(entry.get("column_name", "")),
                        neutralize_csv_cell(entry.get("invalid_value", "")),
                        neutralize_csv_cell(entry.get("error_code", "")),
                        neutralize_csv_cell(entry.get("error_type", "")),
                        neutralize_csv_cell(entry.get("description", "")),
                        neutralize_csv_cell(entry.get("suggested_correction", "")),
                    ]
                )
                batch_count += 1
                if batch_count >= 250:
                    yield buf.getvalue().encode("utf-8")
                    buf.seek(0)
                    buf.truncate(0)
                    batch_count = 0

            if batch_count > 0:
                yield buf.getvalue().encode("utf-8")

        return generate()

    def delete_report(self, db: Session, *, report: ValidationErrorReport) -> str:
        """Mark pending_delete, remove blobs, and delete DB row (or schedule retry)."""
        report_id_str = str(report.report_id)
        user_id_str = str(report.owner_user_id)
        blob_key = report.blob_key

        report.status = "pending_delete"
        db.commit()

        try:
            self.blob_store.delete_prefix(blob_key)
            db.delete(report)
            db.commit()
            logger.info(
                "Validation error report deleted",
                extra={
                    "event": "ERROR_REPORT_DELETED",
                    "user_id": user_id_str,
                    "report_id": report_id_str,
                },
            )
            return "deleted"
        except Exception as exc:  # noqa: BLE001
            now = datetime.now(timezone.utc)
            report.status = "delete_failed"
            report.retry_count = int(report.retry_count or 0) + 1
            report.next_retry_at = now + timedelta(
                seconds=_backoff_seconds(report.retry_count)
            )
            db.commit()
            logger.warning(
                "Error report blob deletion deferred for retry",
                extra={
                    "event": "ERROR_REPORT_DELETE_DEFERRED",
                    "user_id": user_id_str,
                    "report_id": report_id_str,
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
        """Clean up expired and failed validation error reports cleanly."""
        now = datetime.now(timezone.utc)
        stats = {
            "expired_reports_cleaned": 0,
            "failed_report_deletes_resolved": 0,
            "ephemeral_report_orphans_purged": 0,
        }

        expired = list(
            db.execute(
                select(ValidationErrorReport).where(
                    ValidationErrorReport.status == "active",
                    ValidationErrorReport.expires_at <= now,
                )
            ).scalars()
        )
        for row in expired:
            if self.delete_report(db, report=row) == "deleted":
                stats["expired_reports_cleaned"] += 1

        retries = list(
            db.execute(
                select(ValidationErrorReport).where(
                    ValidationErrorReport.status.in_(("pending_delete", "delete_failed")),
                    (ValidationErrorReport.next_retry_at.is_(None))
                    | (ValidationErrorReport.next_retry_at <= now),
                )
            ).scalars()
        )
        for row in retries:
            try:
                self.blob_store.delete_prefix(row.blob_key)
                db.delete(row)
                db.commit()
                stats["failed_report_deletes_resolved"] += 1
            except Exception:  # noqa: BLE001
                db.rollback()
                row.status = "delete_failed"
                row.retry_count += 1
                row.next_retry_at = now + timedelta(seconds=_backoff_seconds(row.retry_count))
                db.commit()

        if reconcile_ephemeral and self.cfg.storage_backend == "ephemeral":
            active = list(
                db.execute(
                    select(ValidationErrorReport).where(
                        ValidationErrorReport.status == "active"
                    )
                ).scalars()
            )
            for row in active:
                if not self.blob_store.exists(f"{row.blob_key}/summary.json"):
                    db.delete(row)
                    stats["ephemeral_report_orphans_purged"] += 1
            if stats["ephemeral_report_orphans_purged"]:
                db.commit()

        return stats
