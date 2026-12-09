"""System liveness (/api/health) and readiness (/api/ready) router."""

from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_app_settings, get_blob_store_dep
from app.core.config import Settings
from app.db.database import check_database_ready
from app.services.blob_store import DatasetBlobStore

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health_check(
    cfg: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Return lightweight service liveness status and runtime upload cap without DB I/O."""
    return {
        "status": "ok",
        "service": "profitlens-api",
        "environment": cfg.environment,
        "version": cfg.app_version,
        "max_upload_size_mb": cfg.max_upload_size_mb,
    }


@router.get("/ready")
def readiness_check(
    blob_store: DatasetBlobStore = Depends(get_blob_store_dep),
) -> JSONResponse:
    """Verify PostgreSQL (SELECT 1) and configured blob-store readiness."""
    db_ok = check_database_ready()
    storage_ok = blob_store.health_check()
    ready = db_ok and storage_ok
    return JSONResponse(
        status_code=(
            status.HTTP_200_OK
            if ready
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        content={
            "status": "ready" if ready else "not_ready",
            "service": "profitlens-api",
            "checks": {
                "database": "ok" if db_ok else "error",
                "storage": "ok" if storage_ok else "error",
            },
        },
    )
