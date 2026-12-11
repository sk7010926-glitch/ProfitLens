# ProfitLens — Phase 8B Incremental File Format Extension Report (`.xls` & `.xlsm`)

**Date:** 2026-12-11  
**Baseline:** Approved Phase 8B `.xlsx` + Smart Column Mapping implementation ([phase-08B-implementation-report.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-08B-implementation-report.md))  
**Status:** Complete — Awaiting Independent Verification & Human Approval (V2 Not Started)

---

## 1. Executive Summary

Phase 8B Excel ingestion was extended cleanly to support both:
- **`.xls` (Legacy BIFF Excel 97–2003)** using open-source **`xlrd-2.0.2`** (`xlrd>=2.0.1,<3.0.0`, BSD-3-Clause, `₹0`) with `on_demand=True`, strict OLE2 signature checking, encrypted `FILEPASS` rejection, bounded worksheet/column/cell limits, and immediate resource release (`wb.release_resources()`) before Pandas analytics.
- **`.xlsm` (Macro-Enabled OpenXML)** using existing **`openpyxl-3.1.5`** (MIT, `₹0`) strictly in read-only safe mode (`read_only=True, data_only=True, keep_vba=False`) without ever parsing or executing VBA macros or external links, while enforcing ZIP/XML decompression bomb limits and XXE checks.

Both formats reuse the existing worksheet selection, Smart Column Mapping confirmation workflow (`POST /api/datasets/inspect-columns` + `ColumnMappingModal`), PII sample redaction (`[REDACTED]`), canonical 21-column CSV validation, non-destructive cleaning pipeline, analytics/matrix/inspector engines, and data lineage manifest with zero database schema changes or migrations.

---

## 2. Implementation Details & Updated Files

### Backend Changes
- `backend/requirements.txt`: Added `xlrd>=2.0.1,<3.0.0` (verified installed `xlrd-2.0.2` wheel, 96 kB, pure Python, BSD license).
- `backend/app/services/excel_ingestor.py`:
  - Added `detect_excel_format(filename)` supporting `.xlsx`, `.xlsm`, and `.xls`.
  - Unified OpenXML security checks (`validate_openxml_security`) across `.xlsx` and `.xlsm`: verifies non-empty ZIP archive (`xl/workbook.xml`), rejects OLE2 spoofing, blocks XXE (`<!DOCTYPE`, `<!ENTITY`), blocks external links (`xl/externallinks/`, `externalLinkPath` `.rels`), limits ZIP entries (`<= 2,000`), enforces decompression bounds (`50 MB` on `CLOUD_512MB_DEMO`, `150 MB` default, `100x` ratio guard), blocks VBA/unexpected `.bin` payloads in `.xlsx`, and permits strictly `xl/vbaproject.bin` inside `.xlsm` (ignored by `keep_vba=False`).
  - Added `.xls` security & parsing (`validate_xls_security`, `_open_xls_workbook`, `_iter_xls_sheet_rows`, `format_xlrd_cell`): requires OLE2 BIFF magic (`\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1`), rejects encrypted/password-protected `.xls` (`ENCRYPTED_WORKBOOK_REJECTED`), caps worksheets (`<= 256`), columns (`<= 512`), rows (`<= cfg.max_rows`), and `CLOUD_512MB_DEMO` cell budget (`<= 3,000,000`), formats BIFF dates (`xlrd.xldate_as_datetime`), booleans, numbers (preserving leading-zero numeric US ZIPs), and error cells (`xlrd.error_text_from_code` caught by `EXCEL_FORMULA_ERRORS`).
  - Unified sample inspection (`inspect_excel_sheets_and_sample`) and CSV conversion (`stream_excel_to_canonical_csv`) onto shared `_extract_sample_from_rows` and `_write_canonical_csv_from_rows`.
- `backend/app/services/validation_service.py`: Updated `validate_file_gate` to accept `.csv`, `.xlsx`, `.xlsm`, and `.xls`.
- `backend/app/services/mapping_service.py`: Extended `inspect_file_columns_and_sample` to dispatch `.xlsx`, `.xlsm`, and `.xls` uniformly.
- `backend/app/services/dataset_service.py`: Updated `ingest_from_path` to persist accurate `file_format` (`xlsx | xlsm | xls | csv`) and `sheet_name` across ingestion & lineage.
- `backend/app/api/routers/datasets.py`: Updated `_stream_upload_to_staging` to retain exact `.xlsx`, `.xlsm`, `.xls`, or `.csv` staging suffixes.

