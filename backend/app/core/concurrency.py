"""Bounded concurrency semaphores for ingestion, hashing, and analytics."""

from collections.abc import Iterator
from contextlib import contextmanager
import threading

from app.core.config import Settings
from app.core.exceptions import ServiceBusyError


class ConcurrencyGuards:
    """Thread-safe concurrency slots enforcing deployment profile resource bounds."""

    def __init__(self, cfg: Settings) -> None:
        self.ingestions = threading.BoundedSemaphore(cfg.max_concurrent_ingestions)
        self.auth_hashes = threading.BoundedSemaphore(cfg.max_concurrent_auth_hashes)
        self.analytics = threading.BoundedSemaphore(cfg.max_concurrent_analytics)

    def _semaphore_for(self, kind: str) -> threading.BoundedSemaphore:
        mapping = {
            "ingestion": self.ingestions,
            "auth_hash": self.auth_hashes,
            "analytics": self.analytics,
        }
        if kind not in mapping:
            raise ValueError(f"Unknown concurrency slot kind: {kind}")
        return mapping[kind]

    @contextmanager
    def acquire(
        self, kind: str, *, timeout: float = 0.25, retry_after_seconds: int = 5
    ) -> Iterator[None]:
        """Acquire a bounded concurrency slot or raise 503 SERVICE_BUSY."""
        sem = self._semaphore_for(kind)
        acquired = sem.acquire(timeout=timeout)
        if not acquired:
            raise ServiceBusyError(retry_after_seconds=retry_after_seconds)
        try:
            yield
        finally:
            sem.release()
