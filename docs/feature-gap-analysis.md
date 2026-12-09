# ProfitLens — Feature Gap Analysis & Requirements Change Impact Assessment

**Date:** December 9, 2026  
**Baseline Audited:** Approved Development Phase 7 (`HEAD` `692f951`, verified by [phase-07-verification-report-r2.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-07-verification-report-r2.md))  
**Scope:** Strictly Read-Only Audit & Impact Assessment across **15** selected features (`NF-01`..`NF-07`, `NF-12`, `FU-01`..`FU-04`, `PF-01`..`PF-03`)  
**Compliance:** Zero edits to application source code, SRS, architecture docs, prior verification reports, DB schema, or [Sample - Superstore.csv](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/backend/data/Sample%20-%20Superstore.csv); zero dependencies installed; ₹0 free-hosting / zero paid-AI-API constraint maintained.

---

## 1. Executive Summary

An exhaustive source-level audit of ProfitLens's codebase (`backend/`, `frontend/`, PostgreSQL Alembic migrations, automated tests) against the 15 requested capabilities reveals strong foundational readiness alongside clear scope, architectural, and sequencing implications:

1. **Zero Hidden Implementations (Honest Baseline):** None of the 8 new features (`NF-01`–`NF-07`, `NF-12`), none of the 3 retained planned features (`PF-01`–`PF-03`), and none of the 4 feature updates (`FU-01`–`FU-04`) are fully implemented end-to-end yet—though 7 of the 15 items (`NF-03`, `NF-05`, `NF-06`, `NF-12`, `FU-01`, `FU-02`, `FU-04`) already have partial reusable primitives (`validation_service.py` quality counters, `cleaning_service.py` transformations/before-after metrics, `analytics_service.py` KPIs/dimensions/product groupings, and Phase 7 responsive shell CSS).
2. **Severe Functional Duplication Risk Without Consolidation:** Four pairs among the 15 selections overlap substantially (`NF-03` vs `FU-03`, `NF-05` vs `PF-02`, `NF-07` vs `PF-01`, and `FU-01`/`FU-02` vs existing Phase 5–6 validation/cleaning outputs). Implementing them independently would violate single-source-of-truth math rules and inflate bundle/memory footprint. Consolidating them into **five shared deterministic backend engines** cuts net implementation complexity substantially while preserving identical reconciliation across UI, charts, and exports.
3. **Financial Integrity Conditionality (`NF-04` True Profit Calculator):** `Sample - Superstore.csv` and the MVP 21-column schema **exclude** COGS breakdowns, fixed overhead, payment processing fees, marketing spend, and return ledgers (`Profit` is net of implicit order-line cost). Computing "True Profit" by fabricating missing costs or subtracting user-entered percentage COGS on Superstore would **fabricate values or double-deduct expenses**. Therefore, `NF-04` is strictly **Conditionally Feasible**: it must activate only when optional additional expense columns or incremental post-line overhead inputs are explicitly provided *and* verified not to overlap existing `Profit`.
4. **Cloud Memory & Dependency Impact (`NF-02` Excel & `PF-03` Forecasting):**
   - `NF-02` (Excel `.xlsx`) requires adding **`openpyxl`** and strict ZIP XML expansion / XXE guards so `5 MB` uploads cannot decompress into `> 80 MB` memory bombs on `CLOUD_512MB_DEMO`.
   - `PF-03` (Forecasting) adds **`statsmodels` + `scikit-learn` (+ `scipy`)**, adding `~80–150 MB` Python RSS on top of Phase 6's `159.19–195.61 MB` baseline—creating significant **`512 MB` OOM risk** unless isolated cleanly in V3 (`CLOUD_2GB_PROD` or pure NumPy/Pandas seasonal fallbacks).
5. **Recommended Roadmap Preservation:** **Do NOT reopen completed Phases 1–7.** Instead:
   - Execute **Phase 8** as scoped (`Analytics Dashboard`, `Loss Inspector`, `Filtered Exports`, integrating **`FU-04`** responsive optimization cleanly from day one and optionally **`NF-12`** Profitability Matrix + **`FU-01`/`FU-02`** Data Health Score & Lineage views).
   - Introduce controlled V1/V1.5 onboarding extension (**Phase 8B** or **Phase 7.5** post-Phase-8) for **`NF-01` (Smart Column Mapping)** + **`NF-02` (Excel Support)** so real-world messy spreadsheets can onboard safely without breaking V1 Superstore parity.
   - Consolidate **`PF-01`, `NF-07`, `PF-02`, `NF-05`, `NF-03`, `FU-03` (rule/trend tier), `NF-06` (outlier detection), and conditional `NF-04`** into structured **V2 Extensions (Phase 9 / Phase 9B)** backed by PostgreSQL history migrations (`Alembic 003+`).
   - Keep **`PF-03` (Experimental Forecasting) and `FU-03`/`NF-06` STL decomposition** in **V3 (Phase 10)** with `statsmodels`/`scikit-learn` behind strict chronological backtesting (`>= 18–24` monthly points), leaving **Cloud Deployment & `512 MB` CI/Staging Verification** in **Phase 11**.

---

## 2. Existing Implementation Inventory

Inspected directly across source directories on December 9, 2026:

