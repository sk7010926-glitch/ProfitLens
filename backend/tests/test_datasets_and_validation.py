"""Phase 5 dataset loading, CSV validation, isolation, cleanup, and memory tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
from io import StringIO
import logging
import os
from pathlib import Path
import time
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, PROFILE_DEFAULTS, Settings, get_database_url
from app.core.logging import JsonPiiSafeFormatter
from app.db.database import dispose_db_engine
from app.db.models import DatasetSession, PendingBlobDeletion, User
from app.main import create_app
from app.services.validation_service import REQUIRED_COLUMNS

CSRF_HEADERS = {
    "Origin": "http://localhost:5173",
    "X-ProfitLens-Client": "1",
}

EXPECTED_SUPERSTORE_SIZE = 2_287_806
EXPECTED_SUPERSTORE_SHA256 = (
    "58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97"
)


def _resolve_test_db_url() -> str:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return explicit
    return (
        make_url(get_database_url())
        .set(database="profitlens_test")
        .render_as_string(hide_password=False)
    )


def _profile_settings(tmp_path: Path, db_url: str, profile_name: str = "LOCAL_DEV", **overrides) -> Settings:
    profile = PROFILE_DEFAULTS[profile_name]
    defaults = dict(
        environment="test",
        deployment_profile=profile_name,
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


def _csv_from_rows(rows: list[list[str]], *, columns: tuple[str, ...] = REQUIRED_COLUMNS) -> str:
    def esc(cell: str) -> str:
        if any(ch in cell for ch in (",", '"', "\n")):
            return '"' + cell.replace('"', '""') + '"'
        return cell

    lines = [",".join(columns)]
    for row in rows:
        lines.append(",".join(esc(c) for c in row))
    return "\n".join(lines) + "\n"


def _sample_row(**overrides: str) -> list[str]:
    base = {
        "Row ID": "1",
        "Order ID": "CA-2026-100001",
        "Order Date": "11/8/2026",
        "Ship Date": "11/11/2026",
        "Ship Mode": "Second Class",
        "Customer ID": "CG-12520",
        "Customer Name": "Jane Buyer",
        "Segment": "Consumer",
        "Country": "United States",
        "City": "Austin",
        "State": "Texas",
        "Postal Code": "78701",
        "Region": "Central",
        "Product ID": "OFF-ST-10000001",
        "Category": "Office Supplies",
        "Sub-Category": "Storage",
        "Product Name": "Compact Desk Organizer",
        "Sales": "120.50",
        "Quantity": "2",
        "Discount": "0.1",
        "Profit": "24.10",
    }
    base.update(overrides)
    return [base[col] for col in REQUIRED_COLUMNS]


def _register_and_verify(client: TestClient, app, *, email: str, full_name: str, passphrase: str) -> None:
    res = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={"email": email, "full_name": full_name, "password": passphrase},
    )
    assert res.status_code == 201
    token = app.state.email_service.outbox[-1].token
    ver = client.post(
        "/api/auth/verify-email",
        headers=CSRF_HEADERS,
        json={"token": token},
    )
    assert ver.status_code == 200


@pytest.fixture()
def pg_dataset_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide clean migrated profitlens_test DB and configured FastAPI app."""
    db_url = _resolve_test_db_url()
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    monkeypatch.setenv("DATABASE_URL", db_url)
    dispose_db_engine()

    app = create_app(_profile_settings(tmp_path, db_url))
    engine = create_engine(db_url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
    try:
        yield app, engine, db_url, tmp_path
    finally:
        engine.dispose()
        dispose_db_engine()


def test_builtin_superstore_validation_counts_and_immutability(pg_dataset_env) -> None:
    """TC-VAL-01/05/07 & TC-SEC-02: Validate reference Superstore dataset accurately & keep file untouched."""
    app, _, _, _ = pg_dataset_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="superstore@example.com",
        full_name="Superstore Analyst",
        passphrase="quiet river maple lantern",
    )

    res = client.post("/api/datasets/builtin", headers=CSRF_HEADERS)
    assert res.status_code == 201
    body = res.json()

    assert body["source_type"] == "builtin"
    assert body["display_name"] == "Sample - Superstore.csv"
    assert body["encoding_used"] == "cp1252"
    assert body["validation_status"] == "WARN"
    assert body["row_count"] == 9994
    assert body["parse_time_ms"] <= 5000
    print(
        f"\n[BUILTIN Sample - Superstore.csv] rows={body['row_count']} "
        f"parse_ms={body['parse_time_ms']} peak_rss_mb={body['peak_rss_mb']}"
    )

    summary = body["validation_summary"]
    assert summary["postal_codes_needing_padding"] == 438
    assert summary["whitespace_cells_with_edge_spaces"] == 16
    assert summary["non_breaking_spaces_detected"] == 427
    assert summary["exact_business_duplicate_pairs"] == 1
    assert summary["split_order_product_pairs"] == 7
    assert summary["product_id_multi_name_count"] == 32
    assert summary["product_name_multi_id_count"] == 16
    assert summary["postal_codes_shared_across_cities"] == 1
    assert summary["non_positive_sales_or_qty_rows"] == 0
    assert summary["ship_before_order_rows"] == 0

    warning_codes = {w["code"] for w in body["warnings"]}
    assert "ENCODING_FALLBACK_CP1252" in warning_codes
    assert "SHORT_US_POSTAL_CODES" in warning_codes
    assert "EXACT_BUSINESS_DUPLICATES" in warning_codes

    # Read back via GET /api/datasets/{id} and list via GET /api/datasets
    ds_id = body["dataset_id"]
    fetched = client.get(f"/api/datasets/{ds_id}")
    assert fetched.status_code == 200
    assert fetched.json()["row_count"] == 9994

    listed = client.get("/api/datasets")
    assert listed.status_code == 200
    assert len(listed.json()["datasets"]) == 1
    assert listed.json()["quota"]["active_datasets"] == 1

    # Original Sample - Superstore.csv remains untouched
    raw_path = Path(BACKEND_DIR) / "data" / "Sample - Superstore.csv"
    assert raw_path.stat().st_size == EXPECTED_SUPERSTORE_SIZE
    digest = hashlib.sha256(raw_path.read_bytes()).hexdigest().upper()
    assert digest == EXPECTED_SUPERSTORE_SHA256


