"""Streaming CSV encoding, schema, business-rule, and unlimited error reporting (Phase 5)."""

from bisect import bisect_right
import codecs
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
import gzip
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any
import uuid

import numpy as np
import pandas as pd
import psutil

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    ValidationAppError,
)
from app.core.logging import redact_text

REQUIRED_COLUMNS: tuple[str, ...] = (
    "Row ID",
    "Order ID",
    "Order Date",
    "Ship Date",
    "Ship Mode",
    "Customer ID",
    "Customer Name",
    "Segment",
    "Country",
    "City",
    "State",
    "Postal Code",
    "Region",
    "Product ID",
    "Category",
    "Sub-Category",
    "Product Name",
    "Sales",
    "Quantity",
    "Discount",
    "Profit",
)

SUPPORTED_DATE_FORMATS: tuple[str, ...] = ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y")
NULL_PLACEHOLDERS = frozenset({"", "na", "n/a", "null", "none", "nan"})
CRITICAL_NON_EMPTY_TEXT_COLS = ("Order ID", "Product ID", "Category")
NON_CRITICAL_TEXT_COLS = (
    "Ship Mode",
    "Customer ID",
    "Customer Name",
    "Segment",
    "Country",
    "City",
    "State",
    "Postal Code",
    "Region",
    "Sub-Category",
    "Product Name",
)
PII_SENSITIVE_COLUMNS = frozenset(
    {"Customer Name", "Customer ID", "City", "Postal Code"}
)
MAX_FIELD_SIZE_BYTES = 1 * 1024 * 1024  # 1 MB per CSV cell
DEFAULT_ERROR_PAGE_SIZE = 50
_MAX_INVALID_VALUE_LEN = 120
_DECODE_CHUNK_BYTES = 64 * 1024


