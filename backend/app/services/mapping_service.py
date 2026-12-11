"""Deterministic Smart Column Mapping and PII-safe header probing (NF-01)."""

import csv
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ValidationAppError
from app.services.excel_ingestor import (
    EXCEL_FORMULA_ERRORS,
    detect_excel_format,
    inspect_excel_sheets_and_sample,
)
from app.services.validation_service import (
    MAX_FIELD_SIZE_BYTES,
    PII_SENSITIVE_COLUMNS,
    REQUIRED_COLUMNS,
    SUPPORTED_DATE_FORMATS,
    detect_csv_encoding,
    redact_text,
)

# Deterministic synonym & alias dictionary covering retail exports (no paid AI APIs)
CANONICAL_ALIASES: dict[str, tuple[str, ...]] = {
    "Row ID": ("row id", "rowid", "row_id", "line id", "line_no", "record id", "seq"),
    "Order ID": ("order id", "orderid", "order_id", "order no", "order number", "order_ref", "invoice id", "invoice no"),
    "Order Date": ("order date", "orderdate", "order_date", "transaction date", "sale date", "purchase date"),
    "Ship Date": ("ship date", "shipdate", "ship_date", "shipping date", "dispatch date", "delivery date"),
    "Ship Mode": ("ship mode", "shipmode", "ship_mode", "shipping mode", "delivery method", "carrier mode"),
    "Customer ID": ("customer id", "customerid", "customer_id", "cust id", "client id", "buyer id"),
    "Customer Name": ("customer name", "customername", "customer_name", "cust name", "client name", "buyer name"),
    "Segment": ("segment", "customer segment", "market segment", "buyer segment"),
    "Country": ("country", "country/region", "nation", "country_name"),
    "City": ("city", "town", "municipality"),
    "State": ("state", "province", "state/province", "region_state"),
    "Postal Code": ("postal code", "postalcode", "postal_code", "zip", "zip code", "zipcode", "postcode"),
    "Region": ("region", "sales region", "territory", "area"),
    "Product ID": ("product id", "productid", "product_id", "sku", "item id", "item code", "prod id"),
    "Category": ("category", "product category", "dept", "department"),
    "Sub-Category": ("sub-category", "subcategory", "sub_category", "sub category", "product subcategory"),
    "Product Name": ("product name", "productname", "product_name", "item name", "sku name", "description"),
    "Sales": ("sales", "revenue", "gross sales", "net sales", "total sales", "sales amount", "amount"),
    "Quantity": ("quantity", "qty", "units", "units sold", "order qty"),
    "Discount": ("discount", "disc", "discount rate", "discount pct", "discount_pct"),
    "Profit": ("profit", "net profit", "order profit", "line profit", "earnings", "gross profit"),
}

_DATE_COLS = frozenset({"Order Date", "Ship Date"})
_NUM_COLS = frozenset({"Sales", "Quantity", "Discount", "Profit", "Row ID"})
_PII_NAME_HINTS = (
    "customer",
    "client",
    "buyer",
    "city",
    "postal",
    "zip",
    "email",
    "e mail",
    "phone",
    "mobile",
    "address",
    "street",
)


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


_NORMALIZED_ALIASES: dict[str, frozenset[str]] = {
    canon: frozenset(_norm_token(alias) for alias in aliases)
    for canon, aliases in CANONICAL_ALIASES.items()
}


def _is_date_compatible(samples: list[str]) -> float:
    non_empty = [s.strip() for s in samples if s.strip()]
    if not non_empty:
        return 0.5
    ok = 0
    for s in non_empty[:20]:
        parsed = False
        for fmt in SUPPORTED_DATE_FORMATS:
            try:
                datetime.strptime(s, fmt)
                parsed = True
                break
            except ValueError:
                continue
        if parsed:
            ok += 1
    return ok / len(non_empty[:20])


