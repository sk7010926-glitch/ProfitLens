# ProfitLens — V2-A Independent Quality Gate & Verification Report

**Audit Scope:** V2-A Only — `NF-03` Profit Doctor, `NF-06` Statistical Anomaly Detection, & `FU-03` Automated Business Insights  
**Audit Date:** 2026-12-11  
**Baseline Preceding Audit:** `docs/v2-a-implementation-report.md` and uncommitted V2-A workspace changes over commit `f8e3412`  
**Final Verdict:** **APPROVED** *(Zero Critical `S1`, High `S2`, or Medium `S3` defects; 3 new Low `S4` items `V2A-DEF-01`–`V2A-DEF-03` recorded alongside 8 tracked Phase 8/8B `S4` items.)*

---

## 1. Executive Summary

An independent, verification-only quality gate audit was performed across all V2-A changes (`backend/app/extensions/insight_engine.py`, `/api/datasets/{dataset_id}/insights`, `/insights` UI, and tests). Verification included Git diff and route auditing, an independent pure-Python reference computation (`csv` + `decimal.Decimal` + `numpy`) over `backend/data/Sample - Superstore.csv` (`scratch/audit_v2a_independent.py`), adversarial security & statistical edge-case probing (`Missing Ship Date`, `Total Sales <= 0`, `n < 12`, zero-MAD/zero-IQR, IDOR, CSRF, `401`, strict schema validation), 10-trial latency benchmarking, Vitest/Vite build re-runs (preserving both contended parallel failure and solo pass results), and visual review of isolated Chromium CDP screenshots.

All mandatory functional, mathematical, statistical, security, performance (`median 110.33 ms`, `max 292.76 ms` `<< 500 ms`), memory (`169.0–172.61 MB` `<< 512 MB`), zero-cost (`₹0`), schema, and V2-A-only scope requirements passed cleanly. No application code, tests, requirements, or database schemas were modified during this audit.

---

## 2. Requirements Traceability Matrix

| Requirement / ID | Approved Expectation | Verified Implementation | Verification Evidence | Status |
|---|---|---|---|---|
| **`NF-03` / `FR-V2-01` (`TC-V2-01`)** | Shared `DiagnosticInsightEngine` diagnoses negative sub-categories, loss exposure, high-discount associations, state disparities, and composite product bleeders with `kind="loss_diagnosis"` under active `FilterState` | `backend/app/extensions/insight_engine.py`, `backend/app/api/routers/analytics.py:88-101`, `frontend/src/pages/InsightsPage.jsx` | Independent Superstore reconciliation (**exact match** on sub-categories `Tables`/`Bookcases`/`Supplies`, sales/profit/loss; `-$0.01` tier sum rounding noted as `V2A-DEF-01`), `test_v2_a_insights_and_anomalies.py` (**PASS**), CDP `v2a_01` | **PASS** |
| **`FU-03` / `FR-V2-02` (`TC-V2-01`, `AC-08`)** | Automated observational insights (category/segment concentration, Pareto loss concentration, monthly shifts, non-positive guards) using strictly non-causal phrasing and zero PII | `insight_engine.py` (`_build_business_insights`, `DIAGNOSTIC_DISCLAIMERS`), `InsightsPage.jsx` | Regex scan across all generated findings confirmed zero `"causes"`, `"caused by"`, `"will recover"`, or `"guaranteed"`; PII strings absent in Superstore & synthetic edge tests; `insightsAndDoctor.test.jsx` (**PASS**) | **PASS** |
| **`NF-06` / `FR-V2-03` (`TC-V2-02`)** | Modified Z-score (`\|M_i\| > 3.5` when `MAD > 0`), automatic `IQR` fence fallback (`MAD == 0`), uniform `IQR == 0` guard, `n >= 12` sample guard, missing-date handling, strictly read-only | `insight_engine.py` (`_run_line_outlier_detector`, `_run_monthly_series_detector`) | Independent NumPy check verified exact `825` margin outliers (`med=27.0%`, `mad=17.0%`), `MAD=0 -> IQR` fallback (`85%` discount spike), `IQR=0` skip, `Ship Date` blank reducing finite `n` to `7 < 12`, row count preserved (`9994` / `16`), `0`-row safe empty output | **PASS** |
| **Shared Reuse & Filter Consistency (`AC-06`)** | Single analytics engine reuses `apply_filters` + `compute_dashboard` and `GlobalFilterBar` + `AbortController` / `requestSeq` without duplicated business math | `insight_engine.py:486-496`, `InsightsPage.jsx:57-93`, `analyticsApi.js:67-76` | `/insights` KPIs match `/dashboard` identically on unfiltered Superstore (`9,994` rows) and `West + Furniture + exclude` (`707` rows); Vitest stale-response & filter-sync tests **PASS** | **PASS** |

---

## 3. Independent Financial, Diagnostic & Statistical Reconciliation