@dataclass
class ValidationOutcome:
    """Validated dataset summary, warnings, bounds, and staged artifacts."""

    encoding_used: str
    validation_status: str  # PASS | WARN | FAIL
    row_count: int
    parse_time_ms: int
    peak_rss_mb: float
    staged_gz_path: Path | None
    compressed_size_bytes: int
    validation_summary: dict[str, Any]
    warnings: list[dict[str, str]]
    filter_bounds: dict[str, Any]
    staged_errors_gz_path: Path | None = None
    error_report_compressed_bytes: int = 0
    total_errors: int = 0
    affected_rows: int = 0
    validation_incomplete: bool = False
    incomplete_reason: str | None = None
    errors_by_column: dict[str, int] = field(default_factory=dict)
    errors_by_type: dict[str, int] = field(default_factory=dict)
    first_page_errors: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _ValidationAccumulators:
    """Memory-compact cross-chunk counters without keeping raw strings in RAM."""

    row_count: int = 0
    whitespace_cells_with_edge_spaces: int = 0
    non_breaking_spaces_detected: int = 0
    missing_non_critical_counts: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    missing_ship_date_rows: int = 0
    row_id_missing_or_non_int: int = 0
    row_id_duplicates: int = 0
    seen_row_ids: set[int] = field(default_factory=set)
    biz_row_hash_counts: Counter[bytes] = field(default_factory=Counter)
    order_product_counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    product_id_to_names: dict[str, set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    product_name_to_ids: dict[str, set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    customer_id_to_names: dict[str, set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    postal_codes_needing_padding: int = 0
    postal_code_to_cities: dict[str, set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    non_positive_sales_rows: int = 0
    non_positive_qty_rows: int = 0
    non_positive_sales_or_qty_rows: int = 0
    ship_before_order_rows: int = 0
    date_min: pd.Timestamp | None = None
    date_max: pd.Timestamp | None = None
    discount_min: float | None = None
    discount_max: float | None = None
    regions: set[str] = field(default_factory=set)
    states: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)
    sub_categories: set[str] = field(default_factory=set)
    segments: set[str] = field(default_factory=set)
    ship_modes: set[str] = field(default_factory=set)


@dataclass
class _ErrorCollector:
    """Streams validation error records to gzipped JSONL while tracking summary counts."""

    errors_gz_path: Path
    max_validation_errors: int
    total_errors: int = 0
    affected_rows: int = 0
    validation_incomplete: bool = False
    incomplete_reason: str | None = None
    errors_by_column: Counter[str] = field(default_factory=Counter)
    errors_by_type: Counter[str] = field(default_factory=Counter)
    first_page_errors: list[dict[str, Any]] = field(default_factory=list)
    _fh: Any = field(default=None, init=False, repr=False)

    def __enter__(self) -> "_ErrorCollector":
        self.errors_gz_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = gzip.open(self.errors_gz_path, mode="wt", encoding="utf-8")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def mark_incomplete(self, reason: str) -> None:
        self.validation_incomplete = True
        if not self.incomplete_reason:
            self.incomplete_reason = reason

    def can_record_more(self) -> bool:
        return self.total_errors < self.max_validation_errors

    def record(
        self,
        *,
        csv_row_number: int,
        excel_row_number: int | None,
        column_name: str,
        raw_value: Any,
        error_code: str,
        error_type: str,
        description: str,
        suggested_correction: str,
    ) -> None:
        if not self.can_record_more():
            self.mark_incomplete(
                f"Recorded maximum {self.max_validation_errors:,} validation errors (resource safety limit reached)."
            )
            return

        self.total_errors += 1
        self.errors_by_column[column_name] += 1
        self.errors_by_type[error_type] += 1

        entry = {
            "error_index": self.total_errors,
            "csv_row_number": int(csv_row_number),
            "excel_row_number": int(excel_row_number) if excel_row_number is not None else None,
            "column_name": column_name,
            "invalid_value": sanitize_invalid_value(column_name, raw_value),
            "error_code": error_code,
            "error_type": error_type,
            "description": description,
            "suggested_correction": suggested_correction,
        }
        assert self._fh is not None
        self._fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if len(self.first_page_errors) < DEFAULT_ERROR_PAGE_SIZE:
            self.first_page_errors.append(entry)


def sanitize_invalid_value(column_name: str, raw_value: Any) -> str:
    """Format an invalid cell value safely subject to privacy protection."""
    if raw_value is None:
        return "(missing)"
    text = str(raw_value).replace("\r", " ").replace("\n", " ").strip()
    if text.lower() in NULL_PLACEHOLDERS:
        return "(missing)" if text == "" else text
    if column_name in PII_SENSITIVE_COLUMNS:
        return "[REDACTED_PII]"
    cleaned = redact_text(text)
    if len(cleaned) > _MAX_INVALID_VALUE_LEN:
        return cleaned[: _MAX_INVALID_VALUE_LEN - 3] + "..."
    return cleaned


def validate_file_gate(
    *,
    filename: str,
    file_size_bytes: int,
    max_upload_size_mb: int,
) -> None:
    """Enforce VAL-01 extension (.csv, .xlsx, .xlsm, or .xls), non-empty, and tier file-size gate."""
    lower = (filename or "").strip().lower()
    if not lower.endswith((".csv", ".xlsx", ".xlsm", ".xls")):
        raise BadRequestError(
            code="MALFORMED_CSV",
            message="Only .csv, .xlsx, .xlsm, and .xls files are supported.",
        )
    if file_size_bytes <= 0:
        raise BadRequestError(
            code="MALFORMED_CSV",
            message="Uploaded file is empty (0 bytes).",
        )
    max_bytes = max_upload_size_mb * 1024 * 1024
    if file_size_bytes > max_bytes:
        raise PayloadTooLargeError(
            code="UPLOAD_TOO_LARGE",
            message=f"File exceeds the {max_upload_size_mb} MB upload limit for this environment.",
        )


def detect_csv_encoding(file_path: Path) -> str:
    """Stream-probe encoding across utf-8-sig, utf-8, and cp1252 (VAL-02)."""
    with file_path.open("rb") as fh:
        head = fh.read(3)

    candidates = (
        ("utf-8-sig",)
        if head.startswith(b"\xef\xbb\xbf")
        else ("utf-8", "cp1252")
    )

    for enc in candidates:
        decoder = codecs.getincrementaldecoder(enc)("strict")
        try:
            with file_path.open("rb") as fh:
                while True:
                    chunk = fh.read(_DECODE_CHUNK_BYTES)
                    if not chunk:
                        decoder.decode(b"", final=True)
                        return enc
                    if b"\x00" in chunk:
                        raise ValidationAppError(
                            code="VALIDATION_FAILED",
                            message="Binary NUL bytes detected; file is not a valid text CSV.",
                        )
                    decoder.decode(chunk, final=False)
        except UnicodeDecodeError:
            continue

    raise ValidationAppError(
        code="VALIDATION_FAILED",
        message="CSV file could not be decoded using UTF-8, UTF-8-SIG, or Windows-1252 (cp1252).",
    )


def _parse_dates_multi_format(series: pd.Series) -> pd.Series:
    """Parse date strings strictly across supported formats (%m/%d/%Y, %Y-%m-%d, %m-%d-%Y)."""
    cleaned = series.astype(str).str.replace("\u00a0", " ", regex=False).str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in SUPPORTED_DATE_FORMATS:
        remaining = parsed.isna() & (cleaned != "")
        if not remaining.any():
            break
        candidate = pd.to_datetime(cleaned[remaining], format=fmt, errors="coerce")
        parsed.loc[remaining] = candidate
    return parsed


@dataclass
class _LineMap:
    """Compact sparse checkpoint mapping for 1-based data row index -> physical CSV line."""

    checkpoints: list[tuple[int, int]]  # (data_row_idx, physical_minus_excel_delta)
    excel_reliable: bool

    def resolve(self, data_row_idx: int) -> tuple[int, int | None]:
        excel_row = data_row_idx + 2
        pos = bisect_right(self.checkpoints, (data_row_idx, 10**9)) - 1
        delta = self.checkpoints[pos][1] if pos >= 0 else 0
        csv_row = excel_row + delta
        return csv_row, (excel_row if self.excel_reliable else None)


def _inspect_structure_and_header(
    *,
    file_path: Path,
    encoding_used: str,
    max_rows: int,
    collector: _ErrorCollector,
) -> tuple[list[str] | None, bool, _LineMap, int]:
    """Scan CSV structure cleanly, capturing multiline row map and structural errors."""
    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_FIELD_SIZE_BYTES)
    checkpoints: list[tuple[int, int]] = []
    last_delta: int | None = None
    has_row_width_errors = False
    total_records = 0

    try:
        with file_path.open("r", encoding=encoding_used, newline="") as fh:
            reader = csv.reader(fh)
            try:
                raw_header = next(reader)
            except StopIteration:
                collector.affected_rows += 1
                collector.record(
                    csv_row_number=1,
                    excel_row_number=1,
                    column_name="*",
                    raw_value="",
                    error_code="EMPTY_DATASET",
                    error_type="structure_error",
                    description="CSV file contains no header row.",
                    suggested_correction="Provide a valid CSV file with the 21 required ProfitLens columns and at least 1 data row.",
                )
                collector.mark_incomplete("CSV file has no header row.")
                return None, True, _LineMap([], False), 0
            except csv.Error as exc:
                collector.affected_rows += 1
                collector.record(
                    csv_row_number=reader.line_num + 1,
                    excel_row_number=None,
                    column_name="*",
                    raw_value="",
                    error_code="MALFORMED_CSV_STRUCTURE",
                    error_type="structure_error",
                    description=f"Malformed CSV header: {exc}",
                    suggested_correction="Ensure header quotes and delimiters are properly formatted.",
                )
                collector.mark_incomplete("Malformed CSV header prevented complete validation.")
                return None, True, _LineMap([], False), 0

            header = [col.lstrip("\ufeff").strip() for col in raw_header]
            header_error = False

            if len(header) != len(set(header)):
                header_error = True
                seen_h: set[str] = set()
                for col in header:
                    if col in seen_h:
                        collector.record(
                            csv_row_number=1,
                            excel_row_number=1,
                            column_name=col or "*",
                            raw_value=col,
                            error_code="DUPLICATE_HEADER_COLUMN",
                            error_type="schema_error",
                            description=f"Duplicate header column '{col}'.",
                            suggested_correction="Remove or rename duplicate column headers so each of the 21 columns is unique.",
                        )
                    seen_h.add(col)

            missing = [col for col in REQUIRED_COLUMNS if col not in header]
            for col in missing:
                header_error = True
                collector.record(
                    csv_row_number=1,
                    excel_row_number=1,
                    column_name=col,
                    raw_value="(missing)",
                    error_code="MISSING_REQUIRED_COLUMN",
                    error_type="schema_error",
                    description=f"Required column '{col}' is missing from the CSV header.",
                    suggested_correction=f"Add the '{col}' column to the CSV header with valid values.",
                )

            extra = [col for col in header if col not in REQUIRED_COLUMNS]
            for col in extra[:20]:
                header_error = True
                collector.record(
                    csv_row_number=1,
                    excel_row_number=1,
                    column_name=col or "*",
                    raw_value=col,
                    error_code="UNEXPECTED_COLUMN",
                    error_type="schema_error",
                    description=f"Unexpected column '{col}' found; expected exact 21-column ProfitLens schema.",
                    suggested_correction="Remove extra columns so the CSV matches the required 21-column schema.",
                )

            if header_error:
                collector.affected_rows += 1
                collector.mark_incomplete(
                    "Header schema errors prevented full row-level validation."
                )
                return header, True, _LineMap([], False), 0

            # Scan all rows via csv.reader to map physical start lines and detect jagged/broken CSVs
            data_idx = 0
            while True:
                phys_start = reader.line_num + 1
                try:
                    row = next(reader)
                except StopIteration:
                    break
                except csv.Error as exc:
                    err_msg = str(exc)
                    is_wide = "field larger than field limit" in err_msg.lower()
                    collector.affected_rows += 1
                    collector.record(
                        csv_row_number=phys_start,
                        excel_row_number=None,
                        column_name="*",
                        raw_value="",
                        error_code="OVERSIZED_CELL" if is_wide else "MALFORMED_CSV_STRUCTURE",
                        error_type="resource_limit" if is_wide else "structure_error",
                        description=(
                            f"CSV cell exceeded 1 MB safety limit near line {phys_start}."
                            if is_wide
                            else f"Malformed CSV syntax near line {phys_start}: {err_msg}"
                        ),
                        suggested_correction=(
                            "Reduce oversized cell text below 1 MB or verify missing closing quotes."
                            if is_wide
                            else "Check for unclosed quotes or corrupted line breaks near this line."
                        ),
                    )
                    collector.mark_incomplete(
                        f"Scan stopped early due to malformed CSV structure at line {phys_start}."
                    )
                    return header, True, _LineMap(checkpoints, False), total_records

                total_records += 1
                if total_records > max_rows:
                    raise PayloadTooLargeError(
                        code="UPLOAD_TOO_LARGE",
                        message=f"Dataset exceeds the maximum allowed {max_rows:,} rows.",
                    )

                if len(row) != len(header):
                    has_row_width_errors = True
                    collector.affected_rows += 1
                    collector.record(
                        csv_row_number=phys_start,
                        excel_row_number=None,
                        column_name="*",
                        raw_value=f"{len(row)} columns",
                        error_code="ROW_WIDTH_MISMATCH",
                        error_type="structure_error",
                        description=f"Expected {len(header)} columns, found {len(row)}.",
                        suggested_correction="Quote text fields containing commas or fix missing/extra delimiters on this line.",
                    )
                    collector.mark_incomplete(
                        "Some rows had mismatched column counts; row-level checks ran on well-formed rows, and Excel row numbers may be unreliable."
                    )
                    continue

                expected_excel = data_idx + 2
                delta = phys_start - expected_excel
                if last_delta is None or delta != last_delta:
                    checkpoints.append((data_idx, delta))
                    last_delta = delta
                data_idx += 1

            if total_records < 1:
                collector.affected_rows += 1
                collector.record(
                    csv_row_number=1,
                    excel_row_number=1,
                    column_name="*",
                    raw_value="",
                    error_code="EMPTY_DATASET",
                    error_type="structure_error",
                    description="CSV contains a header row but 0 data rows.",
                    suggested_correction="Include at least 1 retail order-line row below the header.",
                )
                return header, True, _LineMap(checkpoints, True), 0

            return header, has_row_width_errors, _LineMap(checkpoints, not has_row_width_errors), total_records
    finally:
        csv.field_size_limit(prev_limit)


def _iter_valid_chunks(
    *,
    file_path: Path,
    encoding_used: str,
    header: list[str],
    chunksize: int,
    has_structure_issues: bool,
):
    """Yield Pandas chunks of well-formed 21-column rows."""
    if not has_structure_issues:
        with pd.read_csv(
            file_path,
            encoding=encoding_used,
            dtype=str,
            keep_default_na=False,
            chunksize=chunksize,
        ) as reader:
            for chunk in reader:
                chunk.columns = [c.lstrip("\ufeff").strip() for c in chunk.columns]
                yield chunk
        return

    # Fallback safe streaming iterator when jagged/broken rows exist: yield well-formed batches
    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_FIELD_SIZE_BYTES)
    batch: list[list[str]] = []
    offset = 0
    try:
        with file_path.open("r", encoding=encoding_used, newline="") as fh:
            reader = csv.reader(fh)
            next(reader, None)  # header
            while True:
                try:
                    row = next(reader)
                except (StopIteration, csv.Error):
                    break
                if len(row) != len(header):
                    continue
                batch.append(row)
                if len(batch) >= chunksize:
                    df = pd.DataFrame(batch, columns=header)
                    df.index = pd.RangeIndex(start=offset, stop=offset + len(batch))
                    offset += len(batch)
                    batch = []
                    yield df
            if batch:
                df = pd.DataFrame(batch, columns=header)
                df.index = pd.RangeIndex(start=offset, stop=offset + len(batch))
                yield df
    finally:
        csv.field_size_limit(prev_limit)


def _is_placeholder_series(norm_series: pd.Series) -> pd.Series:
    return norm_series.str.lower().isin(NULL_PLACEHOLDERS)


def _process_chunk(
    chunk: pd.DataFrame,
    *,
    line_map: _LineMap,
    acc: _ValidationAccumulators,
    collector: _ErrorCollector,
) -> bool:
    """Validate one bounded DataFrame chunk, streaming all errors to collector.

    Returns True when this chunk produced 0 critical errors.
    """
    chunk.columns = [c.lstrip("\ufeff").strip() for c in chunk.columns]

    raw_cols: dict[str, pd.Series] = {}
    norm_cols: dict[str, pd.Series] = {}
    for col in REQUIRED_COLUMNS:
        raw_s = chunk[col].astype(str)
        raw_cols[col] = raw_s
        acc.non_breaking_spaces_detected += int(raw_s.str.count("\u00a0").sum())
        acc.whitespace_cells_with_edge_spaces += int((raw_s != raw_s.str.strip()).sum())
        norm_cols[col] = raw_s.str.replace("\u00a0", " ", regex=False).str.strip()

    chunk_error_mask = pd.Series(False, index=chunk.index)

    def emit_mask_errors(
        mask: pd.Series,
        *,
        col: str,
        error_code: str,
        error_type: str,
        description_fn,
        suggested_correction: str,
    ) -> None:
        nonlocal chunk_error_mask
        if not mask.any():
            return
        chunk_error_mask = chunk_error_mask | mask
        raw_series = raw_cols[col]
        for idx in chunk.index[mask]:
            if not collector.can_record_more():
                collector.mark_incomplete(
                    f"Recorded maximum {collector.max_validation_errors:,} validation errors (resource safety limit reached)."
                )
                return
            csv_row, excel_row = line_map.resolve(int(idx))
            val = raw_series.loc[idx]
            collector.record(
                csv_row_number=csv_row,
                excel_row_number=excel_row,
                column_name=col,
                raw_value=val,
                error_code=error_code,
                error_type=error_type,
                description=description_fn(val),
                suggested_correction=suggested_correction,
            )

    # VAL-04: Critical non-empty text fields
    for col in CRITICAL_NON_EMPTY_TEXT_COLS:
        emit_mask_errors(
            _is_placeholder_series(norm_cols[col]),
            col=col,
            error_code="MISSING_REQUIRED_VALUE",
            error_type="missing_value",
            description_fn=lambda _v, c=col: f"Required field '{c}' is missing or empty.",
            suggested_correction=f"Provide a valid non-empty value for '{col}'.",
        )

    # VAL-04: Order Date
    order_dates = _parse_dates_multi_format(norm_cols["Order Date"])
    order_missing = _is_placeholder_series(norm_cols["Order Date"])
    emit_mask_errors(
        order_missing,
        col="Order Date",
        error_code="MISSING_REQUIRED_VALUE",
        error_type="missing_value",
        description_fn=lambda _v: "Required field 'Order Date' is missing.",
        suggested_correction="Enter a valid Order Date in M/D/YYYY, YYYY-MM-DD, or MM-DD-YYYY format.",
    )
    emit_mask_errors(
        (~order_missing) & order_dates.isna(),
        col="Order Date",
        error_code="INVALID_DATE_FORMAT",
        error_type="invalid_date",
        description_fn=lambda v: f"Order Date '{sanitize_invalid_value('Order Date', v)}' does not match a supported date format.",
        suggested_correction="Format dates as M/D/YYYY, YYYY-MM-DD, or MM-DD-YYYY.",
    )

    # VAL-05 / VAL-04: Ship Date (missing allowed as WARN; non-empty unparseable is FAIL)
    ship_raw = norm_cols["Ship Date"]
    ship_missing = _is_placeholder_series(ship_raw)
    ship_dates = _parse_dates_multi_format(ship_raw)
    emit_mask_errors(
        (~ship_missing) & ship_dates.isna(),
        col="Ship Date",
        error_code="INVALID_DATE_FORMAT",
        error_type="invalid_date",
        description_fn=lambda v: f"Ship Date '{sanitize_invalid_value('Ship Date', v)}' does not match a supported date format.",
        suggested_correction="Format Ship Date as M/D/YYYY, YYYY-MM-DD, or MM-DD-YYYY (or leave blank if unknown).",
    )

    # VAL-04: Sales & Profit (never invent missing financial values)
    for fin_col in ("Sales", "Profit"):
        fin_missing = _is_placeholder_series(norm_cols[fin_col])
        fin_num = pd.to_numeric(norm_cols[fin_col], errors="coerce")
        emit_mask_errors(
            fin_missing,
            col=fin_col,
            error_code="MISSING_REQUIRED_VALUE",
            error_type="missing_value",
            description_fn=lambda _v, c=fin_col: f"Required financial field '{c}' is missing; missing financial values cannot be auto-filled.",
            suggested_correction=f"Supply the exact numeric '{fin_col}' value from source records.",
        )
        emit_mask_errors(
            (~fin_missing) & (fin_num.isna() | ~np.isfinite(fin_num.fillna(0.0))),
            col=fin_col,
            error_code="INVALID_NUMBER",
            error_type="invalid_type",
            description_fn=lambda v, c=fin_col: f"{c} '{sanitize_invalid_value(c, v)}' is not a valid finite number.",
            suggested_correction=f"Remove currency symbols or text so '{fin_col}' is a plain decimal number.",
        )
        if fin_col == "Sales":
            sales = fin_num

    # VAL-04: Quantity whole integer
    qty_missing = _is_placeholder_series(norm_cols["Quantity"])
    qty_num = pd.to_numeric(norm_cols["Quantity"], errors="coerce")
    emit_mask_errors(
        qty_missing,
        col="Quantity",
        error_code="MISSING_REQUIRED_VALUE",
        error_type="missing_value",
        description_fn=lambda _v: "Required field 'Quantity' is missing.",
        suggested_correction="Enter the whole-number unit count for Quantity.",
    )
    emit_mask_errors(
        (~qty_missing)
        & (
            qty_num.isna()
            | ~np.isfinite(qty_num.fillna(0.0))
            | ((qty_num.fillna(0.0) % 1) != 0)
        ),
        col="Quantity",
        error_code="INVALID_INTEGER",
        error_type="invalid_type",
        description_fn=lambda v: f"Quantity '{sanitize_invalid_value('Quantity', v)}' must be a whole integer.",
        suggested_correction="Replace fractional or text Quantity values with a whole integer.",
    )

    # VAL-04: Discount numeric within [0, 1]
    disc_missing = _is_placeholder_series(norm_cols["Discount"])
    discount = pd.to_numeric(norm_cols["Discount"], errors="coerce")
    emit_mask_errors(
        disc_missing,
        col="Discount",
        error_code="MISSING_REQUIRED_VALUE",
        error_type="missing_value",
        description_fn=lambda _v: "Required field 'Discount' is missing.",
        suggested_correction="Enter a decimal discount between 0 and 1 (for example, 0 for 0% or 0.2 for 20%).",
    )
    bad_disc_num = (~disc_missing) & (
        discount.isna() | ~np.isfinite(discount.fillna(0.0))
    )
    emit_mask_errors(
        bad_disc_num,
        col="Discount",
        error_code="INVALID_NUMBER",
        error_type="invalid_type",
        description_fn=lambda v: f"Discount '{sanitize_invalid_value('Discount', v)}' is not a valid decimal number.",
        suggested_correction="Convert percentage text (like '20%') to a decimal between 0 and 1 (0.20).",
    )
    emit_mask_errors(
        (~disc_missing) & (~bad_disc_num) & ((discount < 0.0) | (discount > 1.0)),
        col="Discount",
        error_code="OUT_OF_RANGE_DISCOUNT",
        error_type="range_violation",
        description_fn=lambda v: f"Discount '{sanitize_invalid_value('Discount', v)}' is outside the valid range [0, 1].",
        suggested_correction="Express Discount as a decimal fraction between 0 and 1 (for example, 0.20 for 20%).",
    )

    chunk_errors_count = int(chunk_error_mask.sum())
    if chunk_errors_count > 0:
        collector.affected_rows += chunk_errors_count

    # If ANY critical errors already exist globally, skip warning/bounds accumulators to save CPU/RAM
    if collector.total_errors > 0:
        return False

    # Warning & metadata accumulators (only when valid so far)
    acc.row_count += len(chunk)
    acc.missing_ship_date_rows += int(ship_missing.sum())

    for col in NON_CRITICAL_TEXT_COLS:
        miss_count = int(_is_placeholder_series(norm_cols[col]).sum())
        if miss_count:
            acc.missing_non_critical_counts[col] += miss_count

    valid_ship_mask = (~ship_missing) & ship_dates.notna() & order_dates.notna()
    acc.ship_before_order_rows += int(
        (valid_ship_mask & (ship_dates < order_dates)).sum()
    )
    non_pos_sales = sales <= 0.0
    non_pos_qty = qty_num <= 0
    acc.non_positive_sales_rows += int(non_pos_sales.sum())
    acc.non_positive_qty_rows += int(non_pos_qty.sum())
    acc.non_positive_sales_or_qty_rows += int((non_pos_sales | non_pos_qty).sum())

    row_id_raw = norm_cols["Row ID"]
    row_id_num = pd.to_numeric(row_id_raw, errors="coerce")
    row_id_bad = (
        _is_placeholder_series(row_id_raw)
        | row_id_num.isna()
        | ~np.isfinite(row_id_num.fillna(0.0))
        | ((row_id_num.fillna(0.0) % 1) != 0)
    )
    acc.row_id_missing_or_non_int += int(row_id_bad.sum())
    for val in row_id_num[~row_id_bad].astype("int64"):
        iv = int(val)
        if iv in acc.seen_row_ids:
            acc.row_id_duplicates += 1
        else:
            acc.seen_row_ids.add(iv)

    c_min = order_dates.min()
    c_max = order_dates.max()
    if acc.date_min is None or c_min < acc.date_min:
        acc.date_min = c_min
    if acc.date_max is None or c_max > acc.date_max:
        acc.date_max = c_max

    d_min = float(discount.min())
    d_max = float(discount.max())
    if acc.discount_min is None or d_min < acc.discount_min:
        acc.discount_min = d_min
    if acc.discount_max is None or d_max > acc.discount_max:
        acc.discount_max = d_max

    for target_set, col_name in (
        (acc.regions, "Region"),
        (acc.states, "State"),
        (acc.categories, "Category"),
        (acc.sub_categories, "Sub-Category"),
        (acc.segments, "Segment"),
        (acc.ship_modes, "Ship Mode"),
    ):
        vals = norm_cols[col_name]
        non_empty = vals[~_is_placeholder_series(vals)].unique()
        target_set.update(str(v) for v in non_empty)

    biz_cols = [c for c in REQUIRED_COLUMNS if c != "Row ID"]
    for tup in zip(*(norm_cols[c].tolist() for c in biz_cols)):
        digest = hashlib.blake2b(
            "\x1f".join(tup).encode("utf-8"), digest_size=16
        ).digest()
        acc.biz_row_hash_counts[digest] += 1

    for oid, pid, pname, cid, cname, country, city, zip_code in zip(
        norm_cols["Order ID"].tolist(),
        norm_cols["Product ID"].tolist(),
        norm_cols["Product Name"].tolist(),
        norm_cols["Customer ID"].tolist(),
        norm_cols["Customer Name"].tolist(),
        norm_cols["Country"].tolist(),
        norm_cols["City"].tolist(),
        norm_cols["Postal Code"].tolist(),
    ):
        acc.order_product_counts[(oid, pid)] += 1
        if pid and pname and pname.lower() not in NULL_PLACEHOLDERS:
            acc.product_id_to_names[pid].add(pname)
            acc.product_name_to_ids[pname].add(pid)
        if cid and cname and cid.lower() not in NULL_PLACEHOLDERS and cname.lower() not in NULL_PLACEHOLDERS:
            acc.customer_id_to_names[cid].add(cname)
        if country == "United States" and zip_code.isdigit() and 1 <= len(zip_code) <= 4:
            acc.postal_codes_needing_padding += 1
        if country == "United States" and zip_code and city:
            acc.postal_code_to_cities[zip_code].add(city)

    return True


def _build_warnings_and_summary(
    *,
    encoding_used: str,
    acc: _ValidationAccumulators,
) -> tuple[str, list[dict[str, str]], dict[str, Any]]:
    warnings: list[dict[str, str]] = []

    if encoding_used == "cp1252":
        warnings.append(
            {
                "code": "ENCODING_FALLBACK_CP1252",
                "severity": "WARN",
                "message": "Decoded using Windows-1252 (cp1252) fallback and normalized to UTF-8.",
            }
        )

    exact_dup_pairs = sum(1 for c in acc.biz_row_hash_counts.values() if c > 1)
    exact_dup_extra_rows = sum(c - 1 for c in acc.biz_row_hash_counts.values() if c > 1)
    repeated_order_product_pairs = sum(
        1 for c in acc.order_product_counts.values() if c > 1
    )
    split_order_product_pairs = max(0, repeated_order_product_pairs - exact_dup_pairs)
    product_id_multi_name_count = sum(
        1 for names in acc.product_id_to_names.values() if len(names) > 1
    )
    product_name_multi_id_count = sum(
        1 for ids in acc.product_name_to_ids.values() if len(ids) > 1
    )
    customer_id_multi_name_count = sum(
        1 for names in acc.customer_id_to_names.values() if len(names) > 1
    )
    postal_codes_shared_cities = sum(
        1 for city_set in acc.postal_code_to_cities.values() if len(city_set) > 1
    )
    row_id_warnings = acc.row_id_missing_or_non_int + acc.row_id_duplicates
    missing_text_total = sum(acc.missing_non_critical_counts.values())

    if acc.postal_codes_needing_padding > 0:
        warnings.append(
            {
                "code": "SHORT_US_POSTAL_CODES",
                "severity": "WARN",
                "message": f"Detected {acc.postal_codes_needing_padding} US Postal Code entries with 1-4 digits missing leading zeros.",
            }
        )
    if acc.whitespace_cells_with_edge_spaces > 0 or acc.non_breaking_spaces_detected > 0:
        warnings.append(
            {
                "code": "WHITESPACE_NORMALIZATION_NEEDED",
                "severity": "WARN",
                "message": (
                    f"Detected {acc.whitespace_cells_with_edge_spaces} cells with leading/trailing spaces "
                    f"and {acc.non_breaking_spaces_detected} non-breaking space characters."
                ),
            }
        )
    if exact_dup_pairs > 0:
        warnings.append(
            {
                "code": "EXACT_BUSINESS_DUPLICATES",
                "severity": "WARN",
                "message": f"Detected {exact_dup_pairs} exact duplicate business record group(s) ({exact_dup_extra_rows} extra row(s)); all rows preserved.",
            }
        )
    if split_order_product_pairs > 0:
        warnings.append(
            {
                "code": "SPLIT_ORDER_PRODUCT_LINES",
                "severity": "WARN",
                "message": f"Detected {split_order_product_pairs} repeated (Order ID, Product ID) split line-item pair(s).",
            }
        )
    if product_id_multi_name_count > 0 or product_name_multi_id_count > 0:
        warnings.append(
            {
                "code": "PRODUCT_ID_NAME_COLLISIONS",
                "severity": "WARN",
                "message": (
                    f"Detected {product_id_multi_name_count} Product ID(s) with multiple names "
                    f"and {product_name_multi_id_count} Product Name(s) shared across multiple IDs."
                ),
            }
        )
    if missing_text_total > 0 or acc.missing_ship_date_rows > 0:
        warnings.append(
            {
                "code": "NON_CRITICAL_MISSING_VALUES",
                "severity": "WARN",
                "message": (
                    f"Detected {missing_text_total} missing/placeholder non-critical text cell(s) "
                    f"and {acc.missing_ship_date_rows} row(s) missing Ship Date."
                ),
            }
        )
    if acc.non_positive_sales_or_qty_rows > 0:
        warnings.append(
            {
                "code": "NON_POSITIVE_SALES_OR_QUANTITY",
                "severity": "WARN",
                "message": f"Detected {acc.non_positive_sales_or_qty_rows} row(s) with Sales <= 0 or Quantity <= 0 (retained).",
            }
        )
    if acc.ship_before_order_rows > 0:
        warnings.append(
            {
                "code": "SHIP_DATE_BEFORE_ORDER_DATE",
                "severity": "WARN",
                "message": f"Detected {acc.ship_before_order_rows} row(s) where Ship Date precedes Order Date.",
            }
        )
    if row_id_warnings > 0:
        warnings.append(
            {
                "code": "ROW_ID_WARNINGS",
                "severity": "WARN",
                "message": f"Detected {row_id_warnings} missing, non-integer, or duplicate Row ID value(s).",
            }
        )
    if customer_id_multi_name_count > 0:
        warnings.append(
            {
                "code": "CUSTOMER_ID_NAME_MISMATCH",
                "severity": "WARN",
                "message": f"Detected {customer_id_multi_name_count} Customer ID(s) associated with multiple Customer Names.",
            }
        )
    if postal_codes_shared_cities > 0:
        warnings.append(
            {
                "code": "POSTAL_CODES_SHARED_CITIES",
                "severity": "WARN",
                "message": f"Detected {postal_codes_shared_cities} US Postal Code(s) spanning multiple cities.",
            }
        )

    validation_status = "WARN" if warnings else "PASS"
    summary = {
        "postal_codes_needing_padding": acc.postal_codes_needing_padding,
        "whitespace_cells_with_edge_spaces": acc.whitespace_cells_with_edge_spaces,
        "non_breaking_spaces_detected": acc.non_breaking_spaces_detected,
        "missing_text_cells_total": missing_text_total,
        "missing_text_by_column": dict(acc.missing_non_critical_counts),
        "missing_ship_date_rows": acc.missing_ship_date_rows,
        "row_id_warnings": row_id_warnings,
        "exact_business_duplicate_pairs": exact_dup_pairs,
        "exact_business_duplicate_extra_rows": exact_dup_extra_rows,
        "split_order_product_pairs": split_order_product_pairs,
        "product_id_multi_name_count": product_id_multi_name_count,
        "product_name_multi_id_count": product_name_multi_id_count,
        "customer_id_multi_name_count": customer_id_multi_name_count,
        "postal_codes_shared_across_cities": postal_codes_shared_cities,
        "non_positive_sales_rows": acc.non_positive_sales_rows,
        "non_positive_qty_rows": acc.non_positive_qty_rows,
        "non_positive_sales_or_qty_rows": acc.non_positive_sales_or_qty_rows,
        "ship_before_order_rows": acc.ship_before_order_rows,
    }
    return validation_status, warnings, summary


def _empty_summary() -> dict[str, Any]:
    return {
        "postal_codes_needing_padding": 0,
        "whitespace_cells_with_edge_spaces": 0,
        "non_breaking_spaces_detected": 0,
        "missing_text_cells_total": 0,
        "missing_text_by_column": {},
        "missing_ship_date_rows": 0,
        "row_id_warnings": 0,
        "exact_business_duplicate_pairs": 0,
        "exact_business_duplicate_extra_rows": 0,
        "split_order_product_pairs": 0,
        "product_id_multi_name_count": 0,
        "product_name_multi_id_count": 0,
        "customer_id_multi_name_count": 0,
        "postal_codes_shared_across_cities": 0,
        "non_positive_sales_rows": 0,
        "non_positive_qty_rows": 0,
        "non_positive_sales_or_qty_rows": 0,
        "ship_before_order_rows": 0,
    }


def validate_and_stage_csv(
    *,
    source_path: Path,
    original_filename: str,
    staging_dir: Path,
    cfg: Settings,
) -> ValidationOutcome:
    """Validate CSV streaming/chunked and stage compressed source + unlimited error report."""
    start = time.perf_counter()
    process = psutil.Process(os.getpid())
    baseline_rss_mb = process.memory_info().rss / (1024 * 1024)
    peak_rss_mb = baseline_rss_mb

    file_size_bytes = source_path.stat().st_size if source_path.is_file() else 0
    validate_file_gate(
        filename=original_filename,
        file_size_bytes=file_size_bytes,
        max_upload_size_mb=cfg.max_upload_size_mb,
    )

    encoding_used = detect_csv_encoding(source_path)

    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_gz_path = staging_dir / f"{uuid.uuid4().hex}.csv.gz"
    staged_errors_gz_path = staging_dir / f"{uuid.uuid4().hex}_errors.jsonl.gz"
    acc = _ValidationAccumulators()

    try:
        with _ErrorCollector(
            errors_gz_path=staged_errors_gz_path,
            max_validation_errors=cfg.max_validation_errors,
        ) as collector:
            header, has_structure_issues, line_map, _ = _inspect_structure_and_header(
                file_path=source_path,
                encoding_used=encoding_used,
                max_rows=cfg.max_rows,
                collector=collector,
            )

            can_scan_rows = header is not None and not (
                any(
                    code in {"MISSING_REQUIRED_COLUMN", "DUPLICATE_HEADER_COLUMN", "UNEXPECTED_COLUMN", "EMPTY_DATASET", "MALFORMED_CSV_STRUCTURE"}
                    for code in (e["error_code"] for e in collector.first_page_errors)
                )
                and has_structure_issues
                and line_map.checkpoints == []
            )

            if can_scan_rows and header is not None:
                wrote_header = False
                with gzip.open(staged_gz_path, mode="wt", encoding="utf-8", newline="") as gz_fh:
                    for chunk in _iter_valid_chunks(
                        file_path=source_path,
                        encoding_used=encoding_used,
                        header=header,
                        chunksize=cfg.chunksize,
                        has_structure_issues=has_structure_issues,
                    ):
                        chunk_mem_mb = float(chunk.memory_usage(deep=True).sum()) / (1024 * 1024)
                        current_rss_mb = process.memory_info().rss / (1024 * 1024)
                        peak_rss_mb = max(peak_rss_mb, current_rss_mb)
                        rss_delta_mb = max(0.0, current_rss_mb - baseline_rss_mb)

                        if (
                            chunk_mem_mb > cfg.max_single_df_memory_mb
                            or rss_delta_mb > cfg.max_single_df_memory_mb
                        ):
                            raise PayloadTooLargeError(
                                code="UPLOAD_TOO_LARGE",
                                message=(
                                    f"Dataset memory expansion exceeded the {cfg.max_single_df_memory_mb} MB "
                                    "processing safety limit."
                                ),
                            )

                        _process_chunk(
                            chunk,
                            line_map=line_map,
                            acc=acc,
                            collector=collector,
                        )
                        if collector.total_errors == 0 and not has_structure_issues:
                            chunk.to_csv(
                                gz_fh,
                                index=False,
                                header=not wrote_header,
                                lineterminator="\n",
                            )
                            wrote_header = True
                        del chunk
                        if not collector.can_record_more():
                            break

        parse_time_ms = int((time.perf_counter() - start) * 1000)
        peak_rss_mb = max(peak_rss_mb, process.memory_info().rss / (1024 * 1024))
        error_report_bytes = staged_errors_gz_path.stat().st_size

        if collector.total_errors > 0 or has_structure_issues:
            staged_gz_path.unlink(missing_ok=True)
            return ValidationOutcome(
                encoding_used=encoding_used,
                validation_status="FAIL",
                row_count=0,
                parse_time_ms=parse_time_ms,
                peak_rss_mb=round(peak_rss_mb, 2),
                staged_gz_path=None,
                compressed_size_bytes=0,
                validation_summary=_empty_summary(),
                warnings=[],
                filter_bounds={},
                staged_errors_gz_path=staged_errors_gz_path,
                error_report_compressed_bytes=error_report_bytes,
                total_errors=collector.total_errors,
                affected_rows=collector.affected_rows,
                validation_incomplete=collector.validation_incomplete,
                incomplete_reason=collector.incomplete_reason,
                errors_by_column=dict(collector.errors_by_column),
                errors_by_type=dict(collector.errors_by_type),
                first_page_errors=list(collector.first_page_errors),
            )

        validation_status, warnings, summary = _build_warnings_and_summary(
            encoding_used=encoding_used,
            acc=acc,
        )
        filter_bounds = {
            "date_min": acc.date_min.strftime("%Y-%m-%d") if acc.date_min is not None else None,
            "date_max": acc.date_max.strftime("%Y-%m-%d") if acc.date_max is not None else None,
            "discount_min": acc.discount_min,
            "discount_max": acc.discount_max,
            "regions": sorted(acc.regions),
            "states": sorted(acc.states),
            "categories": sorted(acc.categories),
            "sub_categories": sorted(acc.sub_categories),
            "segments": sorted(acc.segments),
            "ship_modes": sorted(acc.ship_modes),
        }

        return ValidationOutcome(
            encoding_used=encoding_used,
            validation_status=validation_status,
            row_count=acc.row_count,
            parse_time_ms=parse_time_ms,
            peak_rss_mb=round(peak_rss_mb, 2),
            staged_gz_path=staged_gz_path,
            compressed_size_bytes=staged_gz_path.stat().st_size,
            validation_summary=summary,
            warnings=warnings,
            filter_bounds=filter_bounds,
            staged_errors_gz_path=staged_errors_gz_path,
            error_report_compressed_bytes=error_report_bytes,
            total_errors=0,
            affected_rows=0,
            validation_incomplete=False,
            incomplete_reason=None,
            errors_by_column={},
            errors_by_type={},
            first_page_errors=[],
        )
    except Exception:
        staged_gz_path.unlink(missing_ok=True)
        staged_errors_gz_path.unlink(missing_ok=True)
        raise