### 2.1 Backend (`backend/`)
- **Dependencies (`backend/requirements.txt`, 17 lines):** `fastapi>=0.115.0`, `uvicorn[standard]`, `python-multipart`, `pandas>=2.2.3`, `numpy>=2.1.0`, `sqlalchemy>=2.0.36`, `alembic>=1.14.0`, `psycopg[binary,pool]>=3.2.0`, `argon2-cffi`, `email-validator`, `boto3`, `httpx`, `pytest`, `psutil`. *(No `openpyxl`, `xlrd`, `statsmodels`, `scikit-learn`, or `scipy` installed.)*
- **Database Schema (`backend/app/db/models.py`, lines 1–362; Alembic heads `001_initial_mvp` & `002_validation_error_reports`):**
  `users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `dataset_sessions` (stores `dataset_id`, `owner_user_id`, `source_type`, `display_name`, `encoding_used`, `row_count`, `compressed_size_bytes`, `blob_key`, `status`, timestamps), `pending_blob_deletions`, `rate_limit_buckets`, and `validation_error_reports`.
- **Core Config & Guards (`backend/app/core/config.py`, lines 21–86):** Resource profiles `LOCAL_DEV` / `CLOUD_2GB_PROD` (`25 MB` upload, `300 MB` DF cap, `512 MB` RAM cache / `2` datasets, `4` concurrent analytics) and `CLOUD_512MB_DEMO` (`5 MB` upload, `80 MB` DF cap, `80 MB` cache / `1` dataset, `1` concurrent ingestion, `1` concurrent `19 MiB` Argon2 hash).
- **Routers (`backend/app/api/routers/`):**
  - `system.py`: `GET /api/health` (returns `max_upload_size_mb`), `GET /api/ready`
  - `auth.py`: `/register`, `/verify-email`, `/resend-verification`, `/login`, `/forgot-password`, `/reset-password`, `/logout`, `/me`, `/profile`, `/change-password`, `/account`
  - `datasets.py`: `GET /api/datasets`, `POST /builtin`, `POST /upload`, `GET /error-reports`, `GET /error-reports/{id}`, `GET .../download`, `DELETE /error-reports/{id}`, `GET /{dataset_id}`, `DELETE /{dataset_id}`
  - `analytics.py`: `POST /api/datasets/{dataset_id}/dashboard`, `POST /api/datasets/{dataset_id}/inspector` (`loss_lines`, `net_loss_orders`, `product_groups`)
  - `exports.py`: `POST .../export/csv`, `POST .../export/json`, `GET .../export/cleaned-csv`
- **Core Services (`backend/app/services/`):**
  - `validation_service.py` (1,194 lines): Strict 21-column `REQUIRED_COLUMNS`, `.csv`-only `validate_file_gate()`, `detect_csv_encoding()` (`utf-8-sig`, `utf-8`, `cp1252`), `_parse_dates_multi_format()`, unlimited streaming `_ErrorCollector`, domain anomaly accumulators (`non_positive_sales_rows`, `non_positive_qty_rows`, `ship_before_order_rows`, duplicates, `Product ID ↔ Name` collisions).
  - `cleaning_service.py` (379 lines): Non-destructive chunked normalizer producing `cleaned.csv.gz` + `cleaning_summary` (`before_after` counts, `whitespace_cells_normalized`, `non_breaking_spaces_replaced`, `postal_codes_padded`, `is_exact_business_duplicate`, `is_split_order_line`, `has_product_id_collision`, `has_product_name_collision`, `shipping_lead_time_days`).
  - `analytics_service.py` (971 lines): `apply_filters()` (`FilterState`), vectorized `compute_kpis()`, `_build_dimension_breakdown()`, `_build_trends()`, `_build_discount_tiers()`, `_build_product_groups_df()`, `compute_dashboard()`, `compute_inspector()`, `DISCLAIMERS`.
  - `export_service.py` + `error_report_service.py`: Formula-injection `neutralize_csv_cell()`, streaming filtered/cleaned CSV & JSON summary.
  - `extensions/__init__.py` (1 line): Empty stub reserved for V2/V3.

### 2.2 Frontend (`frontend/`)
- **Dependencies (`frontend/package.json`, 26 lines):** `react ^18.3.1`, `react-dom ^18.3.1`, `react-router-dom ^7.18.7`, `recharts ^2.13.3` *(already installed, unused until Phase 8)*.
- **Implemented Routes & Views (`frontend/src/App.jsx`, `pages/`, `components/`):**
  - Auth routes (`/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`)
  - Protected workspace (`AppShell.jsx`, `DatasetPage.jsx`, `ProfilePage.jsx`)
  - Implemented Dataset Hub panels: `QuotaBanner`, `DatasetLoaderPanel`, `ValidationSummaryCard`, `ValidationErrorReportPanel`, `DataCleaningSummaryPanel`, `DatasetListPanel`
  - **Deferred Placeholders:** `Phase8PlaceholderPage.jsx` mounted on `/dashboard` and `/inspector`. Zero chart components, Global Filter Bar, Profit Doctor, Matrix, Simulator, or Forecasting views exist yet.

### 2.3 Verified Automated Test Baseline
- Backend: `40 passed` (`test_auth_and_security.py`, `test_cleaning_analytics_and_exports.py`, `test_datasets_and_validation.py`, `test_db_migrations.py`, `test_foundation.py`, `test_health_smoke.py`, `test_validation_error_reports.py`).
- Frontend: `16 passed` across 4 test files (`App.test.jsx`, `authFlows.test.jsx`, `datasetAndErrorReport.test.jsx`, `profileAndAccessibility.test.jsx`) + `vite build` + Chrome E2E verification (`phase-07-verification-report-r2.md`).

---

## 3. Feature Gap Analysis Matrix (15 Selected Features)

| ID | Feature Name (Priority) | Actual Status | Existing Supporting Evidence (Files, Lines, Functions, APIs, Tests) | Missing / Required Capabilities |
|---|---|---|---|---|
| **NF-01** | **Smart Column Mapping** *(High)* | **Not Implemented** | `validation_service.py:29-51` (`REQUIRED_COLUMNS`), strict header check; `DatasetLoaderPanel.jsx:103` (`21 Required Columns`). Verified by `test_datasets_and_validation.py`. | Header alias/fuzzy matching, dtype/value sampling preview endpoint, ambiguity detection, **mandatory user confirmation UI** before validation/cleaning, persisted mapping decision metadata. |
| **NF-02** | **Excel Support** *(High)* | **Not Implemented** | `validation_service.py:242` strictly rejects non-`.csv` (`MALFORMED_CSV`); `DatasetLoaderPanel.jsx:121` accepts only `.csv,text/csv`. *(Note: `excel_row_number` in `validation_service.py:185,316` is CSV error-reporting line metadata only.)* | `openpyxl` dependency, `.xlsx` ZIP/XML bomb & XXE pre-checks, multi-sheet picker UI, streaming `.xlsx`-to-CSV staging converter feeding existing validation/cleaning engine. |
| **NF-03** | **Profit Doctor** *(High)* | **Partially Implemented** / **Overlapping Functionality** | Underlying metrics exist in `analytics_service.py:130-210` (`compute_kpis`), `665-754` (`by_sub_category`, `by_discount_tier`, `by_region`, `by_state`), `924-964` (`_build_product_groups_df`). Zero automated triage/diagnosis code in `extensions/__init__.py`. | Deterministic diagnostic symptom classifier & severity triage (*Margin Bleed*, *Over-Discounting Tier*, *Unprofitable SKU Group*, *Shipping Cost/Region Drag*) shared with `FU-03`, plus dedicated UI diagnostic panel. |
| **NF-04** | **True Profit Calculator** *(Medium — Conditional)* | **Conditionally Feasible** *(Not Implemented)* | `requirements.md:269` (`LIM-01`), `data-quality.md:17`, and `analytics_service.py:13-18` (`DISCLAIMERS["profit_scope"]`) explicitly confirm GAAP COGS/overhead/tax columns are absent in Superstore. | Optional mapped cost columns (`NF-01`) OR explicit user-declared *incremental* expense inputs + mandatory base-profit semantics selector (preventing double-deduction) + adjusted-margin disclaimer. **Blocked when no extra expense data is supplied.** |
| **NF-05** | **Profit Recovery Engine** *(High)* | **Overlapping Functionality** *(Already Planned via `PF-02`)* | `analytics_service.py:168-171` computes `total_loss_amount`; `_build_discount_tiers` & `_build_product_groups_df` isolate loss sources; `architecture.md:356` defines `V2 Recommendations` seam. | Ranked recovery candidates quantifying loss exposure & hypothetical capped-discount deltas via shared `PF-01` math kernel, strictly labeled as non-guaranteed estimates with static-volume assumptions. |
| **NF-06** | **Anomaly Detection** *(High)* | **Partially Implemented** / **Already Planned (`FR-V3-04`)** | V1 business-rule anomalies (`non_positive_sales_rows`, `ship_before_order_rows`, duplicates, missing fields) implemented in `validation_service.py:132-135` & `cleaning_service.py:317-328`. Statistical time-series/KPI outliers (`FR-V3-04`) are **not implemented**. | Statistical outlier detectors (IQR & Median/MAD Modified Z-score on line `Discount`/`Profit`/`Shipping Lead Time` and monthly series spikes in V2; STL residuals in V3) surfaced read-only without deleting rows. |
| **NF-07** | **Reverse Profit Calculator** *(High)* | **Not Implemented** *(Overlaps `PF-01`)* | Zero solver endpoints or schemas exist (`analytics.py`, `extensions/__init__.py`). Underlying `FilterState` + `compute_kpis()` ready for reuse. | Closed-form target-margin / target-profit solver (computing maximum feasible average/cap discount `%` or required sales uplift `%` with `d < 1.0` & zero-guards) inside shared `simulation_service.py`. |
| **NF-12** | **Profitability Matrix** *(High)* | **Partially Implemented** *(Backend Data Ready; UI Not Built)* | `analytics_service.py:480-560, 665-754` computes sales, profit, margin, and line count per `(Product ID, Product Name)` and dimensions; `recharts ^2.13.3` installed in `frontend/package.json:16`. | Backend 2D quadrant classifier (Sales × Profit Margin `%` around median/target thresholds + 2D Category × Region matrix endpoint/fields) and Recharts Scatter/Heatmap Matrix + Inspector drill-down. |
| **FU-01** | **Data Health Score** *(Update)* | **Overlapping Functionality** *(Partially Implemented)* | `validation_service.py:104-146` & `cleaning_service.py:343-370` compute all exact defect/warning counters; `ValidationSummaryCard.jsx` renders individual tiles without a composite score. | Deterministic `0–100` rubric + weighted sub-scores (Completeness, Encoding/Formatting, Key Uniqueness/Collisions, Domain Validity) added cleanly to `ValidationSummary`/`DatasetDetailResponse` + radial/badge gauge UI. |
| **FU-02** | **Data Lineage** *(Update)* | **Partially Implemented** | `models.py:161-238` (`DatasetSession`), `models.py:277-360` (`ValidationErrorReport`), `cleaning_service.py:357-370` (`before_after`), and `analytics_service.py:739` (`filter_echo`) track fragments. | Unified immutable `lineage_manifest` in `metadata.json` / API response tracing raw SHA-256 checksum -> sheet selection (`NF-02`) -> column mapping (`NF-01`) -> cleaning transforms (`DC-01..07`) -> filter snapshot counts -> export checksum/filter audit. |
| **FU-03** | **Automated Business Insights** *(Update)* | **Already Planned (`FR-V3-04`)** *(Zero Code Today)* | `requirements.md:117, 302` scopes `FR-V3-04` as Low V3; `DashboardResponse` provides numeric series. Zero insight-generation code exists. | Deterministic template/narrative insight generator summarizing top drivers, concentration (`Pareto` revenue/loss share), discount cliffs, and seasonal/anomaly callouts sharing `NF-03`/`NF-06` output models. |
| **FU-04** | **Responsive UI Optimization** *(Update)* | **Partially Implemented** | `app.css:787-828` (`1024px` drawer collapse, `767px` single-col layout) verified on Phase 7 Auth/Dataset/Profile in `task-1841` (`tablet_768: True`, `mobile_375: True`). Phase 8 `/dashboard` & `/inspector` remain `Phase8PlaceholderPage.jsx`. | Responsive Global Filter Bar accordion/drawer, mobile/tablet Recharts responsive sizing, wide-table horizontal scroll wrappers + sticky key columns, and responsive containers for new V2/V3 feature modules. |
| **PF-01** | **Discount What-if Simulator** *(Retained V2)* | **Already Planned (`FR-V2-04`)** *(Not Implemented)* | Documented in `requirements.md:108, 256`, `architecture.md:357`, `api-database-design.md:58`; zero code in `extensions/` or `frontend/`. | `simulation_service.py` applying hypothetical discount caps/tier rules on immutable `SessionStore` DF copy (`AC-09` `0%` delta check + fixed-demand assumption banner) + `/simulate/discount` UI. |
| **PF-02** | **Business Recommendations** *(Retained V2)* | **Already Planned (`FR-V2-03`)** *(Not Implemented)* | Documented in `requirements.md:107`, `architecture.md:356`, `api-database-design.md:58`; zero code in `extensions/` or `frontend/`. | Deterministic threshold-triggered, non-causal review recommendations ranked by loss impact and linked to exact `(Product ID, Product Name)` / `Sub-Category` slices (`NF-05` integrated). |
| **PF-03** | **Forecasting** *(Retained V3)* | **Already Planned (`FR-V3-01..03`)** *(Not Implemented)* | Documented in `requirements.md:114-116, 257`, `tech-stack.md:120-128`, `architecture.md:358`; zero `statsmodels`/`scikit-learn` deps installed or routes wired. | Chronological train/holdout splitter, Seasonal Naive & Moving Average baselines, `statsmodels` ETS/SARIMAX runner, `MAE`/`RMSE`/`sMAPE` evaluator, `experimental: true` badges & Recharts fan chart UI. |

---

## 4. Duplicate Functionality Analysis & Consolidation Architecture

Implementing all 15 items independently would produce fragmented numbers and triple maintenance effort. Five structural overlap clusters were identified:

### 4.1 `NF-03` (Profit Doctor) vs `FU-03` (Automated Business Insights)
- **Overlap:** Both consume the exact same `compute_dashboard()` and `_build_product_groups_df()` output under active `FilterState` to explain *why* margin/profit looks the way it does (e.g., negative-margin sub-categories, regional drag, discount inflection, Pareto concentration).
- **Risk if Duplicated:** Contradictory thresholds or wording between a "Profit Doctor" tab and an "Insights" card on `/dashboard`.
- **Recommendation — Shared `DiagnosticInsightEngine` (`app/extensions/insight_engine.py`):** Produces a single typed list of `ObservationFinding` objects with `kind` (`"loss_diagnosis"` | `"driver_insight"` | `"anomaly"`), `severity` (`"critical"` | `"warning"` | `"info"`), `evidence_metrics` (exact numbers from `compute_dashboard`), and mandatory observational wording (`LIM-02`). `NF-03` filters/renders `kind == "loss_diagnosis"` triage cards; `FU-03` renders top executive takeaways across growth/mix/anomalies.

### 4.2 `NF-05` (Profit Recovery Engine) vs `PF-02` (Business Recommendations)
- **Overlap:** Both rank unprofitable sub-categories, losing SKUs `(Product ID, Product Name)`, and steep discount tiers (`>= 30%`) into prioritized corrective review actions. The only distinction is `NF-05` attaches **conditional hypothetical recovery estimates** (e.g., capping high discounts).
- **Financial Accuracy Risk:** Presenting recovery estimates separately from `PF-02` invites phrasing like *"Recover \$42,000 guaranteed"* (violating Section 7 rule *"Do not guarantee estimated profit recovery"*).
- **Recommendation — Unified `Recommendation & Opportunity Service`:** Merge `NF-05` into `PF-02` (`recommendations_service.py`) calling `PF-01`'s `simulation_service.py` to compute bounded `hypothetical_profit_delta` for each recommended lever alongside static-demand caveats. Expose both via `POST /api/datasets/{id}/recommendations`.

### 4.3 `NF-07` (Reverse Profit Calculator) vs `PF-01` (Discount What-If Simulator)
- **Overlap:** Forward What-If asks: *"If max discount is capped at $d_{\max}$, what is projected profit & margin?"* Reverse Profit Calculator asks: *"To achieve target margin $m^*$ (or target profit $\Pi^*$), what max discount cap / average discount reduction / price lift is required?"* Both rely on the exact same algebraic relationship between net `Sales`, `Discount`, implied list price $L_i = \text{Sales}_i / (1 - \text{Discount}_i)$, and `Implied Line Residual`.
- **Risk if Duplicated:** Divergent discount-reconstruction assumptions cause Forward(`d*`) $\neq$ `Target Margin`!
- **Recommendation — Shared `SimulationEngine` (`app/extensions/simulation_service.py`):** Implement one forward projection function `simulate_discount_scenario(df_slice, params)` and run monotonic bisection / closed-form analytical solve over that exact same function for `NF-07` (`solve_target_profit`), guaranteeing Forward(`Reverse(target)`) $\equiv$ `target` within `$0.01` rounding!

### 4.4 `FU-01` (Data Health Score) vs Existing Validation (`validation_service.py` & `cleaning_service.py`)
- **Overlap:** Every metric needed for a health score (critical failures, encoding fallback `cp1252`, missing descriptive cells, `Ship Date` gaps, `Row ID` warnings, duplicate rate, `Product ID`/`Name` collisions, `Ship Date < Order Date`, `Sales <= 0`) is already computed in `ValidationOutcome` and `CleaningOutcome`.
- **Recommendation:** Do **not** scan the CSV again! Compute `data_health_score` as a pure function `compute_data_health_score(validation_summary, cleaning_summary, row_count)` right inside `cleaning_service.py` (using exact already-collected counters) and attach it to `DatasetDetailResponse` + `ValidationSummaryCard.jsx`.

### 4.5 `FU-02` (Data Lineage) vs Existing Validation/Cleaning Reports & `metadata.json`
- **Overlap:** `dataset_sessions`, `validation_error_reports`, `cleaning_summary["before_after"]`, and `DashboardResponse.filter_echo` already record source type, encoding, row counts before/after, and export filter echo.
- **Recommendation:** Extend the existing per-dataset JSON sidecar (`metadata.json` already persisted in `DatasetBlobStore`) with a structured `lineage` array recording stage timestamps, SHA-256 input fingerprint, `NF-02` sheet name, `NF-01` confirmed column map, `DC-01`–`DC-07` row/cell deltas (no PII), and `active_filters` hash during export. Reuse existing `/api/datasets/{id}` detail payload rather than adding redundant DB audit tables in V1.

---

## 5. Data and Technical Feasibility Assessment (Per-Feature Deep Dive)

| ID | Required Inputs & Algorithms / Math | Reusable Existing Modules | BE / FE / API / DB Changes & Extra Deps | Complexity & Blockers |
|---|---|---|---|---|
| **NF-01** *(Smart Column Mapping)* | **Input:** Header row + <=50 sample rows.<br>**Algo:** Deterministic token/synonym dictionary + dtype probe (`date` parse rate, numeric parse rate, cardinality ratio) scoring `[0..1]`; ambiguity threshold if top-2 scores within `0.15` or `< 0.7`. **Mandatory UI confirmation modal** before ingestion. | `validation_service.py` (`REQUIRED_COLUMNS`, `detect_csv_encoding`, `_parse_dates_multi_format`), `DatasetLoaderPanel.jsx`. | **BE:** `POST /api/datasets/inspect-columns` + optional `column_mapping` JSON field on `POST /upload`.<br>**FE:** `ColumnMappingModal.jsx`.<br>**DB:** None (store confirmed map in `metadata.json`).<br>**Deps:** **None** (stdlib `difflib` + regex). | **Medium** — Must forbid silent auto-mapping when ambiguous; no PII in logs (`SEC-04`). |
| **NF-02** *(Excel Support)* | **Input:** `.xlsx`/`.xlsm` file (`<= MAX_UPLOAD_SIZE_MB`).<br>**Algo:** Reject legacy binary `.xls`; inspect ZIP directory uncompressed XML size (`zipfile`), block macros/external links/DTDs, list sheet names (`read_only=True, data_only=True`), stream selected sheet rows to normalized UTF-8 temp CSV via `csv.writer`, then run existing `validate_and_stage_csv()`. | `datasets.py` chunked upload gate, `validation_service.py`, `cleaning_service.py`, `NF-01` preview endpoint. | **BE:** Allow `.xlsx` in `validate_file_gate`, add `excel_ingestor.py`, return sheet list in `/inspect-columns`, pass `sheet_name` + `column_mapping` to `/upload`.<br>**DB:** Extend `dataset_sessions` CHECK constraint if storing `source_format` (or keep `'upload'`).<br>**Deps:** **`openpyxl`** (`requirements.txt`). | **High** — Security critical (ZIP/XML bombs & `#VALUE!`/`#REF!` formula error cells); RAM sensitive on `512 MB`. |
| **NF-03** *(Profit Doctor)* | **Input:** Filtered slice $F$ (`DashboardResponse` + `by_product`).<br>**Algo:** Rule-based deterministic triage over margin `< 0`, high-loss sub-categories, break-even concentration, extreme discount tiers (`> 20%`), shipping lead-time outliers; shares core engine with `FU-03`. | `analytics_service.py` (`compute_dashboard`, `_build_product_groups_df`, `DISCLAIMERS`), `FilterContext`. | **BE:** `extensions/insight_engine.py`, `POST /api/datasets/{id}/insights`.<br>**FE:** `ProfitDoctorPanel.jsx` on `/dashboard` or tab.<br>**DB / Deps:** **None**. | **Medium** — Must avoid causal phrasing (`LIM-02`) and use exact FilterState parity (`AC-06`). |
| **NF-04** *(True Profit Calculator)* | **Input:** Either (a) mapped `Product Cost`/`Shipping Cost`/`Return Cost` columns via `NF-01` **plus explicit user flag** stating whether `Profit` already reflects them, OR (b) incremental user overhead config (`fixed_overhead_usd`, `payment_fee_pct`, `ad_spend_usd`).<br>**Math:** $\Pi_{\text{adj}} = \sum \text{Profit}_i - (\text{Fixed Overhead} + \text{PaymentFee\%} \cdot \sum_{S>0} S_i + \text{AdSpend})$ only when `cost_already_deducted == False`. Guard zero-denominators (`Margin = N/A` if $\text{Sales} \le 0$). | `compute_kpis()`, `FilterState`, `DISCLAIMERS`. | **BE:** Strict Pydantic `TrueProfitRequest` (`confirmation_no_double_count: Literal[True]`), endpoint/calculator in `extensions/true_profit_service.py`.<br>**FE:** Opt-in `TrueProfitCalculatorCard.jsx` (disabled/blocked banner on Superstore unless incremental expenses entered + confirmation checkbox checked).<br>**DB / Deps:** **None** (optional V2 saved config). | **Medium–High (Domain Risk)** — High risk of double-counting COGS if user enters cost `%` on Superstore; requires explicit confirmation gate & clear warning label. |
| **NF-05** *(Profit Recovery Engine)* | **Input:** Filtered slice $F$ + loss lines/groups + discount cap parameters.<br>**Algo:** Identifies top loss drivers ($|\text{Profit}_{<0}|$ by SKU/Sub-Category/Discount Tier), runs `PF-01` simulation at safe candidate caps (e.g., `20%`), ranks by simulated `projected_profit_delta` with static-volume warning. | Consolidated directly with `PF-02` & `PF-01` kernel (`analytics_service.py` + `simulation_service.py`). | **BE:** `POST /api/datasets/{id}/recommendations` (`extensions/recommendations_service.py`).<br>**FE:** `RecommendationsRecoveryPanel.jsx`.<br>**DB / Deps:** **None** (optional V2 `analysis_runs`). | **Medium** — Never claim guaranteed recovery; always display hypothetical assumptions (`LIM-04`). |
| **NF-06** *(Anomaly Detection)* | **Input:** Filtered `Sales`, `Profit`, `Discount`, `shipping_lead_time_days`, monthly aggregates.<br>**Algo:** Modified Z-score $M_i = 0.6745(x_i - \tilde{x}) / \text{MAD}$ (`MAD > 0`, else `IQR` fence `[Q1 - 1.5·IQR, Q3 + 1.5·IQR]`) per category/series (`|M_i| > 3.5` flagged); V3 adds STL seasonal residual spikes. Guard zero-MAD and tiny samples (`n < 12`). | `validation_service.py` V1 rule anomalies; `analytics_service.py` monthly/category series. | **BE:** `extensions/anomaly_service.py` + `POST /api/datasets/{id}/anomalies` (or inside `/insights`).<br>**FE:** `AnomalyAlertsPanel.jsx`.<br>**DB / Deps:** None for V2 NumPy/MAD/IQR; `statsmodels` only for V3 seasonal residuals. | **Medium** — Must handle `MAD == 0` cleanly (common when `Discount` median = 0/0.2) by falling back to `IQR` / percentile fences. |
| **NF-07** *(Reverse Profit Calculator)* | **Input:** Active filter slice $F$, target metric (`target_margin_pct` or `target_profit_usd`), lever (`discount_cap` or `sales_price_uplift_pct`).<br>**Math:** Over lines with $0 \le D_i < 1$, $L_i = S_i / (1 - D_i)$ and $C_i = S_i - \Pi_i$ (residual held fixed under static-unit assumption): capping $\hat{D}_i(d_{\max}) = \min(D_i, d_{\max})$ yields $\hat{S}(d_{\max}) = \sum L_i(1 - \hat{D}_i)$, $\hat{\Pi}(d_{\max}) = \sum (\hat{S}_i - C_i)$, piecewise linear & monotonic in $d_{\max} \in [0, 1]$ -> exact binary search / closed-form solution in `< 5 ms`! Reports `"Infeasible under discount lever alone"` if $d_{\max} = 0$ still misses target. | Shares exact kernel with `PF-01` (`simulation_service.py`), `SessionStore.pin_dataset()`, `apply_filters()`. | **BE:** `POST /api/datasets/{id}/simulate/reverse` (inside `simulation_service.py`).<br>**FE:** Target tab inside V2 Simulator page.<br>**DB / Deps:** **None**. | **Medium** — Must guard `Discount == 1.0` (division by zero reconstructing list price $L_i$) and explicitly output infeasible bounds cleanly (`ERR-03` style). |
| **NF-12** *(Profitability Matrix)* | **Input:** `(Product ID, Product Name)` & Sub-Category aggregates.<br>**Algo:** Median/user-threshold classification into 4 quadrants: *High Sales / Positive Margin (Stars)*, *High Sales / Negative-Low Margin (Bleeders)*, *Low Sales / High Margin (Niche)*, *Low Sales / Negative Margin (Drag)*, plus 2D `Category × Region` / `Segment × Region` profit matrix. | `_build_product_groups_df()`, `_build_dimension_breakdown()`, `recharts` (`<ScatterChart>`). | **BE:** `POST /api/datasets/{id}/matrix` (or `matrix` field cleanly added alongside Inspector).<br>**FE:** `ProfitabilityMatrixChart.jsx` (`ScatterChart` + 2D grid table).<br>**DB / Deps:** **None**. | **Low–Medium** — High visual ROI; keep `ScatterChart` points bounded (`<= 250` top/bottom groups or aggregated bubbles) so SVG remains crisp and fast. |
| **FU-01** *(Data Health Score)* | **Input:** `validation_summary` + `cleaning_summary` + `row_count`.<br>**Formula (Transparent, Weighted 0–100):** 4 equal/weighted pillars: Completeness (`25%`), Encoding/Text Hygiene (`25%`), Key/Identity Integrity (`25%`: duplicate + `Product ID ↔ Name` collision + ZIP ambiguity rates), Domain Validity (`25%`: non-positive & `Ship < Order` rates). Deduct bounded penalties per pillar `max(0, 100 - penalty)`, weighted sum rounded `1` decimal. | `validation_service.py`, `cleaning_service.py`, `ValidationSummaryCard.jsx`. | **BE:** Pure score dict in `cleaning_service.py` returned via `DatasetDetailResponse.data_health`.<br>**FE:** `DataHealthScoreCard.jsx` inside `ValidationSummaryCard` with transparent sub-score tooltip.<br>**DB / Deps:** **None**. | **Low** — Zero runtime overhead; clarifies exact rubric so score is auditable, never a black box. |
| **FU-02** *(Data Lineage)* | **Input:** Source file SHA-256, upload timestamp, sheet (`NF-02`), mapping (`NF-01`), `cleaning_summary`, `filter_echo`, export timestamp.<br>**Algo:** Append structured stage entries (with PII counts only, zero PII values) into `metadata.json` (`DatasetBlobStore`). | `dataset_service.py`, `cleaning_service.py`, `export_service.py`, `DataCleaningSummaryPanel.jsx`. | **BE:** `lineage` list in `DatasetDetailResponse` + `export/json` bundle.<br>**FE:** Timeline stepper inside `/dataset` & print metadata header.<br>**DB / Deps:** **None** (`metadata.json` sidecar; optionally saved in V2 `analysis_runs`). | **Low** — Reuses existing `metadata.json`; zero PII (`SEC-04`). |
| **FU-03** *(Automated Business Insights)* | **Input:** `DashboardResponse` + `NF-06` anomalies.<br>**Algo:** Deterministic template & variance engine (top/bottom contributors, share of total profit/loss, MoM/YoY inflection points, high-discount tier cliff); V3 adds seasonal decomposition insight. | Shared `insight_engine.py` (`NF-03`/`NF-06`), `compute_dashboard()`. | **BE:** Unified `POST /api/datasets/{id}/insights`.<br>**FE:** `InsightsStrip.jsx` on `/dashboard`.<br>**DB / Deps:** None for V2 deterministic tier; `statsmodels` for V3 seasonal decomposition. | **Medium** — Must enforce descriptive/associational language only (`LIM-02`). |
| **FU-04** *(Responsive UI Optimization)* | **Input:** All analytical viewports (`1280px+`, `768px–1279px`, `320px–767px`).<br>**Specs:** Mobile sticky collapsible filter drawer (`Filters (N)`), `<ResponsiveContainer>` chart aspect-ratio height locks, horizontal `overflow-x: auto` table containers with minimum touch targets (`>= 44px` mobile), `@media print` preservation. | `tokens.css`, `app.css`, `print.css`, `AppShell.jsx`. | **BE / API / DB / Deps:** **None**. **FE:** CSS utilities & responsive wrappers applied across Phase 8 (`/dashboard`, `/inspector`) and Phase 9/10 workspaces + Chrome CDP viewport sweeps (`375px`, `768px`, `1280px`). | **Medium** — Best executed directly inside Phase 8 build rather than retrofitted afterward. |
| **PF-01** *(Discount What-If Simulator)* | **Input:** Active slice $F$, discount cap $d_{\max} \in [0, 1]$ or category-specific overrides.<br>**Math:** $\hat{D}_i = \min(D_i, d_{\max})$, list price $L_i = S_i / (1 - D_i)$ (if $D_i < 1$, else unchanged), residual $C_i = S_i - \Pi_i$, $\hat{S}_i = L_i(1 - \hat{D}_i)$, $\hat{\Pi}_i = \hat{S}_i - C_i$; returns baseline vs projected KPIs + deltas + mandatory assumptions (`LIM-04`). Zero-change ($d_{\max} \ge \max D_i$) reconciles identically to `0.00` delta (`AC-09`). | `SessionStore.pin_dataset()`, `apply_filters()`, `compute_kpis()`. | **BE:** `extensions/simulation_service.py`, `POST /api/datasets/{id}/simulate/discount`.<br>**FE:** `/simulate` workspace (`SimulatorPage.jsx`).<br>**DB:** Optional V2 `analysis_runs` history save (`Alembic 003`).<br>**Deps:** **None**. | **Medium** — Directly unifies with `NF-07` reverse solver & `NF-05` recovery estimates. |
| **PF-02** *(Business Recommendations)* | **Input:** Filtered KPIs, Sub-Categories, Products, Discount Tiers, optional `PF-01` delta.<br>**Algo:** Dynamic thresholds (e.g., `sub_category.profit < 0` with `sales > median`, product group cumulative loss share top-10, discount tier margin turn negative) generating cited review items (*non-causal review candidate*). | Shares `recommendations_service.py` with `NF-05` and `insight_engine.py` with `NF-03`/`FU-03`. | **BE:** `POST /api/datasets/{id}/recommendations`.<br>**FE:** `RecommendationsPanel.jsx`.<br>**DB:** Optional V2 saved recommendation snapshot.<br>**Deps:** **None**. | **Medium** — Must cite observed metrics cleanly (`LIM-02`). |
| **PF-03** *(Forecasting)* | **Input:** Monthly aggregated `Sales` and `Profit` series (`>= 18–24` contiguous months; reject/warn sparse custom uploads with `< 12` months instead of forcing invalid `period=12` ETS!).<br>**Algo:** Chronological holdout split (`final 6`–`12` months held out, zero shuffling), Seasonal Naive ($y_{t-12}$) & Trailing Moving Average baselines, `statsmodels` Holt-Winters / ETS (`ExponentialSmoothing`) or SARIMAX, reporting `MAE`, `RMSE`, `sMAPE` (zero-guarded), confidence intervals, and whether model beats baselines (`FR-V3-01`–`03`). | `analytics_service.py` (`_build_trends` monthly series), `recharts` (`<ComposedChart>` with shaded CI band). | **BE:** `extensions/forecast_service.py`, `POST /api/datasets/{id}/forecast`.<br>**FE:** `/forecast` view badged **`Experimental`**, chronological split table + baseline comparison.<br>**DB:** Optional saved run metadata.<br>**Deps:** **`statsmodels`**, **`scikit-learn`** (`scipy` pulled transitively). | **High** — `~80–150 MB` RSS library tax risks `512 MB` free-tier OOM; strict minimum-history validation required. |

