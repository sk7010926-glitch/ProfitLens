"""Phase 8B tests: NF-01 Smart Column Mapping, NF-02 Secure Excel Support & MEM-TEST-EX-01."""

from io import BytesIO
import json
import os
from pathlib import Path
import zipfile

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import openpyxl
import psutil
import pytest
from sqlalchemy.engine import make_url

from app.core.config import BACKEND_DIR, PROFILE_DEFAULTS, Settings, get_database_url
from app.db.database import dispose_db_engine
from app.main import create_app
from app.services.validation_service import REQUIRED_COLUMNS
from tests.xls_test_helper import build_biff8_xls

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
    p = PROFILE_DEFAULTS[profile_name]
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
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def pg_p8b_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
        yield app, db_url, tmp_path
    finally:
        dispose_db_engine()


def _register_and_verify(client: TestClient, app, *, email: str, verify: bool = True) -> None:
    res = client.post(
        "/api/auth/register",
        headers=CSRF_HEADERS,
        json={
            "email": email,
            "full_name": "Excel QA Analyst",
            "password": "quiet river maple lantern",
        },
    )
    assert res.status_code == 201
    if verify:
        tok = app.state.email_service.outbox[-1].token
        assert (
            client.post("/api/auth/verify-email", headers=CSRF_HEADERS, json={"token": tok}).status_code
            == 200
        )


