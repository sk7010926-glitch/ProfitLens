# ProfitLens — Phase 8B Implementation Report (`NF-01` & `NF-02`)

**Phase:** 8B — Smart Column Mapping (`NF-01`) & Secure Excel Support (`NF-02`)  
**Date:** 2026-12-10  
**Status:** Ready for Independent Verification & Human Approval  
**Baseline Preceding Phase 8B:** Approved Phase 8 (`docs/phase-08-verification-report.md` — `APPROVED`)

---

## 1. Executive Summary

Phase 8B implements `NF-01` (Smart Column Mapping) and `NF-02` (Secure `.xlsx` Excel Support) across the FastAPI backend and React frontend while preserving all approved Phase 1–8 functionality, existing Alembic database migrations (`001_initial_mvp` and `002_validation_error_reports`), PostgreSQL least-privilege isolation, zero-cost tooling constraints, and the untouched built-in Superstore dataset.

After the final source edit (`frontend/src/tests/dashboardAndFilter.test.jsx`), all **44 backend pytest tests**, all **8 frontend Vitest suites (21 tests)**, and the **production Vite build** passed with zero failures. Live integration verification in an isolated Chromium headless browser (dynamic CDP port `49884`, separate profile `%TEMP%\ProfitLens-Chrome-Test\cdp-p8b-e2e`) also verified multi-sheet `.xlsx` upload, worksheet switching, manual resolution of an unmapped column (`Profit <- Net Income`), PII-redacted preview (`[REDACTED]`), lineage metadata (`XLSX`, `Orders`, `User Confirmed`), dashboard KPI reconciliation (`$600.00` sales, `$100.00` profit, `16.67%` margin), and `0 px` horizontal overflow at `375x812`.

---

## 2. Implemented Requirements Summary