---

## 6. Architecture and API Impact

### 6.1 Architectural Impact
- **Preserved Core Boundaries (`docs/project-rules.md` & `docs/architecture.md`):** All business logic remains strictly inside `backend/` (under existing `services/` and planned `extensions/`); `frontend/` computes zero independent financial KPIs; `api/datasets/*` preserves `require_owned_dataset` (`401`/`403`/`404`) and unified `FilterState` (`AC-06`).
- **Two-Step Ingestion Pipeline Evolution (When `NF-01`/`NF-02` Enter Scope):**
  Currently: `File -> Stream Validate -> Clean -> Stage`.
  With `NF-01`/`NF-02`: `File -> Lightweight Header/Sheet Probe (/inspect-columns) -> User Mapping & Sheet Confirmation -> Optional Streaming XLSX->CSV Conversion -> Single Canonical Validate & Clean Engine -> Stage`. Crucially, once confirmed/converted, Excel and custom-mapped CSVs converge into the **exact same `validation_service.py` and `cleaning_service.py`**, preserving 21 canonical columns and downstream KPI compatibility (`analytics_service.py` requires **zero schema changes** except optional `NF-04` incremental cost adjustments).

### 6.2 API Contract Changes (Additive Only — Zero Breaking Changes to Approved Phase 7 APIs)
- **Existing V1 Contracts Preserved:** `/api/health`, `/api/ready`, `/api/auth/*`, `/api/datasets`, `/api/datasets/builtin`, `/api/datasets/{id}`, `/api/datasets/error-reports/*`, `/api/datasets/{id}/dashboard`, `/api/datasets/{id}/inspector`, and `/api/datasets/{id}/export/*` retain existing schemas. Additive fields only (`data_health`, `lineage` inside `DatasetDetailResponse`; optional `matrix` payload).
- **Proposed Additive Endpoints:**
  - *Extension Onboarding (Phase 8B / Post-Phase-8):*
    - `POST /api/datasets/inspect-columns` (`verified_user` + CSRF): Probes `.csv` or `.xlsx` headers, sheets (`NF-02`), candidate mapping suggestions + confidence + ambiguities (`NF-01`) without committing dataset quota.
    - Extended `POST /api/datasets/upload` multipart form parts: optional `sheet_name` + JSON `column_mapping` + optional `true_profit_mode` fields.
  - *Phase 8 / Matrix Enhancement:*
    - `POST /api/datasets/{id}/matrix`: Returns Sales × Margin quadrant product classification & 2D Dimension Matrix under `FilterState`.
  - *V2 Analytical Extensions (Consolidating `PF-01`, `NF-07`, `PF-02`, `NF-05`, `NF-03`, `FU-03`, `NF-06`, `NF-04`, Saved History):*
    - `POST /api/datasets/{id}/simulate/discount` (`PF-01` forward)
    - `POST /api/datasets/{id}/simulate/reverse` (`NF-07` inverse target solver)
    - `POST /api/datasets/{id}/true-profit` (`NF-04` conditional incremental expense calculator)
    - `POST /api/datasets/{id}/insights` (unified `NF-03` Profit Doctor + `FU-03` Insights + `NF-06` Anomalies)
    - `POST /api/datasets/{id}/recommendations` (unified `PF-02` + `NF-05`)
    - `GET/POST/DELETE /api/history` (`FR-V2-01`–`02` per-user saved runs)
  - *V3 Forecasting:*
    - `POST /api/datasets/{id}/forecast` (`PF-03` + V3 seasonal anomalies)

