"""Phase 5 validation error reporting, pagination, CSV export, security, and RSS tests."""

import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import logging
import os
from pathlib import Path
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
from app.db.models import DatasetSession, PendingBlobDeletion, ValidationErrorReport
from app.main import create_app
from app.services.validation_service import REQUIRED_COLUMNS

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


def _settings(tmp_path: Path, db_url: str, profile_name: str = "LOCAL_DEV", **overrides) -> Settings:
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
        error_report_ttl_minutes=60,
        max_user_error_reports=10,
        max_validation_errors=100_000,
        max_daily_emails=250,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _row(**overrides: str) -> list[str]:
    base = {
        "Row ID": "1",
        "Order ID": "CA-2026-100001",
        "Order Date": "2026-01-15",
        "Ship Date": "2026-01-18",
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


def _serialize_csv(rows: list[list[str]]) -> bytes:
    buf = StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(REQUIRED_COLUMNS)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _register_and_verify(client: TestClient, app, *, email: str, full_name: str, passphrase: str) -> None:
    res = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={"email": email, "full_name": full_name, "password": passphrase},
    )
    assert res.status_code == 201
    token = app.state.email_service.outbox[-1].token
    assert (
        client.post(
            "/api/auth/verify-email",
            headers=CSRF_HEADERS,
            json={"token": token},
        ).status_code
        == 200
    )


@pytest.fixture()
def pg_report_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_url = _resolve_test_db_url()
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    monkeypatch.setenv("DATABASE_URL", db_url)
    dispose_db_engine()

    app = create_app(_settings(tmp_path, db_url))
    engine = create_engine(db_url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
    try:
        yield app, engine, db_url, tmp_path
    finally:
        engine.dispose()
        dispose_db_engine()


@pytest.mark.parametrize("error_count", [0, 50, 51, 60, 200])
def test_exact_error_counts_pagination_and_csv_download(
    pg_report_env, error_count: int
) -> None:
    """Verify exact detection, grouping, zero-gap pagination (50/page), and full CSV download."""
    app, engine, _, _ = pg_report_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email=f"err_{error_count}@example.com",
        full_name="Error Reporter",
        passphrase="quiet river maple lantern",
    )

    if error_count == 0:
        payload = _serialize_csv([_row()])
        res = client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("clean_zero.csv", payload, "text/csv")},
        )
        assert res.status_code == 201
        report_id = res.json()["error_report_id"]
        assert report_id is not None

        page1 = client.get(f"/api/datasets/error-reports/{report_id}")
        assert page1.status_code == 200
        body = page1.json()
        assert body["total_errors"] == 0
        assert body["affected_rows"] == 0
        assert body["total_pages"] == 0
        assert body["items"] == []

        dl = client.get(f"/api/datasets/error-reports/{report_id}/download")
        assert dl.status_code == 200
        rows = list(csv.reader(StringIO(dl.text)))
        assert len(rows) == 1  # Header only
        return

    # 1 error per row -> error_count affected rows
    bad_rows = [
        _row(**{"Row ID": str(i + 1), "Discount": "1.75"})
        for i in range(error_count)
    ]
    res = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": (f"bad_{error_count}.csv", _serialize_csv(bad_rows), "text/csv")},
    )
    assert res.status_code == 422
    err_body = res.json()
    assert err_body["code"] == "VALIDATION_FAILED"
    report_meta = err_body["error_report"]
    report_id = report_meta["report_id"]

    assert report_meta["total_errors"] == error_count
    assert report_meta["affected_rows"] == error_count
    assert report_meta["errors_by_column"] == {"Discount": error_count}
    assert report_meta["errors_by_type"] == {"range_violation": error_count}
    assert report_meta["validation_incomplete"] is False
    assert len(err_body["details"]) == min(50, error_count)

    # Rejected dataset must NOT create an active DatasetSession row
    with Session(engine) as db:
        assert db.execute(select(DatasetSession)).scalars().all() == []

    # Paginate across ALL pages with default page_size=50 and verify zero gaps/duplicates
    collected_indices: list[int] = []
    expected_pages = (error_count + 49) // 50
    for page_num in range(1, expected_pages + 1):
        p_res = client.get(f"/api/datasets/error-reports/{report_id}?page={page_num}")
        assert p_res.status_code == 200
        p_body = p_res.json()
        assert p_body["page"] == page_num
        assert p_body["page_size"] == 50
        assert p_body["total_pages"] == expected_pages
        for item in p_body["items"]:
            collected_indices.append(item["error_index"])
            assert item["column_name"] == "Discount"
            assert item["error_code"] == "OUT_OF_RANGE_DISCOUNT"
            assert item["suggested_correction"]

    assert collected_indices == list(range(1, error_count + 1))

    # Full CSV download must contain exact header + all error_count items
    dl = client.get(f"/api/datasets/error-reports/{report_id}/download")
    assert dl.status_code == 200
    parsed_csv = list(csv.DictReader(StringIO(dl.text)))
    assert len(parsed_csv) == error_count
    assert [int(r["error_index"]) for r in parsed_csv] == list(range(1, error_count + 1))