`scratch/audit_v2a_independent.py` parsed `backend/data/Sample - Superstore.csv` (`cp1252`) directly with Python `csv.DictReader`, `decimal.Decimal`, and `numpy`, comparing against live `POST /api/datasets/{id}/insights`:

| Metric / Detector | Independent Reference Calculation | `POST /api/datasets/{id}/insights` | Variance / Notes |
|---|---:|---:|---|
| `row_count` | `9,994` | `9,994` | Exact match |
| `total_sales` | `$2,297,200.86` | `$2,297,200.86` | Exact match |
| `total_order_line_profit` | `$286,397.02` | `$286,397.02` | Exact match |
| `total_loss_amount` | `$156,131.29` | `$156,131.29` | Exact match |
| `loss_making_lines` | `1,871` | `1,871` | Exact match |
| Negative Sub-Categories | `3` (`Tables -$17,725.48`, `Bookcases -$3,472.56`, `Supplies -$1,189.10`) | `3` (`Tables -$17,725.48`) | Exact match |
| `> 20%` Discount Tier Profit | `-$135,376.06` | `-$135,376.07` | `-$0.01` rounding-of-sums delta (`V2A-DEF-01`, within `<= $0.01` rule) |
| `<= 20%` Discount Tier Profit | `$421,773.08` | `$421,773.08` | Exact match |
| Discount Median / MAD | `20.0%` / `20.0%` | `20.0%` / `20.0%` | Exact match (`modified_z_score`) |
| Line Profit Margin Median / MAD / Flagged | `27.0%` / `17.0%` / `825` | `27.0%` / `17.0%` / `825` | Exact match (`modified_z_score`) |
| `West + Furniture` (`exclude` duplicates) | `707` | `707` | Exact match (`1` Superstore duplicate is in `East + Office Supplies`) |

### Edge Cases Verified
- **Missing `Ship Date` & Non-Positive Sales (`edge_missing_ship.csv`, 14 rows):** `7` rows lacked `Ship Date` (`NaN` lead time) and rows had `Sales <= 0` / `Sales == 0`. Backend cleanly filtered `NaN` lead times (`sample_count == 7 < 12` -> `status="insufficient_sample"`), preserved `profit_margin_pct: null`, set `contains_non_positive_rows: true`, and leaked zero `"Private Name"` / `"SecretCity"` PII.
- **Zero-MAD (`MAD == 0`) & Zero-Variance (`IQR == 0`):** Independently verified in `test_statistical_anomalies_mad_iqr_small_sample_and_empty_slices_tc_v2_02` (`iqr_fallback` flags `85%` discount spike; uniform 2-day shipping returns `iqr_zero_variance`, `0` flagged).

---

## 4. Audit of Changed Test Expectations & Vitest Timeout Configuration

1. **Changed Expectations in `test_v2_a_insights_and_anomalies.py` & `run_v2a_cdp_e2e.mjs` — JUSTIFIED:**
   - **Discount MAD on Superstore (`iqr_fallback` -> `modified_z_score`, `median=20.0`, `mad=20.0`):** Independently confirmed `48.0%` (`4,798 / 9,994`) of Superstore rows have `0%` discount while `52.0%` have `>= 20%`, placing both median and MAD mathematically at `20.0%`. Updating the test expectation from an assumed `MAD=0` to the true `20.0%` (while keeping synthetic `MAD=0 -> iqr_fallback` tested explicitly in `TC-V2-02`) is mathematically sound and masks no bug.
   - **Filtered `West + Furniture + exclude` Row Count (`706` -> `707`):** Independently confirmed Superstore's single exact business duplicate sits outside `West + Furniture`, so `West + Furniture` contains `707` rows under both `include` and `exclude`. Updating `706` to `707` fixed an erroneous test expectation rather than hiding a defect.
2. **Vitest `maxWorkers: 2` and `testTimeout: 15000` in `frontend/vite.config.js` — JUSTIFIED (With Harness Observation):**
   - Verified via `git diff frontend/vite.config.js` that only worker concurrency (`maxWorkers: 2`) and test timeout (`15000`) were adjusted; zero test assertions were relaxed.
   - However, during this audit, running `vitest run` **concurrently** with `pytest` (`task-3135`) caused `profileAndAccessibility.test.jsx` (`{ timeout: 8000 }` around `findByRole("heading", { name: "Analytics Dashboard" })`) to fail at `9485ms` while stuck inside `<RouteFallback>` (`pl-skeleton`) loading `recharts` (`DashboardPage.jsx`). Re-running Vitest solo without concurrent `pytest` CPU load (`task-3142`) passed all **9 files / 24 tests** (`insightsAndDoctor.test.jsx` in `3468ms`, `dashboardAndFilter.test.jsx` in `8056ms`, `profileAndAccessibility.test.jsx` in `6892ms`). Recorded as `V2A-DEF-03` (`S4`).

---