def test_encodings_date_formats_and_single_row_upload_tc_val_01_08(pg_dataset_env) -> None:
    """TC-VAL-01 & TC-VAL-08: UTF-8, UTF-8-SIG BOM, supported date formats, single-row CSV."""
    app, _, _, _ = pg_dataset_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="encodings@example.com",
        full_name="Encoding Tester",
        passphrase="silver timber forest brook",
    )

    # 1. Single-row UTF-8 CSV with CA- prefix in Germany (Country never inferred from Order ID)
    single_csv = _csv_from_rows(
        [
            _sample_row(
                **{
                    "Order ID": "CA-2026-999",
                    "Order Date": "2026-01-15",
                    "Ship Date": "01-20-2026",
                    "Country": "Germany",
                    "Postal Code": "10115",
                }
            )
        ]
    ).encode("utf-8")
    r_utf8 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("single_clean.csv", single_csv, "text/csv")},
    )
    assert r_utf8.status_code == 201
    assert r_utf8.json()["encoding_used"] == "utf-8"
    assert r_utf8.json()["validation_status"] == "PASS"
    assert r_utf8.json()["row_count"] == 1
    assert r_utf8.json()["filter_bounds"]["date_min"] == "2026-01-15"

    # 2. UTF-8-SIG BOM CSV with %m/%d/%Y date format
    bom_csv = b"\xef\xbb\xbf" + _csv_from_rows(
        [_sample_row(**{"Order Date": "2/5/2026", "Ship Date": "2/7/2026"})]
    ).encode("utf-8")
    r_bom = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("bom.csv", bom_csv, "text/csv")},
    )
    assert r_bom.status_code == 201
    assert r_bom.json()["encoding_used"] == "utf-8-sig"

    # 3. Binary/NUL bytes fail cleanly (422)
    r_bin = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("evil.csv", b"Row ID,Order ID\x00\xff\xfe", "text/csv")},
    )
    assert r_bin.status_code == 422


