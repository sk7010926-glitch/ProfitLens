# ProfitLens — V2-A Diagnostic & Insight Engine Implementation Report

**Scope:** V2-A Only — `NF-03` (Profit Doctor), `NF-06` (Anomaly Detection), `FU-03` (Automated Business Insights V2 Tier)  
**Date:** 2026-12-11  
**Baseline Preceding V2-A:** Approved Phase 8B ([phase-08B-verification-report.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-08B-verification-report.md) — `APPROVED`)  
**Status:** Complete — Awaiting Independent Verification & Human Approval (`V2-B`, `V2-C`, and `V3` Not Started)

---

## 1. Executive Summary

V2-A implements Profit Doctor (`NF-03`), Statistical Anomaly Detection (`NF-06`), and Automated Business Insights (`FU-03` V2 scope) through a single shared deterministic **`DiagnosticInsightEngine`** (`backend/app/extensions/insight_engine.py`) exposed at `POST /api/datasets/{dataset_id}/insights` and rendered in a responsive, accessible lazy-loaded workspace route (`/insights`).

Rather than duplicating filter or KPI calculations, `DiagnosticInsightEngine` delegates directly to `apply_filters` and `compute_dashboard` over the pinned read-only `SessionStore` DataFrame, ensuring exact KPI, product-group, and filter parity across Dashboard, Inspector, Insights, and Exports. All outputs enforce strict observational (non-causal) phrasing, read-only anomaly flagging (no row deletion), zero customer PII exposure, and **`₹0` cost** using existing Pandas and NumPy libraries.

---

## 2. Implemented Requirements Summary

| Requirement | Delivered Capabilities |
|---|---|
| **`NF-03` (`FR-V2-01`, `TC-V2-01`)** — Profit Doctor | Generates structured `ObservationFinding` diagnostics (`kind="loss_diagnosis"`, severity `critical \| warning \| info`) with triggered thresholds, metric payloads, and limitations for: overall order-line loss exposure (`net_loss_making_orders`, `total_loss_amount`), negative cumulative margin sub-categories (e.g., `Tables`, `Bookcases`, `Supplies` on Superstore), observed `> 20%` vs `<= 20%` discount-tier loss-rate association, negative-margin states, and worst `(Product ID, Product Name)` product group (preserving composite collision awareness). |
| **`FU-03` (`FR-V2-02`, `TC-V2-01`)** — Automated Business Insights | Emits deterministic observational narrative insights (`kind="driver_insight"`) covering top Category & Segment sales share, gross loss Pareto concentration (`Top 3 Sub-Categories`), period-over-period monthly shift plus peak/trough months, and non-positive sales / undefined margin guard explanations (`Total Sales <= $0`). *(Seasonal STL residual decomposition remains deferred to V3 `FR-V3-04`.)* |
| **`NF-06` (`FR-V2-03`, `TC-V2-02`)** — Statistical Anomaly Detection | Executes 5 pure NumPy/Pandas statistical detectors read-only across the filtered slice (`Order-Line Profit Margin (%)`, `Order-Line Discount (%)`, `Shipping Lead Time (Days)`, `Monthly Sales Series ($)`, `Monthly Order-Line Profit Series ($)`), generating structured detector summaries + `ObservationFinding` callouts (`kind="anomaly"`) without altering or deleting rows. |

---

## 3. Statistical Methodology (`NF-06`)

All 5 statistical detectors share unified robust outlier logic inside `backend/app/extensions/insight_engine.py` (`_run_line_outlier_detector`, `_run_monthly_series_detector`):

1. **Minimum Sample Guard (`n >= 12`):** Any dimension or filtered slice with fewer than `12` finite observations returns `status="insufficient_sample"` (`method="none"`, `flagged_count=0`), preventing noisy small-sample alerts.
2. **Primary Detector (`MAD > 0`) — Modified Z-Score:**
   $$M_i = \frac{0.6745 \cdot (x_i - \tilde{x})}{\text{MAD}}, \quad \text{where } \text{MAD} = \text{median}(|x_i - \tilde{x}|)$$
   Observations satisfying $|M_i| > 3.5$ are flagged (`method="modified_z_score"`).
3. **Zero-MAD Fallback (`MAD == 0`) — Interquartile Range (`IQR`) Fences:**
   When more than 50% of values equal the median (`MAD <= 1e-12`), detection falls back automatically to Tukey fences:
   $$[\,Q_1 - 1.5 \cdot \text{IQR},\; Q_3 + 1.5 \cdot \text{IQR}\,]$$
   (`method="iqr_fallback"`), handling skewed/clustered distributions such as discrete discount slices cleanly without division by zero.