def test_thousands_of_errors_grouped_streaming_and_memory_bounds(
    tmp_path: Path, pg_report_env
) -> None:
    """Verify 5,000 errors across 2,500 rows under CLOUD_512MB_DEMO with low RSS."""
    _, _, db_url, _ = pg_report_env
    demo_app = create_app(_settings(tmp_path / "demo_errs", db_url, "CLOUD_512MB_DEMO", max_upload_size_mb=10))
    client = TestClient(demo_app)
    _register_and_verify(
        client,
        demo_app,
        email="thousands@example.com",
        full_name="Bulk Error Tester",
        passphrase="silver timber forest brook",
    )

    # 2,500 rows × 2 errors/row (missing Sales + bad Discount) = 5,000 errors across 2,500 rows
    rows = [
        _row(
            **{
                "Row ID": str(i + 1),
                "Sales": "",  # missing financial value (must NEVER be auto-replaced with 0)
                "Discount": "2.50",
            }
        )
        for i in range(2500)
    ]
    res = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("five_thousand_errors.csv", _serialize_csv(rows), "text/csv")},
    )
    assert res.status_code == 422
    report_meta = res.json()["error_report"]
    report_id = report_meta["report_id"]

    assert report_meta["total_errors"] == 5000
    assert report_meta["affected_rows"] == 2500
    assert report_meta["errors_by_column"] == {"Sales": 2500, "Discount": 2500}
    assert report_meta["errors_by_type"] == {"missing_value": 2500, "range_violation": 2500}
    assert report_meta["total_pages"] == 100

    # Filter pagination by column=Sales & page_size=100
    filtered = client.get(f"/api/datasets/error-reports/{report_id}?column=Sales&page=25&page_size=100")
    assert filtered.status_code == 200
    assert filtered.json()["filtered_total_errors"] == 2500
    assert filtered.json()["total_pages"] == 25
    assert len(filtered.json()["items"]) == 100
    assert all(i["column_name"] == "Sales" and i["invalid_value"] == "(missing)" for i in filtered.json()["items"])

    # Streaming full CSV download -> 5,000 rows
    dl = client.get(f"/api/datasets/error-reports/{report_id}/download")
    assert dl.status_code == 200
    dl_rows = list(csv.DictReader(StringIO(dl.text)))
    assert len(dl_rows) == 5000

    import psutil

    rss_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"\n[ERROR_REPORT_5000_ERRORS CLOUD_512MB_DEMO] rss_mb={rss_mb:.2f}")
    assert rss_mb < 400.0


