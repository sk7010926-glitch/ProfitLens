"""Bounded LRU DataFrame cache with active-reader pins and typed re-hydration."""

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import gzip
import threading
import uuid

import pandas as pd

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.services.blob_store import DatasetBlobStore
from app.services.cleaning_service import CLEANED_CSV_DTYPES

# Keep string/category columns immune to Pandas default NA coercion on re-hydration
_REHYDRATE_DTYPES: dict[str, str] = {
    **CLEANED_CSV_DTYPES,
    "shipping_lead_time_days": "string",
}


@dataclass
class CachedDatasetEntry:
    """In-memory cleaned DataFrame tracked by memory footprint and reader pins."""

    dataset_id: uuid.UUID
    blob_key: str
    df: pd.DataFrame
    memory_bytes: int
    active_readers: int = 0
    pending_delete: bool = False


class SessionStore:
    """Thread-safe bounded LRU DataFrame cache backed by DatasetBlobStore."""

    def __init__(self, *, cfg: Settings, blob_store: DatasetBlobStore) -> None:
        self.cfg = cfg
        self.blob_store = blob_store
        self._lock = threading.Lock()
        self._cache: OrderedDict[uuid.UUID, CachedDatasetEntry] = OrderedDict()

    @property
    def cache_count(self) -> int:
        with self._lock:
            return len(self._cache)

    @property
    def total_memory_bytes(self) -> int:
        with self._lock:
            return sum(entry.memory_bytes for entry in self._cache.values())

    def snapshot_stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "cached_datasets": len(self._cache),
                "total_memory_bytes": sum(e.memory_bytes for e in self._cache.values()),
                "total_active_readers": sum(e.active_readers for e in self._cache.values()),
            }

    def rehydrate_dataframe(self, blob_key: str) -> pd.DataFrame:
        """Load cleaned.csv.gz from DatasetBlobStore using exact typed schema."""
        cleaned_key = f"{blob_key}/cleaned.csv.gz"
        try:
            bin_stream = self.blob_store.open_binary_stream(cleaned_key)
        except FileNotFoundError as exc:
            raise NotFoundError(
                code="SESSION_NOT_FOUND",
                message="Cleaned dataset storage artifact is unavailable. Please reload or upload again.",
            ) from exc

        with bin_stream:
            with gzip.GzipFile(fileobj=bin_stream, mode="rb") as gz_stream:
                df = pd.read_csv(
                    gz_stream,
                    encoding="utf-8",
                    dtype=_REHYDRATE_DTYPES,
                    keep_default_na=False,
                    low_memory=False,
                )

        # Normalize optional/typed columns cleanly after zero-NA CSV load
        df["Order Date"] = pd.to_datetime(
            df["Order Date"], format="%Y-%m-%d", errors="raise", cache=True
        )
        df["Ship Date"] = pd.to_datetime(
            df["Ship Date"],
            format="%Y-%m-%d",
            errors="coerce",
            cache=True,
        )
        df["shipping_lead_time_days"] = pd.to_numeric(
            df["shipping_lead_time_days"], errors="coerce"
        ).astype("float32")
        return df

    def _evict_unpinned_lru(self, incoming_bytes: int) -> None:
        max_datasets = max(1, self.cfg.max_memory_datasets)
        max_cache_bytes = self.cfg.max_cache_memory_mb * 1024 * 1024

        # Evict oldest unpinned entries while count >= max_datasets or memory exceeds cap
        for key in list(self._cache.keys()):
            current_bytes = sum(e.memory_bytes for e in self._cache.values())
            if len(self._cache) < max_datasets and (current_bytes + incoming_bytes) <= max_cache_bytes:
                break
            entry = self._cache[key]
            if entry.active_readers == 0:
                self._cache.pop(key, None)

        # Second pass strictly enforcing cache count/memory ceiling on unpinned entries
        while len(self._cache) >= max_datasets:
            evicted = False
            for key in list(self._cache.keys()):
                if self._cache[key].active_readers == 0:
                    self._cache.pop(key, None)
                    evicted = True
                    break
            if not evicted:
                break

    @contextmanager
    def pin_dataset(self, *, dataset_id: uuid.UUID, blob_key: str) -> Iterator[pd.DataFrame]:
        """Acquire a pinned immutable DataFrame snapshot, re-hydrating from storage on cache miss."""
        entry: CachedDatasetEntry | None = None
        with self._lock:
            existing = self._cache.get(dataset_id)
            if existing is not None:
                if existing.pending_delete:
                    raise NotFoundError(
                        code="SESSION_NOT_FOUND",
                        message="Dataset session is being deleted.",
                    )
                existing.active_readers += 1
                self._cache.move_to_end(dataset_id)
                entry = existing

        if entry is None:
            df = self.rehydrate_dataframe(blob_key)
            mem_bytes = int(df.memory_usage(deep=True).sum())
            with self._lock:
                # Re-check in case another thread populated while we decoded
                existing = self._cache.get(dataset_id)
                if existing is not None:
                    if existing.pending_delete:
                        raise NotFoundError(
                            code="SESSION_NOT_FOUND",
                            message="Dataset session is being deleted.",
                        )
                    existing.active_readers += 1
                    self._cache.move_to_end(dataset_id)
                    entry = existing
                else:
                    self._evict_unpinned_lru(mem_bytes)
                    entry = CachedDatasetEntry(
                        dataset_id=dataset_id,
                        blob_key=blob_key,
                        df=df,
                        memory_bytes=mem_bytes,
                        active_readers=1,
                    )
                    self._cache[dataset_id] = entry

        try:
            yield entry.df
        finally:
            with self._lock:
                tracked = self._cache.get(dataset_id)
                if tracked is not None:
                    tracked.active_readers = max(0, tracked.active_readers - 1)
                    if tracked.pending_delete and tracked.active_readers == 0:
                        self._cache.pop(dataset_id, None)

    def mark_for_delete(self, dataset_id: uuid.UUID) -> bool:
        """Remove immediately if unpinned, or defer cache drop until active_readers hits 0."""
        with self._lock:
            entry = self._cache.get(dataset_id)
            if entry is None:
                return True
            if entry.active_readers == 0:
                self._cache.pop(dataset_id, None)
                return True
            entry.pending_delete = True
            return False

    def clear_all(self) -> None:
        with self._lock:
            self._cache.clear()
