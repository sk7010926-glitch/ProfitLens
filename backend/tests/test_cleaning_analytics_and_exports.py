"""Phase 6 unit, integration, KPI ground-truth, export, security, and memory tests."""

import csv
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import time
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import psutil
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.config import BACKEND_DIR, PROFILE_DEFAULTS, Settings, get_database_url
from app.db.database import dispose_db_engine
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
        "City": "Fairfield",
        "State": "Connecticut",
        "Postal Code": "6824",
        "Region": "East",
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
def pg_phase6_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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


def test_superstore_cleaning_kpis_breakdowns_and_duplicate_toggle_tc_kpi_01_02(
    pg_phase6_env,
) -> None:
    """TC-VAL-05, TC-KPI-01, TC-KPI-02 & NFR-02: Superstore ground truth, include/exclude, timing."""
    app, _, _, _ = pg_phase6_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="kpi_truth@example.com",
        full_name="KPI Verifier",
        passphrase="quiet river maple lantern",
    )

    builtin = client.post("/api/datasets/builtin", headers=CSRF_HEADERS)
    assert builtin.status_code == 201
    ds_id = builtin.json()["dataset_id"]

    # Verify cleaning_summary before/after counts
    cleaning = builtin.json()["cleaning_summary"]
    assert cleaning["postal_codes_padded"] == 438
    assert cleaning["non_breaking_spaces_replaced"] == 427
    assert cleaning["exact_business_duplicate_pairs"] == 1
    assert cleaning["exact_business_duplicate_rows_flagged"] == 1
    assert cleaning["split_order_product_pairs"] == 7
    assert cleaning["product_id_multi_name_count"] == 32
    assert cleaning["product_name_multi_id_count"] == 16
    assert cleaning["before_after"]["rows_before"] == 9994
    assert cleaning["before_after"]["rows_after"] == 9994
    assert cleaning["before_after"]["rows_deleted"] == 0

    # Dashboard unfiltered (duplicate_mode="include") + NFR-02 timing check (<= 500ms)
    t0 = time.perf_counter()
    dash_inc = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {"duplicate_mode": "include"}, "trend_granularity": "monthly"},
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert dash_inc.status_code == 200
    assert elapsed_ms <= 500.0, f"Dashboard took {elapsed_ms:.1f}ms"
    d = dash_inc.json()

    assert d["row_count"] == 9994
    assert d["contains_non_positive_rows"] is False
    k = d["kpis"]
    assert k["total_sales"] == pytest.approx(2297200.86, abs=0.01)
    assert k["total_order_line_profit"] == pytest.approx(286397.02, abs=0.01)
    assert k["profit_margin_pct"] == pytest.approx(12.47, abs=0.01)
    assert k["unique_orders"] == 5009
    assert k["units_sold"] == 37873
    assert k["loss_making_lines"] == 1871
    assert k["loss_making_line_rate_pct"] == pytest.approx(18.72, abs=0.01)
    assert k["break_even_lines"] == 65
    assert k["total_loss_amount"] > 0

    # Check trends (48 months) & category/region/discount breakdowns match data-quality.md
    assert len(d["trends"]) == 48
    by_cat = {c["category"]: c for c in d["by_category"]}
    assert by_cat["Technology"]["sales"] == pytest.approx(836154.03, abs=0.01)
    assert by_cat["Technology"]["profit"] == pytest.approx(145454.95, abs=0.01)
    assert by_cat["Office Supplies"]["sales"] == pytest.approx(719047.03, abs=0.01)
    assert by_cat["Office Supplies"]["profit"] == pytest.approx(122490.80, abs=0.01)
    assert by_cat["Furniture"]["sales"] == pytest.approx(741999.80, abs=0.01)
    assert by_cat["Furniture"]["profit"] == pytest.approx(18451.27, abs=0.01)

    by_reg = {r["region"]: r for r in d["by_region"]}
    assert by_reg["West"]["profit"] == pytest.approx(108418.45, abs=0.01)
    assert by_reg["East"]["profit"] == pytest.approx(91522.78, abs=0.01)
    assert by_reg["South"]["profit"] == pytest.approx(46749.43, abs=0.01)
    assert by_reg["Central"]["profit"] == pytest.approx(39706.36, abs=0.01)

    assert len(d["by_discount_tier"]) == 12
    tier_map = {t["tier_label"]: t for t in d["by_discount_tier"]}
    assert tier_map["0%"]["line_count"] == 4798
    assert tier_map["0%"]["loss_line_count"] == 0
    assert tier_map["80%"]["line_count"] == 300
    assert tier_map["80%"]["loss_line_count"] == 300

    # Mandatory disclaimers distinguish order-line profit vs accounting P&L and non-causal discount
    assert "not company-wide accounting net p&l" in d["disclaimers"]["profit_scope"].lower()
    assert "does not prove causation" in d["disclaimers"]["discount_causality"].lower()

    # Yearly granularity check
    dash_yr = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {}, "trend_granularity": "yearly"},
    )
    assert dash_yr.status_code == 200
    years = {y["period"]: y for y in dash_yr.json()["trends"]}
    assert set(years.keys()) == {"2014", "2015", "2016", "2017"}
    assert years["2017"]["sales"] == pytest.approx(733215.26, abs=0.01)

    # Toggle duplicate_mode="exclude" removes exactly Row ID 3407 (1 row)
    dash_exc = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {"duplicate_mode": "exclude"}},
    )
    assert dash_exc.status_code == 200
    de = dash_exc.json()
    assert de["row_count"] == 9993
    assert de["kpis"]["total_sales"] == pytest.approx(2297200.86 - 281.372, abs=0.02)
    assert de["kpis"]["total_order_line_profit"] == pytest.approx(286397.02 + 12.0588, abs=0.02)

    # Check MEM-TEST-01: Superstore DataFrame footprint < 30 MB
    mem_mb = app.state.session_store.total_memory_bytes / (1024 * 1024)
    print(f"\n[MEM-TEST-01 Superstore DF RAM] mem_mb={mem_mb:.2f} dashboard_ms={elapsed_ms:.1f}")
    assert mem_mb < 30.0

    # Verify original Superstore file checksum untouched
    raw_path = Path(BACKEND_DIR) / "data" / "Sample - Superstore.csv"
    assert raw_path.stat().st_size == EXPECTED_SUPERSTORE_SIZE
    assert hashlib.sha256(raw_path.read_bytes()).hexdigest().upper() == EXPECTED_SUPERSTORE_SHA256