def _make_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        if first:
            ws.title = name
            first = False
        for row in rows:
            ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_smart_mapping_probe_pii_redaction_and_confirmation_gate_tc_p8b_01(pg_p8b_env) -> None:
    """TC-P8B-01: Probe renamed CSV headers, redact PII preview, enforce confirmation & prevent duplicates."""
    app, _, tmp_path = pg_p8b_env
    client = TestClient(app)

    # Unauthenticated -> 401
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("probe.csv", b"a,b\n1,2\n", "text/csv")},
        ).status_code
        == 401
    )

    # Unverified -> 403
    _register_and_verify(client, app, email="unverified_p8b@example.com", verify=False)
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("probe.csv", b"a,b\n1,2\n", "text/csv")},
        ).status_code
        == 403
    )

    verified = TestClient(app)
    _register_and_verify(verified, app, email="verified_p8b@example.com", verify=True)

    # Renamed headers missing Row ID (tests __AUTO__ Row ID + deterministic aliases + PII redaction)
    alias_headers = [
        "Order_Ref",
        "Purchase Date",
        "Dispatch Date",
        "Shipping Mode",
        "Client ID",
        "Buyer Name",
        "Market Segment",
        "Nation",
        "Town",
        "Province",
        "Zip Code",
        "Sales Region",
        "SKU",
        "Department",
        "Product Subcategory",
        "Item Name",
        "Revenue",
        "Qty",
        "Discount Rate",
        "Line Profit",
    ]
    sample_row = [
        "CA-2026-88810",
        "2026-03-10",
        "2026-03-14",
        "First Class",
        "CL-9001",
        "Alice SecretBuyer",
        "Consumer",
        "United States",
        "SecretTown",
        "California",
        "06824",
        "West",
        "TEC-PH-1001",
        "Technology",
        "Phones",
        "Studio Headset",
        "250.00",
        "2",
        "0.1",
        "50.00",
    ]
    csv_bytes = (",".join(alias_headers) + "\n" + ",".join(sample_row) + "\n").encode("utf-8")

    probe_res = verified.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        files={"file": ("renamed_retail.csv", csv_bytes, "text/csv")},
    )
    assert probe_res.status_code == 200
    probe = probe_res.json()
    assert probe["file_format"] == "csv"
    assert probe["requires_confirmation"] is True
    assert probe["suggested_mapping"]["Order ID"] == "Order_Ref"
    assert probe["suggested_mapping"]["Sales"] == "Revenue"
    assert probe["suggested_mapping"]["Profit"] == "Line Profit"
    assert probe["suggested_mapping"]["Postal Code"] == "Zip Code"
    assert "Row ID" in probe["missing_required_columns"]

    # Sample preview redacts customer PII
    preview = probe["sample_rows"][0]
    assert preview["Buyer Name"] == "[REDACTED]"
    assert preview["Client ID"] == "[REDACTED]"
    assert preview["Town"] == "[REDACTED]"
    assert preview["Zip Code"] == "[REDACTED]"
    assert "Alice SecretBuyer" not in probe_res.text

    # Unconfirmed mapping or duplicate mapping rejected with 422
    dup_map = {**{c: probe["suggested_mapping"].get(c) for c in REQUIRED_COLUMNS if c != "Row ID"}}
    dup_map["Row ID"] = "__AUTO__"
    dup_map["Profit"] = "Revenue"  # duplicate mapping!
    assert (
        verified.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            data={"column_mapping": json.dumps(dup_map), "mapping_confirmed": "true"},
            files={"file": ("renamed_retail.csv", csv_bytes, "text/csv")},
        ).status_code
        == 422
    )

    valid_map = {**{c: probe["suggested_mapping"].get(c) for c in REQUIRED_COLUMNS if c != "Row ID"}}
    valid_map["Row ID"] = "__AUTO__"
    assert (
        verified.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            data={"column_mapping": json.dumps(valid_map), "mapping_confirmed": "false"},
            files={"file": ("renamed_retail.csv", csv_bytes, "text/csv")},
        ).status_code
        == 422
    )

    # Confirmed mapping succeeds and lineage records confirmation
    up = verified.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={"column_mapping": json.dumps(valid_map), "mapping_confirmed": "true"},
        files={"file": ("renamed_retail.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 201
    detail = up.json()
    assert detail["row_count"] == 1
    assert detail["lineage"][0]["details"]["column_mapping_applied"] is True

    dash = verified.post(
        f"/api/datasets/{detail['dataset_id']}/dashboard",
        headers=CSRF_HEADERS,
        json={},
    ).json()
    assert dash["kpis"]["total_sales"] == pytest.approx(250.0, abs=0.01)
    assert dash["kpis"]["total_order_line_profit"] == pytest.approx(50.0, abs=0.01)


def test_excel_security_bom_xxe_macro_formula_and_csv_parity_tc_p8b_02(
    tmp_path: Path, pg_p8b_env
) -> None:
    """TC-P8B-02: Multi-sheet .xlsx, ZIP zero-preservation, CSV KPI parity, bomb/XXE/macro/formula defense."""
    _, db_url, _ = pg_p8b_env
    demo_app = create_app(_settings(tmp_path / "demo_ex", db_url, "CLOUD_512MB_DEMO"))
    client = TestClient(demo_app)
    _register_and_verify(client, demo_app, email="excel_sec@example.com", verify=True)

    canonical_row1 = [
        1,
        "CA-2026-50001",
        "2026-04-01",
        "2026-04-04",
        "Second Class",
        "CG-501",
        "Secret Customer",
        "Corporate",
        "United States",
        "Fairfield",
        "Connecticut",
        "06824",
        "East",
        "OFF-ST-1001",
        "Office Supplies",
        "Storage",
        "Stackable Tray",
        180.50,
        3,
        0.10,
        36.10,
    ]
    canonical_row2 = [
        2,
        "CA-2026-50002",
        "2026-04-02",
        "2026-04-05",
        "Standard Class",
        "CG-502",
        "Another Customer",
        "Consumer",
        "United States",
        "Austin",
        "Texas",
        "78701",
        "Central",
        "FUR-TA-1002",
        "Furniture",
        "Tables",
        "Oak Table",
        400.00,
        2,
        0.30,
        -45.00,
    ]
    xlsx_bytes = _make_xlsx_bytes(
        {
            "Notes": [["Quarter Summary"], ["Confidential"]],
            "Orders": [list(REQUIRED_COLUMNS), canonical_row1, canonical_row2],
        }
    )

    # Probe sheets + switch to Orders sheet
    p1 = client.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        files={"file": ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert p1.status_code == 200
    assert p1.json()["sheets"] == ["Notes", "Orders"]

    p2 = client.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders"},
        files={"file": ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert p2.status_code == 200
    assert p2.json()["selected_sheet"] == "Orders"
    assert p2.json()["sample_rows"][0]["Postal Code"] == "[REDACTED]"

    # Confirm upload on Orders sheet
    confirmed_map = {col: col for col in REQUIRED_COLUMNS}
    up_xlsx = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={
            "sheet_name": "Orders",
            "column_mapping": json.dumps(confirmed_map),
            "mapping_confirmed": "true",
        },
        files={"file": ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_xlsx.status_code == 201
    xlsx_detail = up_xlsx.json()
    assert xlsx_detail["cleaning_summary"]["postal_codes_padded"] == 0
    assert xlsx_detail["lineage"][0]["details"]["file_format"] == "xlsx"
    assert xlsx_detail["lineage"][0]["details"]["sheet_name"] == "Orders"

    # CSV parity check
    csv_text = "\n".join(
        [
            ",".join(REQUIRED_COLUMNS),
            ",".join(str(x) for x in canonical_row1),
            ",".join(str(x) for x in canonical_row2),
        ]
    ) + "\n"
    up_csv = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        files={"file": ("parity.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert up_csv.status_code == 201

    dash_xlsx = client.post(f"/api/datasets/{xlsx_detail['dataset_id']}/dashboard", headers=CSRF_HEADERS, json={}).json()
    dash_csv = client.post(f"/api/datasets/{up_csv.json()['dataset_id']}/dashboard", headers=CSRF_HEADERS, json={}).json()
    assert dash_xlsx["kpis"] == dash_csv["kpis"]

    # Security rejections:
    # 1. Corrupt / dummy OLE2 .xls -> 400
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("corrupt.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1dummy", "application/vnd.ms-excel")},
        ).status_code
        == 400
    )

    # 2. Encrypted / OLE2 payload disguised as .xlsx -> 400
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("encrypted.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1enc", "application/octet-stream")},
        ).status_code
        == 400
    )

    # 3. Macro-enabled vbaProject.bin inside .xlsx -> 422
    macro_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zin, zipfile.ZipFile(macro_buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/vbaProject.bin", b"FAKE_VBA")
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("macro.xlsx", macro_buf.getvalue(), "application/octet-stream")},
        ).status_code
        == 422
    )

    # 4. XXE DOCTYPE/ENTITY inside XML -> 422
    xxe_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zin, zipfile.ZipFile(xxe_buf, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/workbook.xml":
                data = b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>' + data
            zout.writestr(item, data)
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("xxe.xlsx", xxe_buf.getvalue(), "application/octet-stream")},
        ).status_code
        == 422
    )

    # 5. Uncompressed XML bomb (> 50 MB on CLOUD_512MB_DEMO) -> 413
    bomb_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zin, zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/worksheets/sheet_bomb.xml", b" " * (52 * 1024 * 1024))
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("bomb.xlsx", bomb_buf.getvalue(), "application/octet-stream")},
        ).status_code
        == 413
    )

    # 6. Financial formula error (#REF! in Sales) -> 422
    bad_row = list(canonical_row1)
    bad_row[17] = "#REF!"
    bad_xlsx = _make_xlsx_bytes({"Orders": [list(REQUIRED_COLUMNS), bad_row]})
    assert (
        client.post(
            "/api/datasets/upload",
            headers=CSRF_HEADERS,
            data={"sheet_name": "Orders", "column_mapping": json.dumps(confirmed_map), "mapping_confirmed": "true"},
            files={"file": ("err.xlsx", bad_xlsx, "application/octet-stream")},
        ).status_code
        == 422
    )