def test_multiline_csv_row_numbers_and_incomplete_structure_scans(pg_report_env) -> None:
    """Verify physical vs Excel row numbers on multiline CSVs and incomplete-scan flags."""
    app, _, _, _ = pg_report_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="multiline@example.com",
        full_name="Multiline Tester",
        passphrase="cobalt willow meadow trail",
    )

    # Row 1 (Excel row 2, physical lines 2..4): valid row with 2 embedded newlines in Product Name
    # Row 2 (Excel row 3, physical line 5): bad Discount = 1.5
    multiline_csv = _serialize_csv(
        [
            _row(**{"Row ID": "1", "Product Name": "Line1\nLine2\nLine3"}),
            _row(**{"Row ID": "2", "Discount": "1.5"}),
        ]
    )
    res_ml = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("multiline_errors.csv", multiline_csv, "text/csv")},
    )
    assert res_ml.status_code == 422
    ml_meta = res_ml.json()["error_report"]
    assert ml_meta["validation_incomplete"] is False
    ml_item = res_ml.json()["details"][0]
    assert ml_item["csv_row_number"] == 5  # Exact physical line in raw CSV
    assert ml_item["excel_row_number"] == 3  # Exact Excel row (header=1, data1=2, data2=3)

    # Jagged structure (row 3 has 3 columns) + value errors before (row 2) and after (row 4)
    jagged_text = (
        ",".join(REQUIRED_COLUMNS) + "\n"
        + ",".join(_row(**{"Row ID": "1", "Discount": "2.0"})) + "\n"
        + "bad,jagged,row\n"
        + ",".join(_row(**{"Row ID": "3", "Profit": "not_a_num"})) + "\n"
    ).encode("utf-8")
    res_jag = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("jagged_mixed.csv", jagged_text, "text/csv")},
    )
    assert res_jag.status_code == 422
    jag_meta = res_jag.json()["error_report"]
    assert jag_meta["validation_incomplete"] is True
    assert jag_meta["incomplete_reason"]
    assert jag_meta["total_errors"] == 3
    assert jag_meta["errors_by_type"]["structure_error"] == 1
    assert jag_meta["errors_by_column"]["Discount"] == 1
    assert jag_meta["errors_by_column"]["Profit"] == 1
    # Because structure is malformed, Excel row alignment is flagged unreliable (None)
    assert all(e["excel_row_number"] is None for e in res_jag.json()["details"])


