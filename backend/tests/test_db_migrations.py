"""Phase 2 PostgreSQL 16 integration tests (TC-DB-01, DB-AC-01, and /api/ready)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, get_database_url
from app.db.base import Base
from app.db.database import dispose_db_engine
from app.db.models import (
    AuthSession,
    DatasetSession,
    EmailVerificationToken,
    PasswordResetToken,
    User,
)
from app.main import app


EXPECTED_MVP_TABLES = {
    "users",
    "auth_sessions",
    "email_verification_tokens",
    "password_reset_tokens",
    "dataset_sessions",
    "pending_blob_deletions",
    "rate_limit_buckets",
    "validation_error_reports",
}

DEFERRED_MFA_TABLES = {"user_totp", "totp_recovery_codes", "mfa_challenges"}


def _resolve_test_database_url() -> str:
    """Resolve dedicated PostgreSQL test database URL (defaulting to profitlens_test)."""
    import os

    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return explicit
    base_url = make_url(get_database_url())
    return base_url.set(database="profitlens_test").render_as_string(
        hide_password=False
    )


def _alembic_config(database_url: str) -> Config:
    """Build Alembic Config bound explicitly to the target PostgreSQL URL."""
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return cfg


@pytest.fixture(scope="module")
def pg_test_url() -> str:
    """Ensure local PostgreSQL profitlens_test database is reachable before tests."""
    url = _resolve_test_database_url()
    engine = create_engine(
        url, pool_pre_ping=True, connect_args={"connect_timeout": 10}
    )
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(
            f"PostgreSQL test database is unreachable ({exc}). "
            "Configure backend/.env or TEST_DATABASE_URL and ensure PostgreSQL 16 is running."
        )
    finally:
        engine.dispose()
    return url


@pytest.fixture()
def migrated_test_db(pg_test_url: str):
    """Apply clean Alembic downgrade->upgrade cycle on profitlens_test for each test."""
    cfg = _alembic_config(pg_test_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(pg_test_url, pool_pre_ping=True)
    try:
        yield engine, cfg
    finally:
        engine.dispose()
        dispose_db_engine()


def test_alembic_upgrade_downgrade_and_schema_parity(migrated_test_db) -> None:
    """TC-DB-01: Verify clean upgrade, index/FK creation, zero model drift, and downgrade."""
    engine, cfg = migrated_test_db

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_MVP_TABLES.issubset(tables)
    assert DEFERRED_MFA_TABLES.isdisjoint(tables)

    auth_indexes = {idx["name"] for idx in inspector.get_indexes("auth_sessions")}
    assert "idx_auth_sessions_user_id" in auth_indexes

    dataset_indexes = {idx["name"] for idx in inspector.get_indexes("dataset_sessions")}
    assert {
        "idx_dataset_sessions_owner_status",
        "idx_dataset_sessions_cleanup",
    }.issubset(dataset_indexes)

    pending_indexes = {
        idx["name"] for idx in inspector.get_indexes("pending_blob_deletions")
    }
    assert "idx_pending_blob_deletions_retry" in pending_indexes

    report_indexes = {
        idx["name"] for idx in inspector.get_indexes("validation_error_reports")
    }
    assert {"idx_val_reports_owner_status", "idx_val_reports_cleanup"}.issubset(
        report_indexes
    )

    with engine.connect() as conn:
        mc = MigrationContext.configure(conn)
        diff = compare_metadata(mc, Base.metadata)
        assert diff == []

    command.downgrade(cfg, "base")
    remaining = set(inspect(engine).get_table_names())
    assert EXPECTED_MVP_TABLES.isdisjoint(remaining)

    command.upgrade(cfg, "head")
    restored = set(inspect(engine).get_table_names())
    assert EXPECTED_MVP_TABLES.issubset(restored)


def test_postgresql_constraints_and_cascade_deletes(migrated_test_db) -> None:
    """DB-AC-01: Enforce CHECK/UNIQUE constraints and ON DELETE CASCADE integrity."""
    engine, _ = migrated_test_db
    now = datetime.now(timezone.utc)

    with Session(engine) as session:
        user = User(
            email="analyst@example.com",
            full_name="Retail Analyst",
            password_hash="$argon2id$v=19$m=19456,t=2,p=1$stub$hash",
        )
        session.add(user)
        session.commit()

        # Blank full_name must violate CHECK constraint
        with pytest.raises(IntegrityError):
            session.add(
                User(
                    email="blank@example.com",
                    full_name="   ",
                    password_hash="stub",
                )
            )
            session.commit()
        session.rollback()

        # Duplicate email must violate UNIQUE constraint
        with pytest.raises(IntegrityError):
            session.add(
                User(
                    email="analyst@example.com",
                    full_name="Duplicate",
                    password_hash="stub",
                )
            )
            session.commit()
        session.rollback()

        # Invalid source_type must violate CHECK constraint
        with pytest.raises(IntegrityError):
            session.add(
                DatasetSession(
                    owner_user_id=user.id,
                    source_type="external_url",
                    display_name="bad.csv",
                    encoding_used="utf-8",
                    row_count=10,
                    compressed_size_bytes=128,
                    blob_key="datasets/bad.parquet",
                    status="active",
                    expires_at=now + timedelta(days=30),
                )
            )
            session.commit()
        session.rollback()

        # Invalid status or non-positive row_count must violate CHECK constraints
        with pytest.raises(IntegrityError):
            session.add(
                DatasetSession(
                    owner_user_id=user.id,
                    source_type="upload",
                    display_name="zero.csv",
                    encoding_used="cp1252",
                    row_count=0,
                    compressed_size_bytes=0,
                    blob_key="datasets/zero.parquet",
                    status="active",
                    expires_at=now + timedelta(days=30),
                )
            )
            session.commit()
        session.rollback()

        # Valid child records cascade cleanly when parent user is deleted
        auth_session = AuthSession(
            token_hash="a" * 64,
            user_id=user.id,
            expires_at=now + timedelta(days=7),
        )
        ver_token = EmailVerificationToken(
            user_id=user.id,
            token_hash="b" * 64,
            expires_at=now + timedelta(hours=24),
        )
        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash="c" * 64,
            expires_at=now + timedelta(minutes=15),
        )
        dataset = DatasetSession(
            dataset_id=uuid.uuid4(),
            owner_user_id=user.id,
            source_type="builtin",
            display_name="Sample - Superstore.csv",
            encoding_used="cp1252",
            row_count=9994,
            compressed_size_bytes=512000,
            blob_key=f"datasets/{user.id}/superstore.parquet",
            status="active",
            expires_at=now + timedelta(days=30),
        )
        session.add_all([auth_session, ver_token, reset_token, dataset])
        session.commit()

        session.delete(user)
        session.commit()

        assert session.query(AuthSession).count() == 0
        assert session.query(EmailVerificationToken).count() == 0
        assert session.query(PasswordResetToken).count() == 0
        assert session.query(DatasetSession).count() == 0


def test_ready_endpoint_returns_200_with_healthy_postgresql(
    migrated_test_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/ready returns 200 when PostgreSQL SELECT 1 and local storage succeed."""
    engine, _ = migrated_test_db
    monkeypatch.setenv("DATABASE_URL", engine.url.render_as_string(hide_password=False))
    dispose_db_engine()

    client = TestClient(app)
    response = client.get("/api/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["database"] == "ok"
    assert payload["checks"]["storage"] == "ok"


def test_ready_endpoint_returns_503_when_database_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/ready returns 503 without leaking connection details when DB is down."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:secret_pass@127.0.0.1:59999/unreachable_db?connect_timeout=2",
    )
    dispose_db_engine()

    try:
        client = TestClient(app)
        response = client.get("/api/ready")
        assert response.status_code == 503
        payload = response.json()
        assert payload["status"] == "not_ready"
        assert payload["checks"]["database"] == "error"
        assert "secret_pass" not in response.text
        assert "postgresql+" not in response.text
    finally:
        dispose_db_engine()
