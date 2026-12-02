"""Minimal FastAPI entrypoint for Phase 1 environment smoke verification."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings


def create_app() -> FastAPI:
    """Create minimal FastAPI application with CORS and liveness endpoint."""
    app = FastAPI(title=settings.app_name, version=settings.app_version)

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

    return app


app = create_app()
