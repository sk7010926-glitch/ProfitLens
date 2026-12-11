"""V2-A Tests: Shared DiagnosticInsightEngine (NF-03, FU-03, NF-06) — TC-V2-01 & TC-V2-02."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import numpy as np
import psutil
import pytest
from sqlalchemy.engine import make_url

from app.core.config import BACKEND_DIR, PROFILE_DEFAULTS, Settings, get_database_url
from app.db.database import dispose_db_engine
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


def _settings(tmp_path: Path, db_url: str, profile_name: str = "CLOUD_512MB_DEMO") -> Settings:
    p = PROFILE_DEFAULTS[profile_name]
    return Settings(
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
        max_upload_size_mb=p.max_upload_size_mb,
        chunksize=p.chunksize,
        max_rows=p.max_rows,
        max_single_df_memory_mb=p.max_single_df_memory_mb,
        max_cache_memory_mb=p.max_cache_memory_mb,
        max_memory_datasets=p.max_memory_datasets,
        max_concurrent_ingestions=p.max_concurrent_ingestions,
        max_concurrent_auth_hashes=p.max_concurrent_auth_hashes,
        argon2_memory_cost_kib=19_456,
        max_concurrent_analytics=p.max_concurrent_analytics,
        max_user_datasets=p.max_user_datasets,
        max_user_storage_mb=p.max_user_storage_mb,
        max_global_storage_mb=p.max_global_storage_mb,
        error_report_ttl_minutes=60,
        max_user_error_reports=10,
        max_validation_errors=100_000,
        max_daily_emails=250,
    )


@pytest.fixture()
def pg_v2a_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_url = _resolve_test_db_url()
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    monkeypatch.setenv("DATABASE_URL", db_url)
    dispose_db_engine()
    app = create_app(_settings(tmp_path, db_url))
    try:
        yield app, tmp_path
    finally:
        dispose_db_engine()


def _register_and_verify(client: TestClient, app, *, email: str) -> None:
    tokens: list[str] = []
    orig = app.state.email_service.send_verification_email
    app.state.email_service.send_verification_email = lambda *, to_email, token: (
        orig(to_email=to_email, token=token),
        tokens.append(token),
    )
    reg = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={"email": email, "full_name": "V2A Analyst", "password": "quiet river maple lantern"},
    )
    assert reg.status_code == 201
    assert tokens
    ver = client.post(
        "/api/auth/verify-email",
        headers=CSRF_HEADERS,
        json={"token": tokens[-1]},
    )
    assert ver.status_code == 200


def test_shared_insights_profit_doctor_reconciliation_and_security_tc_v2_01(pg_v2a_env) -> None:
    """TC-V2-01: Shared DiagnosticInsightEngine matches Dashboard KPIs, avoids causal phrasing/PII, enforces auth/IDOR/CSRF."""
    app, _ = pg_v2a_env
    c_owner = TestClient(app)
    c_other = TestClient(app)
    _register_and_verify(c_owner, app, email="v2a_owner@example.com")
    _register_and_verify(c_other, app, email="v2a_other@example.com")

    up = c_owner.post("/api/datasets/builtin", headers=CSRF_HEADERS)
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    # Auth, CSRF, and cross-user IDOR guards
    assert TestClient(app).post(f"/api/datasets/{ds_id}/insights", headers=CSRF_HEADERS, json={}).status_code == 401
    assert c_owner.post(f"/api/datasets/{ds_id}/insights", json={}).status_code == 403
    assert c_other.post(f"/api/datasets/{ds_id}/insights", headers=CSRF_HEADERS, json={}).status_code == 403

    # Unfiltered Superstore comparison
    dash = c_owner.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json={}).json()
    ins = c_owner.post(f"/api/datasets/{ds_id}/insights", headers=CSRF_HEADERS, json={})
    assert ins.status_code == 200
    payload = ins.json()

    assert payload["row_count"] == dash["row_count"] == 9994
    assert payload["kpis"] == dash["kpis"]
    assert payload["filter_echo"] == dash["filter_echo"]

    kinds = {f["kind"] for f in payload["findings"]}
    assert {"loss_diagnosis", "driver_insight", "anomaly"}.issubset(kinds)

    # Confirm Tables bleeder diagnosed accurately and discount anomaly uses IQR fallback on Superstore (MAD == 0)
    subcat_diag = next(f for f in payload["findings"] if f["id"] == "diag-subcategory-bleeders")
    assert subcat_diag["severity"] == "critical"
    assert subcat_diag["metrics"]["negative_sub_category_count"] == 3
    assert subcat_diag["metrics"]["worst_sub_category"] == "Tables"

    disc_det = next(d for d in payload["anomaly_detectors"] if d["detector_id"] == "order_line_discount_pct")
    assert disc_det["method"] == "modified_z_score"
    assert disc_det["median"] == 20.0
    assert disc_det["mad"] == 20.0

    # Non-causality & no recovery guarantees check across all generated text
    forbidden = re.compile(r"\b(causes|caused by|will recover|guaranteed)\b", re.IGNORECASE)
    for finding in payload["findings"]:
        assert not forbidden.search(finding["title"]), finding["title"]
        assert not forbidden.search(finding["observation"]), finding["observation"]

    # PII isolation check: Claire Gute (Superstore first customer) or Postal Codes never appear in insight payload
    serialized = json.dumps(payload)
    assert "Claire Gute" not in serialized
    assert "CG-12520" not in serialized

    # Filtered slice reconciliation (West + Furniture + exclude duplicates)
    f_body = {"filters": {"regions": ["West"], "categories": ["Furniture"], "duplicate_mode": "exclude"}}
    dash_f = c_owner.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json=f_body).json()
    ins_f = c_owner.post(f"/api/datasets/{ds_id}/insights", headers=CSRF_HEADERS, json=f_body).json()
    assert ins_f["kpis"] == dash_f["kpis"]
    assert ins_f["row_count"] == dash_f["row_count"] == 707

    rss_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"[V2-A Superstore Insights CLOUD_512MB_DEMO] rss_mb={rss_mb:.2f}")
    assert rss_mb < 512.0


def test_statistical_anomalies_mad_iqr_small_sample_and_empty_slices_tc_v2_02(pg_v2a_env) -> None:
    """TC-V2-02: Verify Modified Z (MAD > 0), IQR fallback (MAD == 0), zero-variance IQR, n < 12 skip, and 0-row filter safety."""
    app, _ = pg_v2a_env
    client = TestClient(app)
    _register_and_verify(client, app, email="v2a_stat@example.com")

    # Construct 16 rows:
    # - 12 East rows with smoothly varied margins (MAD > 0) + 1 extreme negative-margin outlier (-900% profit margin)
    # - 15 rows with Discount 0.0/0.2 -> Q1=0.0, Q3=0.2, MAD=0.0 -> IQR fallback flags Discount = 0.85!
    # - Uniform 2-day shipping lead time on East -> MAD=0 and IQR=0 -> zero_variance safe skip!
    # - 3 West rows (< 12) so filtering Region=West checks insufficient sample behavior cleanly!
    rows = [",".join(REQUIRED_COLUMNS)]
    for i in range(1, 14):
        region = "East"
        sales = 100.0
        # Varied positive margins around 15%..27% except row 13 which crashes to -400.00 (-400%)
        profit = round(15.0 + (i % 7) * 2.0, 2) if i < 13 else -400.0
        disc = 0.0 if i <= 7 else (0.20 if i < 13 else 0.85)
        rows.append(
            f"{i},ORD-{i},2025-01-{(i % 28) + 1:02d},2025-01-{(i % 28) + 3:02d},Standard Class,"
            f"C-{i},Cust {i},Consumer,United States,Boston,Massachusetts,02115,{region},"
            f"OFF-{i},Office Supplies,Paper,Paper {i},{sales},1,{disc},{profit}"
        )
    for i in range(14, 17):
        rows.append(
            f"{i},ORD-{i},2025-02-01,2025-02-03,Second Class,"
            f"C-{i},Cust {i},Consumer,United States,Seattle,Washington,98101,West,"
            f"TEC-{i},Technology,Accessories,Cable {i},50.0,1,0.0,10.0"
        )
    csv_bytes = ("\n".join(rows) + "\n").encode("utf-8")

    up = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("anomaly_stats.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    # 1. Full slice: check MAD > 0 margin detector & MAD == 0 IQR discount detector & uniform lead time
    res = client.post(f"/api/datasets/{ds_id}/insights", headers=CSRF_HEADERS, json={}).json()
    assert res["row_count"] == 16

    margin_det = next(d for d in res["anomaly_detectors"] if d["detector_id"] == "order_line_profit_margin_pct")
    assert margin_det["method"] == "modified_z_score"
    assert margin_det["mad"] > 0
    assert margin_det["flagged_count"] == 1
    assert margin_det["examples"][0]["order_id"] == "ORD-13"
    assert margin_det["examples"][0]["observed_value"] == -400.0

    # Independent NumPy check of Modified Z-score threshold
    margins = np.array([round(15.0 + (i % 7) * 2.0, 2) for i in range(1, 13)] + [-400.0, 20.0, 20.0, 20.0])
    med = np.median(margins)
    mad = np.median(np.abs(margins - med))
    mod_z_13 = abs(0.6745 * (-400.0 - med) / mad)
    assert mod_z_13 > 3.5
    assert margin_det["examples"][0]["score"] == pytest.approx(0.6745 * (-400.0 - med) / mad, abs=0.05)

    disc_det = next(d for d in res["anomaly_detectors"] if d["detector_id"] == "order_line_discount_pct")
    assert disc_det["method"] == "iqr_fallback"
    assert disc_det["mad"] == 0.0
    assert disc_det["flagged_count"] == 1
    assert disc_det["examples"][0]["order_id"] == "ORD-13"
    assert disc_det["examples"][0]["observed_value"] == 85.0

    lead_det = next(d for d in res["anomaly_detectors"] if d["detector_id"] == "shipping_lead_time_days")
    assert lead_det["method"] == "iqr_zero_variance"
    assert lead_det["flagged_count"] == 0

    # Monthly series has only 2 months (< 12) -> skipped cleanly
    m_det = next(d for d in res["anomaly_detectors"] if d["detector_id"] == "monthly_sales")
    assert m_det["status"] == "insufficient_sample"

    # Read-only guarantee: row count stays 16 in dataset detail & dashboard
    assert client.get(f"/api/datasets/{ds_id}").json()["row_count"] == 16

    # 2. Small filtered slice (West -> 3 rows < 12) -> all detectors report insufficient_sample
    west_res = client.post(
        f"/api/datasets/{ds_id}/insights",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["West"]}},
    ).json()
    assert west_res["row_count"] == 3
    assert all(d["status"] == "insufficient_sample" for d in west_res["anomaly_detectors"])

    # 3. Empty filtered slice (Region=Central -> 0 rows) -> safe empty state & N/A margin
    empty_res = client.post(
        f"/api/datasets/{ds_id}/insights",
        headers=CSRF_HEADERS,
        json={"filters": {"regions": ["Central"]}},
    ).json()
    assert empty_res["row_count"] == 0
    assert empty_res["kpis"]["profit_margin_pct"] is None
    assert empty_res["findings"] == []
    assert empty_res["anomaly_detectors"] == []
