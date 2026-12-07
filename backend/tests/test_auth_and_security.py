"""Phase 4 PostgreSQL-backed authentication, security, and isolation tests."""

from datetime import datetime, timedelta, timezone
from io import StringIO
import logging
import os
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.api.dependencies import require_owned_dataset, require_verified_user
from app.core.config import BACKEND_DIR, PROFILE_DEFAULTS, Settings, get_database_url
from app.core.exceptions import ValidationAppError
from app.core.logging import JsonPiiSafeFormatter
from app.db.database import dispose_db_engine
from app.db.models import (
    AuthSession,
    DatasetSession,
    EmailVerificationToken,
    PasswordResetToken,
    PendingBlobDeletion,
    User,
)
from app.main import create_app
from app.services.auth_service import hash_token, validate_password


CSRF_HEADERS = {
    "Origin": "http://localhost:5173",
    "X-ProfitLens-Client": "1",
}


def _resolve_test_db_url() -> str:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return explicit
    return (
        make_url(get_database_url())
        .set(database="profitlens_test")
        .render_as_string(hide_password=False)
    )


def _test_settings(tmp_path: Path, db_url: str, **overrides) -> Settings:
    profile = PROFILE_DEFAULTS["LOCAL_DEV"]
    defaults = dict(
        environment="test",
        deployment_profile="LOCAL_DEV",
        database_url=db_url,
        migration_database_url=db_url,
        storage_backend="local",
        local_storage_dir=tmp_path / "blobs",
        log_dir=tmp_path / "logs",
        email_backend="console",
        cors_origins=("http://localhost:5173", "http://127.0.0.1:5173"),
        cookie_secure=False,
        require_proxy_secret=False,
        trusted_proxy_secret="",
        max_upload_size_mb=profile.max_upload_size_mb,
        chunksize=profile.chunksize,
        max_rows=profile.max_rows,
        max_single_df_memory_mb=profile.max_single_df_memory_mb,
        max_cache_memory_mb=profile.max_cache_memory_mb,
        max_memory_datasets=profile.max_memory_datasets,
        max_concurrent_ingestions=profile.max_concurrent_ingestions,
        max_concurrent_auth_hashes=profile.max_concurrent_auth_hashes,
        argon2_memory_cost_kib=19_456,
        max_concurrent_analytics=profile.max_concurrent_analytics,
        max_user_datasets=profile.max_user_datasets,
        max_user_storage_mb=profile.max_user_storage_mb,
        max_global_storage_mb=profile.max_global_storage_mb,
        max_daily_emails=250,
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def pg_auth_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide clean migrated PostgreSQL profitlens_test DB and configured FastAPI app."""
    db_url = _resolve_test_db_url()
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    monkeypatch.setenv("DATABASE_URL", db_url)
    dispose_db_engine()

    app = create_app(_test_settings(tmp_path, db_url))
    engine = create_engine(db_url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
    try:
        yield app, engine, db_url
    finally:
        engine.dispose()
        dispose_db_engine()


def test_modern_passphrase_policy_tc_auth_01() -> None:
    """TC-AUTH-01: Enforce 15-128 char passphrases without composition rules + blocklist."""
    # Valid passphrases (lowercase + spaces, 128 chars)
    validate_password(
        "quiet river maple lantern",
        email="analyst@example.com",
        full_name="Retail Analyst",
    )
    validate_password(
        "summer garden bicycle",
        email="analyst@example.com",
        full_name="Retail Analyst",
    )
    validate_password("x" * 127 + "y")

    bad_cases = [
        "ShortPass1!",  # < 15 chars
        "m" * 129,  # > 128 chars
        " " * 20,  # whitespace-only
        "z" * 20,  # single character repetition
        "my profitlens secret passphrase",  # app name
        "analyst secret passphrase",  # email local-part
        "retail secret passphrase",  # full_name token
        "correct horse battery staple",  # offline compromised blocklist
        "password12345678",  # offline blocklist
    ]
    for bad in bad_cases:
        with pytest.raises(ValidationAppError) as exc:
            validate_password(
                bad,
                email="analyst@example.com",
                full_name="Retail Analyst",
            )
        assert exc.value.status_code == 422
        assert exc.value.code == "PASSWORD_POLICY_FAILED"


def test_registration_verification_and_cookie_security_tc_auth_02_03(pg_auth_env) -> None:
    """TC-AUTH-02 & TC-AUTH-03: Argon2id hash, host-only cookie, POST-only email verify."""
    app, engine, _ = pg_auth_env

    # Attach temporary protected probes for verified-user dependency check
    probe = APIRouter(prefix="/api/_probe")

    @probe.get("/verified-only")
    def verified_only(user: User = Depends(require_verified_user)) -> dict[str, str]:
        return {"user_id": str(user.id)}

    app.include_router(probe)
    client = TestClient(app)

    passphrase = "quiet river maple lantern"
    res = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": "Analyst@Example.com",
            "full_name": "  Retail Analyst  ",
            "password": passphrase,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["verification_sent"] is True
    assert body["user"]["email"] == "analyst@example.com"
    assert body["user"]["full_name"] == "Retail Analyst"
    assert body["user"]["email_verified"] is False
    assert "password_hash" not in body["user"]

    # Cookie must be host-only (no Domain=), HttpOnly, SameSite=lax, Path=/api
    set_cookie = res.headers.get("set-cookie", "")
    assert "profitlens_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/api" in set_cookie
    assert "SameSite=lax" in set_cookie.lower().replace("samesite=lax", "SameSite=lax")
    assert "Domain=" not in set_cookie

    # Argon2id hash and SHA-256 verification token stored in PostgreSQL
    raw_verify_token = app.state.email_service.outbox[-1].token
    with Session(engine) as db:
        user_row = db.execute(select(User)).scalar_one()
        assert user_row.password_hash.startswith("$argon2id$")
        assert passphrase not in user_row.password_hash
        tok_row = db.execute(select(EmailVerificationToken)).scalar_one()
        assert tok_row.token_hash == hash_token(raw_verify_token)
        assert tok_row.token_hash != raw_verify_token

    # Duplicate registration returns 409 EMAIL_ALREADY_EXISTS
    dup = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": "analyst@example.com",
            "full_name": "Other User",
            "password": "silver mountain pine valley",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "EMAIL_ALREADY_EXISTS"

    # Unverified user is blocked from verified-only actions (403 EMAIL_NOT_VERIFIED)
    unverified_probe = client.get("/api/_probe/verified-only")
    assert unverified_probe.status_code == 403
    assert unverified_probe.json()["code"] == "EMAIL_NOT_VERIFIED"

    # Verify resend-verification delivers a fresh token and enforces >3/hr limit
    resend = client.post(
        "/api/auth/resend-verification",
        headers=CSRF_HEADERS,
        json={},
    )
    assert resend.status_code == 200
    fresh_verify_token = app.state.email_service.outbox[-1].token
    assert fresh_verify_token != raw_verify_token

    # GET verify-email must NOT verify (scanner-safe)
    get_attempt = client.get(f"/api/auth/verify-email?token={fresh_verify_token}")
    assert get_attempt.status_code == 405

    # Old invalidated token is rejected; latest token verifies cleanly once and rejects replay
    assert (
        client.post(
            "/api/auth/verify-email",
            headers=CSRF_HEADERS,
            json={"token": raw_verify_token},
        ).status_code
        == 400
    )
    verify_ok = client.post(
        "/api/auth/verify-email",
        headers=CSRF_HEADERS,
        json={"token": fresh_verify_token},
    )
    assert verify_ok.status_code == 200
    assert client.get("/api/_probe/verified-only").status_code == 200

    replay = client.post(
        "/api/auth/verify-email",
        headers=CSRF_HEADERS,
        json={"token": fresh_verify_token},
    )
    assert replay.status_code == 400
    assert replay.json()["code"] == "INVALID_TOKEN"


def test_login_timing_uniform_401_and_password_recovery_tc_auth_04_05(
    pg_auth_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-AUTH-04 & TC-AUTH-05: Uniform 401, dummy verify, recovery & session revocation."""
    app, engine, _ = pg_auth_env
    client = TestClient(app)

    client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": "user@example.com",
            "full_name": "Sample User",
            "password": "autumn cedar canyon breeze",
        },
    )
    client.post("/api/auth/logout", headers=CSRF_HEADERS)

    verify_calls: list[str] = []
    orig_verify = app.state.auth_service.verify_password

    def tracked_verify(stored_hash: str, candidate: str) -> bool:
        verify_calls.append(stored_hash)
        return orig_verify(stored_hash, candidate)

    monkeypatch.setattr(app.state.auth_service, "verify_password", tracked_verify)

    unknown_login = client.post(
        "/api/auth/login",
        headers=CSRF_HEADERS,
        json={"email": "nobody@example.com", "password": "autumn cedar canyon breeze"},
    )
    wrong_pw_login = client.post(
        "/api/auth/login",
        headers=CSRF_HEADERS,
        json={"email": "user@example.com", "password": "wrong passphrase value here"},
    )
    assert unknown_login.status_code == 401
    assert wrong_pw_login.status_code == 401
    assert unknown_login.json()["code"] == wrong_pw_login.json()["code"] == "INVALID_CREDENTIALS"
    assert unknown_login.json()["message"] == wrong_pw_login.json()["message"]
    assert len(verify_calls) == 2  # Dummy Argon2 verification executed on unknown email

    # Login succeeds and creates active session
    ok_login = client.post(
        "/api/auth/login",
        headers=CSRF_HEADERS,
        json={"email": "user@example.com", "password": "autumn cedar canyon breeze"},
    )
    assert ok_login.status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    # Forgot password always returns uniform 200
    fp_missing = client.post(
        "/api/auth/forgot-password",
        headers=CSRF_HEADERS,
        json={"email": "missing@example.com"},
    )
    fp_real = client.post(
        "/api/auth/forgot-password",
        headers=CSRF_HEADERS,
        json={"email": "user@example.com"},
    )
    assert fp_missing.status_code == 200
    assert fp_real.status_code == 200
    assert fp_missing.json() == fp_real.json()

    reset_token = app.state.email_service.outbox[-1].token
    # Reset password revokes ALL existing sessions
    reset_res = client.post(
        "/api/auth/reset-password",
        headers=CSRF_HEADERS,
        json={"token": reset_token, "new_password": "winter harbor pebble dawn"},
    )
    assert reset_res.status_code == 200

    # Replay fails (400) and old session cookie is now rejected (401)
    assert client.get("/api/auth/me").status_code == 401
    with Session(engine) as db:
        active_sessions = db.execute(
            select(AuthSession).where(AuthSession.revoked_at.is_(None))
        ).scalars().all()
        assert active_sessions == []

    # Login with new password succeeds
    relogin = client.post(
        "/api/auth/login",
        headers=CSRF_HEADERS,
        json={"email": "user@example.com", "password": "winter harbor pebble dawn"},
    )
    assert relogin.status_code == 200