4. **Zero-Variance Guard (`MAD == 0` and `IQR == 0`):**
   If both `MAD` and `IQR` equal zero (`>= 75%` concentrated at one value), returns `method="iqr_zero_variance"` with `0` statistical outliers flagged so uniform distributions do not trigger false positives.
5. **PII-Free Flagged Examples:** Bounded top `10` examples per detector expose `order_id`, `order_date` (or `period`), `product_id`, `product_name`, `category`, `sub_category`, `observed_value`, `score`, and `direction`—never customer names, customer IDs, cities, or ZIP codes.

---

## 4. Created and Modified Files

### Backend Created / Modified
- **Created:** `backend/app/extensions/insight_engine.py` — Shared `DiagnosticInsightEngine` (`compute_diagnostic_insights`) unifying `NF-03`, `FU-03`, and `NF-06`.
- **Created:** `backend/tests/test_v2_a_insights_and_anomalies.py` — PostgreSQL tests for `TC-V2-01`, `TC-V2-02`, independent NumPy Modified-Z verification, `MAD == 0` IQR fallback, uniform `IQR == 0` guard, `< 12` sample skip, `0`-row filter safety, non-causality copy audit, PII absence, CSRF/IDOR/auth `401`/`403`, and RSS memory ceiling.
- **Modified:** `backend/app/api/schemas/analytics.py` — Added `InsightsRequest`, `ObservationFindingOut`, `AnomalyDetectorSummaryOut`, `DiagnosticDisclaimersOut`, and `InsightsResponse`.
- **Modified:** `backend/app/api/routers/analytics.py` — Added `POST /api/datasets/{dataset_id}/insights` protected by `require_owned_dataset`, `concurrency.acquire("analytics")`, and `session_store.pin_dataset`.

### Frontend Created / Modified
- **Created:** `frontend/src/pages/InsightsPage.jsx` — Lazy-loaded `/insights` page reusing `GlobalFilterBar`, `PrintReportHeader`, `Card`, `Badge`, `Alert`, `Button`, `LoadingSkeleton`, `AbortController` + monotonic `requestSeq` cancellation, dataset quick-activation buttons, tab filters (`All Findings`, `Profit Doctor`, `Business Insights`, `Anomalies`), statistical detector cards, and PII-safe flagged-outlier tables.
- **Created:** `frontend/src/tests/insightsAndDoctor.test.jsx` — Vitest integration tests covering empty dataset state, `503` retry, tab filtering, `GlobalFilterBar` sync, stale-response guard, `0`-row state, and observational non-causality banners.
- **Modified:** `frontend/src/api/analyticsApi.js` — Added `fetchInsights`.
- **Modified:** `frontend/src/App.jsx` & `frontend/src/components/layout/AppShell.jsx` — Registered lazy `/insights` route and header/mobile navigation item (`Insights`) with `No dataset` badge parity.
- **Modified:** `frontend/src/pages/DashboardPage.jsx` — Added secondary header navigation button (`Insights & Profit Doctor`).
- **Modified:** `frontend/vite.config.js` — Configured `maxWorkers: 2` and `testTimeout: 15000` in Vitest options to avoid 9-worker cold lazy-chunk starvation on Windows.

### Database Changes
- **None.** Zero Alembic migrations or new tables added (Saved History excluded per approved scope).

---

## 5. Test, Build & Memory Evidence

### 5.1 Targeted V2-A Backend Suite (`TC-V2-01`, `TC-V2-02`)
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v -s backend\tests\test_v2_a_insights_and_anomalies.py
```
Result: **2 passed, 0 failed in `19.14s`** (`[V2-A Superstore Insights CLOUD_512MB_DEMO] rss_mb=176.65`, well below `512 MB`).

### 5.2 Full Backend Regression Suite
Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -c backend\pyproject.toml -v backend\tests
```
Result: **47 passed, 0 failed in `227.25s (0:03:47)`** (with 1 inherited `StarletteDeprecationWarning` on `httpx` in `fastapi.testclient`). Verified all Phases 1–8B + V2-A tests pass against isolated PostgreSQL `profitlens_test`.