def test_mixed_orders_zero_negative_guards_collisions_and_inspector_tc_kpi_03_04_05(
    pg_phase6_env,
) -> None:
    """TC-KPI-03/04/05: Mixed order loss vs net loss, Margin=N/A guards, collisions, sorting."""
    app, _, _, _ = pg_phase6_env
    client = TestClient(app)
    _register_and_verify(
        client,
        app,
        email="edge_kpis@example.com",
        full_name="Edge KPI Analyst",
        passphrase="silver timber forest brook",
    )

    custom_csv = _serialize_csv(
        [
            # Order MIXED: net +20, has 1 loss line (-10)
            _row(**{"Row ID": "1", "Order ID": "ORD-MIXED", "Product ID": "DUP-PID-1", "Product Name": "Item Alpha", "Sales": "100.00", "Profit": "30.00", "Quantity": "2", "Discount": "0.0"}),
            _row(**{"Row ID": "2", "Order ID": "ORD-MIXED", "Product ID": "DUP-PID-1", "Product Name": "Item Beta", "Sales": "50.00", "Profit": "-10.00", "Quantity": "1", "Discount": "0.3"}),
            # Order NETLOSS: net -15, has 1 loss line (-20)
            _row(**{"Row ID": "3", "Order ID": "ORD-NETLOSS", "Product ID": "OFF-1", "Product Name": "Paper Pad", "Sales": "40.00", "Profit": "5.00", "Quantity": "1", "Discount": "0.0"}),
            _row(**{"Row ID": "4", "Order ID": "ORD-NETLOSS", "Product ID": "OFF-2", "Product Name": "Binder Clip", "Sales": "40.00", "Profit": "-20.00", "Quantity": "1", "Discount": "0.5"}),
            # Non-positive Sales row in South with missing Ship Date and missing Customer Name
            _row(**{"Row ID": "5", "Order ID": "ORD-RETURN", "Region": "South", "Ship Date": "", "Customer Name": "NA", "Sales": "-60.00", "Profit": "-15.00", "Quantity": "1", "Discount": "0.2", "Product Name": '=CMD|" /C calc"!A0'}),
        ]
    )
    up = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("mixed_edge.csv", custom_csv, "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    # Overall: 3 unique orders; 3 orders with >=1 loss line; 2 net loss orders (ORD-NETLOSS, ORD-RETURN)
    dash_all = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {}},
    ).json()
    assert dash_all["contains_non_positive_rows"] is True
    assert dash_all["kpis"]["unique_orders"] == 3
    assert dash_all["kpis"]["orders_with_any_loss_line"] == 3
    assert dash_all["kpis"]["net_loss_making_orders"] == 2

    # Non-positive Sales slice (Region=South -> Sales=-60, Profit=-15): Margin MUST be None (never +25%)
    dash_neg = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["South"]}},
    ).json()
    assert dash_neg["contains_non_positive_rows"] is True
    assert dash_neg["kpis"]["total_sales"] == -60.0
    assert dash_neg["kpis"]["total_order_line_profit"] == -15.0
    assert dash_neg["kpis"]["profit_margin_pct"] is None
    assert dash_neg["by_ship_mode"][0]["avg_lead_time_days"] is None  # missing Ship Date

    # Empty filter slice -> zero guards
    dash_empty = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["NonExistent"]}},
    ).json()
    assert dash_empty["row_count"] == 0
    assert dash_empty["kpis"]["total_sales"] == 0.0
    assert dash_empty["kpis"]["profit_margin_pct"] is None
    assert dash_empty["kpis"]["aov"] is None
    assert dash_empty["kpis"]["loss_making_line_rate_pct"] is None

    # Inspector product_groups keeps DUP-PID-1 distinct by (Product ID, Product Name)
    insp_prod = client.post(
        f"/api/datasets/{ds_id}/inspector",
        headers=CSRF_HEADERS,
        json={"view": "product_groups", "search": "DUP-PID-1", "page_size": 25},
    )
    assert insp_prod.status_code == 200
    items = insp_prod.json()["items"]
    assert len(items) == 2
    assert {i["product_name"] for i in items} == {"Item Alpha", "Item Beta"}
    assert all(i["has_id_collision"] is True for i in items)

    # Inspector rejects disallowed sort_by & invalid page_size
    assert (
        client.post(
            f"/api/datasets/{ds_id}/inspector",
            headers=CSRF_HEADERS,
            json={"view": "loss_lines", "sort_by": "__import__('os')"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/datasets/{ds_id}/inspector",
            headers=CSRF_HEADERS,
            json={"view": "loss_lines", "page_size": 30},
        ).status_code
        == 422
    )


def test_filter_reconciliation_exports_formula_guard_and_ownership_tc_kpi_06_exp_sec(
    pg_phase6_env,
) -> None:
    """TC-KPI-06, TC-EXP-01..03 & TC-SEC-01: Parity across endpoints, formula guard, IDOR 403."""
    app, _, _, _ = pg_phase6_env
    user_a = TestClient(app)
    user_b = TestClient(app)

    _register_and_verify(
        user_a,
        app,
        email="exp_a@example.com",
        full_name="Exporter A",
        passphrase="cobalt willow meadow trail",
    )
    _register_and_verify(
        user_b,
        app,
        email="exp_b@example.com",
        full_name="Exporter B",
        passphrase="amber lighthouse ocean mist",
    )

    csv_bytes = _serialize_csv(
        [
            _row(
                **{
                    "Row ID": "1",
                    "Order ID": "ORD-1",
                    "Category": "Furniture",
                    "Sub-Category": "Tables",
                    "Region": "East",
                    "Postal Code": "6824",
                    "Product Name": '=CMD|" /C calc"!A0',
                    "Sales": "100.00",
                    "Profit": "-12.06",
                    "Discount": "0.3",
                }
            ),
            _row(
                **{
                    "Row ID": "2",
                    "Order ID": "ORD-2",
                    "Category": "Technology",
                    "Sub-Category": "Phones",
                    "Region": "West",
                    "Postal Code": "90210",
                    "Product Name": "Safe Phone",
                    "Sales": "250.00",
                    "Profit": "50.00",
                    "Discount": "0.0",
                }
            ),
        ]
    )
    up = user_a.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("export_check.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    filters = {
        "regions": ["East"],
        "categories": ["Furniture"],
        "profit_sign": "loss_making",
        "discount_min": 0.2,
        "discount_max": 0.5,
    }
    dash = user_a.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": filters},
    ).json()
    insp = user_a.post(
        f"/api/datasets/{ds_id}/inspector",
        headers=CSRF_HEADERS,
        json={"view": "loss_lines", "filters": filters},
    ).json()
    exp_json = user_a.post(
        f"/api/datasets/{ds_id}/export/json",
        headers=CSRF_HEADERS,
        json={"filters": filters},
    )
    exp_csv = user_a.post(
        f"/api/datasets/{ds_id}/export/csv",
        headers=CSRF_HEADERS,
        json={"filters": filters},
    )
    cleaned_csv = user_a.get(f"/api/datasets/{ds_id}/export/cleaned-csv")

    assert exp_json.status_code == 200
    assert exp_csv.status_code == 200
    assert cleaned_csv.status_code == 200

    # Cross-endpoint reconciliation (TC-KPI-06)
    json_body = json.loads(exp_json.text)
    assert dash["row_count"] == insp["total_items"] == json_body["row_count"] == 1
    assert dash["kpis"] == json_body["kpis"]

    # CSV formula injection guard + numeric negative preserved + 5-digit ZIP preserved
    filtered_rows = list(csv.DictReader(StringIO(exp_csv.text)))
    assert len(filtered_rows) == 1
    assert filtered_rows[0]["Product Name"].startswith("'=CMD")
    assert filtered_rows[0]["Profit"] == "-12.06"
    assert filtered_rows[0]["Postal Code"] == "06824"

    cleaned_rows = list(csv.DictReader(StringIO(cleaned_csv.text)))
    assert len(cleaned_rows) == 2
    assert cleaned_rows[0]["Product Name"].startswith("'=CMD")
    assert cleaned_rows[0]["Postal Code"] == "06824"

    # Security: unauthenticated -> 401; User B -> 403 DATASET_ACCESS_DENIED
    anon = TestClient(app)
    assert anon.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 401
    assert user_b.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 403
    assert user_b.post(f"/api/datasets/{ds_id}/inspector", headers=CSRF_HEADERS, json={}).status_code == 403
    assert user_b.post(f"/api/datasets/{ds_id}/export/csv", headers=CSRF_HEADERS, json={}).status_code == 403
    assert user_b.post(f"/api/datasets/{ds_id}/export/json", headers=CSRF_HEADERS, json={}).status_code == 403
    assert user_b.get(f"/api/datasets/{ds_id}/export/cleaned-csv").status_code == 403