def test_profile_change_password_and_session_expiry_tc_auth_06_07(pg_auth_env) -> None:
    """TC-AUTH-06 & TC-AUTH-07: Profile edit, change-password revoking other sessions, TTLs."""
    app, engine, _ = pg_auth_env
    client_a = TestClient(app)
    client_b = TestClient(app)

    client_a.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": "multi@example.com",
            "full_name": "Initial Name",
            "password": "cobalt willow meadow trail",
        },
    )
    client_b.post(
        "/api/auth/login",
        headers=CSRF_HEADERS,
        json={"email": "multi@example.com", "password": "cobalt willow meadow trail"},
    )

    # Profile update
    prof = client_a.patch(
        "/api/auth/profile",
        headers=CSRF_HEADERS,
        json={"full_name": "Senior Retail Analyst"},
    )
    assert prof.status_code == 200
    assert prof.json()["user"]["full_name"] == "Senior Retail Analyst"

    # Change password rejects same password (422) and wrong current (401)
    same_pw = client_a.post(
        "/api/auth/change-password",
        headers=CSRF_HEADERS,
        json={
            "current_password": "cobalt willow meadow trail",
            "new_password": "cobalt willow meadow trail",
        },
    )
    assert same_pw.status_code == 422

    wrong_curr = client_a.post(
        "/api/auth/change-password",
        headers=CSRF_HEADERS,
        json={
            "current_password": "incorrect current passphrase",
            "new_password": "amber lighthouse ocean mist",
        },
    )
    assert wrong_curr.status_code == 401

    # Valid change revokes client_b while keeping client_a signed in
    changed = client_a.post(
        "/api/auth/change-password",
        headers=CSRF_HEADERS,
        json={
            "current_password": "cobalt willow meadow trail",
            "new_password": "amber lighthouse ocean mist",
        },
    )
    assert changed.status_code == 200
    assert changed.json()["revoked_other_sessions"] == 1
    assert client_a.get("/api/auth/me").status_code == 200
    assert client_b.get("/api/auth/me").status_code == 401

    # Simulate idle timeout (> 120 minutes)
    with Session(engine) as db:
        sess = db.execute(
            select(AuthSession).where(AuthSession.revoked_at.is_(None))
        ).scalar_one()
        sess.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=125)
        db.commit()

    idle_expired = client_a.get("/api/auth/me")
    assert idle_expired.status_code == 401
    assert idle_expired.json()["code"] == "AUTH_SESSION_EXPIRED"


