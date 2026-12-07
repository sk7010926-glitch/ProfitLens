"""FastAPI application entrypoint with liveness and readiness probes."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.db.database import check_database_ready, dispose_db_engine


def _check_storage_ready() -> bool:
    """Verify configured storage backend is available without writing user data."""
    if settings.storage_backend == "local":
        try:
            settings.local_storage_dir.mkdir(parents=True, exist_ok=True)
            return settings.local_storage_dir.is_dir() and os.access(
                settings.local_storage_dir, os.W_OK
            )
        except OSError:
            return False
    return bool(settings.storage_backend)


@asynccontextmanager
async def _lifespan(_: FastAPI):
    """Dispose SQLAlchemy connection pools cleanly on application shutdown."""
    yield
    dispose_db_engine()


def create_app() -> FastAPI:
    """Create FastAPI application with CORS, liveness, and PostgreSQL readiness checks."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-ProfitLens-Client"],
    )

    @app.get("/api/health", tags=["system"])
    def health_check() -> dict[str, str]:
        """Return lightweight service liveness status without DB or storage I/O."""
        return {
            "status": "ok",
            "service": "profitlens-api",
            "environment": settings.environment,
            "version": settings.app_version,
        }

    @app.get("/api/ready", tags=["system"])
    def readiness_check() -> JSONResponse:
        """Verify PostgreSQL (SELECT 1) and configured blob-store readiness."""
        db_ok = check_database_ready()
        storage_ok = _check_storage_ready()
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

    return app


app = create_app()
