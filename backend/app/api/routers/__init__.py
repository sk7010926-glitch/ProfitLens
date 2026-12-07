"""API router registry."""

from app.api.routers import analytics, auth, datasets, exports, system

__all__ = ["analytics", "auth", "datasets", "exports", "system"]
