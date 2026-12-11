# ProfitLens — Stage 9 System Integration Report

**Phase / Stage:** Stage 9 — System Integration (V1 Phases 1–8B + V2-A)  
**Date:** 2026-12-11  
**Cost Tier:** `₹0` (Zero paid APIs, zero paid cloud accounts, zero new dependencies added)  
**Original Dataset SHA-256 (`backend/data/Sample - Superstore.csv`):** `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97` *(verified unchanged)*  
**Integration Verdict:** **READY FOR STAGE 10 INDEPENDENT VERIFICATION**

---

## 1. Executive Summary

Stage 9 successfully integrated all completed V1 (Phases 1–8B) and V2-A (`NF-03` Profit Doctor, `NF-06` Anomaly Detection, `FU-03` Automated Business Insights) modules into one cohesive, end-to-end tested application across PostgreSQL 16 (`profitlens_test` isolated test environment), FastAPI, React/Vite, and root `npm run dev` orchestration.

Key accomplishments in Stage 9:

1. **Roadmap & Documentation Reconciliation:** Updated [requirements.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/requirements.md), [architecture.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/architecture.md), and [api-database-design.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/api-database-design.md) so Phases 1–8B and V2-A reflect implemented and verified reality, Stage 9 is active, and V2-B / V2-C / V3 / Stage 10 / cloud deployment remain clearly marked as planned scope.
2. **Orchestration Verification:** Verified root `npm run dev` (`concurrently`) launches FastAPI (`127.0.0.1:8000`) and Vite (`127.0.0.1:5173`) together with healthy proxy pass-through (`WEB=200`, `PROXY_HEALTH=200`, `API_READY=200`).
3. **S4 Defect Remediation (9 Fixed, 1 Partially Fixed, 1 Open Non-Blocking):** Resolved `P8-DEF-01` through `P8-DEF-04`, `P8B-DEF-01`, `P8B-DEF-02`, the local dev `404` portion of `P8B-DEF-04`, and `V2A-DEF-01` through `V2A-DEF-03`. Eliminated the Vitest `jsdom` pool bottleneck (`75.65s -> 9.92s`) via `pool: "vmThreads"` while fixing two genuine async test wait-order races without weakening any assertions.
4. **Sequential Verification & Build:** Backend `pytest` (`47 passed, 0 failed` in `269.43s`), frontend `vitest` (`9 test files, 24 tests passed, 0 failed` in `9.92s`), Vite production build (`2.79s`, `454 modules transformed`), isolated Chromium CDP end-to-end checks (`0` console errors, `0` failed network requests, `349,315`-byte `printToPDF` export), and independent financial reconciliation (`$0.00` variance across all KPIs, Matrix totals, and V2-A discount tiers) all passed after the final code edit.

---

## 2. End-to-End Integration Scope Matrix