### Frontend Changes
- `frontend/src/components/datasets/DatasetLoaderPanel.jsx`: Enabled `.csv`, `.xlsx`, `.xlsm`, and `.xls` client selection, dropzone copy, MIME/extension `accept` list, and size/type validation messages.
- `frontend/src/context/DatasetContext.jsx`: Opens `ColumnMappingModal` automatically for `xlsx`, `xlsm`, and `xls` probes or when confirmation is required.
- `frontend/src/components/datasets/ColumnMappingModal.jsx`: Added distinct format badges (`Excel (.xlsx)`, `Excel Macro (.xlsm)`, `Excel 97-2003 (.xls)`) and informational read-only macro guard alert (`Safe Read-Only Mode (.xlsm)`) clarifying macros/external links are never executed.
- `frontend/src/components/layout/AppShell.jsx`: Updated active dataset header pill to reflect the actual uploaded format (`XLSX`, `XLSM`, `XLS`, `CSV`) instead of hardcoding `CSV`.

### Tests & Documentation Updated
- `backend/tests/xls_test_helper.py` *(Created)*: Pure-Python BIFF8/OLE2 `.xls` test fixture builder supporting multi-sheet workbooks, typed cells, formula error codes, and `FILEPASS` encryption headers (avoids adding external test packages).
- `backend/tests/test_excel_and_mapping.py`: Added `test_xlsm_and_xls_parity_security_and_memory_tc_p8b_02_ext` covering `.xlsm`/`.xls` probing, PII redaction, 4-way `CSV == XLSX == XLSM == XLS` KPI parity, ZIP-spoofed `.xls` (`400`), encrypted `.xls` (`400 ENCRYPTED_WORKBOOK_REJECTED`), `#REF!` error in `.xls` (`422 EXCEL_FORMULA_ERROR`), unexpected `.bin` inside `.xlsm` (`422`), and `CLOUD_512MB_DEMO` RSS bounds.
- `frontend/src/tests/mappingAndExcel.test.jsx` & `frontend/src/tests/datasetAndErrorReport.test.jsx`: Updated client extension checks and added Vitest assertions for `.xlsm` read-only macro notice, `.xls` format badge, and `AppShell` format pill rendering.
- `docs/requirements.md`, `docs/tech-stack.md`, `docs/api-database-design.md`, `docs/testing-plan.md`, `docs/ui-ux-design.md`: Updated `FR-V1-20`, `FR-V1-21`, `AC-18`, `TC-P8B-02`, `MEM-TEST-EX-01`, `UX-AC-14`, dependency table, and endpoint contracts for `.xlsm` and `.xls`.

---

## 3. Test Evidence & Build Verification

### 3.1 Targeted Phase 8B Backend Tests
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v -s backend\tests\test_excel_and_mapping.py
```
Result: **4 passed, 0 failed in 73.13s** (1 inherited `StarletteDeprecationWarning`):
- `test_smart_mapping_probe_pii_redaction_and_confirmation_gate_tc_p8b_01` — **PASSED**
- `test_excel_security_bom_xxe_macro_formula_and_csv_parity_tc_p8b_02` — **PASSED**
- `test_excel_5mb_cloud_512mb_rss_budget_mem_test_ex_01` — **PASSED**
- `test_xlsm_and_xls_parity_security_and_memory_tc_p8b_02_ext` — **PASSED**

### 3.2 Full Backend Regression Suite (PostgreSQL `profitlens_test`)
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v backend\tests
```
Result: **45 passed, 0 failed in 204.39s (0:03:24)** (1 inherited `StarletteDeprecationWarning`). Every test across Phases 1–8B executed cleanly against isolated `profitlens_test`.

### 3.3 Full Frontend Vitest & Production Build
Command:
```powershell
npm --prefix frontend test; if ($LASTEXITCODE -eq 0) { npm --prefix frontend run build }
```
Result:
- **Vitest:** **8 test files passed (8), 22 tests passed (22) in 27.07s** (`App.test.jsx`, `authFlows.test.jsx`, `datasetAndErrorReport.test.jsx`, `datasetHealthAndLineage.test.jsx`, `dashboardAndFilter.test.jsx`, `inspectorAndExports.test.jsx`, `mappingAndExcel.test.jsx`, `profileAndAccessibility.test.jsx`).
- **Production Build:** **`vite build` succeeded in 3.24s** (`453 modules transformed`; largest lazy chunk `DashboardPage`: `442.30 kB` / `113.06 kB` gzip; initial bundle `index`: `224.54 kB` / `71.73 kB` gzip).

