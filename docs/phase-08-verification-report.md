# ProfitLens — Phase 8 Independent Quality Gate Verification Report

**Audit Scope:** Phase 8 (`PL-DEV-P08` — `WP-01` through `WP-07` + `FU-01`, `FU-02`, `FU-04`, `NF-12`)  
**Git Baseline Audited:** `bd42b5b target_verification` (`nothing to commit, working tree clean` at audit start)  
**Date:** 2026-12-10  
**Mode:** Verification-Only Independent QA Audit (no application source code, test assertions, or schema modified)  
**Final Verdict:** **APPROVED** *(Zero Critical `S1`, High `S2`, or Medium `S3` defects; 4 non-blocking Low `S4` polish/traceability items recorded.)*

---

## 1. Requirements Traceability Matrix (`WP-01`–`WP-07` & Phase 8 Enhancements)

| Package / ID | Requirement Baseline | Verified Implementation | Verification Evidence | Status |
| :--- | :--- | :--- | :--- | :--- |
| **WP-01** (`FR-V1-05`, `07`, `08`, `09`) | Core Dashboard KPIs, trends, category/sub-category, region/state, segment, ship mode, non-causal discount notice, null/zero guards | `frontend/src/pages/DashboardPage.jsx`, `KpiStrip.jsx`, `MonthlyTrendChart.jsx`, `CategoryBreakdownChart.jsx`, `DiscountTierPanel.jsx`, `RegionSegmentShipPanel.jsx`, `backend/app/services/analytics_service.py` | Independent `Decimal` audit (`independent_audit.py`), `test_cleaning_analytics_and_exports.py`, `dashboardAndFilter.test.jsx`, live CDP `p8_02`, `p8_07` | **PASS** |
| **WP-02** (`FR-V1-10`, `AC-06`) | Unified `FilterState`, active chips, 1-click reset, `AbortController` + monotonic seq race safety | `frontend/src/context/FilterContext.jsx`, `GlobalFilterBar.jsx`, `DashboardPage.jsx`, `InspectorPage.jsx` | `dashboardAndFilter.test.jsx` (out-of-order delayed response guard), `independent_audit.py`, live CDP `p8_03` (`West + Furniture` = `707` rows) | **PASS** |
| **WP-03** (`FR-V1-04`, `06`) | Product & Loss Inspector: `loss_lines`, `net_loss_orders`, `product_groups`, composite `(Product ID, Product Name)` collisions, server sort/search/pagination | `frontend/src/pages/InspectorPage.jsx`, `DataTable.jsx`, `PaginationControls.jsx`, `analytics_service.py` | `test_mixed_orders_zero_negative_guards_collisions_and_inspector_tc_kpi_03_04_05`, `inspectorAndExports.test.jsx`, live CDP `p8_04` (`1,871` / `1,022` / `1,894`) | **PASS** |
| **WP-04** (`FR-V1-17`, `NF-12`, `AC-17`) | Profitability Matrix: `POST /api/datasets/{id}/matrix`, median/custom thresholds, 4 quadrants (`stars`, `bleeders`, `niche`, `drag`), `limit <= 250`, `Category × Region` 2D grid | `frontend/src/components/analytics/ProfitabilityMatrixPanel.jsx`, `analyticsApi.js`, `analytics_service.py:974-1103`, `analytics.py:67-82` | `test_phase8_matrix_health_score_and_lineage_tc_p8_01_03`, `independent_audit.py`, live CDP `p8_07` | **PASS** *(see `P8-DEF-01`)* |
| **WP-05** (`FR-V1-18`, `FU-01`, `AC-17`) | Deterministic `0–100` Data Health Score (`4 × 0.25` pillars) from existing counters, zero CSV rescan, structural-only note | `frontend/src/components/datasets/DataHealthScoreCard.jsx`, `ValidationSummaryCard.jsx`, `cleaning_service.py:383-495` | `test_phase8_matrix_health_score_and_lineage_tc_p8_01_03`, `datasetHealthAndLineage.test.jsx`, `independent_audit.py` (`96.2` -> `99.6`), live CDP `p8_01` | **PASS** |
| **WP-06** (`FR-V1-19`, `FU-02`, `AC-17`) | PII-free 4-stage Data Lineage (`original_dataset` SHA-256 → `validation` → `cleaning` → `analytics`) + JSON `export` stage | `frontend/src/components/datasets/DataLineagePanel.jsx`, `DatasetPage.jsx`, `dataset_service.py:57-122`, `export_service.py:143-167` | `test_phase8_matrix_health_score_and_lineage_tc_p8_01_03`, `independent_audit.py`, live CDP `p8_01` | **PASS** |
| **WP-07** (`FR-V1-11`, `SEC-03`) | Filtered CSV (formula-neutralized), Filtered JSON summary (with lineage), Full Cleaned CSV, Print-to-PDF styles | `ExportActionBar.jsx`, `PrintReportHeader.jsx`, `exportApi.js`, `print.css`, `exports.py:26-91`, `export_service.py:42-213` | `test_filter_reconciliation_exports_formula_guard_and_ownership_tc_kpi_06_exp_sec`, `independent_audit.py`, `inspectorAndExports.test.jsx`, live CDP CSV/JSON downloads | **PASS** |
| **WP-08 / FU-04** (`AC-17`, `NFR-07`) | Responsive desktop (`1280px`), tablet (`768px`), mobile (`375px`), zero horizontal overflow | `frontend/src/styles/app.css`, `AppShell.jsx`, `GlobalFilterBar.jsx` | Live Chromium CDP (`768x1024`: `scrollW=768`, `375x812`: `scrollW=375`), `p8_05`, `p8_06` | **PASS** |