def test_file_gate_and_critical_validation_failures_no_orphans_tc_val_02_03(
    tmp_path: Path, pg_dataset_env
) -> None:
    """TC-VAL-02 & TC-VAL-03: Reject malformed/oversized/invalid CSVs cleanly without DB/blob orphans."""
    _, engine, db_url, _ = pg_dataset_env
    tight_app = create_app(_profile_settings(tmp_path / "tight", db_url, max_upload_size_mb=1))
    client = TestClient(tight_app)
    _register_and_verify(
        client,
        tight_app,
        email="valfail@example.com",
        full_name="Validation Tester",
        passphrase="cobalt willow meadow trail",
    )

    # Non-CSV extension -> 400
    assert (
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("notes.txt", b"a,b\n1,2\n", "text/plain")},
        ).status_code
        == 400
    )

    # 0-byte CSV -> 400
    assert (
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("empty.csv", b"", "text/csv")},
        ).status_code
        == 400
    )

    # Oversized (> 1 MB) -> 413
    oversized = b"a" * (1 * 1024 * 1024 + 512)
    assert (
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("huge.csv", oversized, "text/csv")},
        ).status_code
        == 413
    )

    # Missing required columns -> 422 naming missing columns
    bad_cols = b"Row ID,Order ID\n1,CA-1\n"
    r_cols = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("missing_cols.csv", bad_cols, "text/csv")},
    )
    assert r_cols.status_code == 422
    assert "Profit" in r_cols.json()["message"]

    # Row with mismatched column count -> 422
    bad_width = _csv_from_rows([_sample_row()]).splitlines()
    bad_width.append("1,2,3")
    assert (
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("jagged.csv", ("\n".join(bad_width) + "\n").encode("utf-8"), "text/csv")},
        ).status_code
        == 422
    )

    # Critical field failures (bad Order Date, non-numeric Sales, fractional Qty, Discount > 1)
    bad_rows_csv = _csv_from_rows(
        [
            _sample_row(**{"Order Date": "not-a-date", "Sales": "abc", "Quantity": "2.5", "Discount": "1.5"}),
            _sample_row(**{"Order ID": "", "Product ID": "NA", "Category": ""}),
        ]
    ).encode("utf-8")
    r_crit = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("critical_fail.csv", bad_rows_csv, "text/csv")},
    )
    assert r_crit.status_code == 422
    assert r_crit.json()["code"] == "VALIDATION_FAILED"
    assert len(r_crit.json()["details"]) >= 4

    # Zero leftover dataset rows or dataset blobs after rejected uploads (error reports remain downloadable)
    with Session(engine) as db:
        assert db.execute(select(DatasetSession)).scalars().all() == []
    dataset_blob_files = [
        p
        for p in (tmp_path / "tight" / "blobs" / "datasets").rglob("*")
        if p.is_file()
    ] if (tmp_path / "tight" / "blobs" / "datasets").exists() else []
    assert dataset_blob_files == []


def test_non_critical_warnings_retained_tc_val_04_06(pg_dataset_env) -> None:
    """TC-VAL-04 & TC-VAL-06: Retain rows with WARN anomalies and report exact counts."""
    app, _, _, _ = pg_dataset_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="warns@example.com",
        full_name="Warn Analyst",
        passphrase="amber lighthouse ocean mist",
    )

    csv_bytes = _csv_from_rows(
        [
            _sample_row(
                **{
                    "Row ID": "10",
                    "Customer Name": "NA",
                    "City": "",
                    "Ship Date": "",
                    "Sales": "-50.00",
                    "Quantity": "0",
                    "Profit": "-10.00",
                }
            ),
            _sample_row(
                **{
                    "Row ID": "10",  # duplicate Row ID
                    "Order ID": "CA-2026-100002",
                    "Order Date": "2026-05-10",
                    "Ship Date": "2026-05-05",  # Ship Date < Order Date
                    "Product Name": "null",
                }
            ),
            _sample_row(
                **{
                    "Row ID": "bad_id",  # non-integer Row ID
                    "Order ID": "CA-2026-100003",
                }
            ),
        ]
    ).encode("utf-8")

    res = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("warnings_fixture.csv", csv_bytes, "text/csv")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["validation_status"] == "WARN"
    assert body["row_count"] == 3
    summary = body["validation_summary"]
    assert summary["missing_ship_date_rows"] == 1
    assert summary["ship_before_order_rows"] == 1
    assert summary["non_positive_sales_rows"] == 1
    assert summary["non_positive_qty_rows"] == 1
    assert summary["non_positive_sales_or_qty_rows"] == 1
    assert summary["row_id_warnings"] == 2
    assert summary["missing_text_by_column"]["Customer Name"] == 1
    assert summary["missing_text_by_column"]["City"] == 1
    assert summary["missing_text_by_column"]["Product Name"] == 1