def _is_numeric_compatible(canon_col: str, samples: list[str]) -> float:
    non_empty = [s.strip() for s in samples if s.strip()]
    if not non_empty:
        return 0.5
    ok = 0
    for s in non_empty[:20]:
        try:
            val = float(s)
        except ValueError:
            continue
        if canon_col == "Discount" and not (0.0 <= val <= 1.0):
            continue
        if canon_col == "Quantity" and not val.is_integer():
            continue
        ok += 1
    return ok / len(non_empty[:20])


def _score_pair(canon_col: str, src_col: str, sample_col_vals: list[str]) -> float:
    c_norm = _norm_token(canon_col)
    s_norm = _norm_token(src_col)
    if not s_norm:
        return 0.0

    if src_col.strip() == canon_col:
        name_score = 1.0
    elif s_norm == c_norm:
        name_score = 0.96
    elif s_norm in _NORMALIZED_ALIASES.get(canon_col, frozenset()):
        name_score = 0.88
    else:
        c_words = set(c_norm.split())
        s_words = set(s_norm.split())
        if not c_words or not s_words:
            name_score = 0.0
        else:
            jaccard = len(c_words & s_words) / len(c_words | s_words)
            name_score = 0.72 * jaccard if jaccard > 0 else 0.0

    if name_score == 0.0:
        return 0.0

    # Mild dtype/domain adjustment using bounded sample values
    if canon_col in _DATE_COLS:
        compat = _is_date_compatible(sample_col_vals)
        score = name_score * (0.75 + 0.25 * compat)
    elif canon_col in _NUM_COLS:
        compat = _is_numeric_compatible(canon_col, sample_col_vals)
        score = name_score * (0.75 + 0.25 * compat)
    else:
        score = name_score

    return round(min(1.0, score), 3)


def _probe_csv_sample(
    source_path: Path, *, max_sample_rows: int = 50
) -> tuple[str, list[str], list[list[str]]]:
    encoding_used = detect_csv_encoding(source_path)
    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_FIELD_SIZE_BYTES)
    try:
        with source_path.open("r", encoding=encoding_used, newline="") as fh:
            reader = csv.reader(fh)
            raw_header = next(reader, None)
            if not raw_header:
                raise ValidationAppError(
                    code="EMPTY_CSV",
                    message="Uploaded CSV file has no header row.",
                )
            headers = [c.lstrip("\ufeff").replace("\xa0", " ").strip() for c in raw_header]
            sample_rows: list[list[str]] = []
            for row in reader:
                padded = list(row[: len(headers)])
                while len(padded) < len(headers):
                    padded.append("")
                sample_rows.append(padded)
                if len(sample_rows) >= max_sample_rows:
                    break
            return encoding_used, headers, sample_rows
    except UnicodeDecodeError as exc:
        raise ValidationAppError(
            code="ENCODING_ERROR",
            message="Unable to decode CSV header/sample cleanly.",
        ) from exc
    except csv.Error as exc:
        raise BadRequestError(
            code="MALFORMED_CSV",
            message=f"Malformed CSV syntax encountered during header probe: {exc}",
        ) from exc
    finally:
        csv.field_size_limit(prev_limit)