---

## 2. Independent Financial Reconciliation & `$0.01` Investigation

Executed an independent pure-Python `csv` + `decimal.Decimal` audit (`scratch/independent_audit.py`, zero Pandas/NumPy/application-service imports) directly against `backend/data/Sample - Superstore.csv` (`SHA-256: 58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`) and compared line-by-line against ProfitLens endpoints on isolated PostgreSQL `profitlens_test`.

### 2.1 Unfiltered Superstore Ground Truth (`9,994` rows, `duplicate_mode="include"`)

| Metric | Independent `Decimal` CSV Truth | `/dashboard` API | `/matrix` / `/inspector` API | Delta |
|---|---:|---:|---:|---:|
| Row Count | `9,994` | `9,994` | `9,994` (`/matrix`) | `0` |
| Total Sales | `2297200.8603` (`$2,297,200.86`) | `2297200.86` | `2297200.8603` raw / `2297200.87` rounded sum | `$0.00` exact / `+$0.01` rounded sum |
| Total Order-Line Profit | `286397.0217` (`$286,397.02`) | `286397.02` | `286397.02` rounded sum | `$0.00` |
| Profit Margin (%) | `12.47%` | `12.47` | — | `0.00%` |
| Total Loss Amount | `156131.2857` (`$156,131.29`) | `156131.29` | — | `$0.00` |
| Unique Orders / Units Sold | `5,009` / `37,873` | `5,009` / `37,873` | — | `0` / `0` |
| Loss Lines / Break-Even Lines | `1,871` / `65` | `1,871` / `65` | `1,871` (`/inspector loss_lines`) | `0` |
| Orders w/ Any Loss / Net Loss Orders | `1,318` / `1,022` | `1,318` / `1,022` | `1,022` (`/inspector net_loss_orders`) | `0` |
| Composite Product Groups | `1,894` (`median=$288.713`) | — | `1,894` (`/matrix` & `/inspector`) | `0` |