### 3.4 Live Isolated Chromium CDP E2E Verification (`cdpPort: 55900`)
- Executed end-to-end against isolated `profitlens_test` FastAPI (`127.0.0.1:8000`) + Vite proxy (`127.0.0.1:5173`) using headless Chromium (`%TEMP%\ProfitLens-Chrome-Test\cdp-p8b-ext-e2e`). Personal Chrome (`9222`) untouched.
- Uploaded real generated multi-sheet `.xlsm` (`phase8b_ext_macro.xlsm`) containing `xl/vbaProject.bin` and multi-sheet BIFF8 `.xls` (`phase8b_ext_multi.xls`):
  1. Confirmed `Excel Macro (.xlsm)` + `Safe Read-Only Mode (.xlsm)` banner rendered before upload, switched worksheet `Summary` -> `Orders`, verified `[REDACTED]` PII preview, mapped `Profit` <- `Net Income`, uploaded cleanly (`XLSM` header badge & lineage confirmed).
  2. Confirmed `Excel 97-2003 (.xls)` modal, switched worksheet `Summary` -> `Orders`, mapped `Profit` <- `Net Income`, uploaded cleanly (`XLS` header badge), and reconciled Dashboard KPIs identically (`$600.00` Total Sales, `$100.00` Total Reported Profit, `16.67%` Margin, `$15.00` Loss Amount, `4` Unique Orders, `7` Units Sold).
  3. Checked responsive overflow at `375x812`: `mobileOverflow: 0`.
  4. Runtime checks: `0` console errors, `0` `/api/*` HTTP errors (`>= 400`, excluding expected pre-login `/api/auth/me` check; one non-API browser `404` on `/favicon.ico`).
- Captures saved in artifacts directory:
  - `p8b_ext_01_xlsm_modal.png`
  - `p8b_ext_02_xlsm_lineage.png`
  - `p8b_ext_03_xls_modal.png`
  - `p8b_ext_04_xls_dashboard.png`
- Stopped both test servers (`task-2897`, `task-2898`) and confirmed ports `8000` and `5173` closed via `Get-NetTCPConnection`.

---

## 4. Resource Measurements & Cost Assessment

### Free-Tier Resource Compliance (`CLOUD_512MB_DEMO`)
Measured process peak RSS via `psutil` under `CLOUD_512MB_DEMO` (`5 MB` upload limit, post-upload + `/dashboard` analytics execution):
- **`MEM-TEST-EX-01` (`.xlsx`, `1.65 MB`, 20,000 rows):** `183.88 MB` RSS (`<< 512 MB`)
- **`MEM-TEST-EX-02` (`.xls`, `4.29 MB`, 7,500 rows via `xlrd on_demand=True` + immediate `release_resources()`):** `208.06 MB` RSS (`<< 512 MB`)
- **`MEM-TEST-EX-03` (`.xlsm`, `1.63 MB`, 20,000 rows via `openpyxl read_only=True, keep_vba=False`):** `202.43 MB` RSS (`<< 512 MB`)

Because `xlrd` uses `on_demand=True`, enforces a `5 MB` free-tier upload ceiling + `3,000,000` cell limit on `CLOUD_512MB_DEMO`, and releases BIFF workbook structures before Pandas loads the staged UTF-8 CSV, both `.xls` and `.xlsm` operate safely within the free-tier memory target and do **not** require format exclusion.

### Cost Assessment
- **`openpyxl-3.1.5`:** MIT License (`₹0`)
- **`xlrd-2.0.2`:** BSD-3-Clause License (`₹0`)
- No paid AI APIs, paid SaaS parsers, or paid hosting services were added (`₹0` target preserved).

---

## 5. Dataset Integrity & Scope Controls

- **Built-in Dataset SHA-256 (`backend\data\Sample - Superstore.csv`):**  
  `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97` (verified unchanged via `Get-FileHash`).
- **Database Schema:** Zero new Alembic migrations or database tables added.
- **Scope Boundaries:** V2 and V3 features were not started.

---

## 6. Remaining Limitations

1. **Legacy BIFF `.xls` Pre-2003 Encryption & Macro Variants:** Encrypted `.xls` workbooks are explicitly rejected (`400 ENCRYPTED_WORKBOOK_REJECTED`). Excel 4.0/VBA macros inside `.xls` or `.xlsm` are never parsed or executed (`xlrd` reads cell records only; `openpyxl` uses `keep_vba=False`), which assumes users saved cached formula/display values in Excel before uploading.
2. **Header Chip Fallback Before Re-Fetch:** While newly uploaded `.xls`/`.xlsm`/`.xlsx` sessions render accurate format pills in `AppShell.jsx` and `DataLineagePanel.jsx`, `/api/datasets` list items remain compact (`DatasetListItemOut` has no separate `file_format` column, so `AppShell` falls back to display-name extension when lineage isn't attached).
3. **Free-Tier Hosting Verification:** `208.06 MB` RSS was measured locally on Windows under `CLOUD_512MB_DEMO` config; live Linux container RSS remains unverified until Phase 11 deployment.
4. **Minor Dev Browser Asset Notice:** `/favicon.ico` returned HTTP `404` on the Vite dev server (no functional/API impact).