def test_excel_5mb_cloud_512mb_rss_budget_mem_test_ex_01(tmp_path: Path, pg_p8b_env) -> None:
    """MEM-TEST-EX-01: Streamed openpyxl ingestion + analytics on ~3-4 MB .xlsx stays << 512 MB RSS."""
    _, db_url, _ = pg_p8b_env
    demo_app = create_app(_settings(tmp_path / "mem_ex", db_url, "CLOUD_512MB_DEMO"))
    client = TestClient(demo_app)
    _register_and_verify(client, demo_app, email="excel_mem@example.com", verify=True)

    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet(title="Orders")
    ws.append(list(REQUIRED_COLUMNS))
    for idx in range(1, 20_001):
        ws.append(
            [
                idx,
                f"CA-2026-{idx:06d}",
                "2026-05-01",
                "2026-05-04",
                "Standard Class",
                f"CUST-{idx % 200}",
                f"Customer {idx % 200}",
                "Consumer",
                "United States",
                "Seattle",
                "Washington",
                "98101",
                "West",
                f"OFF-ST-{idx % 50:04d}",
                "Office Supplies",
                "Storage",
                f"Organizer Model {idx % 50}",
                125.00,
                2,
                0.10,
                22.50,
            ]
        )
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    raw_xlsx = buf.getvalue()
    assert len(raw_xlsx) <= 5 * 1024 * 1024

    confirmed_map = {col: col for col in REQUIRED_COLUMNS}
    up = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders", "column_mapping": json.dumps(confirmed_map), "mapping_confirmed": "true"},
        files={"file": ("scale_20k.xlsx", raw_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset_id"]

    assert client.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    rss_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"[MEM-TEST-EX-01 20k .xlsx ({len(raw_xlsx) / (1024 * 1024):.2f} MB)] rss_mb={rss_mb:.2f}")
    assert rss_mb < 512.0


def test_xlsm_and_xls_parity_security_and_memory_tc_p8b_02_ext(
    tmp_path: Path, pg_p8b_env
) -> None:
    """Extend TC-P8B-02 / MEM-TEST-EX-01: .xlsm (openpyxl keep_vba=False) & .xls (xlrd on_demand) parity, security & RSS."""
    _, db_url, _ = pg_p8b_env
    demo_app = create_app(_settings(tmp_path / "ext_ex", db_url, "CLOUD_512MB_DEMO"))
    client = TestClient(demo_app)
    _register_and_verify(client, demo_app, email="excel_ext@example.com", verify=True)

    # Row 1 includes integer 2116 so cleaner pads to "02116" consistently across CSV/XLSX/XLSM/XLS
    row1 = [
        1, "CA-2026-88001", "2026-06-01", "2026-06-04", "Second Class",
        "CG-881", "Alice Client", "Corporate", "United States", "Cambridge",
        "Massachusetts", 2116, "East", "OFF-ST-8801", "Office Supplies",
        "Storage", "Archive Box", 180.50, 3, 0.10, 36.10,
    ]
    row2 = [
        2, "CA-2026-88002", "2026-06-02", "2026-06-05", "Standard Class",
        "CG-882", "Bob Client", "Consumer", "United States", "Austin",
        "Texas", 78701, "Central", "FUR-TA-8802", "Furniture",
        "Tables", "Drafting Desk", 400.00, 2, 0.30, -45.00,
    ]
    headers = list(REQUIRED_COLUMNS)
    xlsx_bytes = _make_xlsx_bytes({"Summary": [["Info"], ["Sheet 1"]], "Orders": [headers, row1, row2]})

    # Build valid .xlsm containing harmless dummy xl/vbaProject.bin (must NEVER execute, read via keep_vba=False)
    xlsm_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zin, zipfile.ZipFile(xlsm_buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/vbaProject.bin", b"VBA_MACRO_PAYLOAD_IGNORED_READONLY")
    xlsm_bytes = xlsm_buf.getvalue()

    # Build valid multi-sheet BIFF8 .xls
    xls_bytes = build_biff8_xls({"Summary": [["Info"], ["Sheet 1"]], "Orders": [headers, row1, row2]})

    confirmed_map = {col: col for col in REQUIRED_COLUMNS}
    csv_text = "\n".join(
        [",".join(headers), ",".join(str(x) for x in row1), ",".join(str(x) for x in row2)]
    ) + "\n"

    # 1. Inspect .xlsm & .xls sheets + PII redaction
    probe_xlsm = client.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders"},
        files={"file": ("orders.xlsm", xlsm_bytes, "application/vnd.ms-excel.sheet.macroEnabled.12")},
    )
    assert probe_xlsm.status_code == 200
    assert probe_xlsm.json()["file_format"] == "xlsm"
    assert probe_xlsm.json()["sheets"] == ["Summary", "Orders"]
    assert probe_xlsm.json()["sample_rows"][0]["Customer Name"] == "[REDACTED]"

    probe_xls = client.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders"},
        files={"file": ("orders.xls", xls_bytes, "application/vnd.ms-excel")},
    )
    assert probe_xls.status_code == 200
    assert probe_xls.json()["file_format"] == "xls"
    assert probe_xls.json()["sheets"] == ["Summary", "Orders"]
    assert probe_xls.json()["sample_rows"][0]["Postal Code"] == "[REDACTED]"

    # 2. 4-Way Financial Parity: CSV == XLSX == XLSM == XLS
    def _upload_and_kpi(fname: str, raw: bytes, ctype: str, is_csv: bool = False) -> dict:
        if is_csv:
            up = client.post("/api/datasets/upload", headers=CSRF_HEADERS, files={"file": (fname, raw, ctype)})
        else:
            up = client.post(
                "/api/datasets/upload",
                headers=CSRF_HEADERS,
                data={
                    "sheet_name": "Orders",
                    "column_mapping": json.dumps(confirmed_map),
                    "mapping_confirmed": "true",
                },
                files={"file": (fname, raw, ctype)},
            )
        assert up.status_code == 201, up.text
        detail = up.json()
        ds_id = detail["dataset_id"]
        kpi = client.post(f"/api/datasets/{ds_id}/dashboard", headers=CSRF_HEADERS, json={}).json()["kpis"]
        # Free quota slot cleanly after capture (CLOUD_512MB_DEMO max 3 active datasets)
        assert client.delete(f"/api/datasets/{ds_id}", headers=CSRF_HEADERS).status_code == 200
        return {"detail": detail, "kpis": kpi}

    res_csv = _upload_and_kpi("p.csv", csv_text.encode("utf-8"), "text/csv", is_csv=True)
    res_xlsx = _upload_and_kpi("p.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    res_xlsm = _upload_and_kpi("p.xlsm", xlsm_bytes, "application/vnd.ms-excel.sheet.macroEnabled.12")
    res_xls = _upload_and_kpi("p.xls", xls_bytes, "application/vnd.ms-excel")

    assert res_xlsm["detail"]["lineage"][0]["details"]["file_format"] == "xlsm"
    assert res_xls["detail"]["lineage"][0]["details"]["file_format"] == "xls"
    assert res_xlsx["kpis"] == res_csv["kpis"]
    assert res_xlsm["kpis"] == res_csv["kpis"]
    assert res_xls["kpis"] == res_csv["kpis"]
    assert res_xlsm["detail"]["cleaning_summary"]["postal_codes_padded"] == 1
    assert res_xls["detail"]["cleaning_summary"]["postal_codes_padded"] == 1

    # 3. Format-specific security blocks:
    # - Spoofed ZIP renamed to .xls -> 400 INVALID_WORKBOOK
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("spoof.xls", xlsx_bytes, "application/vnd.ms-excel")},
        ).status_code
        == 400
    )
    # - Encrypted BIFF8 .xls (FILEPASS) -> 400 ENCRYPTED_WORKBOOK_REJECTED
    enc_xls = build_biff8_xls({"Orders": [headers, row1]}, inject_filepass=True)
    enc_res = client.post(
        "/api/datasets/inspect-columns",
        headers=CSRF_HEADERS,
        files={"file": ("secret.xls", enc_xls, "application/vnd.ms-excel")},
    )
    assert enc_res.status_code == 400
    assert enc_res.json()["code"] == "ENCRYPTED_WORKBOOK_REJECTED"

    # - Formula error cell (#REF! code=23) inside .xls financial column -> 422 EXCEL_FORMULA_ERROR
    bad_xls_row = list(row1)
    bad_xls_row[17] = {"error_code": 23}
    err_xls = build_biff8_xls({"Orders": [headers, bad_xls_row]})
    err_xls_res = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders", "column_mapping": json.dumps(confirmed_map), "mapping_confirmed": "true"},
        files={"file": ("err.xls", err_xls, "application/vnd.ms-excel")},
    )
    assert err_xls_res.status_code == 422
    assert err_xls_res.json()["code"] == "EXCEL_FORMULA_ERROR"

    # - Unexpected non-VBA binary or external link inside .xlsm -> 422
    bad_xlsm_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(xlsm_bytes), "r") as zin, zipfile.ZipFile(bad_xlsm_buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/embeddings/oleObject1.bin", b"UNEXPECTED_BIN")
    assert (
        client.post(
            "/api/datasets/inspect-columns",
            headers=CSRF_HEADERS,
            files={"file": ("bad_bin.xlsm", bad_xlsm_buf.getvalue(), "application/octet-stream")},
        ).status_code
        == 422
    )

    # 4. Free-tier RSS checks on multi-MB .xls (7,500 rows) & .xlsm (20,000 rows) under CLOUD_512MB_DEMO
    big_xls_rows = [headers] + [
        [
            i, f"CA-2026-{i:06d}", "2026-06-01", "2026-06-04", "Standard Class",
            f"CUST-{i % 100}", f"Cust {i % 100}", "Consumer", "United States",
            "Boston", "Massachusetts", 2116, "East", f"OFF-ST-{i % 40:04d}",
            "Office Supplies", "Storage", f"Tray {i % 40}", 120.0, 2, 0.1, 24.0,
        ]
        for i in range(1, 7_501)
    ]
    big_xls_bytes = build_biff8_xls({"Orders": big_xls_rows})
    assert len(big_xls_bytes) <= 5 * 1024 * 1024
    up_big_xls = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders", "column_mapping": json.dumps(confirmed_map), "mapping_confirmed": "true"},
        files={"file": ("scale_7500.xls", big_xls_bytes, "application/vnd.ms-excel")},
    )
    assert up_big_xls.status_code == 201
    big_xls_id = up_big_xls.json()["dataset_id"]
    assert client.post(f"/api/datasets/{big_xls_id}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    rss_xls_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"[MEM-TEST-EX-02 .xls ({len(big_xls_bytes) / (1024 * 1024):.2f} MB, 7500 rows)] rss_mb={rss_xls_mb:.2f}")
    assert rss_xls_mb < 512.0
    assert client.delete(f"/api/datasets/{big_xls_id}", headers=CSRF_HEADERS).status_code == 200

    wb_m = openpyxl.Workbook(write_only=True)
    ws_m = wb_m.create_sheet(title="Orders")
    ws_m.append(headers)
    for idx in range(1, 20_001):
        ws_m.append([
            idx, f"CA-2026-{idx:06d}", "2026-06-01", "2026-06-04", "Standard Class",
            f"CUST-{idx % 200}", f"Cust {idx % 200}", "Consumer", "United States",
            "Boston", "Massachusetts", "02116", "East", f"OFF-ST-{idx % 50:04d}",
            "Office Supplies", "Storage", f"Tray {idx % 50}", 125.00, 2, 0.10, 22.50,
        ])
    buf_m = BytesIO()
    wb_m.save(buf_m)
    wb_m.close()
    xlsm_scale_buf = BytesIO()
    with zipfile.ZipFile(BytesIO(buf_m.getvalue()), "r") as zin, zipfile.ZipFile(xlsm_scale_buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/vbaProject.bin", b"VBA_STREAM_IGNORED")
    raw_big_xlsm = xlsm_scale_buf.getvalue()
    assert len(raw_big_xlsm) <= 5 * 1024 * 1024
    up_big_xlsm = client.post(
        "/api/datasets/upload",
        headers=CSRF_HEADERS,
        data={"sheet_name": "Orders", "column_mapping": json.dumps(confirmed_map), "mapping_confirmed": "true"},
        files={"file": ("scale_20k.xlsm", raw_big_xlsm, "application/vnd.ms-excel.sheet.macroEnabled.12")},
    )
    assert up_big_xlsm.status_code == 201
    big_xlsm_id = up_big_xlsm.json()["dataset_id"]
    assert client.post(f"/api/datasets/{big_xlsm_id}/dashboard", headers=CSRF_HEADERS, json={}).status_code == 200
    rss_xlsm_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"[MEM-TEST-EX-03 .xlsm ({len(raw_big_xlsm) / (1024 * 1024):.2f} MB, 20000 rows)] rss_mb={rss_xlsm_mb:.2f}")
    assert rss_xlsm_mb < 512.0