### 2.2 Filtered Reconciliation (`West` + `Furniture` + `duplicate_mode="exclude"`)
- `/dashboard`: `707` rows, `total_sales = 252612.74`, `total_order_line_profit = 11504.95`.
- `/export/json`: `filtered_row_count = 707`, `total_sales = 252612.74`, `total_order_line_profit = 11504.95`, `"export"` lineage stage included with matching `filter_echo`.
- `/export/csv`: `707` streamed CSV rows, `Sales` sum = `252612.74`, `Profit` sum = `11504.95`.
- `/matrix`: `matrix_quadrant_profit_sum = 11504.95`, `matrix_quadrant_sales_sum = 252612.75` (`+$0.01` rounded-sum artifact).

### 2.3 Root Cause of the `$0.01` Sales Discrepancy
- Exact `Decimal` quadrant Sales in `independent_audit.py`:
  - **Stars (`745`):** `1649843.7462` → rounded `1649843.75` (`+0.0038`)
  - **Bleeders (`202`):** `539820.4451` → rounded `539820.45` (`+0.0049`)
  - **Niche (`845`):** `96788.8670` → rounded `96788.87` (`+0.0030`)
  - **Drag (`102`):** `10747.8020` → rounded `10747.80` (`-0.0020`)
- Unrounded quadrant sum equals **`2297200.8603` (`$2,297,200.86`)** identically.
- However, `analytics_service.py:1070-1077` rounds each quadrant individually to 2 decimal places (`_safe_round(raw_totals[q]["sales"])`), and `ProfitabilityMatrixPanel.jsx:188-195` sums those four pre-rounded floats client-side (`1649843.75 + 539820.45 + 96788.87 + 10747.80 = 2297200.87`), causing the `$0.01` difference next to `(Dashboard: $2,297,200.86)`. Similarly, summing the 12 rounded `matrix_2d` rows (`Category × Region`) yields `2297200.84` Sales (`-$0.02`) and `286397.03` Profit (`+$0.01`).
- **Assessment:** All underlying calculations are exact; the variance falls within `testing-plan.md` Section 6's `<= 0.01` rounding tolerance (classified as `P8-DEF-01`, Low `S4`).

---

## 3. Data Health Score (`FU-01`) & Data Lineage (`FU-02`) Audit

- Verified `cleaning_service.py:383-495` formula mathematically against `Sample - Superstore.csv`:
  - `completeness = 100.0` (`0` missing text cells, `0` missing Ship Dates)
  - `encoding_hygiene = 100 - 5.0 (cp1252) - ((16 + 427 + 438) / 9994 * 100) = 86.185 -> 86.2`; post-cleaning = `100.0` (verified `short_us_postal_codes_after == 0`, `whitespace_cells_after == 0`, `non_breaking_spaces_after == 0`)
  - `key_integrity = 100 - (1/9994 * 200) - ((32 + 16) / 9994 * 300) = 98.539 -> 98.5`
  - `domain_validity = 100.0` (`0` non-positive rows, `0` `Ship < Order`)
  - Mean scores: **`96.2` Original** / **`99.6` Cleaned** (`Excellent`), computed strictly from persisted validation/cleaning counts without CSV rescanning and labeled structural-only (`"Measures structural data quality only, not financial profitability."`).
- Verified `dataset_service.py:57-122` and `export_service.py:143-167`: 4-stage lifecycle (`original_dataset` → `validation` → `cleaning` → `analytics`) plus `"export"` stage in `/export/json`, preserving `source_modified: false`, exact SHA-256, and zero customer PII (`Customer Name`, `City`, `Postal Code`).

---

## 4. Security, Authorization, Race Safety & Resource Audit