## 5. Security, PII, Performance, Build, DB & Scope Results

- **Security (`scratch/audit_v2a_independent.py` + `test_v2_a_insights_and_anomalies.py`):** Verified `401` unauthenticated, `403` cross-user IDOR, `403` missing CSRF headers, `422` extra payload field rejection (`extra="forbid"`), concurrency protection via `concurrency.acquire("analytics")` + `session_store.pin_dataset`, and zero customer PII (`Customer Name`, `Customer ID`, `City`, `Postal Code`) in responses.
- **Latency & Peak RSS (`CLOUD_512MB_DEMO`):**
  - 10 repeated trials of `POST /api/datasets/{id}/insights` on Superstore (`9,994` rows): **`min = 102.01 ms`**, **`median = 110.33 ms`**, **`max = 292.76 ms`** (all well below the `500 ms` `NFR-02` threshold).
  - Peak process RSS: **`169.0 MB`** (`audit_v2a_independent.py`) and **`172.61 MB`** (`test_v2_a_insights_and_anomalies.py`), well below `512 MB`.
- **Freshly Executed Tests & Build:**
  - Backend (`task-3134`): `pytest -c backend\pyproject.toml -v -s backend\tests\test_v2_a_insights_and_anomalies.py backend\tests\test_foundation.py` -> **10 passed, 0 failed in `17.51s`** (1 inherited `StarletteDeprecationWarning`).
  - Frontend Parallel Run (`task-3135`, concurrent with `pytest`): `8 passed | 1 failed` (`23/24` passed; `profileAndAccessibility.test.jsx` lazy-import timeout under CPU contention).
  - Frontend Solo Run & Build (`task-3142`): **`9 passed (9), 24 passed (24) in 75.65s`**; **`vite build` succeeded cleanly in `5.70s`** (`454 modules`, lazy `InsightsPage` `8.03 kB` / `2.84 kB` gzip).
- **Browser Evidence (Reused from verified isolated CDP run `cdpPort: 59543`):** `v2a_01_insights_desktop.png`, `v2a_02_anomalies.png`, and `v2a_03_mobile_375.png` verified `/dashboard -> /insights` navigation, tab filters, anomaly tables, `West + Furniture` `707` filter sync, `0 px` overflow at `375x812`, `0` console errors, and `0` `/api/*` HTTP errors.
- **Scope, Cost & Dataset Integrity:**
  - `git diff backend/requirements.txt frontend/package.json` is empty (`₹0` new dependencies; zero paid AI APIs).
  - Router inspection confirmed strictly `analytics`, `auth`, `datasets`, `exports`, `system` endpoints — zero V2-B (`simulate`, `recommendations`, `true-profit`), V2-C, or V3 (`forecast`) routes/pages; zero Alembic migrations beyond `001` & `002`.
  - Original dataset [Sample - Superstore.csv](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/data/Sample%20-%20Superstore.csv) SHA-256 unchanged: `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`.

---

## 6. Defects & Remaining Limitations

| ID | Severity | Location | Finding & Impact |
|---|---|---|---|
| **V2A-DEF-01** | **S4 — Low** | `backend/app/extensions/insight_engine.py:390-396` | Summing pre-rounded `by_discount_tier["profit"]` entries yields `-$135,376.07` vs unrounded `Decimal` sum `-$135,376.06` (`-$0.01` rounding-of-sums variance, within `<= $0.01` rounding rule). |
| **V2A-DEF-02** | **S4 — Low** | `frontend/src/pages/DashboardPage.jsx:145-149`, `frontend/src/pages/InsightsPage.jsx:144-153` | Navigation buttons wrap `<Button>` inside `<Link>` (`<a><button></a>`), introducing nested interactive DOM controls (inherited pattern from Phase 8 `DashboardPage`/`InspectorPage`). |
| **V2A-DEF-03** | **S4 — Low** | `frontend/src/tests/profileAndAccessibility.test.jsx:128-134` | Fixed `{ timeout: 8000 }` on `findByRole` waiting for `DashboardPage` (`recharts`) cold lazy transform fails intermittently under concurrent heavy CPU load (`9485ms` in `task-3135`), though passes cleanly solo (`6266ms` in `task-3142`). |

*Carried-Forward Tracked `S4` Items (Unchanged Outside V2-A Scope):* `P8-DEF-01`–`P8-DEF-04` and `P8B-DEF-01`–`P8B-DEF-04`; live Linux free-tier container RSS remains unverified until Phase 11 deployment; V2 seasonal residual decomposition remains deferred to V3.

---

## 7. Final Quality Gate Decision

**Verdict:** **APPROVED** — V2-A (`NF-03`, `NF-06`, `FU-03`) meets all approved functional, statistical, financial reconciliation, security, performance (`< 500 ms`), memory (`< 512 MB`), zero-cost (`₹0`), and scope acceptance criteria cleanly with zero `S1`–`S3` defects.