def inspect_file_columns_and_sample(
    source_path: Path,
    *,
    original_filename: str,
    sheet_name: str | None,
    cfg: Settings,
) -> dict[str, Any]:
    """Inspect .csv, .xlsx, .xlsm, or .xls headers, sheets, deterministic mappings, and PII-safe preview."""
    lower = original_filename.strip().lower()
    excel_fmt = detect_excel_format(lower)
    if excel_fmt:
        file_format = excel_fmt
        sheets, selected_sheet, headers, sample_rows, formula_errors = inspect_excel_sheets_and_sample(
            source_path,
            file_format=excel_fmt,
            sheet_name=sheet_name,
            cfg=cfg,
        )
        encoding_used = "utf-8"
    elif lower.endswith(".csv"):
        file_format = "csv"
        encoding_used, headers, sample_rows = _probe_csv_sample(source_path)
        sheets = []
        selected_sheet = None
        formula_errors = []
    else:
        raise BadRequestError(
            code="UNSUPPORTED_FILE_TYPE",
            message="Only .csv, .xlsx, .xlsm, and .xls files are supported.",
        )

    # Column value vectors for dtype checks
    col_samples: dict[str, list[str]] = {
        h: [r[idx] if idx < len(r) else "" for r in sample_rows]
        for idx, h in enumerate(headers)
    }

    suggested_mapping: dict[str, str | None] = {}
    confidence: dict[str, float] = {}
    ambiguous_fields: list[str] = []
    used_sources: set[str] = set()

    # Exact canonical matches get priority first
    for canon_col in REQUIRED_COLUMNS:
        for h in headers:
            if h == canon_col and h not in used_sources:
                suggested_mapping[canon_col] = h
                confidence[canon_col] = 1.0
                used_sources.add(h)
                break

    # Pass 2: Global score-sorted greedy assignment across remaining pairs
    # so strong aliases (e.g. "Customer ID" -> "Client ID") are never stolen
    # by earlier columns sharing weak tokens like "ID".
    candidates: list[tuple[float, str, str]] = []
    per_canon_scores: dict[str, list[tuple[float, str]]] = {c: [] for c in REQUIRED_COLUMNS}
    for canon_col in REQUIRED_COLUMNS:
        if canon_col in suggested_mapping:
            continue
        for h in headers:
            if h in used_sources:
                continue
            sc = _score_pair(canon_col, h, col_samples.get(h, []))
            if sc >= 0.30:
                candidates.append((sc, canon_col, h))
                per_canon_scores[canon_col].append((sc, h))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    for sc, canon_col, h in candidates:
        if canon_col in suggested_mapping or h in used_sources:
            continue
        suggested_mapping[canon_col] = h
        confidence[canon_col] = sc
        used_sources.add(h)
        sorted_cands = sorted(per_canon_scores[canon_col], key=lambda x: (-x[0], x[1]))
        second_score = sorted_cands[1][0] if len(sorted_cands) > 1 else 0.0
        if sc < 0.70 or (second_score > 0.0 and (sc - second_score) < 0.15):
            ambiguous_fields.append(canon_col)

    for canon_col in REQUIRED_COLUMNS:
        if canon_col not in suggested_mapping:
            suggested_mapping[canon_col] = None
            confidence[canon_col] = 0.0

    missing_required_columns = [
        c for c in REQUIRED_COLUMNS if suggested_mapping.get(c) is None
    ]
    exact_canonical = (
        file_format == "csv"
        and len(headers) == len(REQUIRED_COLUMNS)
        and all(h == c for h, c in zip(headers, REQUIRED_COLUMNS))
    )

    requires_confirmation = (
        not exact_canonical
        or file_format == "xlsx"
        or len(ambiguous_fields) > 0
        or len(missing_required_columns) > 0
    )

    # PII-redacted sample preview (max 10 rows)
    pii_source_cols = {
        suggested_mapping[c]
        for c in PII_SENSITIVE_COLUMNS
        if suggested_mapping.get(c) is not None
    }
    for h in headers:
        lh = _norm_token(h)
        if any(hint in lh for hint in _PII_NAME_HINTS):
            pii_source_cols.add(h)

    preview_rows: list[dict[str, str]] = []
    for row in sample_rows[:10]:
        row_obj: dict[str, str] = {}
        for idx, h in enumerate(headers):
            val = row[idx] if idx < len(row) else ""
            if h in pii_source_cols and val.strip():
                row_obj[h] = "[REDACTED]"
            else:
                row_obj[h] = redact_text(val)[:120]
        preview_rows.append(row_obj)

    return {
        "file_format": file_format,
        "encoding_used": encoding_used,
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "source_columns": headers,
        "required_columns": list(REQUIRED_COLUMNS),
        "suggested_mapping": suggested_mapping,
        "confidence": confidence,
        "ambiguous_fields": ambiguous_fields,
        "missing_required_columns": missing_required_columns,
        "formula_errors_detected": formula_errors[:20],
        "requires_confirmation": requires_confirmation,
        "sample_rows": preview_rows,
    }


