"""Streaming CSV encoding, schema, business-rule, and memory-bounded validation (Phase 5)."""

import codecs
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
import gzip
import hashlib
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
MAX_FIELD_SIZE_BYTES = 1 * 1024 * 1024  # 1 MB per CSV cell
MAX_DIAGNOSTIC_ERRORS = 50
_DECODE_CHUNK_BYTES = 64 * 1024


@dataclass
class ValidationOutcome:
    """Validated dataset summary, warnings, bounds, and staged compressed payload path."""

    encoding_used: str
    validation_status: str
    row_count: int
    parse_time_ms: int
    peak_rss_mb: float
    staged_gz_path: Path
    compressed_size_bytes: int
    validation_summary: dict[str, Any]
    warnings: list[dict[str, str]]
    filter_bounds: dict[str, Any]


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


def validate_file_gate(
    *,
    filename: str,
    file_size_bytes: int,
    max_upload_size_mb: int,
) -> None:
    """Enforce VAL-01 extension, non-empty, and tier file-size gate."""
    if not filename or not filename.strip().lower().endswith(".csv"):
        raise BadRequestError(
            code="MALFORMED_CSV",
            message="Only .csv files are supported.",
        )
    if file_size_bytes <= 0:
        raise BadRequestError(
            code="MALFORMED_CSV",
            message="Uploaded CSV file is empty (0 bytes).",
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


def _check_header_and_structure(
    *,
    file_path: Path,
    encoding_used: str,
    max_rows: int,
) -> tuple[list[str], int]:
    """Verify 21-column header, single-cell <= 1 MB guard, row widths, and row cap."""
    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_FIELD_SIZE_BYTES)
    try:
        with file_path.open("r", encoding=encoding_used, newline="") as fh:
            reader = csv.reader(fh)
            try:
                raw_header = next(reader)
            except StopIteration as exc:
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message="CSV file contains no header row.",
                ) from exc
            except csv.Error as exc:
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message=f"Malformed CSV header: {exc}",
                ) from exc

            header = [col.lstrip("\ufeff").strip() for col in raw_header]
            if len(header) != len(set(header)):
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message="CSV header contains duplicate column names.",
                )

            missing = [col for col in REQUIRED_COLUMNS if col not in header]
            if missing:
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message=f"Upload rejected: missing required columns [{', '.join(missing)}].",
                    details=[{"column": col, "issue": "Required column is missing."} for col in missing],
                )

            if len(header) != len(REQUIRED_COLUMNS):
                extra = [col for col in header if col not in REQUIRED_COLUMNS]
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message=f"Upload rejected: expected exact 21-column schema; unexpected columns [{', '.join(extra[:10])}].",
                )

            row_count = 0
            line_num = 1
            try:
                for row in reader:
                    line_num += 1
                    if len(row) != len(header):
                        raise ValidationAppError(
                            code="VALIDATION_FAILED",
                            message="CSV contains rows with mismatched column counts.",
                            details=[
                                {
                                    "row": line_num,
                                    "column": "*",
                                    "issue": f"Expected {len(header)} columns, found {len(row)}.",
                                }
                            ],
                        )
                    row_count += 1
                    if row_count > max_rows:
                        raise PayloadTooLargeError(
                            code="UPLOAD_TOO_LARGE",
                            message=f"Dataset exceeds the maximum allowed {max_rows:,} rows.",
                        )
            except csv.Error as exc:
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message=f"Malformed CSV structure or oversized field (> 1 MB) near line {line_num}.",
                    details=[{"row": line_num, "column": "*", "issue": str(exc)}],
                ) from exc

            if row_count < 1:
                raise ValidationAppError(
                    code="VALIDATION_FAILED",
                    message="CSV contains a header row but 0 data rows.",
                )

            return header, row_count
    finally:
        csv.field_size_limit(prev_limit)


def _normalize_text_for_checks(series: pd.Series) -> pd.Series:
    return series.astype(str).str.replace("\u00a0", " ", regex=False).str.strip()


def _is_placeholder_series(norm_series: pd.Series) -> pd.Series:
    return norm_series.str.lower().isin(NULL_PLACEHOLDERS)