def test_verified_gate_isolation_rate_limit_and_log_privacy_tc_sec(pg_dataset_env) -> None:
    """TC-SEC-01/02/05/06: Unverified 403, IDOR 403, distinct builtin IDs, upload 429, zero PII logs."""
    app, _, _, _ = pg_dataset_env

    log_buf = StringIO()
    handler = logging.StreamHandler(log_buf)
    handler.setFormatter(JsonPiiSafeFormatter())
    pl_logger = logging.getLogger("profitlens")
    pl_logger.addHandler(handler)

    try:
        user_a = TestClient(app)
        user_b = TestClient(app)

        # Unverified user A is blocked from builtin & upload (403 EMAIL_NOT_VERIFIED)
        user_a.post(
            "/api/auth/register",
            headers=CSRF_HEADERS,
            json={
                "email": "user_a@example.com",
                "full_name": "User Alpha",
                "password": "winter harbor pebble dawn",
            },
        )
        assert (
            user_a.post("/api/datasets/builtin", headers=CSRF_HEADERS).status_code == 403
        )
        token_a = app.state.email_service.outbox[-1].token
        assert (
            user_a.post(
                "/api/auth/verify-email",
                headers=CSRF_HEADERS,
                json={"token": token_a},
            ).status_code
            == 200
        )

        _register_and_verify(
            user_b,
            app,
            email="user_b@example.com",
            full_name="User Beta",
            passphrase="golden prairie thunder cloud",
        )

        # Both users load builtin dataset independently with distinct dataset_ids
        ds_a = user_a.post("/api/datasets/builtin", headers=CSRF_HEADERS)
        ds_b = user_b.post("/api/datasets/builtin", headers=CSRF_HEADERS)
        assert ds_a.status_code == 201 and ds_b.status_code == 201
        id_a = ds_a.json()["dataset_id"]
        id_b = ds_b.json()["dataset_id"]
        assert id_a != id_b

        # Cross-user GET/DELETE returns 403 DATASET_ACCESS_DENIED; unknown UUID -> 404
        assert user_b.get(f"/api/datasets/{id_a}").status_code == 403
        assert user_b.delete(f"/api/datasets/{id_a}", headers=CSRF_HEADERS).status_code == 403
        assert user_a.get(f"/api/datasets/{uuid.uuid4()}").status_code == 404

        # Upload rate limit: > 10 uploads/hr for user_b returns 429 + Retry-After
        tiny_csv = _csv_from_rows([_sample_row(**{"Customer Name": "Secret Buyer Name", "Postal Code": "90210"})]).encode("utf-8")
        for i in range(10):
            if i >= 2:
                # Delete previous upload so quota count stays < 3 while hitting 10/hr rate limit
                current_ids = [d["dataset_id"] for d in user_b.get("/api/datasets").json()["datasets"] if d["dataset_id"] != id_b]
                if current_ids:
                    user_b.delete(f"/api/datasets/{current_ids[0]}", headers=CSRF_HEADERS)
            up = user_b.post(
                "/api/datasets/upload",
                headers=CSRF_HEADERS,
                files={"file": (f"small_{i}.csv", tiny_csv, "text/csv")},
            )
            assert up.status_code == 201

        rate_limited = user_b.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("small_11.csv", tiny_csv, "text/csv")},
        )
        assert rate_limited.status_code == 429
        assert "Retry-After" in rate_limited.headers

        logs = log_buf.getvalue()
        assert "Secret Buyer Name" not in logs
        assert "90210" not in logs
        assert "user_a@example.com" not in logs
        assert "user_b@example.com" not in logs
        assert "winter harbor pebble dawn" not in logs
    finally:
        pl_logger.removeHandler(handler)