---

## 7. Database Impact Assessment

1. **Completed Phase 1–7 Schema Preserved Unchanged (`Alembic 001` & `002`):** No changes to existing auth, session, outbox, quota, or error-report tables are required before Phase 8 finishes.
2. **Additive Extensions Needed Across Proposed Later Phases:**
   - **V1 Data Health Score & Data Lineage (`FU-01`, `FU-02`) + Smart Mapping (`NF-01`) + Excel (`NF-02`):** Zero PostgreSQL DDL migration strictly required if persisted inside the existing `metadata.json` blob sidecar (already stored alongside `cleaned.csv.gz` in `DatasetBlobStore`!). *Optional minor constraint update* if surfacing `source_format IN ('csv', 'xlsx')` directly on `dataset_sessions` via a small `Alembic 003` migration (`source_type` remains `'builtin' | 'upload'`).
   - **V2 Persistent History (`FR-V2-01`–`02`, supporting saved `PF-01`/`NF-04`/`NF-07`/`PF-02` runs):** Planned **`Alembic 003/004`** tables (`analysis_runs` storing saved `FilterState`, `duplicate_mode`, `mapping_spec`, `true_profit_config`, `summary_snapshot` JSONB, `owner_user_id` FK `ON DELETE CASCADE`), honoring existing `users` cascade deletion & quota discipline.

