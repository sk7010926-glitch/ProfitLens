# ProfitLens — Phase 8B Independent Quality Gate & Verification Report

**Audit Scope:** Phase 8B — `NF-01` Smart Column Mapping & `NF-02` Secure Excel Support (`.xlsx`, `.xlsm`, `.xls`)  
**Audited Baseline Commits:** `30808f7` (`Mapping_group`) and `f8e3412` (`Excel_import`)  
**Audit Date:** 2026-12-11  
**Final Verdict:** **APPROVED** *(Zero Critical `S1`, High `S2`, or Medium `S3` defects; 4 non-blocking Low `S4` defense-in-depth/UX items documented alongside tracked Phase 8 `S4` items.)*

---

## 1. Executive Summary

An independent, verification-only quality gate was performed across Phase 8B (`NF-01` Smart Column Mapping and `NF-02` Secure `.xlsx`/`.xlsm`/`.xls` ingestion). Verification combined source inspection, license/dependency inspection, Git baseline checks (`git show --stat 30808f7 f8e3412`), PostgreSQL `profitlens_test` execution of dedicated and regression tests, an independent `Decimal`-arithmetic & adversarial security probe script (`scratch/audit_phase8b_independent.py`), frontend Vitest + production Vite build, and visual review of isolated Chromium CDP E2E evidence.

All mandatory functional, financial accuracy, security, staging-cleanup, free-tier memory (`< 512 MB`), zero-cost licensing, schema-integrity, and scope requirements passed cleanly. No application code or tests were modified during this audit, and V2/V3 features remain unstarted.

---

## 2. Requirements Traceability Matrix

| Requirement / Test ID | Specification Summary | Verified Implementation | Verification Evidence | Status |
|---|---|---|---|---|
| **FR-V1-20 (`NF-01`, `TC-P8B-01`)** | Probe `.csv`/`.xlsx`/`.xlsm`/`.xls` headers (`POST /api/datasets/inspect-columns`), deterministic alias confidence, ambiguity detection, PII redaction (`[REDACTED]`), explicit user confirmation (`mapping_confirmed`), reject missing/duplicate mappings | `backend/app/api/routers/datasets.py:124-169`, `backend/app/services/mapping_service.py:25-370`, `backend/app/services/dataset_service.py:322-408`, `frontend/src/components/datasets/ColumnMappingModal.jsx` | `test_smart_mapping_probe_pii_redaction_and_confirmation_gate_tc_p8b_01` (**PASS**), independent probe (`422` on unconfirmed/duplicate/missing), `mappingAndExcel.test.jsx` (**PASS**), CDP `p8b_01`/`p8b_ext_01`/`03` | **PASS** |
| **FR-V1-21 (`NF-02`, `TC-P8B-02`)** | Multi-sheet `.xlsx`/`.xlsm` (`openpyxl` `read_only=True, data_only=True, keep_vba=False`) & `.xls` (`xlrd` `on_demand=True`); ZIP/OLE2 signature check, macro/XXE/external-link/encryption/bomb/formula-error guards, ZIP leading-zero preservation, 4-way financial parity | `backend/app/services/excel_ingestor.py:1-540`, `backend/app/services/validation_service.py:235-250`, `frontend/src/components/datasets/DatasetLoaderPanel.jsx` | `test_excel_security_bom_xxe_macro_formula_and_csv_parity_tc_p8b_02` & `test_xlsm_and_xls_parity_security_and_memory_tc_p8b_02_ext` (**PASS**), independent 4-way `Decimal` reconciliation (**PASS**), `p8b_ext_01`–`04` | **PASS** |
| **AC-18 / `MEM-TEST-EX-01`..`03`** | Preserve `CLOUD_512MB_DEMO` peak RSS `< 512 MB` across `.xlsx`, `.xls`, and `.xlsm` ingestion + dashboard analytics | `excel_ingestor.py` streaming OpenXML reader, `.xls` `on_demand=True` + `release_resources()` before Pandas | Fresh audit run (`task-2964`): `.xlsx` **`184.38 MB`**, `.xls` **`218.69 MB`**, `.xlsm` **`204.68 MB`** RSS (`<< 512 MB`); `5.1 MB` rejected `413` | **PASS** |
| **UX-AC-14** | Sheet selector, `ColumnMappingModal` confirmation gate, read-only `.xlsm` notice, PII-redacted preview, lineage badges (`file_format`, `sheet_name`, `column_mapping_applied`) | `ColumnMappingModal.jsx`, `DataLineagePanel.jsx:11-23`, `AppShell.jsx:72-79`, `DatasetContext.jsx:268-335` | Fresh `mappingAndExcel.test.jsx` (`2/2 PASS`), CDP `.xlsx` (`p8b_01`–`03`) & `.xlsm`/`.xls` (`p8b_ext_01`–`04`), `0 px` overflow at `375x812` | **PASS** |