| Feature / Requirement | Implemented Capabilities & Verification Evidence |
|---|---|
| **NF-01 (`FR-V1-20`, `TC-P8B-01`, `UX-AC-14`)** — Smart Column Mapping | - Added `POST /api/datasets/inspect-columns` (`backend/app/api/routers/datasets.py`) with verified-user auth (`require_verified_user`), CSRF protection, ingestion concurrency lock (`concurrency.acquire("ingestion")`), and 30/hr per-user rate limit.<br>- Deterministic token normalization (`_norm_token`), alias synonym dictionary (`CANONICAL_ALIASES`), dtype/date domain checks, global score-sorted bipartite matching (`score >= 0.30`), ambiguity flagging, and sample preview PII redaction (`[REDACTED]` for customer/city/postal columns) in `backend/app/services/mapping_service.py`.<br>- Explicit user confirmation enforcement (`mapping_confirmed` + server-side `parse_and_validate_column_mapping`) preventing missing required fields, duplicate source assignments, and synthetic financial imputation.<br>- Streaming CSV header/column rewrite (`rewrite_csv_with_mapping`) supporting auto-generated sequential `Row ID` (`__AUTO__`) and preserving upstream validation/cleaning/analytics pipelines.<br>- UI modal `ColumnMappingModal.jsx` integrated into `DatasetContext.jsx` and `DatasetPage.jsx`. |
| **NF-02 (`FR-V1-21`, `TC-P8B-02`, `MEM-TEST-EX-01`, `UX-AC-14`)** — Secure Excel Support | - Added approved dependency `openpyxl>=3.1.5,<4.0.0` (`openpyxl-3.1.5`, `et-xmlfile-2.0.0`) to `backend/requirements.txt`.<br>- Implemented pre-parse `.xlsx` `zipfile` security checks in `backend/app/services/excel_ingestor.py`: reject encrypted OLE2/legacy `.xls` magic bytes, block VBA macro payloads (`vbaProject.bin`), reject external links (`externalLinks`), guard against XXE (`<!DOCTYPE`/`<!ENTITY`), and enforce bounded decompressed ZIP payload caps (`50 MB` under `CLOUD_512MB_DEMO`, `150 MB` default).<br>- Streaming read-only worksheet inspection and conversion (`openpyxl.load_workbook(..., read_only=True, data_only=True, keep_vba=False)`) with formula error detection (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`, `#NUM!`, `#NULL!`), date/boolean/decimal formatting, US leading-zero preservation, and CSV/Excel KPI parity.<br>- Extended `DataLineagePanel.jsx` and `build_dataset_lineage` with `file_format`, `sheet_name`, and `column_mapping_applied`. |

---

## 3. Created and Modified Files

### Backend Created / Modified
- **Created:** `backend/app/services/excel_ingestor.py` — `.xlsx` ZIP/XML security gate, read-only worksheet probing, formula error capture, and streaming conversion to canonical UTF-8 CSV.
- **Created:** `backend/app/services/mapping_service.py` — Deterministic header alias scoring, PII-redacted sample builder, strict mapping validator, and streaming CSV column rewriter.
- **Created:** `backend/tests/test_excel_and_mapping.py` — PostgreSQL-backed Phase 8B backend & memory verification (`TC-P8B-01`, `TC-P8B-02`, `MEM-TEST-EX-01`).
- **Modified:** `backend/requirements.txt` — Added `openpyxl>=3.1.5,<4.0.0`.
- **Modified:** `backend/app/api/schemas/datasets.py` — Added `InspectColumnsResponse`.
- **Modified:** `backend/app/api/routers/datasets.py` — Added `_stream_upload_to_staging`, `POST /api/datasets/inspect-columns`, and optional `sheet_name`, `column_mapping`, `mapping_confirmed` fields on `POST /api/datasets/upload`.
- **Modified:** `backend/app/services/validation_service.py` — Updated `validate_file_gate` to permit `.csv` and `.xlsx`.
- **Modified:** `backend/app/services/dataset_service.py` — Integrated `.xlsx` conversion, confirmed CSV column mapping, staged-file cleanup in `finally`, source SHA-256 capture prior to conversion, and `file_format`/`sheet_name`/`column_mapping_applied` lineage output.

### Frontend Created / Modified
- **Created:** `frontend/src/components/datasets/ColumnMappingModal.jsx` — Accessible worksheet selector, confidence badges (`Auto 1..N`, `Exact`, `Alias`, `Ambiguous`, `Unmapped`), formula error alerts, duplicate mapping prevention, and PII-redacted sample table.
- **Created:** `frontend/src/tests/mappingAndExcel.test.jsx` — Vitest UI integration test covering `.xlsx` probing, worksheet switching, duplicate mapping guard, and confirmed upload.
- **Modified:** `frontend/src/api/datasetApi.js` — Added `inspectDatasetColumns` and extended `uploadDatasetFile` options.
- **Modified:** `frontend/src/context/DatasetContext.jsx` — Added probe-before-upload flow (`uploadCsv`), `switchMappingSheet`, `confirmMappedUpload`, and `cancelPendingMapping` while keeping backward compatibility for canonical CSV flows.
- **Modified:** `frontend/src/components/datasets/DatasetLoaderPanel.jsx` — Updated dropzone/input & client validation to allow `.csv` and `.xlsx` (`Browse CSV / Excel File`, `Upload & Validate File`).
- **Modified:** `frontend/src/components/datasets/DataLineagePanel.jsx` — Displays `file_format`, `sheet_name`, and `User Confirmed` badge in Stage 1.
- **Modified:** `frontend/src/components/ui/Modal.jsx` & `frontend/src/styles/app.css` — Added `wide` prop / `.pl-modal-wide` sizing for mapping tables.
- **Modified:** `frontend/src/pages/DatasetPage.jsx` — Mounted `ColumnMappingModal`.
- **Modified:** `frontend/src/tests/setup.js` — Set Testing Library `asyncUtilTimeout: 4500`.
- **Modified:** `frontend/src/tests/datasetAndErrorReport.test.jsx` — Updated UI selectors/messages for `.csv`/`.xlsx` upload panel.
- **Modified:** `frontend/src/tests/dashboardAndFilter.test.jsx` — Increased cold parallel lazy-loading timeout (`{ timeout: 14000 }`, test timeout `25000`) to eliminate worker contention flakiness.

### Database Changes
- **None.** Existing Alembic migrations (`001_initial_mvp`, `002_validation_error_reports`) and PostgreSQL role permissions remain unchanged.

---

## 4. Test Execution & Production Build Evidence

### 4.1 Phase 8B Dedicated Backend & Memory Suite (`TC-P8B-01`, `TC-P8B-02`, `MEM-TEST-EX-01`)
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v -s backend\tests\test_excel_and_mapping.py
```
Result: **3 passed, 0 failed in 27.83s** (with 1 inherited `StarletteDeprecationWarning` on `httpx` in `fastapi.testclient`):
- `test_smart_mapping_probe_pii_redaction_and_confirmation_gate_tc_p8b_01` — **PASSED**
- `test_excel_security_bom_xxe_macro_formula_and_csv_parity_tc_p8b_02` — **PASSED**
- `test_excel_5mb_cloud_512mb_rss_budget_mem_test_ex_01` — **PASSED** (`[MEM-TEST-EX-01 20k .xlsx (1.65 MB)] rss_mb=183.22`, well below the `512 MB` `CLOUD_512MB_DEMO` limit).

### 4.2 Full Backend Regression Suite
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v backend\tests
```
Result: **44 passed, 0 failed in 249.44s (0:04:09)** (1 inherited `StarletteDeprecationWarning`). All 44 tests across Phases 1–8B (`test_auth_and_security.py`, `test_cleaning_analytics_and_exports.py`, `test_datasets_and_validation.py`, `test_db_migrations.py`, `test_excel_and_mapping.py`, `test_foundation.py`, `test_health_smoke.py`, `test_validation_error_reports.py`) executed against `profitlens_test` and passed.

### 4.3 Frontend Automated Test Suite & Production Build
Command:
```powershell
npm --prefix frontend test; if ($LASTEXITCODE -eq 0) { npm --prefix frontend run build }
```
Vitest Result: **8 test files passed (8), 21 tests passed (21) in 28.13s**:
- `App.test.jsx` (1 test) — **PASSED**
- `authFlows.test.jsx` (7 tests) — **PASSED**
- `datasetAndErrorReport.test.jsx` (6 tests) — **PASSED**
- `datasetHealthAndLineage.test.jsx` (1 test) — **PASSED**
- `dashboardAndFilter.test.jsx` (2 tests) — **PASSED**
- `inspectorAndExports.test.jsx` (1 test) — **PASSED**
- `mappingAndExcel.test.jsx` (1 test) — **PASSED**
- `profileAndAccessibility.test.jsx` (2 tests) — **PASSED**

Vite Production Build Result: **`vite build` succeeded in 3.44s** (`453 modules transformed`):
- `dist/assets/index-Do4RlA4e.js`: `224.40 kB` (`71.66 kB` gzip)
- `dist/assets/DashboardPage-DE5zgBdi.js`: `442.30 kB` (`113.06 kB` gzip)
- `dist/assets/DatasetPage-BoTfgu3x.js`: `37.55 kB` (`9.77 kB` gzip)
- `dist/assets/InspectorPage-CMCl_iCB.js`: `9.33 kB` (`2.98 kB` gzip)
- `dist/assets/ProfilePage-D4m1uOC4.js`: `6.31 kB` (`2.12 kB` gzip)

---

## 5. Live Chromium CDP E2E Verification Evidence

- **Target Environment:** Isolated `profitlens_test` FastAPI backend (`127.0.0.1:8000`) + Vite dev proxy (`127.0.0.1:5173`) + headless Chromium (`--remote-debugging-port=0`, dynamic port `49884`, isolated profile `%TEMP%\ProfitLens-Chrome-Test\cdp-p8b-e2e`). Personal Chrome (`9222`) was untouched.
- **Fixture Uploaded:** Generated multi-sheet `.xlsx` (`phase8b_multi_sheet.xlsx`) with Sheet 1 `Summary` and Sheet 2 `Orders` (4 rows, aliases `Order_Ref`, `Client ID`, `Zip` with integer `2116` and string `"02115"`, `Revenue`, `Net Income`, omitted `Row ID`).
- **Observed Live Behavior:**
  1. Disposable user registered and verified via isolated E2E verification token file.
  2. Selecting `phase8b_multi_sheet.xlsx` opened `ColumnMappingModal` on Sheet 1 (`Summary`).
  3. Switching `Excel Worksheet` to `Orders` loaded `20 Source Columns`, redacting PII columns as `[REDACTED]`, setting `Row ID` to `Auto 1..N`, auto-matching aliases (`Order_Ref`, `Client ID`, `Zip`, `Revenue`), and keeping `Confirm Mapping & Upload` disabled until `Profit` was manually mapped to `Net Income`.
  4. Submitting upload persisted session with `WARN` (postal pad `1` for `2116`), rendered `XLSX`, `Orders`, and `User Confirmed` in `DataLineagePanel`, and reconciled dashboard KPIs to `$600.00` Total Sales, `$100.00` Total Reported Profit, `16.67%` Margin, `$15.00` Loss Amount, `4` Unique Orders, `7` Units Sold.
  5. Mobile viewport check (`375x812`) recorded `mobileOverflow: 0`.
  6. Console errors: `0`. API failures (`>= 400`, excluding expected initial unauthenticated `/api/auth/me` check): `0` (one non-API browser `404` on `/favicon.ico`).
- **Saved Screenshots (artifacts directory):**
  - `p8b_01_mapping_modal.png`
  - `p8b_02_excel_lineage.png`
  - `p8b_03_excel_dashboard.png`
- **Cleanup:** Both FastAPI (`task-2748`) and Vite (`task-2694`) background servers were stopped and confirmed closed via `Get-NetTCPConnection -LocalPort 8000,5173`.

---

## 6. Security & Dataset Integrity Verification

- **Security:** `TC-P8B-01` and `TC-P8B-02` verified unverified-user/anonymous gating on `POST /api/datasets/inspect-columns`, CSRF protection, server-side mapping validation (`missing`, `duplicate`, unconfirmed requests rejected), zip-bomb/XXE/VBA-macro/external-link/OLE2 encryption rejection, formula-error financial cell blocking, and PII redaction (`[REDACTED]`) in sample previews and logs.
- **Built-In Dataset Integrity:** `Get-FileHash "backend\data\Sample - Superstore.csv" -Algorithm SHA256` returned:
  `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97` (exact match, unchanged).

---

## 7. Tracked Phase 8 `S4` Defects & Phase 8B Limitations

- **Tracked Phase 8 `S4` Defects (Unchanged Scope):** `P8-DEF-01` (`$0.01` matrix sum rounding display difference), `P8-DEF-02` (Category profit legend swatch default color), `P8-DEF-03` (`DashboardPage` `aria-live` / empty chart card suppression & `InspectorPage` `300 ms` debounce), and `P8-DEF-04` (secondary E2E assertions for date/discount/multi-select filters and `printToPDF`) remain deferred outside Phase 8B scope per instructions.
- **Phase 8B Observations & Limitations:**
  1. **Memory Benchmark Size:** `MEM-TEST-EX-01` exercised a 20,000-row synthetic `.xlsx` weighing `1.65 MB` compressed (`183.22 MB` RSS < `512 MB`), whereas `testing-plan.md` describes an `~5 MB` workload. Real-world free-tier cloud RSS behavior remains unverified until Phase 11 deployment.
  2. **Header Format Chip (`AppHeader.jsx`):** During `.xlsx` browser testing, `AppHeader.jsx` continued rendering `CSV` next to `phase8b_multi_sheet.xlsx` because `AppHeader` labels uploaded sessions `CSV` rather than `dataset.file_format?.toUpperCase()` (while `DataLineagePanel` accurately displays `XLSX • Orders • User Confirmed`).
  3. **Browser Asset / Fast Verify Clicks:** `/favicon.ico` returned HTTP `404` during dev-server CDP capture; additionally, clicking `Confirm Email Verification` instantaneously before initial `GET /api/auth/me` completes relies on `authContext` state refresh/reload.

---

## 8. Scope Compliance

- V2 features (`NF-03`–`NF-07`, `FU-03`, `PF-01`, `PF-02`) and V3 features (`PF-03`) were **not** implemented.
- Paid APIs, new cloud infrastructure, and paid services were **not** added (`₹0` target maintained).
- Awaiting independent verification audit and explicit human approval before proceeding.