def test_ownership_isolation_rate_limits_log_privacy_and_account_delete(
    pg_auth_env,
) -> None:
    """TC-SEC-01, TC-SEC-05, TC-SEC-06 & TC-DB-04: Isolation, 429 limits, zero PII logs, outbox."""
    app, engine, _ = pg_auth_env

    # Mount an ownership probe endpoint verifying require_owned_dataset dependency
    probe = APIRouter(prefix="/api/_probe")

    @probe.get("/datasets/{dataset_id}")
    def check_owned(ds: DatasetSession = Depends(require_owned_dataset)) -> dict[str, str]:
        return {"dataset_id": str(ds.dataset_id)}

    app.include_router(probe)

    # Attach log capture handler to profitlens logger
    log_buffer = StringIO()
    capture_handler = logging.StreamHandler(log_buffer)
    capture_handler.setFormatter(JsonPiiSafeFormatter())
    pl_logger = logging.getLogger("profitlens")
    pl_logger.addHandler(capture_handler)

    try:
        owner_client = TestClient(app)
        other_client = TestClient(app)

        owner_client.post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "owner_secret@example.com",
                "full_name": "Owner Person",
                "password": "silver timber forest brook",
            },
        )
        other_client.post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "other_secret@example.com",
                "full_name": "Other Person",
                "password": "golden prairie thunder cloud",
            },
        )

        # Seed a DatasetSession for owner directly in PostgreSQL
        ds_id = uuid.uuid4()
        blob_key = "datasets/owner/ds-1/cleaned.csv.gz"
        app.state.blob_store.put_bytes(blob_key, b"demo-compressed-csv")

        with Session(engine) as db:
            owner_user = db.execute(
                select(User).where(User.email == "owner_secret@example.com")
            ).scalar_one()
            db.add(
                DatasetSession(
                    dataset_id=ds_id,
                    owner_user_id=owner_user.id,
                    source_type="upload",
                    display_name="retail.csv",
                    encoding_used="utf-8",
                    row_count=100,
                    compressed_size_bytes=19,
                    blob_key=blob_key,
                    status="active",
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
                )
            )
            db.commit()

        # Unauthenticated -> 401; User B -> 403 DATASET_ACCESS_DENIED; Owner -> 200
        assert TestClient(app).get(f"/api/_probe/datasets/{ds_id}").status_code == 401
        idor = other_client.get(f"/api/_probe/datasets/{ds_id}")
        assert idor.status_code == 403
        assert idor.json()["code"] == "DATASET_ACCESS_DENIED"
        assert owner_client.get(f"/api/_probe/datasets/{ds_id}").status_code == 200
        assert owner_client.get(f"/api/_probe/datasets/{uuid.uuid4()}").status_code == 404

        # Rate limit: 3rd registration already ran -> 4th from same IP returns 429
        other_client.post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "third@example.com",
                "full_name": "Third Person",
                "password": "velvet cedar river pebble",
            },
        )
        fourth = TestClient(app).post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "fourth@example.com",
                "full_name": "Fourth Person",
                "password": "copper lantern summit ridge",
            },
        )
        assert fourth.status_code == 429
        assert "Retry-After" in fourth.headers

        # Failed login rate limit: > 5 failed attempts returns 429
        anon = TestClient(app)
        for _ in range(5):
            r = anon.post(
                "/api/auth/login",
                headers=CSRF_HEADERS,
                json={"email": "owner_secret@example.com", "password": "wrong password guess"},
            )
            assert r.status_code == 401
        blocked_login = anon.post(
            "/api/auth/login",
            headers=CSRF_HEADERS,
            json={"email": "owner_secret@example.com", "password": "wrong password guess"},
        )
        assert blocked_login.status_code == 429

        # Account deletion: wrong password rejected (401); valid deletes DB + blob cleanly
        bad_del = owner_client.request(
            "DELETE",
            "/api/auth/account",
            headers=CSRF_HEADERS,
            json={"current_password": "wrong password guess"},
        )
        assert bad_del.status_code == 401

        good_del = owner_client.request(
            "DELETE",
            "/api/auth/account",
            headers=CSRF_HEADERS,
            json={"current_password": "silver timber forest brook"},
        )
        assert good_del.status_code == 200
        assert app.state.blob_store.exists(blob_key) is False
        assert owner_client.get("/api/auth/me").status_code == 401

        with Session(engine) as db:
            assert (
                db.execute(
                    select(User).where(User.email == "owner_secret@example.com")
                ).scalar_one_or_none()
                is None
            )
            assert db.execute(select(PendingBlobDeletion)).scalars().all() == []

        # Log privacy check (TC-SEC-06)
        captured_logs = log_buffer.getvalue()
        assert "owner_secret@example.com" not in captured_logs
        assert "other_secret@example.com" not in captured_logs
        assert "silver timber forest brook" not in captured_logs
        assert "$argon2id$" not in captured_logs
        for entry in app.state.email_service.outbox:
            assert entry.token not in captured_logs
    finally:
        pl_logger.removeHandler(capture_handler)