- **Endpoint Ownership & Isolation (`analytics.py`, `exports.py`):** Every route (`/dashboard`, `/inspector`, `/matrix`, `/export/csv`, `/export/json`, `/export/cleaned-csv`) injects `Depends(require_owned_dataset)` (`401`/`403`/`404` verified via `test_phase8_matrix_health_score_and_lineage_tc_p8_01_03` and `test_filter_reconciliation_exports_formula_guard_and_ownership_tc_kpi_06_exp_sec`).
- **Concurrency & Active-Reader Pinning:** Analytics and matrix routes acquire `concurrency.acquire("analytics")` and `session_store.pin_dataset(...)`, while `/export/cleaned-csv` streams directly from `cleaned.csv.gz` in `O(1)` memory.
- **CSV Formula Injection (`export_service.py:42-66`):** Prefixes string cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r` with `'` while preserving signed numeric values in `_NUMERIC_COLUMNS`.
- **Frontend Auth, CSRF & Async Race Safety:** `client.js` injects `X-ProfitLens-Client: 1` on mutating requests, uses `credentials: "include"` host-only cookies, stores zero secrets in `localStorage`, and clears state on `401`/logout. `DashboardPage.jsx`, `InspectorPage.jsx`, and `ProfitabilityMatrixPanel.jsx` all pair `AbortController` with monotonic `seqRef` counters (`seq !== seqRef.current` discards stale responses), and `GlobalFilterBar` remains unlocked during background fetches so rapid filter changes abort stale requests cleanly.

---

## 5. Test, Performance, Bundle & Scope Verification

| Check | Scope & Execution | Result |
|---|---|---|
| **Critical Backend Re-Run (`task-2528`)** | `pytest -c backend\pyproject.toml -v backend\tests\test_cleaning_analytics_and_exports.py backend\tests\test_foundation.py` (re-run on `bd42b5b` against `profitlens_test`) | **13 passed, 0 failed** (`39.05 s`), 1 pre-existing `StarletteDeprecationWarning` |
| **Full Backend Regression (`task-2240`)** | Full `backend\tests` suite (no backend source changes since `task-2240`) | **41 passed, 0 failed** (`130.84 s`) |
| **Frontend Vitest Suite (`task-2475`)** | `npm --prefix frontend test` across all 7 test files (post-final edit) | **7 files, 20 tests passed** (`15.57 s`) |
| **Frontend Build & Bundle Split (`task-2475`)** | `npm --prefix frontend run build` (`vite build`) | **Passed (`2.71 s`)** — zero chunk warnings; entry `index-DFGnCDNQ.js` = `222.71 kB` (`71.20 kB` gzip); `DashboardPage` (w/ Recharts) lazy-loaded at `442.30 kB` (`113.06 kB` gzip) |
| **10x Cold / Warm Benchmarks (`task-2371`)** | `scratch/bench_dashboard.py` on `profitlens_test` (`LOCAL_DEV`, clearing `SessionStore._cache` before each cold run) | Unfiltered cold median `186.20 ms` (`max 226.80 ms`), warm median `44.09 ms`; Filtered cold median `135.60 ms` (`max 291.70 ms`), warm median `33.06 ms`; Peak RSS `166.11 MB` |
| **Live Browser E2E (`task-2467`)** | Isolated headless Chromium (`PID 23244`, port `60994`, `%TEMP%\ProfitLens-Chrome-Test\cdp-e2e`) over Vite proxy + FastAPI + `profitlens_test` | **Passed** — all 6+1 screenshots inspected, CSV (`2.51 MB`) & JSON (`43.3 KB`) downloads verified, `768px`/`375px` `0px` overflow, `0` console/API errors |
| **Original Dataset Integrity (`Step 2524`)** | `Get-FileHash -Algorithm SHA256 "backend\data\Sample - Superstore.csv"` | `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97` (**Unchanged**) |
| **Scope & Dependency Boundary** | `git diff --stat` on `package.json`, `requirements.txt`, `migrations`; keyword scan for `inspect-columns`, `openpyxl`, `true-profit`, `forecast`, `what-if`, `recommendation`, `Profit Doctor` | **Clean** — 0 new dependencies, 0 migrations, 0 Phase 8B/V2/V3 code |

---

## 6. Defect Register