| Area | Integrated Workflow Verified | Key Modules | Status | Verification Evidence |
|---|---|---|---|---|
| **Orchestration** | Root `npm run dev` spawning backend Uvicorn + frontend Vite `/api` proxy | [package.json](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/package.json), [vite.config.js](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/vite.config.js) | **VERIFIED** | `task-3231` HTTP probes: `WEB=200`, `PROXY_HEALTH=200`, `API_READY=200` |
| **Auth & Security** | Registration, Argon2id login, HttpOnly cookies, email verification, password reset, CSRF, profile, account deletion, session expiry | `auth` routers/services, `AuthContext.jsx`, `ProfilePage.jsx` | **VERIFIED** | `pytest` auth/security tests (`task-3255`), `vitest` `authFlows.test.jsx` & `profileAndAccessibility.test.jsx` (`task-3261`) |
| **Multi-Format Ingestion** | CSV, `.xlsx`, `.xlsm`, `.xls`, header inspection, Smart Column Mapping (`NF-01`), worksheet preview, PII redaction, confirmation gate | [excel_ingestor.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/excel_ingestor.py), [mapping_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/mapping_service.py) | **VERIFIED** | `pytest` `test_excel_and_mapping.py` 4/4 (`task-3255`), `vitest` `mappingAndExcel.test.jsx` (`task-3261`) |
| **Quality, Health & Lineage** | 21-column validation, full error pagination & CSV error download, cleaning summary, Data Health Score (`FU-01`), Data Lineage (`FU-02`) | `dataset` services, `DatasetPage.jsx`, health/lineage panels | **VERIFIED** | `pytest` (`task-3255`), `vitest` `datasetAndErrorReport.test.jsx` & `datasetHealthAndLineage.test.jsx` (`task-3261`) |
| **Dashboard, Matrix & Filters** | Global `FilterState`, KPIs, Trends, Category/Region/Segment/Discount/Shipping charts, Profitability Matrix (`NF-12`) | [analytics_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/analytics_service.py), [DashboardPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/DashboardPage.jsx), [ProfitabilityMatrixPanel.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/analytics/ProfitabilityMatrixPanel.jsx) | **VERIFIED** | `pytest` (`task-3255`), `vitest` `dashboardAndFilter.test.jsx` (`task-3261`), CDP `task-3245` (`p9_01_dashboard_matrix_exact.png`) |
| **Inspector & Exports** | Loss lines, net loss orders, composite product grouping, `300 ms` debounced search, CSV/JSON/cleaned exports, browser PDF print | [InspectorPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InspectorPage.jsx), `analytics.py` | **VERIFIED** | `pytest` (`task-3255`), `vitest` `inspectorAndExports.test.jsx` (`task-3261`), CDP `task-3245` `Page.printToPDF` (`349,315` bytes) |
| **Diagnostic Insights (`V2-A`)** | Profit Doctor (`NF-03`), Anomaly Detection (`NF-06`), Automated Business Insights (`FU-03`) sharing `DiagnosticInsightEngine` under `FilterState` | [insight_engine.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/extensions/insight_engine.py), [InsightsPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InsightsPage.jsx), [AppShell.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/layout/AppShell.jsx) | **VERIFIED** | `pytest` `test_v2_a_insights_and_anomalies.py` (`task-3255`), `vitest` `insightsAndDoctor.test.jsx` (`task-3261`), `audit_v2a_independent.py` (`task-3268`) |

---

## 3. Tracked S4 Defect Closure Matrix (All 11 Items)