---

## 8. Security, Privacy, and Performance Impact

### 8.1 Security & Privacy Controls
- **Excel (`NF-02`) Threat Surface:** `.xlsx` is a compressed ZIP containing XML worksheets (`xl/worksheets/*.xml`). Must defend against:
  1. **ZIP/XML Bombs:** Pre-inspect `zipfile.ZipFile.infolist()` uncompressed size sum *before* parsing (`<= 50 MB` uncompressed XML on `CLOUD_512MB_DEMO`, `<= 150 MB` on `CLOUD_2GB_PROD`, max entry count/ratio bounds) and enforce `MAX_ROWS = 150_000`.
  2. **XXE / External Links / Macros:** Use `openpyxl.load_workbook(..., read_only=True, data_only=True)` (`keep_vba=False`), reject `.xls`/`.xlsb`/macro-enabled streams if restricted, and never fetch external workbook URIs.
  3. **Formula Error Cells & Injection:** Detect cached formula errors (`#REF!`, `#DIV/0!`, `#VALUE!`) via `validation_service`; maintain `neutralize_csv_cell()` (`SEC-03`) on all exports.
- **Mapping Preview (`NF-01`) & Logs (`SEC-04`):** Preview (`POST /inspect-columns`) must redact PII-sensitive preview cells or inspect types server-side without writing customer names, cities, ZIPs, or column sample values to `backend/logs/`. Apply `require_verified_user` (`403`) + rate limit (`429`) to `/inspect-columns`.

