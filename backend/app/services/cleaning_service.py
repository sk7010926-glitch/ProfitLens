"""Non-destructive data cleaning engine implementing DC-01..DC-07 (Phase 6)."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import hashlib
from pathlib import Path
from typing import Any
import uuid

import numpy as np
import pandas as pd

from app.core.config import Settings
from app.services.validation_service import (
    NULL_PLACEHOLDERS,
    REQUIRED_COLUMNS,
    SUPPORTED_DATE_FORMATS,
)

CLEANED_EXTRA_COLUMNS: tuple[str, ...] = (
    "_row_seq",
    "shipping_lead_time_days",
    "is_exact_business_duplicate",
    "duplicate_group_id",
    "is_split_order_line",
    "is_non_positive_sale_or_qty",
    "has_product_id_collision",
    "has_product_name_collision",
)

CLEANED_ALL_COLUMNS: tuple[str, ...] = REQUIRED_COLUMNS + CLEANED_EXTRA_COLUMNS

# Used during SessionStore typed re-hydration so leading ZIP zeros and memory bounds are preserved
CLEANED_CSV_DTYPES: dict[str, str] = {
    "Row ID": "string",
    "Order ID": "string",
    "Order Date": "string",
    "Ship Date": "string",
    "Ship Mode": "category",
    "Customer ID": "string",
    "Customer Name": "string",
    "Segment": "category",
    "Country": "category",
    "City": "string",
    "State": "category",
    "Postal Code": "string",
    "Region": "category",
    "Product ID": "string",
    "Category": "category",
    "Sub-Category": "category",
    "Product Name": "string",
    "Sales": "float64",
    "Quantity": "int32",
    "Discount": "float64",
    "Profit": "float64",
    "_row_seq": "int32",
    "shipping_lead_time_days": "float32",
    "is_exact_business_duplicate": "bool",
    "duplicate_group_id": "string",
    "is_split_order_line": "bool",
    "is_non_positive_sale_or_qty": "bool",
    "has_product_id_collision": "bool",
    "has_product_name_collision": "bool",
}

_TEXT_DEFAULT_UNKNOWN_COLS: tuple[str, ...] = (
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


@dataclass
class CleaningOutcome:
    """Cleaned dataset artifact path, compressed size, and detailed before/after summary."""

    staged_cleaned_gz_path: Path
    cleaned_compressed_size_bytes: int
    cleaning_summary: dict[str, Any]


def _parse_dates_multi(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in SUPPORTED_DATE_FORMATS:
        rem = parsed.isna() & (cleaned != "")
        if not rem.any():
            break
        parsed.loc[rem] = pd.to_datetime(cleaned[rem], format=fmt, errors="coerce")
    return parsed


def _biz_digest(row_values: tuple[str, ...]) -> bytes:
    return hashlib.blake2b("\x1f".join(row_values).encode("utf-8"), digest_size=16).digest()


def _clean_text_series(
    raw_series: pd.Series, *, default_unknown: bool
) -> tuple[pd.Series, int, int, int]:
    """Replace 0xA0, trim whitespace, and optionally default missing/placeholder text to Unknown."""
    s = raw_series.astype(str)
    nbsp_count = int(s.str.count("\u00a0").sum())
    s_norm = s.str.replace("\u00a0", " ", regex=False).str.strip()
    ws_modified = int((s_norm != s).sum())

    missing_defaulted = 0
    if default_unknown:
        miss_mask = s_norm.str.lower().isin(NULL_PLACEHOLDERS)
        missing_defaulted = int(miss_mask.sum())
        if missing_defaulted:
            s_norm = s_norm.where(~miss_mask, "Unknown")

    return s_norm, ws_modified, nbsp_count, missing_defaulted


def clean_and_stage_csv(
    *,
    staged_source_gz_path: Path,
    staging_dir: Path,
    cfg: Settings,
) -> CleaningOutcome:
    """Apply DC-01..DC-07 non-destructively in bounded chunks and write cleaned.csv.gz."""
    biz_cols = [c for c in REQUIRED_COLUMNS if c != "Row ID"]

    # Pass 1: Gather cross-chunk duplicate hashes, split order-products, and product collisions
    biz_hash_counts: Counter[bytes] = Counter()
    order_product_counts: Counter[tuple[str, str]] = Counter()
    product_id_names: dict[str, set[str]] = defaultdict(set)
    product_name_ids: dict[str, set[str]] = defaultdict(set)

    with pd.read_csv(
        staged_source_gz_path,
        compression="gzip",
        encoding="utf-8",
        dtype=str,
        keep_default_na=False,
        chunksize=cfg.chunksize,
    ) as reader:
        for chunk in reader:
            cleaned_cols: dict[str, list[str]] = {}
            for col in REQUIRED_COLUMNS:
                default_unk = col in _TEXT_DEFAULT_UNKNOWN_COLS
                s_norm, _, _, _ = _clean_text_series(chunk[col], default_unknown=default_unk)
                if col == "Postal Code":
                    # Apply ZIP normalization key consistently before duplicate hash check
                    country_s, _, _, _ = _clean_text_series(chunk["Country"], default_unknown=True)
                    us_mask = (country_s == "United States") & s_norm.str.fullmatch(r"\d{1,4}")
                    s_norm = s_norm.where(~us_mask, s_norm.str.zfill(5))
                cleaned_cols[col] = s_norm.tolist()

            for row_vals in zip(*(cleaned_cols[c] for c in biz_cols)):
                biz_hash_counts[_biz_digest(row_vals)] += 1

            for oid, pid, pname in zip(
                cleaned_cols["Order ID"],
                cleaned_cols["Product ID"],
                cleaned_cols["Product Name"],
            ):
                order_product_counts[(oid, pid)] += 1
                if pid and pname and pname != "Unknown":
                    product_id_names[pid].add(pname)
                    product_name_ids[pname].add(pid)
            del chunk

    # Assign deterministic duplicate group IDs only to hashes appearing >= 2 times
    dup_group_ids: dict[bytes, str] = {}
    for idx, (digest, count) in enumerate(
        ((h, c) for h, c in biz_hash_counts.items() if c > 1), start=1
    ):
        dup_group_ids[digest] = f"dup-{idx}"

    multi_name_pids = frozenset(pid for pid, names in product_id_names.items() if len(names) > 1)
    multi_id_pnames = frozenset(pname for pname, ids in product_name_ids.items() if len(ids) > 1)

    # Pass 2: Stream cleaned chunks cleanly to staged cleaned.csv.gz
    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_cleaned_gz = staging_dir / f"{uuid.uuid4().hex}_cleaned.csv.gz"

    seen_dup_groups: set[str] = set()
    seen_row_ids: set[int] = set()

    total_rows = 0
    postal_codes_padded = 0
    whitespace_cells_normalized = 0
    non_breaking_spaces_replaced = 0
    missing_text_defaulted_unknown = 0
    missing_ship_date_rows = 0
    row_id_warnings = 0
    non_positive_sales_or_qty_rows = 0
    ship_before_order_rows = 0
    exact_dup_rows_flagged = 0
    split_order_product_line_count = 0

    try:
        wrote_header = False
        row_seq_cursor = 0
        with (
            pd.read_csv(
                staged_source_gz_path,
                compression="gzip",
                encoding="utf-8",
                dtype=str,
                keep_default_na=False,
                chunksize=cfg.chunksize,
            ) as reader,
            gzip.open(staged_cleaned_gz, mode="wt", encoding="utf-8", newline="") as gz_fh,
        ):
            for chunk in reader:
                chunk_len = len(chunk)
                total_rows += chunk_len
                out = pd.DataFrame(index=chunk.index)

                for col in REQUIRED_COLUMNS:
                    default_unk = col in _TEXT_DEFAULT_UNKNOWN_COLS
                    s_norm, ws_mod, nbsp_mod, miss_unk = _clean_text_series(
                        chunk[col], default_unknown=default_unk
                    )
                    whitespace_cells_normalized += ws_mod
                    non_breaking_spaces_replaced += nbsp_mod
                    missing_text_defaulted_unknown += miss_unk
                    out[col] = s_norm

                # DC-03: 5-digit string US Postal Code padding
                us_zip_mask = (out["Country"] == "United States") & out["Postal Code"].str.fullmatch(r"\d{1,4}")
                postal_codes_padded += int(us_zip_mask.sum())
                out["Postal Code"] = out["Postal Code"].where(
                    ~us_zip_mask, out["Postal Code"].str.zfill(5)
                )

                # DC-05: Compute exact business duplicate & split flags BEFORE date/numeric reformatting
                # so the normalized string tuples match Pass 1 digests identically.
                is_dup_flags: list[bool] = []
                dup_grp_vals: list[str] = []
                is_split_flags: list[bool] = []
                for row_vals, oid, pid in zip(
                    zip(*(out[c].tolist() for c in biz_cols)),
                    out["Order ID"].tolist(),
                    out["Product ID"].tolist(),
                ):
                    digest = _biz_digest(row_vals)
                    grp_id = dup_group_ids.get(digest, "")
                    if grp_id:
                        dup_grp_vals.append(grp_id)
                        if grp_id in seen_dup_groups:
                            is_dup_flags.append(True)
                            exact_dup_rows_flagged += 1
                            is_split_flags.append(False)
                        else:
                            seen_dup_groups.add(grp_id)
                            is_dup_flags.append(False)
                            is_split_flags.append(False)
                    else:
                        dup_grp_vals.append("")
                        is_dup_flags.append(False)
                        is_split = order_product_counts[(oid, pid)] > 1
                        if is_split:
                            split_order_product_line_count += 1
                        is_split_flags.append(is_split)

                # DC-04: Row ID warning check + internal sequential _row_seq
                rid_raw = out["Row ID"]
                rid_num = pd.to_numeric(rid_raw, errors="coerce")
                rid_bad = (
                    rid_raw.str.lower().isin(NULL_PLACEHOLDERS)
                    | rid_num.isna()
                    | ~np.isfinite(rid_num.fillna(0.0))
                    | ((rid_num.fillna(0.0) % 1) != 0)
                )
                row_id_warnings += int(rid_bad.sum())
                for val in rid_num[~rid_bad].astype("int64"):
                    iv = int(val)
                    if iv in seen_row_ids:
                        row_id_warnings += 1
                    else:
                        seen_row_ids.add(iv)

                out["_row_seq"] = np.arange(
                    row_seq_cursor, row_seq_cursor + chunk_len, dtype=np.int32
                )
                row_seq_cursor += chunk_len

                # DC-04: Dates + shipping lead time (preserve missing Ship Date as NaN/unavailable)
                order_dt = _parse_dates_multi(out["Order Date"])
                ship_miss = out["Ship Date"].str.lower().isin(NULL_PLACEHOLDERS)
                missing_ship_date_rows += int(ship_miss.sum())
                ship_dt = _parse_dates_multi(out["Ship Date"])
                ship_dt = ship_dt.where(~ship_miss, pd.NaT)

                valid_ship = ship_dt.notna() & order_dt.notna()
                ship_before_order_rows += int((valid_ship & (ship_dt < order_dt)).sum())
                lead_days = (ship_dt - order_dt).dt.days.astype("float64")
                lead_days = lead_days.where(valid_ship, np.nan)

                out["Order Date"] = order_dt.dt.strftime("%Y-%m-%d")
                out["Ship Date"] = ship_dt.dt.strftime("%Y-%m-%d").fillna("")
                out["shipping_lead_time_days"] = lead_days

                # Numeric types (never invent missing values)
                sales = pd.to_numeric(out["Sales"], errors="raise").astype("float64")
                qty = pd.to_numeric(out["Quantity"], errors="raise").astype("int32")
                disc = pd.to_numeric(out["Discount"], errors="raise").astype("float64")
                profit = pd.to_numeric(out["Profit"], errors="raise").astype("float64")
                out["Sales"] = sales
                out["Quantity"] = qty
                out["Discount"] = disc
                out["Profit"] = profit

                non_pos_mask = (sales <= 0.0) | (qty <= 0)
                non_positive_sales_or_qty_rows += int(non_pos_mask.sum())
                out["is_non_positive_sale_or_qty"] = non_pos_mask.to_numpy(dtype=bool)

                # DC-05: Assign exact business duplicate & split flags computed above
                out["is_exact_business_duplicate"] = np.array(is_dup_flags, dtype=bool)
                out["duplicate_group_id"] = dup_grp_vals
                out["is_split_order_line"] = np.array(is_split_flags, dtype=bool)

                # DC-06: Product ID <-> Name collision flags
                out["has_product_id_collision"] = out["Product ID"].isin(multi_name_pids)
                out["has_product_name_collision"] = out["Product Name"].isin(multi_id_pnames)

                out.to_csv(
                    gz_fh,
                    index=False,
                    header=not wrote_header,
                    lineterminator="\n",
                )
                wrote_header = True
                del chunk, out

        split_pair_count = max(
            0,
            sum(1 for c in order_product_counts.values() if c > 1) - len(dup_group_ids),
        )
        cleaning_summary = {
            "postal_codes_padded": postal_codes_padded,
            "whitespace_cells_normalized": whitespace_cells_normalized,
            "non_breaking_spaces_replaced": non_breaking_spaces_replaced,
            "missing_text_defaulted_unknown": missing_text_defaulted_unknown,
            "missing_ship_date_rows": missing_ship_date_rows,
            "row_id_warnings": row_id_warnings,
            "exact_business_duplicate_pairs": len(dup_group_ids),
            "exact_business_duplicate_rows_flagged": exact_dup_rows_flagged,
            "split_order_product_pairs": split_pair_count,
            "product_id_multi_name_count": len(multi_name_pids),
            "product_name_multi_id_count": len(multi_id_pnames),
            "non_positive_sales_or_qty_rows": non_positive_sales_or_qty_rows,
            "ship_before_order_rows": ship_before_order_rows,
            "before_after": {
                "rows_before": total_rows,
                "rows_after": total_rows,
                "rows_deleted": 0,
                "short_us_postal_codes_before": postal_codes_padded,
                "short_us_postal_codes_after": 0,
                "whitespace_cells_before": whitespace_cells_normalized,
                "whitespace_cells_after": 0,
                "non_breaking_spaces_before": non_breaking_spaces_replaced,
                "non_breaking_spaces_after": 0,
                "missing_text_cells_before": missing_text_defaulted_unknown,
                "missing_text_cells_defaulted_unknown": missing_text_defaulted_unknown,
                "exact_duplicate_rows_flagged": exact_dup_rows_flagged,
            },
        }
        return CleaningOutcome(
            staged_cleaned_gz_path=staged_cleaned_gz,
            cleaned_compressed_size_bytes=staged_cleaned_gz.stat().st_size,
            cleaning_summary=cleaning_summary,
        )
    except Exception:
        staged_cleaned_gz.unlink(missing_ok=True)
        raise


def compute_data_health_score(
    validation_summary: dict[str, Any],
    cleaning_summary: dict[str, Any] | None,
    *,
    row_count: int,
    encoding_used: str,
) -> dict[str, Any]:
    """Compute explainable 0-100 data health score from existing summary counters (FU-01)."""
    rows = max(int(row_count or 0), 1)
    cs = cleaning_summary or {}
    ba = cs.get("before_after") or {}

    missing_text = int(validation_summary.get("missing_text_cells_total", 0))
    missing_ship = int(validation_summary.get("missing_ship_date_rows", 0))
    ws_edge = int(validation_summary.get("whitespace_cells_with_edge_spaces", 0))
    nbsp_cnt = int(validation_summary.get("non_breaking_spaces_detected", 0))
    zip_pad = int(validation_summary.get("postal_codes_needing_padding", 0))
    dup_extra = int(validation_summary.get("exact_business_duplicate_extra_rows", 0))
    row_id_warns = int(validation_summary.get("row_id_warnings", 0))
    pid_col = int(validation_summary.get("product_id_multi_name_count", 0))
    pname_col = int(validation_summary.get("product_name_multi_id_count", 0))
    cust_col = int(validation_summary.get("customer_id_multi_name_count", 0))
    non_pos = int(validation_summary.get("non_positive_sales_or_qty_rows", 0))
    ship_before = int(validation_summary.get("ship_before_order_rows", 0))

    # Original dataset quality across 4 equal 25% pillars
    text_miss_rate = missing_text / float(rows * 11)
    ship_miss_rate = missing_ship / float(rows)
    completeness_orig = max(0.0, 100.0 - (text_miss_rate * 250.0 + ship_miss_rate * 100.0))

    enc_penalty = 5.0 if encoding_used == "cp1252" else 0.0
    hygiene_rate = (ws_edge + nbsp_cnt + zip_pad) / float(rows)
    encoding_hygiene_orig = max(0.0, 100.0 - enc_penalty - min(95.0, hygiene_rate * 100.0))

    dup_rate = dup_extra / float(rows)
    row_id_rate = row_id_warns / float(rows)
    collision_penalty = min(40.0, ((pid_col + pname_col + cust_col) / float(rows)) * 300.0)
    key_integrity = max(
        0.0, 100.0 - min(40.0, dup_rate * 200.0) - min(20.0, row_id_rate * 100.0) - collision_penalty
    )

    domain_rate = (non_pos + ship_before) / float(rows)
    domain_validity = max(0.0, 100.0 - min(100.0, domain_rate * 200.0))

    overall_orig = round(
        (completeness_orig + encoding_hygiene_orig + key_integrity + domain_validity) / 4.0,
        1,
    )

    # Post-cleaning score preserves unresolved Ship Dates, duplicates, collisions & domain flags
    completeness_clean = max(0.0, 100.0 - (ship_miss_rate * 100.0))
    encoding_hygiene_clean = (
        100.0
        if ba.get("short_us_postal_codes_after", 0) == 0
        and ba.get("whitespace_cells_after", 0) == 0
        and ba.get("non_breaking_spaces_after", 0) == 0
        else encoding_hygiene_orig
    )
    cleaned_overall = round(
        (completeness_clean + encoding_hygiene_clean + key_integrity + domain_validity) / 4.0,
        1,
    )

    def _grade(score: float) -> str:
        if score >= 90.0:
            return "Excellent"
        if score >= 75.0:
            return "Good"
        if score >= 55.0:
            return "Fair"
        return "Needs Attention"

    return {
        "overall_score": overall_orig,
        "cleaned_score": cleaned_overall,
        "grade": _grade(overall_orig),
        "cleaned_grade": _grade(cleaned_overall),
        "formula_weights": {
            "completeness": 0.25,
            "encoding_hygiene": 0.25,
            "key_integrity": 0.25,
            "domain_validity": 0.25,
        },
        "sub_scores": {
            "completeness": round(completeness_orig, 1),
            "encoding_hygiene": round(encoding_hygiene_orig, 1),
            "key_integrity": round(key_integrity, 1),
            "domain_validity": round(domain_validity, 1),
        },
        "cleaned_sub_scores": {
            "completeness": round(completeness_clean, 1),
            "encoding_hygiene": round(encoding_hygiene_clean, 1),
            "key_integrity": round(key_integrity, 1),
            "domain_validity": round(domain_validity, 1),
        },
        "deductions": {
            "missing_text_cells_total": missing_text,
            "missing_ship_date_rows": missing_ship,
            "cp1252_fallback": encoding_used == "cp1252",
            "whitespace_cells_with_edge_spaces": ws_edge,
            "non_breaking_spaces_detected": nbsp_cnt,
            "postal_codes_needing_padding": zip_pad,
            "exact_business_duplicate_extra_rows": dup_extra,
            "row_id_warnings": row_id_warns,
            "identifier_collisions_total": pid_col + pname_col + cust_col,
            "non_positive_sales_or_qty_rows": non_pos,
            "ship_before_order_rows": ship_before,
        },
        "note": (
            "Measures structural data quality only, not financial profitability. "
            "Post-cleaning score improves after encoding, whitespace, NBSP, and ZIP normalization; "
            "business duplicates, identifier collisions, and domain anomalies remain flagged transparently."
        ),
    }