def _process_chunk(
    chunk: pd.DataFrame,
    *,
    start_row_index: int,
    acc: _ValidationAccumulators,
    errors: list[dict[str, Any]],
) -> None:
    """Run VAL-04..VAL-07 checks across one bounded DataFrame chunk."""
    # Strip any header whitespace matched during read_csv
    chunk.columns = [c.lstrip("\ufeff").strip() for c in chunk.columns]

    # Normalized string mirror (without mutating chunk written to staged UTF-8 file)
    norm_cols: dict[str, pd.Series] = {}
    for col in REQUIRED_COLUMNS:
        raw_s = chunk[col].astype(str)
        nb_count = int(raw_s.str.count("\u00a0").sum())
        acc.non_breaking_spaces_detected += nb_count
        acc.whitespace_cells_with_edge_spaces += int((raw_s != raw_s.str.strip()).sum())
        cleaned_s = raw_s.str.replace("\u00a0", " ", regex=False).str.strip()
        norm_cols[col] = cleaned_s

    def add_error(row_idx_series: pd.Index, col: str, issue: str) -> None:
        for idx in row_idx_series:
            if len(errors) >= MAX_DIAGNOSTIC_ERRORS:
                return
            errors.append(
                {
                    "row": int(idx) + 2,  # 1-based CSV line including header
                    "column": col,
                    "issue": issue,
                }
            )

    # VAL-04: Critical non-empty text fields
    for col in CRITICAL_NON_EMPTY_TEXT_COLS:
        bad_mask = _is_placeholder_series(norm_cols[col])
        if bad_mask.any():
            add_error(chunk.index[bad_mask], col, f"{col} must not be empty.")

    # VAL-04: Order Date required & valid format
    order_dates = _parse_dates_multi_format(norm_cols["Order Date"])
    bad_order_dates = order_dates.isna()
    if bad_order_dates.any():
        add_error(
            chunk.index[bad_order_dates],
            "Order Date",
            "Invalid or missing Order Date (supported: M/D/YYYY, YYYY-MM-DD, MM-DD-YYYY).",
        )

    # VAL-05 / VAL-04: Ship Date optional/placeholder WARN vs unparseable non-empty FAIL
    ship_raw = norm_cols["Ship Date"]
    ship_missing = _is_placeholder_series(ship_raw)
    acc.missing_ship_date_rows += int(ship_missing.sum())
    ship_dates = _parse_dates_multi_format(ship_raw)
    bad_ship_dates = (~ship_missing) & ship_dates.isna()
    if bad_ship_dates.any():
        add_error(
            chunk.index[bad_ship_dates],
            "Ship Date",
            "Invalid Ship Date format (supported: M/D/YYYY, YYYY-MM-DD, MM-DD-YYYY).",
        )

    # VAL-04: Sales & Profit finite floats
    sales = pd.to_numeric(norm_cols["Sales"], errors="coerce")
    bad_sales = sales.isna() | ~np.isfinite(sales.fillna(0.0))
    if bad_sales.any():
        add_error(chunk.index[bad_sales], "Sales", "Sales must be a valid finite number.")

    profit = pd.to_numeric(norm_cols["Profit"], errors="coerce")
    bad_profit = profit.isna() | ~np.isfinite(profit.fillna(0.0))
    if bad_profit.any():
        add_error(chunk.index[bad_profit], "Profit", "Profit must be a valid finite number.")

    # VAL-04: Quantity must be finite integer
    qty_num = pd.to_numeric(norm_cols["Quantity"], errors="coerce")
    bad_qty = (
        qty_num.isna()
        | ~np.isfinite(qty_num.fillna(0.0))
        | ((qty_num.fillna(0.0) % 1) != 0)
    )
    if bad_qty.any():
        add_error(chunk.index[bad_qty], "Quantity", "Quantity must be a whole integer.")

    # VAL-04: Discount must be numeric in [0, 1]
    discount = pd.to_numeric(norm_cols["Discount"], errors="coerce")
    bad_disc_num = discount.isna() | ~np.isfinite(discount.fillna(0.0))
    if bad_disc_num.any():
        add_error(
            chunk.index[bad_disc_num],
            "Discount",
            "Discount must be a valid number between 0 and 1.",
        )
    bad_disc_range = (~bad_disc_num) & ((discount < 0.0) | (discount > 1.0))
    if bad_disc_range.any():
        add_error(
            chunk.index[bad_disc_range],
            "Discount",
            "Discount must be within [0, 1].",
        )

    if errors:
        return

    # Non-critical checks only proceed if chunk passed critical VAL-04 checks
    acc.row_count += len(chunk)

    # VAL-05: Missing/placeholder counts in descriptive columns
    for col in NON_CRITICAL_TEXT_COLS:
        miss_count = int(_is_placeholder_series(norm_cols[col]).sum())
        if miss_count:
            acc.missing_non_critical_counts[col] += miss_count

    # VAL-06: Date ordering & non-positive domain anomalies
    valid_ship_mask = (~ship_missing) & ship_dates.notna() & order_dates.notna()
    acc.ship_before_order_rows += int(
        (valid_ship_mask & (ship_dates < order_dates)).sum()
    )
    non_pos_sales = sales <= 0.0
    non_pos_qty = qty_num <= 0
    acc.non_positive_sales_rows += int(non_pos_sales.sum())
    acc.non_positive_qty_rows += int(non_pos_qty.sum())
    acc.non_positive_sales_or_qty_rows += int((non_pos_sales | non_pos_qty).sum())

    # VAL-07: Row ID missing/non-int/duplicate checks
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

    # Filter bounds metadata from validated chunk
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

    # VAL-07: Exact business duplicates (20 cols excluding Row ID), split lines, collisions & ZIPs
    biz_cols = [c for c in REQUIRED_COLUMNS if c != "Row ID"]
    row_tuples = zip(*(norm_cols[c].tolist() for c in biz_cols))
    for tup in row_tuples:
        digest = hashlib.blake2b(
            "\x1f".join(tup).encode("utf-8"), digest_size=16
        ).digest()
        acc.biz_row_hash_counts[digest] += 1

    order_ids = norm_cols["Order ID"].tolist()
    product_ids = norm_cols["Product ID"].tolist()
    product_names = norm_cols["Product Name"].tolist()
    customer_ids = norm_cols["Customer ID"].tolist()
    customer_names = norm_cols["Customer Name"].tolist()
    countries = norm_cols["Country"].tolist()
    cities = norm_cols["City"].tolist()
    zips = norm_cols["Postal Code"].tolist()

    for oid, pid, pname, cid, cname, country, city, zip_code in zip(
        order_ids,
        product_ids,
        product_names,
        customer_ids,
        customer_names,
        countries,
        cities,
        zips,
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


def validate_and_stage_csv(
    *,
    source_path: Path,
    original_filename: str,
    staging_dir: Path,
    cfg: Settings,
) -> ValidationOutcome:
    """Validate CSV streaming/chunked and stage normalized UTF-8 gzip payload without modifying source_path."""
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
    _check_header_and_structure(
        file_path=source_path,
        encoding_used=encoding_used,
        max_rows=cfg.max_rows,
    )

    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_gz_path = staging_dir / f"{uuid.uuid4().hex}.csv.gz"
    acc = _ValidationAccumulators()
    errors: list[dict[str, Any]] = []

    try:
        wrote_header = False
        with (
            pd.read_csv(
                source_path,
                encoding=encoding_used,
                dtype=str,
                keep_default_na=False,
                chunksize=cfg.chunksize,
            ) as reader,
            gzip.open(staged_gz_path, mode="wt", encoding="utf-8", newline="") as gz_fh,
        ):
            for chunk_idx, chunk in enumerate(reader):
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
                    start_row_index=chunk_idx * cfg.chunksize,
                    acc=acc,
                    errors=errors,
                )
                if errors:
                    raise ValidationAppError(
                        code="VALIDATION_FAILED",
                        message="CSV upload rejected due to critical validation errors.",
                        details=errors,
                    )

                chunk.to_csv(
                    gz_fh,
                    index=False,
                    header=not wrote_header,
                    lineterminator="\n",
                )
                wrote_header = True
                del chunk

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

        peak_rss_mb = max(
            peak_rss_mb, process.memory_info().rss / (1024 * 1024)
        )
        parse_time_ms = int((time.perf_counter() - start) * 1000)
        compressed_size_bytes = staged_gz_path.stat().st_size

        return ValidationOutcome(
            encoding_used=encoding_used,
            validation_status=validation_status,
            row_count=acc.row_count,
            parse_time_ms=parse_time_ms,
            peak_rss_mb=round(peak_rss_mb, 2),
            staged_gz_path=staged_gz_path,
            compressed_size_bytes=compressed_size_bytes,
            validation_summary=summary,
            warnings=warnings,
            filter_bounds=filter_bounds,
        )
    except Exception:
        staged_gz_path.unlink(missing_ok=True)
        raise