---

## 3. Financial Reconciliation (Independent Reference Audit)

Using `scratch/audit_phase8b_independent.py` with independent `decimal.Decimal` arithmetic (`ROUND_HALF_UP`) on a 4-row retail fixture containing `datetime.date` cells, numeric (`2116`) and string (`"02115"`) leading-zero US Postal Codes, renamed headers (`Order_Ref`, `Revenue`), omitted `Row ID` (`__AUTO__`), mixed profit signs (profitable, `-40.50` loss, `0.00` break-even), and `Orders` selected as Sheet 2:

| Metric | Independent `Decimal` Ref | `CSV` Upload | `XLSX` Upload | `XLSM` Upload | `XLS` Upload | Filtered Export (`/export/json`) |
|---|---:|---:|---:|---:|---:|---:|
| **Total Sales** | `560.0` | `560.0` | `560.0` | `560.0` | `560.0` | Exact match (`560.0`) |
| **Order-Line Profit** | `10.0` | `10.0` | `10.0` | `10.0` | `10.0` | Exact match (`10.0`) |
| **Profit Margin (%)** | `1.79` | `1.79` | `1.79` | `1.79` | `1.79` | Exact match (`1.79`) |
| **Total Loss Amount** | `40.5` | `40.5` | `40.5` | `40.5` | `40.5` | Exact match (`40.5`) |
| **Units Sold** | `10` | `10` | `10` | `10` | `10` | Exact match (`10`) |

All 4 formats produced identical `/dashboard` and `/export/json` metrics and accurate `original_dataset` lineage (`file_format`: `csv | xlsx | xlsm | xls`, `sheet_name`: `Orders`, `column_mapping_applied`: `True` on mapped Excel uploads). Live Chromium CDP screenshots (`p8b_03_excel_dashboard.png`, `p8b_ext_04_xls_dashboard.png`) also independently confirmed `$600.00` Sales / `$100.00` Profit / `16.67%` Margin across multi-sheet `.xlsx`, `.xlsm`, and `.xls`.

---

## 4. Security & Cleanup Audit Results

Verified directly in `test_excel_and_mapping.py` and `scratch/audit_phase8b_independent.py` against `CLOUD_512MB_DEMO`:
- **Auth, Email Verification & CSRF:** Unverified user calls to `POST /api/datasets/inspect-columns` returned `403`; missing `X-ProfitLens-Client` header or untrusted `Origin: https://evil.example` returned `403`.
- **Cross-User IDOR Prevention:** `User B` requests to `User A`'s Excel datasets (`GET /api/datasets/{id}`, `POST /dashboard`, `DELETE /api/datasets/{id}`) returned `403`.
- **Confirmation & Financial Safety:** Excel uploads with `mapping_confirmed="false"`, duplicate mapped columns, blank required columns, or unknown source column names returned `422` without fabricating financial defaults.
- **File Signature & Container Security:**
  - OLE2 bytes disguised as `.xlsx`/`.xlsm` rejected `400`.
  - OpenXML ZIP or plain HTML/text disguised as `.xls` rejected `400`.
  - Encrypted `.xls` (`FILEPASS` BIFF record) rejected `400 ENCRYPTED_WORKBOOK_REJECTED`.
  - VBA stream (`xl/vbaProject.bin`) inside `.xlsx` or unexpected `.bin` stream inside `.xlsm` rejected `422 MACRO_WORKBOOK_REJECTED`; valid `.xlsm` opened strictly with `read_only=True, data_only=True, keep_vba=False`.
  - External links (`xl/externalLinks/...`), XXE (`<!DOCTYPE`/`<!ENTITY`), uncompressed ZIP bombs (`> 50 MB` demo cap), and financial `#REF!` cells rejected (`422` / `413`).
- **Temporary File Hygiene:** `_staging` directory checked immediately after valid uploads, spoofed uploads, and rejected attacks — **`staging_leftovers: 0`**.

---

## 5. Resource, Build, Automated Test & Integrity Results

- **Freshly Executed Targeted Backend Suite (`task-2964`):**
  `backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v -s backend\tests\test_excel_and_mapping.py backend\tests\test_db_migrations.py backend\tests\test_foundation.py` -> **16 passed, 0 failed in `101.82s`** (1 inherited `StarletteDeprecationWarning`). Verified zero V2/V3 routes (`test_no_premature_v2_v3_or_mfa_routes`) and Alembic `001`/`002` PostgreSQL parity (`test_alembic_upgrade_downgrade_and_schema_parity`).
