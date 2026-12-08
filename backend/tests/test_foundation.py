"""Phase 3 backend foundation unit and integration tests."""

from io import BytesIO
import json
import logging
from pathlib import Path
import threading

from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
import pytest

from app.api.dependencies import get_client_ip

from app.core.concurrency import ConcurrencyGuards
from app.core.config import PROFILE_DEFAULTS, Settings, load_settings, validate_settings
from app.core.exceptions import ConflictError, RateLimitExceededError
from app.core.logging import JsonPiiSafeFormatter, reset_request_id, set_request_id
from app.main import create_app
from app.services.blob_store import LocalDiskBlobStore, R2BlobStore


def _base_settings(tmp_path: Path, **overrides) -> Settings:
    """Build valid Settings isolated to tmp_path for unit tests."""
    profile = PROFILE_DEFAULTS["LOCAL_DEV"]
    defaults = dict(
        environment="test",
        deployment_profile="LOCAL_DEV",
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
        argon2_memory_cost_kib=profile.argon2_memory_cost_kib,
        max_concurrent_analytics=profile.max_concurrent_analytics,
        max_user_datasets=profile.max_user_datasets,
        max_user_storage_mb=profile.max_user_storage_mb,
        max_global_storage_mb=profile.max_global_storage_mb,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_profile_defaults_and_startup_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify profile resource tiers and fail-fast production security invariants."""
    monkeypatch.setenv("DEPLOYMENT_PROFILE", "CLOUD_512MB_DEMO")
    monkeypatch.setenv("ENVIRONMENT", "development")
    demo = load_settings()
    assert demo.max_upload_size_mb == 5
    assert demo.argon2_memory_cost_kib == 19_456
    assert demo.max_concurrent_auth_hashes == 1
    assert demo.max_cache_memory_mb == 80

    # Production requires COOKIE_SECURE=true
    insecure_prod = _base_settings(
        tmp_path,
        environment="production",
        cors_origins=("https://profitlens.pages.dev",),
        cookie_secure=False,
    )
    with pytest.raises(ValueError, match="COOKIE_SECURE=true"):
        validate_settings(insecure_prod)

    # Wildcard CORS is always forbidden
    wildcard_cfg = _base_settings(tmp_path, cors_origins=("*",))
    with pytest.raises(ValueError, match="wildcard"):
        validate_settings(wildcard_cfg)

    # Proxy secret enforcement rejects placeholder values
    bad_proxy = _base_settings(
        tmp_path,
        require_proxy_secret=True,
        trusted_proxy_secret="CHANGE_ME_PROXY_SECRET",
    )
    with pytest.raises(ValueError, match="TRUSTED_PROXY_SECRET"):
        validate_settings(bad_proxy)

    # R2 storage backend requires credentials
    bad_r2 = _base_settings(tmp_path, storage_backend="r2")
    with pytest.raises(ValueError, match="STORAGE_BACKEND=r2"):
        validate_settings(bad_r2)


def test_no_premature_v2_v3_or_mfa_routes(tmp_path: Path) -> None:
    """Confirm Phase 6 exposes MVP system, auth, dataset, analytics, and export routes only."""
    app = create_app(_base_settings(tmp_path))
    paths = set(app.openapi()["paths"].keys())
    assert "/api/health" in paths
    assert "/api/ready" in paths
    assert any(p.startswith("/api/auth/") for p in paths)
    assert {
        "/api/datasets",
        "/api/datasets/builtin",
        "/api/datasets/upload",
        "/api/datasets/{dataset_id}",
        "/api/datasets/{dataset_id}/dashboard",
        "/api/datasets/{dataset_id}/inspector",
        "/api/datasets/{dataset_id}/export/csv",
        "/api/datasets/{dataset_id}/export/json",
        "/api/datasets/{dataset_id}/export/cleaned-csv",
    }.issubset(paths)
    assert not any("forecast" in p or "simulate" in p or "recommendations" in p or "history" in p for p in paths)
    assert not any("totp" in p or "mfa" in p for p in paths)


def test_centralized_err01_handlers_and_request_id(tmp_path: Path) -> None:
    """Verify ERR-01 JSON schema for AppError, 422 validation, and 500 errors."""
    app = create_app(_base_settings(tmp_path))
    probe_router = APIRouter(prefix="/api/_probe")

    @probe_router.get("/conflict")
    def raise_conflict() -> None:
        raise ConflictError(code="TEST_CONFLICT", message="Duplicate test item.")

    @probe_router.get("/ratelimit")
    def raise_rate_limit() -> None:
        raise RateLimitExceededError(retry_after_seconds=42)

    @probe_router.get("/typed/{item_id}")
    def typed_item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    @probe_router.get("/boom")
    def raise_unhandled() -> None:
        raise RuntimeError("sensitive internal detail should not leak")

    app.include_router(probe_router)
    client = TestClient(app, raise_server_exceptions=False)

    r_conflict = client.get("/api/_probe/conflict", headers={"X-Request-ID": "req-123"})
    assert r_conflict.status_code == 409
    assert r_conflict.headers["X-Request-ID"] == "req-123"
    assert r_conflict.json() == {
        "code": "TEST_CONFLICT",
        "message": "Duplicate test item.",
        "details": [],
        "request_id": "req-123",
    }

    r_limit = client.get("/api/_probe/ratelimit")
    assert r_limit.status_code == 429
    assert r_limit.headers["Retry-After"] == "42"
    assert r_limit.json()["code"] == "RATE_LIMIT_EXCEEDED"

    r_val = client.get("/api/_probe/typed/not-an-int")
    assert r_val.status_code == 422
    val_payload = r_val.json()
    assert val_payload["code"] == "VALIDATION_ERROR"
    assert len(val_payload["details"]) == 1

    r_boom = client.get("/api/_probe/boom")
    assert r_boom.status_code == 500
    assert r_boom.json()["code"] == "INTERNAL_SERVER_ERROR"
    assert "sensitive internal detail" not in r_boom.text


def test_csrf_cors_and_proxy_guards(tmp_path: Path) -> None:
    """Verify Origin/CSRF headers, proxy-secret guard, and CORS restriction."""
    cfg = _base_settings(
        tmp_path,
        require_proxy_secret=True,
        trusted_proxy_secret="super-strong-test-proxy-secret-value",
    )
    app = create_app(cfg)
    probe_router = APIRouter(prefix="/api/_probe")

    @probe_router.post("/mutate")
    def mutate_probe() -> dict[str, bool]:
        return {"mutated": True}

    @probe_router.get("/ip")
    def ip_probe(client_ip: str = Depends(get_client_ip)) -> dict[str, str]:
        return {"client_ip": client_ip}

    app.include_router(probe_router)
    client = TestClient(app)

    # Public probe works without proxy secret
    assert client.get("/api/health").status_code == 200

    # Mutation without X-Proxy-Secret fails with 403
    no_proxy = client.post(
        "/api/_probe/mutate",
        headers={"Origin": "http://localhost:5173", "X-ProfitLens-Client": "1"},
    )
    assert no_proxy.status_code == 403
    assert no_proxy.json()["code"] == "PROXY_VERIFICATION_FAILED"

    # Mutation missing X-ProfitLens-Client fails with 403 CSRF
    no_csrf_header = client.post(
        "/api/_probe/mutate",
        headers={
            "X-Proxy-Secret": "super-strong-test-proxy-secret-value",
            "Origin": "http://localhost:5173",
        },
    )
    assert no_csrf_header.status_code == 403
    assert no_csrf_header.json()["code"] == "CSRF_CHECK_FAILED"

    # Cross-origin mutation fails with 403 CSRF and no wildcard ACAO
    bad_origin = client.post(
        "/api/_probe/mutate",
        headers={
            "X-Proxy-Secret": "super-strong-test-proxy-secret-value",
            "Origin": "https://evil.example.com",
            "X-ProfitLens-Client": "1",
        },
    )
    assert bad_origin.status_code == 403
    assert bad_origin.headers.get("access-control-allow-origin") != "*"

    # Valid trusted proxy + allowed origin + X-ProfitLens-Client succeeds
    ok = client.post(
        "/api/_probe/mutate",
        headers={
            "X-Proxy-Secret": "super-strong-test-proxy-secret-value",
            "Origin": "http://localhost:5173",
            "X-ProfitLens-Client": "1",
        },
    )
    assert ok.status_code == 200
    assert ok.json() == {"mutated": True}
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"

    trusted_ip = client.get(
        "/api/_probe/ip",
        headers={
            "X-Proxy-Secret": "super-strong-test-proxy-secret-value",
            "CF-Connecting-IP": "203.0.113.42",
        },
    )
    assert trusted_ip.status_code == 200
    assert trusted_ip.json() == {"client_ip": "203.0.113.42"}


def test_pii_free_json_log_formatter() -> None:
    """SEC-04: Structured logger scrubs sensitive keys, emails, and DSN passwords."""
    formatter = JsonPiiSafeFormatter()
    token = set_request_id("req-log-test")
    try:
        record = logging.LogRecord(
            name="profitlens.audit",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="User alice@example.com failed on postgresql+psycopg://user:TopSecret@localhost:5432/db",
            args=(),
            exc_info=None,
        )
        record.user_id = "00000000-0000-0000-0000-000000000001"
        record.email = "alice@example.com"
        record.password = "correct horse battery staple"
        record.customer_name = "Alice Customer"
        record.postal_code = "10001"
        record.event = "LOGIN_FAILURE"

        parsed = json.loads(formatter.format(record))
        assert parsed["request_id"] == "req-log-test"
        assert parsed["user_id"] == "00000000-0000-0000-0000-000000000001"
        assert parsed["event"] == "LOGIN_FAILURE"
        assert parsed["email"] == "[REDACTED]"
        assert parsed["password"] == "[REDACTED]"
        assert parsed["customer_name"] == "[REDACTED]"
        assert parsed["postal_code"] == "[REDACTED]"
        assert "alice@example.com" not in parsed["message"]
        assert "TopSecret" not in parsed["message"]
    finally:
        reset_request_id(token)


def test_concurrency_guard_raises_service_busy(tmp_path: Path) -> None:
    """Verify bounded concurrency slots reject overflow with 503 SERVICE_BUSY."""
    guards = ConcurrencyGuards(_base_settings(tmp_path, max_concurrent_ingestions=1))
    errors: list[Exception] = []

    with guards.acquire("ingestion", timeout=0.05):
        def worker() -> None:
            try:
                with guards.acquire("ingestion", timeout=0.02, retry_after_seconds=7):
                    pass
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()

    assert len(errors) == 1
    assert errors[0].status_code == 503
    assert errors[0].code == "SERVICE_BUSY"
    assert errors[0].headers["Retry-After"] == "7"


def test_local_disk_blob_store_crud_and_traversal_defense(tmp_path: Path) -> None:
    """Verify LocalDiskBlobStore round-trip, prefix cleanup, and traversal block."""
    store = LocalDiskBlobStore(tmp_path / "blobs")
    assert store.health_check() is True

    key = "datasets/user-1/ds-1/cleaned.csv.gz"
    written = store.put_bytes(key, b"compressed-bytes")
    assert written == 16
    assert store.exists(key) is True
    assert store.get_bytes(key) == b"compressed-bytes"

    store.delete_prefix("datasets/user-1/ds-1")
    assert store.exists(key) is False
    with pytest.raises(FileNotFoundError):
        store.get_bytes(key)

    for bad_key in ("../escape.txt", "/abs/path.txt", "C:\\win\\path.txt", "datasets/../../x"):
        with pytest.raises(Exception) as exc_info:
            store.put_bytes(bad_key, b"x")
        assert exc_info.value.code == "INVALID_BLOB_KEY"


class _FakePaginator:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects

    def paginate(self, *, Bucket: str, Prefix: str):
        del Bucket
        yield {"Contents": [{"Key": k} for k in list(self.objects) if k.startswith(Prefix)]}


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        del Bucket, ContentType
        self.objects[Key] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict:
        del Bucket
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": BytesIO(self.objects[Key])}

    def head_object(self, *, Bucket: str, Key: str) -> dict:
        del Bucket
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key])}

    def get_paginator(self, name: str) -> _FakePaginator:
        assert name == "list_objects_v2"
        return _FakePaginator(self.objects)

    def delete_objects(self, *, Bucket: str, Delete: dict) -> None:
        del Bucket
        for obj in Delete["Objects"]:
            self.objects.pop(obj["Key"], None)

    def head_bucket(self, *, Bucket: str) -> dict:
        del Bucket
        return {}


def test_r2_blob_store_interface_with_fake_s3() -> None:
    """Verify R2BlobStore S3 operations, missing-key translation, and cleanup."""
    store = R2BlobStore(
        endpoint_url="https://example.r2.cloudflarestorage.com",
        bucket_name="profitlens-test",
        access_key_id="key",
        secret_access_key="secret",
        client=_FakeS3Client(),
    )
    assert store.health_check() is True

    key = "datasets/u1/d1/cleaned.csv.gz"
    assert store.exists(key) is False
    store.put_bytes(key, b"payload")
    assert store.exists(key) is True
    assert store.get_bytes(key) == b"payload"

    store.delete_prefix("datasets/u1/d1")
    assert store.exists(key) is False
    with pytest.raises(FileNotFoundError):
        store.get_bytes(key)