def parse_and_validate_column_mapping(
    raw_mapping_json: str,
    *,
    source_columns: list[str],
) -> dict[str, str | None]:
    """Parse user-confirmed column mapping JSON and reject duplicates/missing targets."""
    try:
        parsed = json.loads(raw_mapping_json)
    except json.JSONDecodeError as exc:
        raise ValidationAppError(
            code="INVALID_COLUMN_MAPPING",
            message="column_mapping must be valid JSON.",
        ) from exc

    if not isinstance(parsed, dict):
        raise ValidationAppError(
            code="INVALID_COLUMN_MAPPING",
            message="column_mapping must be a JSON object mapping canonical columns to source headers.",
        )

    src_set = set(source_columns)
    normalized: dict[str, str | None] = {}
    used_sources: dict[str, str] = {}

    for canon_col in REQUIRED_COLUMNS:
        src = parsed.get(canon_col)
        if canon_col == "Row ID" and (src is None or src == "" or src == "__AUTO__"):
            normalized[canon_col] = "__AUTO__"
            continue
        if not isinstance(src, str) or not src.strip():
            raise ValidationAppError(
                code="MISSING_REQUIRED_MAPPING",
                message=f"Required column '{canon_col}' must be mapped to a source column.",
            )
        src_clean = src.strip()
        if src_clean not in src_set:
            raise ValidationAppError(
                code="UNKNOWN_SOURCE_COLUMN",
                message=f"Mapped source column '{src_clean}' for '{canon_col}' does not exist in uploaded file.",
            )
        if src_clean in used_sources:
            raise ValidationAppError(
                code="DUPLICATE_COLUMN_MAPPING",
                message=(
                    f"Source column '{src_clean}' cannot be mapped to both "
                    f"'{used_sources[src_clean]}' and '{canon_col}'."
                ),
            )
        used_sources[src_clean] = canon_col
        normalized[canon_col] = src_clean

    return normalized


def rewrite_csv_with_mapping(
    source_path: Path,
    *,
    output_csv_path: Path,
    column_mapping: dict[str, str | None],
    max_rows: int,
) -> tuple[str, list[str]]:
    """Stream source CSV into canonical 21-column UTF-8 CSV using confirmed column_mapping."""
    encoding_used, headers, _ = _probe_csv_sample(source_path, max_sample_rows=1)
    validated_map = column_mapping
    src_index = {h: idx for idx, h in enumerate(headers)}
    output_csv_path.parent.mkdir(parents=True, exist_ok=True)

    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_FIELD_SIZE_BYTES)
    try:
        with (
            source_path.open("r", encoding=encoding_used, newline="") as in_fh,
            output_csv_path.open("w", encoding="utf-8", newline="") as out_fh,
        ):
            reader = csv.reader(in_fh)
            next(reader, None)  # skip original header
            writer = csv.writer(out_fh, lineterminator="\n")
            writer.writerow(REQUIRED_COLUMNS)

            row_count = 0
            for raw_row in reader:
                row_count += 1
                if row_count > max_rows:
                    raise ValidationAppError(
                        code="ROW_LIMIT_EXCEEDED",
                        message=f"CSV exceeds maximum supported {max_rows:,} rows.",
                    )
                out_row: list[str] = []
                for canon_col in REQUIRED_COLUMNS:
                    mapped_src = validated_map.get(canon_col)
                    if mapped_src == "__AUTO__":
                        out_row.append(str(row_count))
                    else:
                        idx = src_index[mapped_src]  # type: ignore[index]
                        out_row.append(raw_row[idx] if idx < len(raw_row) else "")
                writer.writerow(out_row)

        if row_count == 0:
            raise ValidationAppError(
                code="EMPTY_CSV",
                message="Uploaded CSV contains no data rows.",
            )
        return encoding_used, headers
    finally:
        csv.field_size_limit(prev_limit)
