"""FastAPI application entrypoint wiring config, logging, middleware, and routers."""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routers import analytics, auth, datasets, exports, system
from app.core.concurrency import ConcurrencyGuards
from app.core.config import Settings, load_settings, validate_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.rate_limiter import PostgresRateLimiter
from app.db.database import dispose_db_engine, get_db_engine
from app.middleware.request_guard import register_request_middleware
from app.services.auth_service import AuthService
from app.services.blob_store import get_blob_store
from app.services.dataset_service import DatasetService
from app.services.email_service import create_email_service
from app.services.error_report_service import ErrorReportService
from app.services.session_store import SessionStore

_CLEANUP_INTERVAL_SECONDS = 300
logger = get_logger("profitlens.lifecycle")


def _run_cleanup_once(app: FastAPI, *, reconcile_ephemeral: bool) -> None:
    """Execute one non-fatal database and blob cleanup sweep."""
    cfg: Settings = app.state.settings
    dataset_service: DatasetService = app.state.dataset_service
    try:
        engine = get_db_engine(cfg.database_url)
        with Session(engine) as db:
            dataset_service.run_cleanup_sweep(
                db, reconcile_ephemeral=reconcile_ephemeral
            )
    except SQLAlchemyError as exc:
        logger.warning(
            "Lifecycle cleanup sweep skipped (database unavailable)",
            extra={
                "event": "CLEANUP_SWEEP_SKIPPED",
                "error_type": exc.__class__.__name__,
            },
        )


async def _periodic_cleanup_loop(app: FastAPI) -> None:
    """Run periodic orphan/outbox cleanup sweeps while app stays alive."""
    while True:
        await asyncio.sleep(_CLEANUP_INTERVAL_SECONDS)
        await asyncio.to_thread(_run_cleanup_once, app, reconcile_ephemeral=False)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Run startup cleanup, start periodic sweep task, and dispose DB pools cleanly."""
    await asyncio.to_thread(_run_cleanup_once, app, reconcile_ephemeral=True)
    cleanup_task = asyncio.create_task(_periodic_cleanup_loop(app))
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        dispose_db_engine()


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create and validate FastAPI application with Phase 5 dataset foundation."""
    cfg = custom_settings or load_settings()
    validate_settings(cfg)
    configure_logging(environment=cfg.environment, log_dir=cfg.log_dir)

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        lifespan=_lifespan,
    )
    app.state.settings = cfg
    app.state.concurrency = ConcurrencyGuards(cfg)
    app.state.blob_store = get_blob_store(cfg)
    app.state.rate_limiter = PostgresRateLimiter()
    app.state.email_service = create_email_service(cfg)
    app.state.auth_service = AuthService(
        cfg=cfg,
        concurrency=app.state.concurrency,
        rate_limiter=app.state.rate_limiter,
        email_service=app.state.email_service,
    )
    app.state.error_report_service = ErrorReportService(
        cfg=cfg,
        rate_limiter=app.state.rate_limiter,
        blob_store=app.state.blob_store,
    )
    app.state.session_store = SessionStore(
        cfg=cfg,
        blob_store=app.state.blob_store,
    )
    app.state.dataset_service = DatasetService(
        cfg=cfg,
        concurrency=app.state.concurrency,
        rate_limiter=app.state.rate_limiter,
        blob_store=app.state.blob_store,
        error_report_service=app.state.error_report_service,
        session_store=app.state.session_store,
    )

    register_exception_handlers(app)
    register_request_middleware(app, cfg)

    # Registered last so CORS headers apply outermost (including error responses).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-ProfitLens-Client",
            "X-Proxy-Secret",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    app.include_router(system.router)
    app.include_router(auth.router)
    app.include_router(datasets.router)
    app.include_router(analytics.router)
    app.include_router(exports.router)

    return app


app = create_app()