def test_formula_injection_privacy_security_and_cleanup(
    pg_report_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify SEC-03 formula neutralization, log privacy, IDOR 403, expiry & account deletion."""
    app, engine, _, _ = pg_report_env

    log_buf = StringIO()
    handler = logging.StreamHandler(log_buf)
    handler.setFormatter(JsonPiiSafeFormatter())
    pl_logger = logging.getLogger("profitlens")
    pl_logger.addHandler(handler)

    try:
        owner = TestClient(app)
        other = TestClient(app)
        _register_and_verify(
            owner,
            app,
            email="rep_owner@example.com",
            full_name="Report Owner",
            passphrase="amber lighthouse ocean mist",
        )
        _register_and_verify(
            other,
            app,
            email="rep_other@example.com",
            full_name="Other User",
            passphrase="golden prairie thunder cloud",
        )

        # CSV containing formula-injection payload in Sales, numeric negative in Discount, and email in Order Date
        evil_csv = _serialize_csv(
            [
                _row(
                    **{
                        "Sales": '=CMD|" /C calc"!A0',
                        "Discount": "-0.25",
                        "Order Date": "secret_user@example.com",
                    }
                )
            ]
        )
        res = owner.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("formula_and_pii.csv", evil_csv, "text/csv")},
        )
        assert res.status_code == 422
        report_id = res.json()["error_report"]["report_id"]

        # Unauthenticated -> 401; Other user -> 403 DATASET_ACCESS_DENIED
        assert TestClient(app).get(f"/api/datasets/error-reports/{report_id}").status_code == 401
        assert TestClient(app).get(f"/api/datasets/error-reports/{report_id}/download").status_code == 401
        assert other.get(f"/api/datasets/error-reports/{report_id}").status_code == 403
        assert other.get(f"/api/datasets/error-reports/{report_id}/download").status_code == 403
        assert other.delete(f"/api/datasets/error-reports/{report_id}", headers=CSRF_HEADERS).status_code == 403

        # Formula injection neutralized in CSV download; numeric negative preserved; email masked
        dl = owner.get(f"/api/datasets/error-reports/{report_id}/download")
        assert dl.status_code == 200
        dl_rows = list(csv.DictReader(StringIO(dl.text)))
        by_col = {r["column_name"]: r["invalid_value"] for r in dl_rows}
        assert by_col["Sales"].startswith("'=CMD")
        assert by_col["Discount"] == "-0.25"
        assert "secret_user@example.com" not in by_col["Order Date"]

        # Check logs stayed PII-free
        logs = log_buf.getvalue()
        assert "secret_user@example.com" not in logs
        assert "rep_owner@example.com" not in logs
        assert '=CMD|" /C calc"!A0' not in logs

        # Create a 2nd report, test expiry cleanup sweep + account deletion outbox cascade
        res2 = owner.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            files={"file": ("second_bad.csv", evil_csv, "text/csv")},
        )
        report_id_2 = res2.json()["error_report"]["report_id"]

        with Session(engine) as db:
            r1 = db.get(ValidationErrorReport, uuid.UUID(report_id))
            assert r1 is not None
            r1.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        assert owner.get(f"/api/datasets/error-reports/{report_id}").status_code == 404
        with Session(engine) as db:
            sweep = app.state.dataset_service.run_cleanup_sweep(db)
            assert sweep["expired_reports_cleaned"] == 1
            assert db.get(ValidationErrorReport, uuid.UUID(report_id)) is None

        # Simulate transient delete error on account deletion -> PendingBlobDeletion retains report blob_key
        orig_del = app.state.blob_store.delete_prefix
        monkeypatch.setattr(app.state.blob_store, "delete_prefix", lambda _p: (_ for _ in ()).throw(OSError("R2 down")))
        del_acc = owner.request(
            "DELETE",
            "/api/auth/account",
            headers=CSRF_HEADERS,
            json={"current_password": "amber lighthouse ocean mist"},
        )
        assert del_acc.status_code == 200
        monkeypatch.setattr(app.state.blob_store, "delete_prefix", orig_del)

        with Session(engine) as db:
            assert db.get(ValidationErrorReport, uuid.UUID(report_id_2)) is None
            assert len(db.execute(select(PendingBlobDeletion)).scalars().all()) == 1
            sweep2 = app.state.dataset_service.run_cleanup_sweep(db)
            assert sweep2["outbox_blobs_resolved"] == 1
            assert db.execute(select(PendingBlobDeletion)).scalars().all() == []
    finally:
        pl_logger.removeHandler(handler)


def test_error_report_quota_delete_and_rate_limiting(
    tmp_path: Path, pg_report_env
) -> None:
    """Verify max_user_error_reports quota (409), report DELETE, and read rate limit (429)."""
    _, _, db_url, _ = pg_report_env
    capped_app = create_app(
        _settings(tmp_path / "quota_rep", db_url, max_user_error_reports=2)
    )
    client = TestClient(capped_app)
    _register_and_verify(
        client,
        capped_app,
        email="rep_quota@example.com",
        full_name="Quota Tester",
        passphrase="copper lantern summit ridge",
    )

    bad_csv = _serialize_csv([_row(**{"Discount": "2.0"})])
    r1 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("bad1.csv", bad_csv, "text/csv")},
    )
    r2 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("bad2.csv", bad_csv, "text/csv")},
    )
    assert r1.status_code == 422 and r2.status_code == 422
    rep1 = r1.json()["error_report"]["report_id"]

    # 3rd fails with 409 QUOTA_EXCEEDED
    r3 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("bad3.csv", bad_csv, "text/csv")},
    )
    assert r3.status_code == 409
    assert r3.json()["code"] == "QUOTA_EXCEEDED"

    # Deleting report 1 frees slot cleanly
    assert client.delete(f"/api/datasets/error-reports/{rep1}", headers=CSRF_HEADERS).status_code == 200
    assert len(client.get("/api/datasets/error-reports").json()["reports"]) == 1

    # Read rate limit (> 60/min -> 429 + Retry-After)
    rep2 = r2.json()["error_report"]["report_id"]
    for _ in range(60):
        assert client.get(f"/api/datasets/error-reports/{rep2}?page=1").status_code == 200
    blocked = client.get(f"/api/datasets/error-reports/{rep2}?page=1")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