| ID | Severity | Location | Finding & Reproduction | Business / Technical Impact | Recommended Fix |
|---|---|---|---|---|---|
| **P8-DEF-01** | **S4 — Low** | `backend/app/services/analytics_service.py:1070-1077`, `frontend/src/components/analytics/ProfitabilityMatrixPanel.jsx:187-195` | Summing the 4 pre-rounded `quadrant_totals[q].total_sales` values client-side displays `$2,297,200.87` alongside `(Dashboard: $2,297,200.86)` on Superstore (and `$252,612.75` vs `$252,612.74` on `West + Furniture + exclude`), a `+$0.01` rounding-of-sums artifact (`matrix_2d` sum = `$2,297,200.84`). Underlying unrounded sums match `2297200.8603` identically. | Minor visual reconciliation confusion (`$0.01`) despite exact backend totals. | Return unrounded/pre-summed `total_sales` & `total_profit` on `MatrixResponse` (or note per-quadrant rounding in caption). |
| **P8-DEF-02** | **S4 — Low** | `frontend/src/components/analytics/CategoryBreakdownChart.jsx:61-68` | `<Bar dataKey="profit">` sets per-bar `<Cell>` fills without a default `fill="#0f766e"` on `<Bar>`, causing the Recharts `<Legend />` swatch for `Order-Line Profit ($)` to render black (`#000`) in `p8_07_dashboard_charts_matrix.png`. | Minor chart legend color inconsistency. | Add `fill="#0f766e"` prop to `<Bar dataKey="profit" ...>`. |
| **P8-DEF-03** | **S4 — Low** | `frontend/src/pages/DashboardPage.jsx:193-246`, `frontend/src/pages/InspectorPage.jsx:239-245, 439` | Minor variances against `docs/ui-ux-design.md` Sections 9.1, 9.2 & 10.2: `DashboardPage.jsx` has no `aria-live="polite"` update region and keeps empty chart cards rendered below the `|F| == 0` alert; `InspectorPage.jsx` uses a `220 ms` search debounce instead of `300 ms` and omits explicit *"Search within filtered results"* helper text. | Minor accessibility & UX spec polish. | Add `aria-live="polite"` filter-count announcement, suppress chart grid when `row_count === 0`, and set Inspector debounce/label per spec. |
| **P8-DEF-04** | **S4 — Low** | `frontend/src/tests/`, `scratch/run_phase8_cdp_e2e.mjs` | While covered at backend API level, `GlobalFilterBar` date-range, discount-bounds, `Sub-Category`/`State` multi-checkbox menus, Matrix custom-threshold UI submission, and Chromium `Page.printToPDF` print preview rendering lack dedicated automated UI/browser assertions. | Low residual regression risk on secondary filter controls and print layout. | Add Vitest/CDP assertions for date/discount/multi-select filters, custom Matrix thresholds, and `printToPDF` check. |

---

## 7. Remaining Limitations

- All performance benchmarks and E2E checks ran on local Windows 11 + PostgreSQL 16 (`LOCAL_DEV`); cloud hosting memory/cold-start bounds (`CLOUD_512MB_DEMO` on Render/Neon/Cloudflare Pages) remain unverified until Phase 11 deployment.
- Live E2E ran cleanly on an isolated headless Chromium CDP profile (`PID 23244`, port `60994`) rather than the user-facing `chrome_devtools` MCP (which collided with personal Chrome holding port `9222`); `@media print` preview was verified via stylesheet & Vitest `window.print()` spy rather than visual PDF capture.

---

## 8. Final Quality Gate Decision

**Verdict: `APPROVED`**

Phase 8 satisfies all mandatory functional, financial accuracy, security, ownership isolation, lazy-loading bundle, responsive layout, and performance (`<= 500 ms` cold/warm) acceptance criteria with zero unresolved `S1`–`S3` defects. The project may proceed to Phase 8B (`NF-01` Smart Column Mapping & `NF-02` Secure Excel Support) upon explicit human approval, while tracking `P8-DEF-01`–`P8-DEF-04` (`S4`) for minor cleanup.