| ID | Origin | Summary of Finding | Stage 9 Action & Files | Status | Verification Evidence |
|---|---|---|---|---|---|
| **P8-DEF-01** | Phase 8 | Matrix quadrant sum display rounded client-side caused `$0.01` visual delta (`$2,297,200.87` vs `$2,297,200.86`) | Added unrounded-sum `total_sales` and `total_profit` fields on `MatrixResponse` in [analytics.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/api/schemas/analytics.py) and [analytics_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/analytics_service.py); consumed in [ProfitabilityMatrixPanel.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/analytics/ProfitabilityMatrixPanel.jsx) | **FIXED** | `task-3245` & `p9_01_dashboard_matrix_exact.png`: `$2,297,200.86 / $286,397.02` exact match |
| **P8-DEF-02** | Phase 8 | `CategoryBreakdownChart` profit `<Legend />` swatch rendered black (`#000`) | Added `fill="#0f766e"` on `<Bar dataKey="profit">` in [CategoryBreakdownChart.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/analytics/CategoryBreakdownChart.jsx#L61) | **FIXED** | `task-3245`: `profitBarHasFill: true`; `p9_01_dashboard_matrix_exact.png` teal swatch |
| **P8-DEF-03** | Phase 8 | Missing `aria-live="polite"` update & empty chart suppression on Dashboard; `220 ms` search debounce & label on Inspector | Added `aria-live="polite" role="status"`, `.pl-sr-only`, empty chart guard (`row_count === 0`) in [DashboardPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/DashboardPage.jsx) & [app.css](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/styles/app.css); `300 ms` debounce & *"Search within filtered results"* in [InspectorPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InspectorPage.jsx) | **FIXED** | `task-3245` (`hasFilterSearchHint: true`), `task-3261` Vitest Dashboard & Inspector suites |
| **P8-DEF-04** | Phase 8 | Automated/CDP verification gap for secondary filter controls, custom Matrix thresholds UI, and `Page.printToPDF` | Executed CDP checks for date range controls, custom `$500.00 / 5%` Matrix threshold UI submission, and `Page.printToPDF` | **FIXED** | `task-3245`: custom thresholds rendered `$500.00 (custom)`, PDF output `349,315` bytes |
| **P8B-DEF-01** | Phase 8B | OpenXML ZIP bomb check relied on central-directory `info.file_size` metadata | Updated `validate_openxml_security` in [excel_ingestor.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/excel_ingestor.py#L205-L248) to stream XML/`.rels` entries in `64 KB` chunks counting actual uncompressed bytes against `max_uncompressed` | **FIXED** | `task-3255`: `test_excel_and_mapping.py` 4/4 PASS |
| **P8B-DEF-02** | Phase 8B | `/inspect-columns` preview did not redact unmapped `Email`/`Phone`/`Address` headers | Expanded `_PII_NAME_HINTS` (`email`, `e mail`, `phone`, `mobile`, `address`, `street`) & enforced `redact_text(val)[:120]` in [mapping_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/mapping_service.py) | **FIXED** | `task-3255`: `test_smart_mapping_probe_pii_redaction_and_confirmation_gate_tc_p8b_01` PASS |
| **P8B-DEF-03** | Phase 8B | `DatasetListItemOut` has no separate `file_format` field (header resolves via `lineage` when detail loaded, else filename extension) | Deferred as optional non-blocking enhancement (no schema/API contract churn needed during Stage 9 integration) | **OPEN (S4 Non-Blocking)** | Tracked for Stage 10 review |
| **P8B-DEF-04** | Phase 8B | Dev `/favicon.ico` `404` & unverified Linux `CLOUD_512MB_DEMO` RSS (`184–219 MB` Windows) | Added [favicon.svg](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/public/favicon.svg) linked from [index.html](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/index.html); live Linux PaaS RSS measurement remains deferred to Phase 11 deployment | **PARTIALLY FIXED** | `task-3245`: `failedRequestCount: 0` in Chromium CDP; Phase 11 carries cloud RSS check |
| **V2A-DEF-01** | V2-A | `insight_engine.py` `> 20%` tier profit summed pre-rounded values (`-$135,376.07` vs `-$135,376.06`) | Updated `_build_loss_diagnoses` in [insight_engine.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/extensions/insight_engine.py) to sum unrounded `profit_arr` / `sales_arr` before rounding | **FIXED** | `task-3268`: `gt_20_profit: -135376.06 == ref_gt20: -135376.06` (exact `$0.00` delta) |
| **V2A-DEF-02** | V2-A | Nested interactive `<Link><Button>` (`<a><button></a>`) DOM structure | Replaced `<Link><Button>` with `<Link className="pl-btn ...">` across [DashboardPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/DashboardPage.jsx), [InspectorPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InspectorPage.jsx), [InsightsPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InsightsPage.jsx), and [app.css](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/styles/app.css) | **FIXED** | `task-3245`, `task-3261` |
| **V2A-DEF-03** | V2-A | Vitest intermittent cold-transform timeout (`9485ms > 8000ms`) under CPU load | Configured `pool: "vmThreads"`, `maxWorkers: 2`, `testTimeout: 15000` in [vite.config.js](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/vite.config.js); fixed async test wait ordering in [dashboardAndFilter.test.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/tests/dashboardAndFilter.test.jsx) & [mappingAndExcel.test.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/tests/mappingAndExcel.test.jsx) | **FIXED** | `task-3261`: Vitest runtime improved from `75.65s` to **`9.92s`** (`9 files / 24 tests passed`) |

---

## 4. Modified and Created Files (Stage 9 Scope)

**Backend Modified:**
- [analytics.py (router)](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/api/routers/analytics.py) *(also carries V2-A/Stage 9 endpoints)*
- [analytics.py (schemas)](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/api/schemas/analytics.py)
- [analytics_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/analytics_service.py)
- [excel_ingestor.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/excel_ingestor.py)
- [mapping_service.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/services/mapping_service.py)
- [insight_engine.py](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/app/extensions/insight_engine.py) *(also carries V2-A engine + `V2A-DEF-01` fix)*

**Frontend Modified / Created:**
- [index.html](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/index.html) & [favicon.svg](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/public/favicon.svg)
- [vite.config.js](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/vite.config.js)
- [app.css](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/styles/app.css)
- [CategoryBreakdownChart.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/analytics/CategoryBreakdownChart.jsx)
- [ProfitabilityMatrixPanel.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/components/analytics/ProfitabilityMatrixPanel.jsx)
- [DashboardPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/DashboardPage.jsx)
- [InspectorPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InspectorPage.jsx)
- [InsightsPage.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/pages/InsightsPage.jsx)
- [dashboardAndFilter.test.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/tests/dashboardAndFilter.test.jsx)
- [mappingAndExcel.test.jsx](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/frontend/src/tests/mappingAndExcel.test.jsx)

**Documentation Updated / Created:**
- [requirements.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/requirements.md)
- [architecture.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/architecture.md)
- [api-database-design.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/api-database-design.md)
- [phase-09-integration-report.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-09-integration-report.md) *(this report)*

---

## 5. Financial Reconciliation & Analytical Accuracy

Verified independently against `Sample - Superstore.csv` (`task-3268`, `audit_v2a_independent.py`) and live Chromium rendering (`task-3245`):

| Metric | Reference (`Sample - Superstore.csv`) | Backend / UI Output | Delta |
|---|---|---|---|
| Cleaned Row Count | `9,994` | `9,994` | `0` |
| Total Sales | `$2,297,200.86` | `$2,297,200.86` *(Dashboard & Matrix reconciled)* | `$0.00` |
| Total Order-Line Profit | `$286,397.02` | `$286,397.02` *(Dashboard & Matrix reconciled)* | `$0.00` |
| Total Loss Exposure | `$156,131.29` (`1,871` lines) | `$156,131.29` (`1,871` lines) | `$0.00` |
| Discount Tier `<= 20%` Profit | `$421,773.08` (`8,601` lines) | `$421,773.08` (`8,601` lines) | `$0.00` |
| Discount Tier `> 20%` Profit | `-$135,376.06` (`1,393` lines) | `-$135,376.06` (`1,393` lines) | `$0.00` |
| Negative Sub-Categories | `Tables` (`-$17,725.48`), `Bookcases` (`-$3,472.56`), `Supplies` (`-$1,189.10`) | Exact match (`-$17,725.48`, `-$3,472.56`, `-$1,189.10`) | `$0.00` |
| Margin Anomaly Count (`Modified Z`) | `825` | `825` (`median: 27.0%`, `MAD: 17.0%`) | `0` |

---

## 6. Test Execution, Build, Browser & Performance Measurements

All verification runs executed **after** the final code/documentation edits, with backend and frontend suites run **sequentially** to prevent CPU contention:

1. **Backend Regression Suite (`task-3255`):**
   - Command: `backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v backend\tests` (`profitlens_test` isolated DB)
   - Result: **47 passed, 0 failed in `269.43s` (`0:04:29`)** *(1 pre-existing `StarletteDeprecationWarning` on `httpx` in `fastapi.testclient`)*.
2. **Frontend Test Suite (`task-3261`):**
   - Command: `npm --prefix frontend test`
   - Result: **9 test files passed (9), 24 tests passed (24) in `9.92s`** (`0` skipped, `0` failed):
     - `profileAndAccessibility.test.jsx`: `3,080 ms`
     - `dashboardAndFilter.test.jsx`: `3,566 ms`
     - `mappingAndExcel.test.jsx`: `757 ms`
     - `datasetAndErrorReport.test.jsx`: `1,573 ms`
     - `datasetHealthAndLineage.test.jsx`: `293 ms`
     - `insightsAndDoctor.test.jsx`: `638 ms`
     - `authFlows.test.jsx`: `606 ms`
     - `App.test.jsx`: `56 ms`
     - `inspectorAndExports.test.jsx`: `475 ms`
3. **Frontend Production Build (`task-3261`):**
   - Command: `npm --prefix frontend run build`
   - Result: **`vite build` succeeded in `2.79s`** (`454 modules transformed`). Key chunks:
     - `dist/assets/index-C84QRq9k.js`: `224.81 kB` (`71.81 kB` gzip)
     - `dist/assets/DashboardPage-B-s-caD3.js`: `442.70 kB` (`113.17 kB` gzip)
     - `dist/assets/DatasetPage-DtdJEA1r.js`: `38.03 kB` (`9.93 kB` gzip)
     - `dist/assets/InsightsPage-CDKDpXwe.js`: `8.03 kB` (`2.85 kB` gzip)
4. **Root `npm run dev` Orchestration (`task-3231`):**
   - Result: Both FastAPI (`8000`) and Vite (`5173`) started cleanly via `npm run dev`; probes returned `WEB=200`, `PROXY_HEALTH=200`, `API_READY=200`. Ports confirmed stopped afterwards (`task-3237`, `task-3267`).
5. **Isolated Chromium CDP Stage 9 Verification (`task-3245`, port `50754`, isolated `%TEMP%\ProfitLens-Chrome-Test`):**
   - Verified Matrix exact total reconciliation (`$2,297,200.86 / $286,397.02`), teal bar swatch (`profitBarHasFill: true`), custom threshold submission (`$500.00 (custom)`), Inspector *"Search within filtered results"* hint (`hasFilterSearchHint: true`), tablet/mobile responsive layout (`tabletOverflow: -15`, `mobileOverflow: 0`), `Page.printToPDF` (`349,315` bytes), **`consoleErrorCount: 0`**, **`failedRequestCount: 0`**.
   - Screenshots captured: [p9_01_dashboard_matrix_exact.png](file:///C:/Users/sathish%20M/.gemini/antigravity/brain/60231235-6ed2-44b6-9637-cdde1b1ef00a/p9_01_dashboard_matrix_exact.png), [p9_02_mobile_responsive.png](file:///C:/Users/sathish%20M/.gemini/antigravity/brain/60231235-6ed2-44b6-9637-cdde1b1ef00a/p9_02_mobile_responsive.png).
6. **Latency & Process Memory (`task-3268`, V2-A + Alembic + Analytics Script):**
   - `GET /api/datasets/{id}/insights` benchmark timings: **`min: 93.97 ms`, `median: 98.80 ms`, `max: 300.45 ms`** (all within the `<= 500 ms` requirement).
   - Process RSS at completion: **`168.18 MB`** (within `512 MB` `CLOUD_512MB_DEMO` ceiling on Windows dev; Linux container verification deferred to Phase 11).

---

## 7. Security, Dataset Integrity & Cost Assessment

- **Authentication, Ownership & CSRF:** Preserved across all routers and `/insights`; zero cross-user leakage or unauthenticated access observed in `pytest` security tests (`task-3255`).
- **Excel / Mapping Hardening:** OpenXML bomb guard now measures actual decompressed byte counts via `64 KB` streaming chunks (`P8B-DEF-01`), and `/inspect-columns` redacts sensitive unmapped PII column previews (`P8B-DEF-02`).
- **Clean Server Shutdown:** Zero active processes listening on ports `8000` and `5173` (`task-3267`).
- **Original Dataset Integrity:** `backend/data/Sample - Superstore.csv` SHA-256 confirmed intact (`58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`).
- **Cost & Dependencies:** Strictly `₹0` cost, zero new Python or npm dependencies introduced, zero new database migrations (schema stays cleanly on `001_initial_mvp` -> `002_validation_error_reports`).

---

## 8. Remaining Non-Blocking Limitations & Scope Controls

1. `P8B-DEF-03` (`S4`): `DatasetListItemOut` omits an explicit `file_format` attribute (non-blocking UX detail).
2. `P8B-DEF-04` (cloud portion): Actual Linux PaaS `512 MB` container RSS telemetry remains unverified until Phase 11 deployment.
3. Inherited `StarletteDeprecationWarning` in `fastapi.testclient` (`httpx` vs `httpx2`).
4. **Scope Guardrail:** V2-B (`PF-01`, `NF-07`, `PF-02`, `NF-05`), V2-C (`NF-04`), V3 (`PF-03`), Stage 10 independent verification, and cloud deployment were **not** started.

---

## 9. Readiness Verdict

Stage 9 System Integration is complete. All `S1`–`S3` checks pass with zero regressions, `9` of `11` tracked `S4` findings are closed (`1` partially closed with cloud PaaS deferred to Phase 11, `1` optional `S4` remaining), root `npm run dev` and Chromium E2E flows are verified, and all test servers are stopped cleanly.

**Verdict:** **READY FOR STAGE 10 INDEPENDENT VERIFICATION** *(awaiting independent verification / human approval).*