- **Baseline Full Regression Suite (`task-2886`, same HEAD `f8e3412`):** **45 passed, 0 failed in `204.39s`**.
- **Freshly Executed Frontend Phase 8B Test & Build (`task-2969`):**
  - `npm --prefix frontend test -- src/tests/mappingAndExcel.test.jsx` -> **2 passed (2) in `18.18s`** (prior full Vitest run on commit `f8e3412` passed all **8 files / 22 tests in `27.07s`**).
  - `npm --prefix frontend run build` -> **`vite build` succeeded cleanly in `4.90s`** (`453 modules transformed`).
- **Memory & Boundary Limits (`CLOUD_512MB_DEMO`):**
  - `MEM-TEST-EX-01` (`.xlsx`, `1.65 MB`, `20k` rows): **`184.38 MB` RSS**
  - `MEM-TEST-EX-02` (`.xls`, `4.29 MB`, `7.5k` rows): **`218.69 MB` RSS**
  - `MEM-TEST-EX-03` (`.xlsm`, `1.63 MB`, `20k` rows): **`204.68 MB` RSS**
  - `5.1 MB` upload rejected `413 UPLOAD_TOO_LARGE` against `5 MB` tier ceiling; ingestion concurrency bounded by `ConcurrencyGuards` (`max_concurrent_ingestions=1`).
- **Browser Evidence (Reused from `f8e3412` Chromium CDP Runs):**
  - Isolated Chrome profiles (`cdpPort: 49884` & `cdpPort: 55900`) verified `.xlsx`, `.xlsm`, and `.xls` workflows (`p8b_01`–`p8b_03`, `p8b_ext_01`–`p8b_ext_04`), `0` console errors, `0` `/api/*` HTTP errors, and `0 px` mobile overflow (`375x812`).
- **Cost, Licenses & Dataset Checksum:**
  - Verified installed packages via `pip show`: `openpyxl 3.1.5` (`MIT`, `₹0`), `et-xmlfile 2.0.0` (`MIT`, `₹0`), `xlrd 2.0.2` (`BSD`, `₹0`).
  - Original dataset [Sample - Superstore.csv](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/data/Sample%20-%20Superstore.csv) SHA-256 unchanged: `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`.
  - Migrations directory contains strictly `001_initial_mvp.py` and `002_validation_error_reports.py`.

---

## 6. Defects & Remaining Limitations

| ID | Severity | Location | Finding & Impact |
|---|---|---|---|
| **P8B-DEF-01** | **S4 — Low** | `backend/app/services/excel_ingestor.py:180-205` | ZIP decompression check sums ZIP central-directory `info.file_size` headers; relies on `openpyxl` `read_only=True` `iterparse` + `max_rows` streaming bound if a crafted ZIP lies in header metadata. |
| **P8B-DEF-02** | **S4 — Low** | `backend/app/services/mapping_service.py:51,279-298` | `/inspect-columns` redacts mapped `PII_SENSITIVE_COLUMNS` and headers matching `customer`/`client`/`buyer`/`city`/`postal`/`zip`; unmapped extra columns like `Email` or `Phone` would be truncated to 120 chars rather than redacted. |
| **P8B-DEF-03** | **S4 — Low** | `frontend/src/components/layout/AppShell.jsx:72-79` | Header badge resolves `.xlsx`/`.xlsm`/`.xls` via `lineage` when active detail is loaded and falls back to filename extension for list summaries (`DatasetListItemOut` has no separate `file_format` field). |
| **P8B-DEF-04** | **S4 — Low** | Dev assets / Environment | Vite dev server returns `404` on `/favicon.ico` (cosmetic); `CLOUD_512MB_DEMO` RSS (`184–219 MB`) was measured locally on Windows rather than live Linux PaaS hardware (deferred to Phase 11). Tracked Phase 8 `S4` items (`P8-DEF-01`–`P8-DEF-04`) remain unchanged outside scope. |

---

## 7. Quality Gate Decision

| Gate | Status | Notes |
|---|---|---|
| Functional & Traceability | **PASS** | `NF-01` & `NF-02` verified end-to-end across CSV/XLSX/XLSM/XLS |
| Financial Reconciliation | **PASS** | Exact 4-way KPI parity & `Decimal` reference match |
| Security & Isolation | **PASS** | Auth, CSRF, IDOR, signatures, macros/XXE/links/encryption/bombs verified |
| Memory & Resource Limits | **PASS** | Peak RSS `184–219 MB` across all formats (`<< 512 MB`) |
| Cost & Scope Compliance | **PASS** | Only `₹0` MIT/BSD wheels added; zero DB migrations; zero V2/V3 code |

**Final Verdict:** **APPROVED** — Phase 8B (`NF-01` & `NF-02`, including `.xls` & `.xlsm` extension) satisfies all acceptance criteria and may proceed to V2 upon explicit human authorization.