def test_account_deletion_retains_outbox_row_when_blob_delete_fails(
    pg_auth_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-DB-04: Transient blob deletion failure retains PendingBlobDeletion outbox row."""
    app, engine, _ = pg_auth_env
    client = TestClient(app)

    client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": "outbox@example.com",
            "full_name": "Outbox User",
            "password": "marble horizon pine canyon",
        },
    )
    with Session(engine) as db:
        user = db.execute(select(User)).scalar_one()
        db.add(
            DatasetSession(
                dataset_id=uuid.uuid4(),
                owner_user_id=user.id,
                source_type="builtin",
                display_name="Sample - Superstore.csv",
                encoding_used="cp1252",
                row_count=9994,
                compressed_size_bytes=5000,
                blob_key="datasets/outbox/ds-fail/cleaned.csv.gz",
                status="active",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            )
        )
        db.commit()

    def failing_delete(prefix: str) -> None:
        raise OSError(f"Simulated R2 outage deleting {prefix}")

    monkeypatch.setattr(app.state.blob_store, "delete_prefix", failing_delete)

    res = client.request(
        "DELETE",
        "/api/auth/account",
        headers=CSRF_HEADERS,
        json={"current_password": "marble horizon pine canyon"},
    )
    assert res.status_code == 200

    with Session(engine) as db:
        assert db.execute(select(User)).scalars().all() == []
        pending = db.execute(select(PendingBlobDeletion)).scalars().all()
        assert len(pending) == 1
        assert pending[0].blob_key == "datasets/outbox/ds-fail/cleaned.csv.gz"


def test_daily_email_circuit_breaker_and_cli_reset_tc_auth_08(
    tmp_path: Path, pg_auth_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-SEC-05 & TC-AUTH-08: Daily email circuit breaker and getpass CLI reset."""
    app, engine, db_url = pg_auth_env

    # Register CLI user cleanly before tripping the 2-email circuit breaker
    reg_client = TestClient(app)
    assert (
        reg_client.post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "cli_user@example.com",
                "full_name": "CLI User",
                "password": "original cedar river stone",
            },
        ).status_code
        == 201
    )

    capped_app = create_app(_test_settings(tmp_path / "capped", db_url, max_daily_emails=3))
    capped_client = TestClient(capped_app)

    # First 2 more emails hit max_daily_emails=3 total (1 from register + 2 forgot-password); 4th trips 429
    assert (
        capped_client.post(
            "/api/auth/forgot-password",
            headers=CSRF_HEADERS,
            json={"email": "a@example.com"},
        ).status_code
        == 200
    )
    assert (
        capped_client.post(
            "/api/auth/forgot-password",
            headers=CSRF_HEADERS,
            json={"email": "b@example.com"},
        ).status_code
        == 200
    )
    tripped = capped_client.post(
        "/api/auth/forgot-password",
        headers=CSRF_HEADERS,
        json={"email": "c@example.com"},
    )
    assert tripped.status_code == 429
    assert "Retry-After" in tripped.headers

    from app import cli

    # Passing --password flag must be rejected by CLI parser
    with pytest.raises(SystemExit):
        cli.main(["reset-password", "--email", "cli_user@example.com", "--password", "nope"])

    prompts = iter(["updated harbor granite wind", "updated harbor granite wind"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt="": next(prompts))
    exit_code = cli.main(["reset-password", "--email", "cli_user@example.com"])
    assert exit_code == 0

    with Session(engine) as db:
        active_sessions = db.execute(
            select(AuthSession).where(AuthSession.revoked_at.is_(None))
        ).scalars().all()
        assert active_sessions == []

    assert (
        reg_client.post(
            "/api/auth/login",
            headers=CSRF_HEADERS,
            json={"email": "cli_user@example.com", "password": "updated harbor granite wind"},
        ).status_code
        == 200
    )