def test_quotas_concurrent_lock_rollback_and_cleanup_sweep_tc_db_02_03_04(
    pg_dataset_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-DB-02/03/04: Quota enforcement, concurrent upload lock, outbox failure & cleanup sweeps."""
    app, engine, _, tmp_path = pg_dataset_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="quota@example.com",
        full_name="Quota Analyst",
        passphrase="copper lantern summit ridge",
    )

    csv_bytes = _csv_from_rows([_sample_row()]).encode("utf-8")

    # Concurrently submit 5 uploads when max_user_datasets = 3
    def do_upload(idx: int) -> int:
        return client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": (f"c_{idx}.csv", csv_bytes, "text/csv")},
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(do_upload, range(5)))

    with Session(engine) as db:
        active_rows = db.execute(
            select(DatasetSession).where(DatasetSession.status == "active")
        ).scalars().all()
        assert len(active_rows) <= 3

    # Fill up to 3 active datasets if concurrency busy (503) returned early
    while len(client.get("/api/datasets").json()["datasets"]) < 3:
        r = client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("fill.csv", csv_bytes, "text/csv")},
        )
        assert r.status_code == 201

    fourth = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("over_quota.csv", csv_bytes, "text/csv")},
    )
    assert fourth.status_code == 409
    assert fourth.json()["code"] == "QUOTA_EXCEEDED"

    # Simulated blob put failure deletes reservation cleanly (TC-DB-03)
    first_id = client.get("/api/datasets").json()["datasets"][0]["dataset_id"]
    assert client.delete(f"/api/datasets/{first_id}", headers=CSRF_HEADERS).status_code == 200

    orig_put = app.state.blob_store.put_bytes

    def fail_put(*args, **kwargs):
        raise OSError("Simulated storage outage during upload")

    monkeypatch.setattr(app.state.blob_store, "put_bytes", fail_put)
    with pytest.raises(OSError):
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("fail_blob.csv", csv_bytes, "text/csv")},
        )
    monkeypatch.setattr(app.state.blob_store, "put_bytes", orig_put)

    with Session(engine) as db:
        uploading_rows = db.execute(
            select(DatasetSession).where(DatasetSession.status == "uploading")
        ).scalars().all()
        assert uploading_rows == []

    # Simulated delete failure -> delete_failed -> resolved by cleanup sweep (TC-DB-04)
    target_id = client.get("/api/datasets").json()["datasets"][0]["dataset_id"]
    orig_del = app.state.blob_store.delete_prefix

    def fail_del(prefix: str) -> None:
        raise OSError(f"Simulated delete failure for {prefix}")

    monkeypatch.setattr(app.state.blob_store, "delete_prefix", fail_del)
    del_res = client.delete(f"/api/datasets/{target_id}", headers=CSRF_HEADERS)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "pending_retry"
    assert client.get(f"/api/datasets/{target_id}").status_code == 404

    # Also seed a stalled uploading row (>15m old), expired active row, and PendingBlobDeletion outbox row
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        user_row = db.execute(select(User)).scalar_one()
        failed_row = db.get(DatasetSession, uuid.UUID(target_id))
        assert failed_row is not None and failed_row.status == "delete_failed"
        failed_row.next_retry_at = now - timedelta(seconds=5)

        stalled_row = DatasetSession(
            dataset_id=uuid.uuid4(),
            owner_user_id=user_row.id,
            source_type="upload",
            display_name="stalled.csv",
            encoding_used="utf-8",
            row_count=1,
            compressed_size_bytes=0,
            blob_key=f"datasets/{user_row.id}/stalled-1",
            status="uploading",
            created_at=now - timedelta(minutes=20),
            expires_at=now + timedelta(hours=1),
        )
        expired_row = DatasetSession(
            dataset_id=uuid.uuid4(),
            owner_user_id=user_row.id,
            source_type="upload",
            display_name="expired.csv",
            encoding_used="utf-8",
            row_count=1,
            compressed_size_bytes=10,
            blob_key=f"datasets/{user_row.id}/expired-1",
            status="active",
            expires_at=now - timedelta(minutes=1),
        )
        outbox_row = PendingBlobDeletion(
            blob_key=f"datasets/{user_row.id}/outbox-1",
            next_retry_at=now - timedelta(seconds=5),
        )
        db.add_all([stalled_row, expired_row, outbox_row])
        db.commit()

    monkeypatch.setattr(app.state.blob_store, "delete_prefix", orig_del)
    with Session(engine) as db:
        sweep = app.state.dataset_service.run_cleanup_sweep(db)

    assert sweep["stalled_uploads_purged"] >= 1
    assert sweep["expired_datasets_cleaned"] >= 1
    assert sweep["failed_deletes_resolved"] >= 1
    assert sweep["outbox_blobs_resolved"] >= 1


def test_memory_bounds_wide_cell_row_cap_and_rss_stress_mem_tests(
    tmp_path: Path, pg_dataset_env
) -> None:
    """MEM-TEST-01/02/04 & CLOUD-MEM-TEST-01: Bomb aborts and real psutil RSS verification."""
    _, _, db_url, _ = pg_dataset_env

    # 1. CLOUD_512MB_DEMO profile RSS test with Superstore + ~5.5 MB CSV
    demo_app = create_app(_profile_settings(tmp_path / "demo", db_url, "CLOUD_512MB_DEMO", max_upload_size_mb=10))
    demo_client = TestClient(demo_app)
    _register_and_verify(
        demo_client,
        demo_app,
        email="mem_demo@example.com",
        full_name="Memory Demo",
        passphrase="velvet cedar river pebble",
    )

    demo_builtin = demo_client.post("/api/datasets/builtin", headers=CSRF_HEADERS)
    assert demo_builtin.status_code == 201
    assert demo_builtin.json()["peak_rss_mb"] < 400.0

    # Wide-cell bomb (> 1 MB single cell) aborts cleanly (422)
    wide_csv = _csv_from_rows([_sample_row(**{"Product Name": "X" * (1_100_000)})]).encode("utf-8")
    r_wide = demo_client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("wide_bomb.csv", wide_csv, "text/csv")},
    )
    assert r_wide.status_code == 422

    # Row-cap abort (> max_rows)
    row_cap_app = create_app(_profile_settings(tmp_path / "rowcap", db_url, "LOCAL_DEV", max_rows=5))
    rc_client = TestClient(row_cap_app)
    assert (
        rc_client.post(
            "/api/auth/login",
            headers=CSRF_HEADERS,
            json={"email": "mem_demo@example.com", "password": "velvet cedar river pebble"},
        ).status_code
        == 200
    )
    six_rows = _csv_from_rows([_sample_row(**{"Row ID": str(i), "Order ID": f"CA-{i}"}) for i in range(1, 7)]).encode("utf-8")
    assert (
        rc_client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("six_rows.csv", six_rows, "text/csv")},
        ).status_code
        == 413
    )

    # Synthetic ~5.5 MB upload (~28k rows) under CLOUD_512MB_DEMO
    template_row = ",".join(_sample_row()) + "\n"
    header_line = ",".join(REQUIRED_COLUMNS) + "\n"
    target_5mb = 5_500_000
    repeat_5mb = max(1, (target_5mb - len(header_line)) // len(template_row))
    synth_5mb_bytes = (header_line + (template_row * repeat_5mb)).encode("utf-8")
    assert len(synth_5mb_bytes) >= 5_000_000

    res_5mb = demo_client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("stress_5mb.csv", synth_5mb_bytes, "text/csv")},
    )
    assert res_5mb.status_code == 201
    print(
        f"\n[CLOUD_512MB_DEMO 5.5MB] rows={res_5mb.json()['row_count']} "
        f"parse_ms={res_5mb.json()['parse_time_ms']} peak_rss_mb={res_5mb.json()['peak_rss_mb']}"
    )
    assert res_5mb.json()["peak_rss_mb"] < 400.0

    # Synthetic ~20 MB upload (~100k rows) under LOCAL_DEV (max_upload_size_mb=25)
    local_app = create_app(_profile_settings(tmp_path / "local25", db_url, "LOCAL_DEV"))
    local_client = TestClient(local_app)
    assert (
        local_client.post(
            "/api/auth/login",
            headers=CSRF_HEADERS,
            json={"email": "mem_demo@example.com", "password": "velvet cedar river pebble"},
        ).status_code
        == 200
    )
    # Delete 1st dataset so user quota stays <= 3
    demo_client.delete(f"/api/datasets/{demo_builtin.json()['dataset_id']}", headers=CSRF_HEADERS)

    rows_100k = 100_000
    synth_100k_bytes = (header_line + (template_row * rows_100k)).encode("utf-8")
    res_100k = local_client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("stress_100k.csv", synth_100k_bytes, "text/csv")},
    )
    assert res_100k.status_code == 201
    assert res_100k.json()["row_count"] == 100_000
    print(
        f"[LOCAL_DEV 100k rows ({len(synth_100k_bytes) / (1024*1024):.2f} MB)] "
        f"parse_ms={res_100k.json()['parse_time_ms']} peak_rss_mb={res_100k.json()['peak_rss_mb']}"
    )
    assert res_100k.json()["peak_rss_mb"] < 512.0