### 8.2 Performance, CPU & Free-Hosting (`512 MB` RAM) Compatibility
- **Phase 6 Benchmark Baseline (`task-1830`):** Built-in ingest Peak RSS = **`159.19 MB`** (and `195.61 MB` measured in `CLOUD-MEM-TEST-01` E2E stress in `architecture.md:278`); Cold `POST /dashboard` `max = 273.1 ms` (`<= 500 ms`).
- **Low-Memory Safe Additions (`NF-01`, `NF-03`, `NF-04`, `NF-05`, `NF-06` V2, `NF-07`, `NF-12`, `FU-01`–`04`, `PF-01`, `PF-02`):** Pure NumPy/Pandas vectorized passes over pinned `SessionStore` DataFrames keep extra RSS negligible (`< 5–15 MB` transient) and finish well under `500 ms`.
- **High-Memory Risk — Excel (`NF-02`):** Streaming `openpyxl` (`read_only=True`) keeps RAM bounded (`~30–60 MB`), *only* if `zipfile` bomb limits and early row-width/row-count aborts run before loading into Pandas.
- **High-Memory Risk — V3 Forecasting (`PF-03`):** Importing **`statsmodels` + `scipy` + `scikit-learn`** adds **`~80–150 MB` permanent resident RSS** once imported (`195 MB` + `~120 MB` = `~315–350 MB`, leaving thin headroom before Render Free's hard `512 MB` OOM kill during concurrent requests!).
  - **Mandatory Mitigation:** Keep `PF-03` strictly in V3; lazy-import `statsmodels`/`sklearn` inside the forecasting worker; gate with `ConcurrencyGuards` (`MAX_CONCURRENT_FORECASTS = 1`); enforce `CLOUD_MEM-TEST-02` RSS verification before allowing V3 on `512 MB` free tier (or offer lightweight pure-NumPy Holt-Winters fallback on `CLOUD_512MB_DEMO` vs full SARIMAX on `CLOUD_2GB_PROD`).

---

## 9. Dependency & Cost Assessment (`₹0` / Zero-Paid-API Target)

| Layer / Phase | Proposed Package | Estimated Cost / License | Purpose | Free-Tier Risk |
|---|---|---|---|---|
| **Core MVP + Phase 8 (`FU-01..04`, `NF-12`)** | **Zero new packages** *(Recharts `^2.13.3` already installed)* | ₹0 | Matrix charts, Data Health Score, Lineage, Responsive CSS | Low (`0` extra RSS) |
| **Smart Ingestion (`NF-01`, `NF-02`)** | Backend: **`openpyxl`** (`>= 3.1.5`, MIT) | ₹0 | Read-only `.xlsx` worksheet parsing *(no paid OCR/LLM parser)* | Medium (`ZIP` XML bomb defense required) |
| **V2 Extensions (`PF-01`, `NF-07`, `PF-02`, `NF-05`, `NF-03`, `NF-04`, `NF-06`, `FU-03`)** | **Zero new packages** *(Pure NumPy + Pandas)* | ₹0 | Deterministic simulator, inverse solver, MAD/IQR outliers, rule insights/recs | Low (`< 15 MB` transient RSS) |
| **V3 Intelligence (`PF-03`, V3 `FU-03`)** | Backend: **`statsmodels`**, **`scikit-learn`** (`scipy` transitive; BSD licenses) | ₹0 | ETS/Holt-Winters, SARIMAX, STL decomposition, evaluation metrics | **High on `512 MB` tier** (`~80–150 MB` extra RSS; verified by `CLOUD-MEM-TEST-02`) |
| **AI / LLM APIs** | **None (`0`)** | ₹0 | Explicit constraint compliance (deterministic explainable analytics only) | None |

---

## 10. Proposed Implementation Roadmap (Respecting Phases 1–7 Baseline)

Completed **Phases 1–7 remain closed and untouched**. Below is the dependency-ordered sequence recommended for owner approval:

### Phase 8 — Core V1 Dashboard, Inspector, Exports & Responsive Workspace *(Unchanged Core + Low-Risk Updates)*
- **Feature IDs:** Existing `FR-V1-05`–`FR-V1-11` + **`FU-04` (Responsive UI Optimization)** + **`NF-12` (Profitability Matrix)** + **`FU-01` (Data Health Score)** + **`FU-02` (Data Lineage)**. *(Note: `NF-12`, `FU-01`, `FU-02` can alternatively be split into Phase 8B if owner prefers strict pure Phase 8 first.)*
- **Objectives:** Replace `Phase8PlaceholderPage.jsx` with the full synchronized `/dashboard` (Recharts SVG, KPI strip, disclaimers), Global Filter Bar, `/inspector` paginated tables, filtered CSV/JSON/Print exports, responsive mobile/tablet filter drawers (`FU-04`), Data Health gauge (`FU-01`), Transformation Lineage view (`FU-02`), and Sales × Margin Profitability Matrix (`NF-12`).
- **Prerequisites:** Approved Phase 7 (`HEAD 692f951`).
- **Modules Affected:** `backend/app/services/cleaning_service.py` (`FU-01`), `dataset_service.py` (`FU-02`), `analytics_service.py` (`NF-12`), `frontend/src/pages/DashboardPage.jsx`, `InspectorPage.jsx`, `components/analytics/*`, `styles/app.css`, `styles/print.css`.
- **Expected Deliverables:** Complete V1 analytical UI matching `ui-ux-design.md`, zero extra packages, responsive verified across `1280px`/`768px`/`375px` in Chrome.
- **Acceptance Criteria:** `AC-04`–`AC-07`, `UX-AC-01`–`08`, `<= 500 ms` local queries, `@media print` pass, 0 KPI discrepancies vs exports.
- **Verification Requirements:** Pytest matrix/health/lineage tests + Vitest Recharts/filter tests + real Chrome E2E across all viewports.
- **Estimated Complexity:** **Medium–High**.

### Phase 8B (Controlled Pre-V2 Onboarding Upgrade) — Flexible Spreadsheet Ingestion
- **Feature IDs:** **`NF-01` (Smart Column Mapping)**, **`NF-02` (Excel Support)**.
- **Objectives:** Allow analysts to upload custom `.xlsx` workbooks (`openpyxl`) and differently named CSV/Excel columns via deterministic mapping heuristics + mandatory user confirmation modal before entering canonical validation.
- **Prerequisites:** Phase 8 complete.
- **Modules Affected:** `backend/requirements.txt` (`openpyxl`), `app/services/excel_ingestor.py` (new), `validation_service.py`, `api/routers/datasets.py`, `frontend/src/components/datasets/ColumnMappingModal.jsx`.
- **Expected Deliverables:** `/api/datasets/inspect-columns`, confirmed `column_mapping` + `sheet_name` upload flow, ZIP/XML bomb guards, Superstore backward compatibility preserved 100%.
- **Acceptance Criteria:** Ambiguous headers always prompt confirmation; invalid `.xls`/macro/ZIP bombs rejected (`400`/`413`/`422`); `Sample - Superstore.csv` unchanged (`SHA-256` match); `CLOUD_512MB_DEMO` RSS `< 512 MB`.
- **Verification Requirements:** ZIP bomb & XXE unit tests, multi-sheet & ambiguous mapping Pytest/Vitest tests, Chrome E2E `.xlsx` upload -> dashboard reconciliation.
- **Estimated Complexity:** **High**.

### Phase 9 — V2 Advanced Profit Intelligence, Simulator & History (`Alembic 003+`)
- **Feature IDs:** **`PF-01` (Discount What-If Simulator)**, **`NF-07` (Reverse Profit Calculator)**, **`PF-02` + `NF-05` (Unified Recommendation & Profit Recovery Engine)**, **`NF-03` + `FU-03` (Diagnostic Profit Doctor & V2 Rule Insights)**, **`NF-06` (Statistical MAD/IQR Anomaly Detection)**, **`NF-04` (Conditional True Profit Calculator)**, plus V2 Saved Analysis History (`FR-V2-01`–`02`).
- **Objectives:** Build shared deterministic `simulation_service.py`, `insight_engine.py`, `anomaly_service.py`, `recommendations_service.py`, `true_profit_service.py`, and PostgreSQL `analysis_runs` history persistence.
- **Prerequisites:** Phase 8 (and Phase 8B if optional expense columns from `NF-01` feed `NF-04`).
- **Modules Affected:** `backend/app/extensions/`, `backend/app/db/models.py` & `migrations/versions/003_*`, `frontend/src/pages/SimulatorPage.jsx`, `InsightsPage.jsx`, `HistoryPage.jsx`.
- **Expected Deliverables:** Forward/Reverse simulator parity (`Forward(Reverse(target)) == target`), ranked non-causal recommendations with static-volume recovery scenarios, conditional True Profit calculator blocking double-deduction, statistical outlier panel.
- **Acceptance Criteria:** `AC-09`, `0%` cap delta `== $0.00`, `Discount == 1.0` & zero-MAD safe guards pass, mandatory assumptions & non-causality disclaimers rendered everywhere, zero invented cost fields.
- **Verification Requirements:** Independent math solver checks, double-count rejection tests (`NF-04`), Alembic upgrade/downgrade on PostgreSQL 16, Vitest & Chrome E2E.
- **Estimated Complexity:** **High**.

### Phase 10 — V3 Experimental Forecasting & Seasonal Insights
- **Feature IDs:** **`PF-03` (Forecasting + Chronological Evaluation + Baselines)**, plus V3 STL/Seasonal components of **`FU-03`** and **`NF-06`**.
- **Objectives:** Add seasonal ETS/SARIMAX forecasting benchmarked strictly chronologically against Seasonal Naive and Moving Average baselines with `MAE`/`RMSE`/`sMAPE` metrics and **`Experimental`** badges.
- **Prerequisites:** Phase 9 complete; explicit RAM budget approval (`CLOUD_2GB_PROD` vs light fallback on `512 MB`).
- **Modules Affected:** `backend/requirements.txt` (`statsmodels`, `scikit-learn`), `backend/app/extensions/forecast_service.py`, `frontend/src/pages/ForecastPage.jsx`.
- **Expected Deliverables:** `/api/datasets/{id}/forecast`, strict minimum-month guard (`>= 18–24` monthly points), chronological holdout tables, fan-chart Recharts view.
- **Acceptance Criteria:** `AC-10`, zero future leakage in split tests, `sMAPE` zero-denominator safe guard, `Experimental` badge always visible, RSS verified cleanly (`CLOUD-MEM-TEST-02`).
- **Verification Requirements:** Synthetic seasonal ground-truth backtest Pytest suite + `psutil` Peak RSS profiling with `statsmodels`/`scipy` loaded.
- **Estimated Complexity:** **High**.

### Phase 11 — Cloud Production Deployment, Pages Proxy & Live `512 MB` / `2 GB` Verification *(Existing Planned Final Phase)*
- **Scope:** Deploy Cloudflare Pages + Pages Functions `/api/*` (`X-Proxy-Secret`), Neon PostgreSQL, Render (`CLOUD_512MB_DEMO` & `CLOUD_2GB_PROD`), Cloudflare R2, Brevo/Resend, GitHub Actions CI/CD, and run mandatory `CLOUD-MEM-TEST-01` & `CLOUD-MEM-TEST-02`.

---

## 11. Testing & Acceptance Verification Strategy

- **Mathematical Ground-Truth Reconciliation:** Extend `test_cleaning_analytics_and_exports.py` style `stdlib` reference verification to `NF-07` (verify `abs(Forward(Reverse(target)) - target) <= 0.01`), `NF-04` (double-deduction block & zero-expense error rejection), `FU-01` deterministic health weights, and `PF-03` chronological holdout leakage checks.
- **Security & Resource Stress Suites:** Add `.xlsx` ZIP/XML bomb fixtures (malicious high compression ratio `> 50x`, missing sheets, `#REF!` formula cells, `> 150,000` rows), mapping confirmation bypass tests (cannot upload renamed columns without explicit confirmed mapping), and `psutil` RSS stress tests (`MEM-TEST-EX-01` for `openpyxl`, `CLOUD-MEM-TEST-02` for `statsmodels`/`scikit-learn`).
- **Browser Accessibility & Responsiveness (`FU-04`):** Retain real Chromium verification at `1280px`, `768px`, and `375px` (`scrollWidth <= innerWidth`), keyboard traversal across new modals/filter drawers, `@media print` checks, and `0` console/HTTP regressions.

---

## 12. Key Risks and Limitations

1. **`512 MB` Free-Tier RAM Ceiling (`CLOUD_512MB_DEMO`):** Phase 6 E2E peak RSS is already `195.61 MB` (`architecture.md:278`). Adding `statsmodels` + `scipy` + `scikit-learn` (`PF-03`) pushes baseline RSS close to `~315–350 MB`, risking OOM on Render Free during concurrent operations unless Phase 10 uses `CLOUD_2GB_PROD` (`1–2 GB`) or lightweight pure-NumPy seasonal models on `512 MB`.
2. **True Profit Double-Counting Risk (`NF-04`):** Retail users frequently confuse percentage COGS assumptions with Superstore's already cost-adjusted `Profit` column (`LIM-01`). Without mandatory user declaration + disabled-by-default guard on datasets lacking cost columns, calculated "True Profit" would be mathematically wrong.
3. **Sparse / Short Custom CSVs for Forecasting (`PF-03`):** Custom user uploads with only `1–6` months of history cannot produce meaningful `period=12` seasonal forecasts; ProfitLens must explicitly decline ETS forecasting below minimum seasonal history thresholds rather than emitting misleading flat/noisy lines.
4. **Ambiguous Spreadsheet Headers (`NF-01`):** Heuristic column mapping cannot distinguish `Order Date` vs `Ship Date` or `Gross Sales` vs `Net Sales` with 100% certainty; enforcing user confirmation trades one extra UI modal click for analytical safety.
5. **Spreadsheet Upload Attack Surface (`NF-02`):** `.xlsx` zip decompression bombs and Excel macro/XML exploits require strict pre-read size/entry limits (`zipfile` inspection) before `openpyxl` runs.

---

## 13. Decisions Requiring Human Approval

Before implementing Phase 8 or altering any specification documents, explicit project-owner decisions are requested on the following items:

| # | Decision Item | Recommended Option | Impact If Deferred / Alternative |
|---|---|---|---|
| **D-01** | **Phase 8 Scope Boundary (`FU-01`, `FU-02`, `NF-12`, `FU-04`)** | Include **`FU-04` (Responsive UI)** natively inside Phase 8, and confirm whether **`NF-12` (Profitability Matrix), `FU-01` (Data Health Score), and `FU-02` (Data Lineage)** should join **Phase 8** or sit in **Phase 8B** right after core `/dashboard` & `/inspector`. | Including `FU-01`, `FU-02`, `NF-12` in Phase 8 adds high MVP UX value with **0 new packages**, extending Phase 8 moderately. Keeping Phase 8 strict (`FR-V1-05..11 + FU-04`) preserves maximum schedule predictability. |
| **D-02** | **Approve `NF-01` + `NF-02` (`openpyxl`) in Phase 8B** | Approve adding **`openpyxl`** (MIT, `₹0`) and two-step `/inspect-columns` confirmation UI in Phase 8B after Phase 8. | Without `NF-01`/`NF-02`, custom uploads remain strictly exact-21-column `.csv`. |
| **D-03** | **Module Consolidation (`NF-03`/`FU-03`, `NF-05`/`PF-02`, `NF-07`/`PF-01`)** | Approve merging overlapping features into shared V2 engines (`insight_engine`, `recommendations_service`, `simulation_service`) in Phase 9 rather than building separate duplicate endpoints/panels. | Separate unmerged implementations risk conflicting numbers and higher maintenance/test burden. |
| **D-04** | **`NF-04` True Profit Input Policy** | Restrict `NF-04` strictly to **user-supplied optional expense columns or explicit incremental overhead inputs + mandatory non-double-count confirmation checkbox**; block fabrication on Superstore. | Permitting guessed COGS `%` on Superstore violates financial accuracy guarantees. |
| **D-05** | **V3 Forecasting (`PF-03`) Compute Tier Strategy** | Approve **`statsmodels` + `scikit-learn`** strictly for **Phase 10 (V3)**, and confirm whether `CLOUD_512MB_DEMO` (`Render Free`) should either limit V3 Forecasting to `CLOUD_2GB_PROD` / lightweight pure-NumPy Seasonal Naive + Holt-Winters to stay safely under `512 MB` RAM. | Loading full `scipy`/`statsmodels` on `512 MB` Render Free carries measurable OOM kill risk under concurrent requests. |
| **D-06** | **Authorization to Update Planning Docs & Proceed to Phase 8** | Approve updating `docs/requirements.md`, `docs/architecture.md`, `docs/api-database-design.md`, `docs/tech-stack.md`, `docs/ui-ux-design.md`, and `docs/testing-plan.md` for approved extensions (`D-01`–`D-05`), and grant go-ahead for **Phase 8**. | Until approved, codebase, roadmap docs, and Phase 7 baseline remain locked. |
