"""Privacy-safe, formula-neutralized streaming CSV and JSON export service (Phase 6)."""

from collections.abc import Iterator
import csv
from datetime import datetime, timezone
import gzip
from io import StringIO, TextIOWrapper
import json
from typing import Any

import pandas as pd

from app.api.schemas.analytics import FilterState
from app.core.concurrency import ConcurrencyGuards
from app.db.models import DatasetSession
from app.services.analytics_service import apply_filters, compute_dashboard
from app.services.blob_store import DatasetBlobStore
from app.services.cleaning_service import CLEANED_ALL_COLUMNS
from app.services.session_store import SessionStore
from app.services.validation_service import REQUIRED_COLUMNS

EXPORT_CHUNK_ROWS = 5_000
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_NUMERIC_COLUMNS = frozenset(
    {
        "Row ID",
        "Sales",
        "Quantity",
        "Discount",
        "Profit",
        "_row_seq",
        "shipping_lead_time_days",
        "is_exact_business_duplicate",
        "is_split_order_line",
        "is_non_positive_sale_or_qty",
        "has_product_id_collision",
        "has_product_name_collision",
    }
)


def neutralize_export_string(value: Any) -> str:
    """Prefix string values starting with formula characters while leaving blanks safe."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def _format_cell_for_csv(col_name: str, value: Any) -> Any:
    if col_name in ("Order Date", "Ship Date"):
        if pd.isna(value) or value == "":
            return ""
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d")
        return str(value)
    if col_name in _NUMERIC_COLUMNS:
        if pd.isna(value) or value == "":
            return ""
        return value
    if pd.isna(value):
        return ""
    return neutralize_export_string(value)


def stream_filtered_csv(
    *,
    dataset: DatasetSession,
    filters: FilterState,
    session_store: SessionStore,
    concurrency: ConcurrencyGuards,
) -> Iterator[bytes]:
    """Stream filtered CSV rows in 5,000-row chunks with formula neutralization."""

    def generate() -> Iterator[bytes]:
        with concurrency.acquire("analytics"):
            with session_store.pin_dataset(
                dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
            ) as df:
                filtered = apply_filters(df, filters)
                export_cols = list(REQUIRED_COLUMNS) + [
                    "is_exact_business_duplicate",
                    "duplicate_group_id",
                    "is_split_order_line",
                    "is_non_positive_sale_or_qty",
                ]
                buf = StringIO()
                writer = csv.writer(buf, lineterminator="\r\n")
                writer.writerow(export_cols)
                yield buf.getvalue().encode("utf-8")
                buf.seek(0)
                buf.truncate(0)

                total = len(filtered)
                for start in range(0, total, EXPORT_CHUNK_ROWS):
                    chunk = filtered.iloc[start : start + EXPORT_CHUNK_ROWS]
                    col_lists = [
                        [_format_cell_for_csv(col, val) for val in chunk[col].tolist()]
                        for col in export_cols
                    ]
                    writer.writerows(zip(*col_lists))
                    yield buf.getvalue().encode("utf-8")
                    buf.seek(0)
                    buf.truncate(0)

    return generate()


def build_filtered_json_summary(
    *,
    dataset: DatasetSession,
    filters: FilterState,
    trend_granularity: str,
    session_store: SessionStore,
    concurrency: ConcurrencyGuards,
    blob_store: DatasetBlobStore | None = None,
) -> bytes:
    """Build privacy-safe JSON analytics summary aligned identically with /dashboard."""
    with concurrency.acquire("analytics"):
        with session_store.pin_dataset(
            dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
        ) as df:
            dashboard = compute_dashboard(
                df,
                dataset_id=dataset.dataset_id,
                filters=filters,
                trend_granularity=trend_granularity,
            )

    generated_at = datetime.now(timezone.utc).isoformat()
    lineage: list[dict[str, Any]] = []
    data_health: dict[str, Any] | None = None
    if blob_store is not None:
        try:
            meta = json.loads(blob_store.get_bytes(f"{dataset.blob_key}/metadata.json").decode("utf-8"))
            lineage = list(meta.get("lineage") or [])
            data_health = meta.get("data_health")
        except Exception:  # noqa: BLE001
            lineage = []

    lineage.append(
        {
            "stage": "export",
            "label": "Filtered Analytics Export",
            "timestamp": generated_at,
            "details": {
                "duplicate_mode": filters.duplicate_mode,
                "filtered_row_count": dashboard.get("row_count", 0),
                "filter_echo": dashboard.get("filter_echo", {}),
                "formula_neutralized": True,
            },
        }
    )

    payload: dict[str, Any] = {
        "dataset_id": str(dataset.dataset_id),
        "display_name": dataset.display_name,
        "source_type": dataset.source_type,
        "encoding_used": dataset.encoding_used,
        "generated_at": generated_at,
        "data_health": data_health,
        "lineage": lineage,
        **{k: v for k, v in dashboard.items() if k != "dataset_id"},
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def stream_cleaned_dataset_csv(
    *,
    dataset: DatasetSession,
    blob_store: DatasetBlobStore,
) -> Iterator[bytes]:
    """Stream full unfiltered cleaned CSV directly from cleaned.csv.gz in O(1) memory."""
    cleaned_key = f"{dataset.blob_key}/cleaned.csv.gz"
    bin_stream = blob_store.open_binary_stream(cleaned_key)

    def generate() -> Iterator[bytes]:
        with bin_stream:
            with gzip.GzipFile(fileobj=bin_stream, mode="rb") as gz_stream:
                with TextIOWrapper(gz_stream, encoding="utf-8", newline="") as text_stream:
                    reader = csv.reader(text_stream)
                    header = next(reader, list(CLEANED_ALL_COLUMNS))
                    str_col_indices = {
                        idx for idx, col_name in enumerate(header) if col_name not in _NUMERIC_COLUMNS
                    }

                    buf = StringIO()
                    writer = csv.writer(buf, lineterminator="\r\n")
                    writer.writerow(header)
                    yield buf.getvalue().encode("utf-8")
                    buf.seek(0)
                    buf.truncate(0)

                    batch = 0
                    for row in reader:
                        safe_row = [
                            neutralize_export_string(val) if idx in str_col_indices else val
                            for idx, val in enumerate(row)
                        ]
                        writer.writerow(safe_row)
                        batch += 1
                        if batch >= EXPORT_CHUNK_ROWS:
                            yield buf.getvalue().encode("utf-8")
                            buf.seek(0)
                            buf.truncate(0)
                            batch = 0

                    if batch > 0:
                        yield buf.getvalue().encode("utf-8")

    return generate()