def test_lru_rehydration_active_reader_pin_and_memory_profiles_mem_02_03_04_cloud(
    tmp_path: Path, pg_phase6_env
) -> None:
    """MEM-TEST-02/03/04 & CLOUD-MEM-TEST-01: Eviction, re-hydration, pin defer, and RSS stress."""
    _, _, db_url, _ = pg_phase6_env

    # 1. LRU eviction (max_memory_datasets=1) & typed ZIP re-hydration (MEM-TEST-03)
    lru_app = create_app(
        _settings(tmp_path / "lru", db_url, "CLOUD_512MB_DEMO", max_upload_size_mb=10)
    )
    client = TestClient(lru_app)
    _register_and_verify(
        client,
        lru_app,
        email="mem_p6@example.com",
        full_name="Memory Analyst",
        passphrase="copper lantern summit ridge",
    )

    csv_zip = _serialize_csv([_row(**{"Postal Code": "6824", "Sales": "200.00", "Profit": "40.00"})])
    ds1 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("ds1.csv", csv_zip, "text/csv")},
    ).json()["dataset_id"]
    ds2 = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("ds2.csv", _serialize_csv([_row(**{"Order ID": "ORD-2"})]), "text/csv")},
    ).json()["dataset_id"]

    # Query ds1 then ds2 -> max_memory_datasets=1 evicts ds1 cleanly
    assert client.post(f"/api/datasets/{ds1}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    assert client.post(f"/api/datasets/{ds2}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    assert lru_app.state.session_store.cache_count == 1

    # Re-querying ds1 re-hydrates from cleaned.csv.gz preserving "06824" ZIP string
    rehydrated_csv = client.post(
        f"/api/datasets/{ds1}/export/csv", headers=CSRF_HEADERS, json={}
    )
    assert rehydrated_csv.status_code == 200
    assert list(csv.DictReader(StringIO(rehydrated_csv.text)))[0]["Postal Code"] == "06824"

    # 2. Active-reader pin defers cache eviction until reader exits (MEM-TEST-04)
    ds1_uuid = uuid.UUID(ds1)
    blob_key_1 = f"datasets/{list(lru_app.state.session_store._cache.values())[0].blob_key.split('/')[1]}/{ds1}"
    with lru_app.state.session_store.pin_dataset(dataset_id=ds1_uuid, blob_key=blob_key_1):
        removed_now = lru_app.state.session_store.mark_for_delete(ds1_uuid)
        assert removed_now is False
        assert lru_app.state.session_store.snapshot_stats()["total_active_readers"] == 1
    assert lru_app.state.session_store.cache_count == 0

    # 3. CLOUD-MEM-TEST-01: ~5.5 MB upload + dashboard + streaming export under CLOUD_512MB_DEMO
    client.delete(f"/api/datasets/{ds1}", headers=CSRF_HEADERS)
    client.delete(f"/api/datasets/{ds2}", headers=CSRF_HEADERS)

    template = ",".join(_row()) + "\n"
    header = ",".join(REQUIRED_COLUMNS) + "\n"
    rep_5mb = max(1, (5_500_000 - len(header)) // len(template))
    csv_5mb = (header + template * rep_5mb).encode("utf-8")

    up_5mb = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("cloud_5mb.csv", csv_5mb, "text/csv")},
    )
    assert up_5mb.status_code == 201
    ds_5mb = up_5mb.json()["dataset_id"]

    assert client.post(f"/api/datasets/{ds_5mb}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    exp_5mb = client.post(f"/api/datasets/{ds_5mb}/export/csv", headers=CSRF_HEADERS, json={})
    assert exp_5mb.status_code == 200
    demo_rss = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"\n[CLOUD-MEM-TEST-01 5.5MB E2E] rss_mb={demo_rss:.2f}")
    assert demo_rss < 400.0

    # 4. MEM-TEST-02: ~19 MB (100,000 rows) under LOCAL_DEV -> clean, query, 5k-chunk export
    client.delete(f"/api/datasets/{ds_5mb}", headers=CSRF_HEADERS)
    local_app = create_app(_settings(tmp_path / "local_100k", db_url, "LOCAL_DEV"))
    local_client = TestClient(local_app)
    assert (
        local_client.post(
            "/api/auth/login",
            headers=CSRF_HEADERS,
            json={"email": "mem_p6@example.com", "password": "copper lantern summit ridge"},
        ).status_code
        == 200
    )
    csv_100k = (header + template * 100_000).encode("utf-8")
    t0 = time.perf_counter()
    up_100k = local_client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("stress_100k.csv", csv_100k, "text/csv")},
    )
    assert up_100k.status_code == 201
    ds_100k = up_100k.json()["dataset_id"]
    assert local_client.post(f"/api/datasets/{ds_100k}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    exp_100k = local_client.post(f"/api/datasets/{ds_100k}/export/csv", headers=CSRF_HEADERS, json={})
    assert exp_100k.status_code == 200
    total_ms = (time.perf_counter() - t0) * 1000
    local_rss = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"[MEM-TEST-02 100k E2E] elapsed_ms={total_ms:.0f} rss_mb={local_rss:.2f}")
    assert local_rss < 512.0