### 5.3 Full Frontend Vitest & Production Build
Command:
```powershell
npm --prefix frontend test; if ($LASTEXITCODE -eq 0) { npm --prefix frontend run build }
```
- **Vitest:** **9 test files passed (9), 24 tests passed (24) in `46.28s`** (`insightsAndDoctor.test.jsx` ran in `1541ms`).
- **Vite Build:** **`vite build` succeeded in `4.77s`** (`454 modules transformed`; lazy `InsightsPage` chunk: `8.03 kB` / `2.84 kB` gzip; initial bundle `index`: `224.81 kB` / `71.81 kB` gzip).

### 5.4 Live Isolated Chromium CDP E2E Verification (`cdpPort: 59543`)
- Executed against isolated `profitlens_test` FastAPI (`127.0.0.1:8000`) + Vite proxy (`127.0.0.1:5173`) inside headless Chromium (`%TEMP%\ProfitLens-Chrome-Test\cdp-v2a-e2e`; personal Chrome untouched).
- Loaded built-in `Sample - Superstore.csv` (`9,994` rows), navigated Dashboard -> `Insights & Profit Doctor`:
  - Verified `Observational Analytics & Read-Only Policy`, `All Findings (9)`, `Profit Doctor (5)`, `Business Insights (3)`, `Anomalies (1)`, `2 Critical`, `5 Warning`, `9,994 Filtered Lines`.
  - Switched tabs (`Profit Doctor`, `Anomalies`), verified `Statistical Anomaly Detection (Read-Only)` showing `Order-Line Profit Margin (%) — Modified Z-Score (MAD)` (`825 flagged (8.25%)`, `n = 9,994`, top outlier `-275%`, score `-11.98`).
  - Applied `West` + `Furniture` filter -> verified `707 Filtered Lines`, clicked `Reset Filters` -> restored `9,994 Filtered Lines`.
  - Checked responsive mobile layout (`375x812`): **`mobileOverflow: 0`**.
  - Checked runtime telemetry: **`0` console errors, `0` failed `/api/*` requests (`>= 400`)**.
- Saved artifacts: `v2a_01_insights_desktop.png`, `v2a_02_anomalies.png`, `v2a_03_mobile_375.png`.
- Stopped both local dev servers and confirmed zero active listeners on `8000` and `5173` via `Get-NetTCPConnection`.

---

## 6. Cost Assessment, Dataset Integrity & Tracked S4 Defects

- **Cost Assessment:** **`₹0`** — Zero new backend/frontend packages added; all analytics execute deterministically via existing Pandas & NumPy. No paid LLM/AI APIs or cloud resources were introduced.
- **Built-in Dataset Integrity (`backend\data\Sample - Superstore.csv`):** SHA-256 verified unchanged via `Get-FileHash`:  
  `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`
- **Tracked Open `S4` Defects (Deferred Outside V2-A Scope for Final Release Review):**
  - **Phase 8 (`4` S4 items):** `P8-DEF-01` (`$0.01` matrix sum rounding display difference), `P8-DEF-02` (Category profit legend swatch default color), `P8-DEF-03` (`DashboardPage` `aria-live` / empty chart card suppression & `InspectorPage` `300 ms` debounce), `P8-DEF-04` (secondary E2E assertions for date/discount/multi-select filters & `printToPDF`).
  - **Phase 8B (`4` S4 items):** `P8B-DEF-01` (ZIP central-directory header trust during pre-scan), `P8B-DEF-02` (redacting generic unmapped `Email`/`Phone` headers in `/inspect-columns` preview), `P8B-DEF-03` (`DatasetListItemOut` format pill hydration), `P8B-DEF-04` (Vite dev `/favicon.ico` `404` & Linux PaaS RSS verification deferred to Phase 11).

---

## 7. Remaining Limitations & Scope Boundaries

1. **V2-B, V2-C & V3 Deferred:** Discount What-If Simulator (`PF-01`), Reverse Profit Calculator (`NF-07`), Business Recommendations & Profit Recovery Engine (`PF-02`, `NF-05`), Conditional True Profit Calculator (`NF-04`), and Forecasting / Seasonal Residual Insights (`PF-03`, V3 `FU-03`) are **not** included in V2-A.
2. **Linux Container Verification:** `176.65 MB` peak RSS was verified locally on Windows under `CLOUD_512MB_DEMO`; real Linux PaaS RSS will be verified in Phase 11.
3. **Anomaly Table Top-10 Cap:** To preserve crisp payload sizes and memory bounds, each detector serializes up to `10` most extreme flagged order-line/month examples (`5` rendered inline per card in UI) alongside full counts/rates.
