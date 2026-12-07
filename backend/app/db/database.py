"""SQLAlchemy 2.x PostgreSQL engine, pooling, session helper, and readiness probe."""

from collections.abc import Iterator
from threading import Lock

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_database_url

_ENGINE_LOCK = Lock()
_engine_url: str | None = None
_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine tuned for local PostgreSQL 16 and serverless Neon."""
    url = database_url or get_database_url()
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": 10},
    )


def get_db_engine(database_url: str | None = None) -> Engine:
    """Return cached SQLAlchemy engine, rebuilding cleanly if DATABASE_URL changes."""
    global _engine_url, _engine, _session_factory
    target_url = database_url or get_database_url()
    with _ENGINE_LOCK:
        if _engine is None or _engine_url != target_url:
            if _engine is not None:
                _engine.dispose()
            _engine = create_db_engine(target_url)
            _engine_url = target_url
            _session_factory = sessionmaker(
                bind=_engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
        return _engine


def dispose_db_engine() -> None:
    """Dispose the active engine pool cleanly."""
    global _engine_url, _engine, _session_factory
    with _ENGINE_LOCK:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _engine_url = None
        _session_factory = None


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    get_db_engine()
    assert _session_factory is not None
    with _session_factory() as session:
        yield session


def check_database_ready(engine: Engine | None = None) -> bool:
    """Verify PostgreSQL connectivity via lightweight SELECT 1 probe."""
    active_engine = engine or get_db_engine()
    try:
        with active_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