def test_phase8_matrix_health_score_and_lineage_tc_p8_01_03(pg_phase6_env) -> None:
    """Verify NF-12 Profitability Matrix, FU-01 Data Health Score & FU-02 Data Lineage."""
    app, _, _, _ = pg_phase6_env
    client = TestClient(app)

    _register_and_verify(
        client,
        app,
        email="p8_owner@example.com",
        full_name="Phase 8 Owner",
        passphrase="quiet river maple lantern",
    )
    builtin = client.post("/api/datasets/builtin", headers=CSRF_HEADERS)
    assert builtin.status_code == 201
    detail = builtin.json()
    ds_id = detail["dataset_id"]

    # FU-01 Data Health Score: original vs cleaned normalization visibility
    health = detail["data_health"]
    assert health is not None
    assert sum(health["formula_weights"].values()) == pytest.approx(1.0)
    assert 0.0 <= health["overall_score"] <= 100.0
    assert health["cleaned_score"] > health["overall_score"]
    assert health["cleaned_sub_scores"]["encoding_hygiene"] == 100.0
    assert health["deductions"]["postal_codes_needing_padding"] == 438
    assert "not financial profitability" in health["note"].lower()

    # FU-02 Data Lineage: Original -> Validation -> Cleaning -> Analytics
    lineage = detail["lineage"]
    assert [s["stage"] for s in lineage] == [
        "original_dataset",
        "validation",
        "cleaning",
        "analytics",
    ]
    assert (
        lineage[0]["details"]["source_sha256"]
        == "58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97"
    )
    assert lineage[2]["details"]["rows_deleted"] == 0

    # NF-12 Profitability Matrix matches /dashboard KPIs identically
    dash = client.post(
        f"/api/datasets/{ds_id}/dashboard",
        headers=CSRF_HEADERS,
        json={"filters": {"categories": ["Furniture"], "duplicate_mode": "exclude"}},
    ).json()
    mat_resp = client.post(
        f"/api/datasets/{ds_id}/matrix",
        headers=CSRF_HEADERS,
        json={"filters": {"categories": ["Furniture"], "duplicate_mode": "exclude"}, "limit": 250},
    )
    assert mat_resp.status_code == 200
    mat = mat_resp.json()
    assert mat["row_count"] == dash["row_count"]
    assert mat["returned_points"] <= 250
    assert sum(mat["quadrant_counts"].values()) == mat["total_product_groups"]
    q_sales = sum(v["total_sales"] for v in mat["quadrant_totals"].values())
    q_profit = sum(v["total_profit"] for v in mat["quadrant_totals"].values())
    assert q_sales == pytest.approx(dash["kpis"]["total_sales"], abs=0.05)
    assert q_profit == pytest.approx(dash["kpis"]["total_order_line_profit"], abs=0.05)
    assert sum(m["sales"] for m in mat["matrix_2d"]) == pytest.approx(
        dash["kpis"]["total_sales"], abs=0.05
    )

    # Empty filter result |F|==0 handles Matrix cleanly
    empty_mat = client.post(
        f"/api/datasets/{ds_id}/matrix",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["NonExistentRegion"]}},
    )
    assert empty_mat.status_code == 200
    assert empty_mat.json()["total_product_groups"] == 0
    assert empty_mat.json()["points"] == []

    # JSON export includes Export lineage stage with active filter_echo and zero customer PII
    exp_json = client.post(
        f"/api/datasets/{ds_id}/export/json",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["West"]}},
    )
    assert exp_json.status_code == 200
    exp_payload = exp_json.json()
    assert exp_payload["lineage"][-1]["stage"] == "export"
    assert exp_payload["lineage"][-1]["details"]["filter_echo"]["regions"] == ["West"]
    assert "Claire Gute" not in exp_json.text

    # Clean single-row upload scores 100.0 and unauthorized user receives 403 on /matrix
    clean_csv = _serialize_csv([_row(**{"Postal Code": "06824"})])
    up_clean = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("perfect.csv", clean_csv, "text/csv")},
    )
    assert up_clean.status_code == 201
    assert up_clean.json()["data_health"]["overall_score"] == 100.0

    other = TestClient(app)
    _register_and_verify(
        other,
        app,
        email="p8_intruder@example.com",
        full_name="Phase 8 Intruder",
        passphrase="quiet river maple lantern",
    )
    assert (
        other.post(f"/api/datasets/{ds_id}/matrix", headers=CSRF_HEADERS, json={}).status_code
        == 403
    )
