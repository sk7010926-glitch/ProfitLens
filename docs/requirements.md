# Software Requirements Specification (SRS)

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Version:** 3.0 (Online Multi-User & Local Dev Parity Baseline)  
**References:** `docs/project-rules.md`, `docs/data-quality.md`  
**Scope Status:** Requirements Planning Only (no dependencies installed; no application code created)

---

## 1. Project Overview

**ProfitLens** is a publicly accessible, multi-user web-based retail analytics application (with full local development and testing parity) that enables retail managers and analysts to validate, clean, and analyze order-line transaction CSV datasets—starting with the built-in read-only reference dataset (`backend/data/Sample - Superstore.csv`) as well as user-uploaded CSV files matching the required retail schema.

ProfitLens transforms raw order-line records into transparent **sales and order-line profit & loss (P&L)** metrics, category and regional margin breakdowns, discount-tier analyses, and monthly trends. It preserves source data integrity, flags ambiguous records rather than silently deleting them, separates descriptive facts from causal claims, and organizes delivery cleanly across **Version 1 (MVP)**, **Version 2 (Advanced Features)**, and **Version 3 (Intelligent / Forecasting Features)**.

---

## 2. Problem Statement

Retail teams routinely work with transactional CSV exports that create analytical blind spots and data-integrity risks:
- **Hidden Order-Line Losses:** Overall revenue can mask pockets of steep margin erosion. In the reference dataset (`9,994` rows, `5,009` unique orders), `1,871` order lines (`18.72%`) are loss-making, and certain sub-categories (`Tables`, `Bookcases`, `Supplies`) show negative aggregate profit.
- **CSV Format & Encoding Traps:** Real-world exports frequently use `Windows-1252` (`cp1252`) encoding (which fails strict `UTF-8` parsers), contain non-breaking spaces (`0xA0`) or trailing whitespace, strip leading zeros from 4-digit US ZIP codes, and include ambiguous duplicates or many-to-many `Product ID` / `Product Name` mappings.
- **Misleading Profit & Causal Assumptions:** Order-line `Profit` in retail transaction exports is frequently misinterpreted as company-wide Net Profit (ignoring operating expenses such as payroll, rent, marketing, taxes, and returns), and statistical correlations (such as higher discounts coinciding with higher loss rates) are often overstated as guaranteed causal outcomes.

ProfitLens addresses these gaps with schema-based validation, non-destructive cleaning, mathematically explicit KPIs, consistent cross-dashboard filtering, and strictly bounded simulation and forecasting capabilities.

---

## 3. Project Objectives

- **OBJ-01 — Schema-Based Ingestion & Multi-Encoding Support:** Load the read-only built-in dataset or user-uploaded CSVs matching the retail order-line schema, supporting `UTF-8`, `UTF-8-SIG`, and `Windows-1252` (`cp1252`) with configurable upload size limits.
- **OBJ-02 — Transparent Validation & Safe Cleaning:** Distinguish critical validation errors from non-critical warnings, normalize formatting (whitespace, non-breaking spaces, 5-digit ZIP zero-padding), and flag—never auto-delete—ambiguous duplicates and product-mapping collisions.
- **OBJ-03 — Accurate, Consistent Order-Line Analytics:** Dynamically compute mathematically defined KPIs (distinguishing loss-making order lines from loss-making orders) and keep all dashboard components and filtered exports synchronized under one active filter state.
- **OBJ-04 — Clear Boundaries & Honest Decision Support:** Explicitly separate order-line profit from company-wide net profit, avoid causal claims, document all assumptions in V2 What-If simulations, and treat V3 forecasting as experimental until evaluated chronologically against simple baselines.
- **OBJ-05 — Rule-Compliant Hybrid Cloud & Local Architecture:** Maintain strict `frontend/` and `backend/` separation, Windows local-dev compatibility (`npm run dev`), secure online deployment (`HTTPS`, PostgreSQL primary DB, persistent/durable dataset storage), privacy-safe exports, and PII-free structured logging without modifying `backend/data/Sample - Superstore.csv`.

---

## 4. Target Users

| User ID | Role | Primary Goals | Version Relevance |
| :--- | :--- | :--- | :--- |
| **USR-01** | Retail Store / Operations Manager | Monitor overall sales, order-line profit, loss-making products/orders, and regional performance. | V1, V2 |
| **USR-02** | Pricing & Merchandising Analyst | Analyze discount tiers, category/sub-category margins, and test documented What-If discount caps. | V1, V2 |
| **USR-03** | Finance / Business Analyst | Audit monthly/yearly revenue and order-line profit trends, export filtered reports, and evaluate forecast reliability. | V1, V2, V3 |
| **USR-04** | Technical / Data Reviewer | Inspect validation errors/warnings, cleaning transformation logs, duplicate flags, and product-mapping collisions. | V1, V2 |

---

## 5. Real-World Business Use Cases

- **UC-01 — New CSV Onboarding & Quality Audit:** An analyst uploads a newly exported retail sales CSV; ProfitLens validates schema, encoding, and data ranges, surfaces critical errors or non-critical warnings, and logs cleaning actions without altering the original file.
- **UC-02 — Margin & Loss-Making Order Triage:** An operations manager views KPIs separating loss-making order lines from loss-making orders, filters by `Category`, `Sub-Category`, `Region`, and `State`, inspects the worst-performing `(Product ID, Product Name)` items, and exports the filtered loss table to CSV.
- **UC-03 — Discount Tier Review & Scenario Exploration:** A pricing analyst reviews sales, profit, margin, and loss rates across discount tiers, then uses the V2 What-If Discount Simulator (with explicit no-elasticity assumptions) to explore how capping discounts might alter historical order-line profit.
- **UC-04 — Historical Trend & Experimental Forecast Review:** A business analyst tracks monthly seasonality and tests V3 monthly forecasts on a strict chronological holdout split against Seasonal Naive and Moving Average baselines before considering any projection.

---

## 6. Project Scope

### In Scope by Version
- **Version 1 (MVP):** Publicly accessible multi-user web app (plus full localhost dev parity) featuring user registration, email verification, email/password authentication, email-based password recovery (plus host CLI fallback in local dev), profile & password management, self-service account/dataset deletion, **PostgreSQL** primary database (`SQLAlchemy 2.x` + `Alembic`), durable cloud object storage (or local `backend/tmp/` in dev) with per-user quotas, protected routes & APIs, built-in read-only reference dataset loading, schema-based CSV upload (`UTF-8`, `UTF-8-SIG`, `cp1252`), validation & safe cleaning summary, interactive sales & order-line profit dashboard, loss-making order/line & product detection, category/region/discount/monthly trend views, unified interactive filters, and authorized filtered exports.
- **Version 2 (Advanced Features):** Extension of the PostgreSQL schema for saved analysis history and duplicate preferences, rule-based non-causal recommendations backed by observed metrics, and an assumption-documented What-If discount simulator.
- **Version 3 (Intelligent / Forecasting Features):** Experimental monthly sales and order-line profit forecasting, strict chronological train-test split evaluation, benchmarking against simple baselines, and seasonal/anomaly insights.

### Out of Scope
- Company-wide GAAP Net Profit & Loss (P&L), balance sheets, tax accounting, or return/refund ledger management (source schema lacks COGS breakdown and operating expenses).
- Two-Factor Authentication (TOTP), MFA recovery codes, MFA enrollment/verification interfaces, and random password/passphrase generators in MVP (deferred to future versions).
- Multi-role enterprise RBAC, SSO/OAuth providers, subscription billing/payments, or team-shared workspaces in the MVP (MVP provides single-tier verified user accounts with strict per-user dataset isolation).
- Modifying `backend/data/Sample - Superstore.csv` or overwriting user-uploaded source files.
- SKU-level daily demand forecasting (transaction history per SKU is too sparse and product IDs/names contain collisions).
- Automated price updates or live ERP/POS integrations.

---

## 7. Functional Requirements

All analytical results in `FR-V1-*`, `FR-V2-*`, and `FR-V3-*` must be **computed dynamically** from the active cleaned dataset—never hardcoded to `Sample - Superstore.csv` figures.

### Version 1 — MVP

| ID | Requirement | Details |
| :--- | :--- | :--- |
| **FR-V1-01** | **Built-In Dataset & CSV Upload** | Users can load the built-in `backend/data/Sample - Superstore.csv` (read-only) or upload any `.csv` file up to a configurable max size (default `25 MB`). |
| **FR-V1-02** | **Schema-Based Validation & Encoding Detection** | System validates against the required 21-column retail order-line schema, auto-detects `UTF-8`, `UTF-8-SIG`, or `Windows-1252` (`cp1252`), and classifies issues into **Critical Errors** (blocking) and **Warnings** (non-blocking). |
| **FR-V1-03** | **Safe Data Cleaning & Quality Summary** | System normalizes non-breaking spaces (`0xA0`), trims leading/trailing whitespace, zero-pads 4-digit US `Postal Code` strings to 5 digits, parses dates/numbers, and presents a structured Data Quality Summary of all transformations and warnings. |
| **FR-V1-04** | **Ambiguous Duplicate & Product-Key Handling** | System flags exact business duplicates (identical across all columns except `Row ID`) and split `(Order ID, Product ID)` lines without deleting rows. Users can toggle **Include Flagged Exact Duplicates** (default) vs **Exclude Flagged Exact Duplicates**. Product views group by `(Product ID, Product Name)` by default and surface `Product ID ↔ Product Name` collisions. |
| **FR-V1-05** | **Sales & Order-Line Profit Dashboard** | Displays dynamic KPI cards for `Total Sales`, `Total Order-Line Profit`, `Profit Margin (%)`, `Total Loss Amount`, `Unique Orders`, `Units Sold`, `Loss-Making Lines (Count & %)`, and `Loss-Making Orders (Count & %)` with a visible disclaimer that profit reflects **order-line profit**, not company-wide net profit. |
| **FR-V1-06** | **Loss-Making Product & Order Detection** | Provides filterable, sortable tables for loss-making order lines (`Profit < 0`), net loss-making orders (`Order Profit < 0`), and worst-performing `(Product ID, Product Name)` groups. |
| **FR-V1-07** | **Category, Sub-Category & Region Analysis** | Displays sales, order-line profit, profit margin, total loss amount, and average discount across `Category`, `Sub-Category`, `Region`, `State`, and `Segment`. |
| **FR-V1-08** | **Discount Analysis** | Aggregates sales, order-line profit, margin, and loss-making line rate across observed discount tiers/buckets using strictly observational (non-causal) labels. |
| **FR-V1-09** | **Monthly Sales & Profit Trends** | Plots monthly and yearly time-series of `Sales`, `Order-Line Profit`, and `Profit Margin (%)` computed dynamically across the active dataset's date range. |
| **FR-V1-10** | **Unified Interactive Filters** | Provides global filters—`Order Date` range, `Region`, `State`, `Category`, `Sub-Category`, `Segment`, `Ship Mode`, `Discount` range, `Profit Sign` (All / Profitable / Break-Even / Loss-Making), and `Duplicate Mode`—applied identically across all dashboard KPIs, charts, and tables. |
| **FR-V1-11** | **Consistent Report Export** | Exports the **currently filtered** analytics summary (KPIs + breakdown tables + active filter metadata + order-line profit disclaimer) as `.json`/print-ready report and filtered line items/tables as privacy-safe `.csv` (plus an explicitly labeled optional export of the full cleaned dataset), restricted strictly to the authenticated dataset owner. |
| **FR-V1-12** | **User Registration, Login & Logout** | Users register with email, display name, and strong password; log in via email + password using `HttpOnly` cookie sessions; and log out (revoking the active server session, clearing the cookie, and clearing frontend workspace state). |
| **FR-V1-13** | **User Profile & Password Management** | Authenticated users view/update profile details (`full_name`) and change their password after verifying `current_password`. Password updates immediately revoke all other active sessions for that user. |
| **FR-V1-14** | **Auth Session Lifecycle, Email Verification & Password Recovery** | Server-side auth sessions enforce configurable idle (`120 min`) and absolute (`24 hr`) expiration (`401` on expiry). New accounts require email verification (`24h` single-use `POST` token) before uploading datasets. Online recovery sends single-use `15 min` password-reset tokens via transactional email (uniform `200` on request, revoking all sessions upon reset); local dev also retains `cli.py reset-password`. |
| **FR-V1-15** | **User-Specific Dataset Ownership & Access Control** | Every uploaded CSV or built-in `Sample - Superstore.csv` load creates a `dataset_id` bound to `owner_user_id`. All protected frontend routes and backend dataset, analytics, and export endpoints verify authenticated identity (`401`), email verification (`403` for uploads), and ownership (`403` on cross-user access). |
| **FR-V1-16** | **Self-Service Account Deletion, Quotas & Retention** | Authenticated users can delete individual datasets (`DELETE /api/datasets/{id}`) or permanently delete their own account (`DELETE /api/auth/account` after password re-authentication), purging DB rows and queued object-storage blobs. Per-user dataset counts and byte quotas prevent abuse. |

### Version 2 — Advanced Features

| ID | Requirement | Details |
| :--- | :--- | :--- |
| **FR-V2-01** | **Persistent Analysis History Schema** | Extends the PostgreSQL database (`Alembic` migrations) introduced in V1 to persist saved analysis runs, cleaned dataset snapshots, validation reports, and user duplicate-handling preferences across sessions. |
| **FR-V2-02** | **Analysis History** | Allows users to list, reload, inspect, and delete previously saved dataset uploads and filter snapshots. |
| **FR-V2-03** | **Evidence-Based Business Recommendations** | Generates rule-based observations backed by dynamic thresholds and exact metrics (e.g., negative-margin sub-categories, high-discount tiers), explicitly worded as **observed correlations and review candidates**, never guaranteed causes. |
| **FR-V2-04** | **What-If Discount Simulator** | Lets users test hypothetical maximum discount caps (e.g., `20%`) or tier adjustments on the active dataset, showing projected order-line profit deltas alongside **mandatory documented assumptions** (fixed demand volume, unchanged list price, no return-rate change, order-line scope only). |

### Version 3 — Intelligent / Forecasting Features

| ID | Requirement | Details |
| :--- | :--- | :--- |
| **FR-V3-01** | **Experimental Monthly Forecasting** | Generates monthly aggregated `Sales` and `Order-Line Profit` forecasts with uncertainty intervals, clearly badged in the UI as **Experimental** until validated against baselines on the active dataset. |
| **FR-V3-02** | **Chronological Train-Test Split Evaluation** | Evaluates forecasting models strictly on chronological splits (e.g., earlier months for training, final `6`–`12` months for holdout testing—never random shuffling) and reports `MAE`, `RMSE`, and `sMAPE`/`MAPE` (with zero-guard). |
| **FR-V3-03** | **Baseline Model Comparison** | Benchmarks every forecasting model side-by-side against simple baselines (**Seasonal Naive** and **Trailing Moving Average**) on the same holdout window and surfaces whether the model outperforms the baselines. |
| **FR-V3-04** | **Advanced Business Insights** | Extracts trend/seasonality decomposition and anomalous month detection from aggregated series with explicit data-sufficiency and non-causality caveats. |

---

## 8. Non-Functional Requirements

| ID | Category | Requirement |
| :--- | :--- | :--- |
| **NFR-01** | **Platform & Rule Compliance** | All frontend code/dependencies live in `frontend/`; backend code/datasets/logs live in `backend/`; documentation lives in `docs/`; Windows-compatible paths/scripts; unified local startup via root `npm run dev` (`concurrently`). |
| **NFR-02** | **Performance** | Validating and cleaning a CSV of ~`10,000` rows (`~2–3 MB`) shall complete in `<= 5 seconds`; filtered dashboard API queries shall complete in `<= 500 ms` locally. |
| **NFR-03** | **Source Data Immutability** | `backend/data/Sample - Superstore.csv` must only be opened read-only and must never be modified, overwritten, or deleted by the application. |
| **NFR-04** | **Usability & Transparency** | All metrics, errors, warnings, and disclaimers must appear in plain English, distinguish order-line profit from net profit, and handle zero-row filter states gracefully. |
| **NFR-05** | **Hybrid Cloud & Local REST Architecture** | Frontend communicates over same-origin `/api` HTTPS REST in cloud deployment (e.g., Pages Functions reverse proxy or custom-domain subdomain) and HTTP/JSON REST via Vite `/api` proxy in local dev, backed by PostgreSQL without unnecessary distributed/microservice complexity. |
| **NFR-06** | **Maintainability & Reproducibility** | Modular separation of ingestion, validation, cleaning, KPI calculation, simulation, and forecasting services; deterministic cleaning/splitting behavior with automated unit and API tests. |

---

## 9. User Stories

- **US-01:** *As a Retail Manager*, I want to load the built-in dataset or upload a retail CSV and see critical errors vs. non-critical warnings so I know whether my numbers are reliable before making decisions.
- **US-02:** *As a Data Reviewer*, I want ambiguous duplicate rows and `Product ID` / `Product Name` mismatches flagged rather than silently deleted so I can choose whether to include or exclude flagged duplicates consistently across all views.
- **US-03:** *As a Finance Analyst*, I want mathematically clear KPIs that separate loss-making order lines from loss-making orders and show total loss amount so I do not misread line-level issues as order-level totals.
- **US-04:** *As a Pricing Analyst*, I want every chart, KPI card, and exported CSV/summary report to reflect my exact active filters so exported numbers always match what I see on screen.
- **US-05:** *As a Merchandising Planner (V2)*, I want to run a What-If discount cap simulation with visible assumptions so I understand the limits of the estimate before proposing any pricing experiment.
- **US-06:** *As a Business Planner (V3)*, I want any monthly sales and profit forecast evaluated chronologically against Seasonal Naive and Moving Average baselines so I do not rely on an unvalidated model.

---

## 10. User Workflow (MVP — Online & Local Authenticated Workspace)

1. **Launch & Register / Verify:** User opens ProfitLens (`https://...pages.dev` online or `http://localhost:5173` locally). Unauthenticated visitors to protected routes redirect to `/login`. New users register on `/register` (`15–128` char password policy with offline blocklist check) and confirm their `24h` email verification link via `POST /api/auth/verify-email`.
2. **Authenticate:** User logs in on `/login` (`HttpOnly`, `SameSite=Lax`, host-only cookie; `Secure` in production). Forgotten passwords trigger `/forgot-password` email recovery (`15m` token).
3. **Select or Upload Dataset:** Verified user loads a private session copy of read-only `Sample - Superstore.csv` or uploads a `.csv` file (within tier size and per-user byte quotas). Backend binds `dataset_id` to `owner_user_id` in PostgreSQL and stores cleaned artifacts durably (Cloudflare R2 in cloud; `backend/tmp/` locally).
4. **Automated Validation & Cleaning:** Backend decodes (`UTF-8` / `UTF-8-SIG` / `cp1252`), validates schema/types/ranges, and runs safe cleaning (`FAIL` blocks load; `WARN` shows Data Quality Summary).
5. **Configure Duplicate & Filter State & Explore Dashboard:** User sets duplicate handling (`Include` vs `Exclude`), slices global filters (`Order Date`, `Region`, `State`, `Category`, `Sub-Category`, `Segment`, `Ship Mode`, `Discount`, `Profit Sign`), and reviews synchronized KPIs, charts, and server-paginated tables.
6. **Export, Manage Profile or Delete Account:** User exports authorized filtered CSV/JSON/Print reports, updates profile/password in `/profile`, deletes datasets, permanently deletes their account (`DELETE /api/auth/account`), or logs out.

*(V2 adds saving/reloading sessions via DB History and running the What-If Simulator; V3 adds Experimental Monthly Forecasting with chronological baseline evaluation.)*

---

## 11. Business Metric Definitions

Let $F$ be the active filtered set of order-line rows, $|F|$ be the row count in $F$, and $O(F)$ be the set of distinct `Order ID` values in $F$, where $F_o = \{i \in F : \text{Order ID}_i = o\}$ is the subset of lines in order $o$.

| Metric | Mathematical Definition | Notes & Edge Cases |
| :--- | :--- | :--- |
| **Total Sales** | $\text{Total Sales} = \sum_{i \in F} \text{Sales}_i$ | Net line revenue (USD) after discount; `0.00` if $F = \emptyset$. |
| **Total Order-Line Profit** | $\text{Total Profit} = \sum_{i \in F} \text{Profit}_i$ | Reported order-line profit (USD); **not** company-wide Net Profit. |
| **Profit Margin (%)** | $\text{Margin (\%)} = \left(\frac{\sum_{i \in F} \text{Profit}_i}{\sum_{i \in F} \text{Sales}_i}\right) \times 100$ | Computed only when $\sum_{i \in F} \text{Sales}_i > 0$; returns `N/A` (safe guard) when $\sum_{i \in F} \text{Sales}_i \le 0$ to prevent inverted positive `%` on net-negative return slices. |
| **Total Loss Amount** | $\text{Total Loss Amount} = \sum_{i \in F,\; \text{Profit}_i < 0} |\text{Profit}_i|$ | Positive magnitude of aggregate line losses (also displayable with signed sum $\sum_{\text{Profit}_i < 0} \text{Profit}_i$). |
| **Unique Orders** | $N_{\text{orders}} = |O(F)| = \text{count distinct}(\text{Order ID}_i \text{ for } i \in F)$ | Order count within the active filter. |
| **Units Sold** | $\text{Units Sold} = \sum_{i \in F} \text{Quantity}_i$ | Total units across filtered order lines. |
| **Average Order Value (AOV)** | $\text{AOV} = \frac{\text{Total Sales}}{N_{\text{orders}}}$ | Returns `N/A` if $N_{\text{orders}} = 0$. |
| **Loss-Making Order Lines** | $N_{\text{loss\_lines}} = |\{i \in F : \text{Profit}_i < 0\}|$, $\text{Rate (\%)} = \frac{N_{\text{loss\_lines}}}{|F|} \times 100$ | Lines with $\text{Profit}_i = 0$ are tracked separately as **break-even lines**; `N/A` if $|F| = 0$. |
| **Loss-Making Orders (Any Loss Line)** | $N_{\text{orders\_any\_loss}} = |\{o \in O(F) : \exists\, i \in F_o,\; \text{Profit}_i < 0\}|$, $\text{Rate (\%)} = \frac{N_{\text{orders\_any\_loss}}}{N_{\text{orders}}} \times 100$ | Distinct from line count: an order with 3 lines where 1 loses money counts as `1` order here. |
| **Net Loss-Making Orders** | $N_{\text{net\_loss\_orders}} = |\{o \in O(F) : \sum_{i \in F_o} \text{Profit}_i < 0\}|$, $\text{Rate (\%)} = \frac{N_{\text{net\_loss\_orders}}}{N_{\text{orders}}} \times 100$ | Orders whose combined profit across filtered lines in $F_o$ is negative. |
| **Simple Mean Discount (%)** | $\bar{D}_{\text{simple}} = \left(\frac{1}{|F|} \sum_{i \in F} \text{Discount}_i\right) \times 100$ | Unweighted mean across lines (`N/A` if $|F| = 0$). |
| **Implied Line Residual** | $\text{Residual}_i = \text{Sales}_i - \text{Profit}_i$ | Residual amount only; bundles COGS, shipping, and line costs—never labeled as pure COGS. |
| **Shipping Lead Time (Days)** | $\text{LeadTime}_i = (\text{Ship Date}_i - \text{Order Date}_i)\text{ in days}$ | Computed per line when both dates are valid. |

*Note on Reference Dataset Check:* On the full unfiltered `Sample - Superstore.csv` (`9,994` lines), dynamic evaluation of these formulas reproduces `Total Sales = $2,297,200.86`, `Total Profit = $286,397.02`, `Margin = 12.47%`, `Unique Orders = 5,009`, `Units Sold = 37,873`, and `Loss-Making Order Lines = 1,871 (18.72%)`.

---

## 12. Data Cleaning Requirements

All cleaning operations are **non-destructive** (source files remain untouched) and report exact counts of affected records:

- **DC-01 — Encoding Normalization:** Decode input streams by trying `utf-8-sig` (handling UTF-8 BOM), then `utf-8`, then `cp1252` (Windows-1252). Normalize all internal text to UTF-8 and record which encoding succeeded.
- **DC-02 — Whitespace & Non-Breaking Space Normalization:** Replace non-breaking space characters (`\u00a0` / `0xA0`) with standard ASCII spaces (`" "`), collapse accidental leading/trailing whitespace on all string columns, and record count of modified cells.
- **DC-03 — Postal Code Standardization:** Parse `Postal Code` strictly as a **string** (never an integer). For numeric US ZIP codes of length `1`–`4` digits (when `Country == "United States"`), left-pad with `"0"` to 5 digits (e.g., `"6824"` → `"06824"`), preserving original non-numeric international codes if present in custom CSVs.
- **DC-04 — Type & Date Standardization:** Parse `Row ID` as integer when valid (missing or non-integer `Row ID` in custom CSVs is treated as `WARN` with an internal sequential `_row_seq` assigned for row identity); parse `Quantity` as integer; parse `Sales`, `Discount`, `Profit` as numeric floats/decimals; parse `Order Date` and `Ship Date` into ISO `YYYY-MM-DD` (supporting `%m/%d/%Y`, `%Y-%m-%d`, and `%m-%d-%Y`).
- **DC-05 — Non-Destructive Duplicate Flagging:**
  - Identify rows identical across all columns except `Row ID` and assign `is_exact_business_duplicate = true` plus a `duplicate_group_id`. **Never delete automatically.**
  - Identify repeated `(Order ID, Product ID)` rows with differing quantities/amounts and assign `is_split_order_line = true` (valid separate line items, preserved in all default calculations).
- **DC-06 — Composite Product Grouping Key:** Preserve original `Product ID` and `Product Name`, generate a collision index (`product_id_multi_name`, `product_name_multi_id`), and default all product-level aggregations to `(Product ID, Product Name)` so colliding IDs do not merge distinct products.
- **DC-07 — Country Prefix Guard:** Never derive `Country` from `Order ID` prefixes (`CA-`, `US-`); always read the `Country` column directly.

---

## 13. Dataset Validation Requirements

Validation is **schema-based** (not tied to `Sample - Superstore.csv` filename, `2.18 MB` size, or `9,994` row count) and categorizes findings into **Critical Errors (`FAIL`)** and **Non-Critical Warnings (`WARN`)**:

### Required Schema (21 Columns)
`Row ID`, `Order ID`, `Order Date`, `Ship Date`, `Ship Mode`, `Customer ID`, `Customer Name`, `Segment`, `Country`, `City`, `State`, `Postal Code`, `Region`, `Product ID`, `Category`, `Sub-Category`, `Product Name`, `Sales`, `Quantity`, `Discount`, `Profit`.

| ID | Check | Rule & Threshold | Outcome & Severity |
| :--- | :--- | :--- | :--- |
| **VAL-01** | **File Extension & Size** | Must be `.csv`, non-empty (`> 0 bytes`), and `<= MAX_UPLOAD_SIZE_MB` (configurable, default `25 MB`). | **Critical Error (`FAIL`)** — reject upload (`400` / `413`). |
| **VAL-02** | **Decoding** | Must decode cleanly under `utf-8-sig`, `utf-8`, or `cp1252`. | **Critical Error (`FAIL`)** if all fail; **Warning (`WARN`)** if `cp1252` fallback is required. |
| **VAL-03** | **Header & Row Structure** | All 21 required columns present (after trimming header names/BOM), `>= 1` data row, and every row has exact column count matching header. | **Critical Error (`FAIL`)** — reject upload (`422`), flag incomplete validation when structural flaws interrupt or affect row alignment, and persist an owner-scoped error report. |
| **VAL-04** | **Critical Field Completeness & Parsing** | `Order ID`, `Order Date`, `Product ID`, `Category`, `Sales`, `Quantity`, `Discount`, `Profit` must be non-empty and validly typed on every row (`0 <= Discount <= 1`). Missing financial values are never auto-filled. | **Critical Error (`FAIL`)** — scan all discoverable errors within safety limits, report total/affected-row/grouped counts (`page=1, page_size=50` preview in `422`), and persist a paginated (`50`/page) + downloadable CSV error report. |
| **VAL-05** | **Non-Critical Field Completeness** | Empty/placeholder (`NA`, `null`, `NaN`) values in descriptive text fields (`Customer Name`, `City`, `Postal Code`, `Product Name`) or `Ship Date`. | **Warning (`WARN`)** — substitute `"Unknown"` only in missing text display labels (missing `Ship Date` yields `N/A` for `Shipping Lead Time`), and report exact missing counts per column. |
| **VAL-06** | **Date Ordering & Domain Anomalies** | Check whether `Ship Date < Order Date`, `Sales <= 0`, or `Quantity <= 0` (out-of-range `Discount` is handled as a Critical Error under `VAL-04`). | **Warning (`WARN`)** — possible return, credit adjustment, or data anomaly; surfaced in the Data Quality panel without blocking load. |
| **VAL-07** | **Duplicate & Consistency Checks** | Check missing, non-integer, or duplicate `Row ID`s, exact business duplicates (ignoring `Row ID`), split `(Order ID, Product ID)` pairs, `Product ID ↔ Product Name` collisions, `Customer ID ↔ Name` mismatches, 4-digit US ZIPs, and ZIPs shared across cities. | **Warning (`WARN`)** — surfaced in Data Quality Summary; no rows deleted. |

---

## 14. Error Handling Requirements

- **ERR-01 — Structured Error Payloads:** Backend returns standardized JSON error responses (`code`, `message`, `details`, plus `error_report` summary on `422 VALIDATION_FAILED`) with appropriate HTTP status codes: `400` (malformed request/non-CSV/invalid reset or verification token), `401` (missing, invalid, or expired auth session; uniform `INVALID_CREDENTIALS` on failed login), `403` (unverified email for uploads, cross-user dataset/report access, or failed CSRF/proxy-secret check), `404` (unknown or expired dataset/report ID), `409` (duplicate registration email or quota exceeded), `413` (exceeds tier upload size limit), `422` (schema/validation or password-policy critical failures), `429` (auth/email/upload/report rate-limit exceeded with `Retry-After`), `500` (unexpected server error), and `503` (DB/readiness unavailable).
- **ERR-02 — Actionable Plain-English Messages:** Frontend translates error responses into readable guidance (e.g., *"Invalid email or password."*, *"Your session has expired. Please log in again."*, *"Upload rejected: missing required columns [Profit, Discount]."*) without exposing raw stack traces or leaking whether an email exists during login.
- **ERR-03 — Safe Math & Division Guards:** All division operations (`Profit Margin %`, `AOV`, `Loss Rate %`, `MAPE`) explicitly guard against zero denominators and return `null` / `"N/A"` rather than `Infinity`, `NaN`, or HTTP 500 errors.
- **ERR-04 — Empty Filter State:** When active filters match `0` rows, all dashboard widgets render a clear *"No matching records for the current filter selection"* state with a one-click **Reset Filters** control.

---

## 15. Security and Privacy Requirements

- **SEC-01 — Same-Origin Proxy, HTTPS & Restricted CORS:** Frontend communicates with the backend over same-origin `/api` reverse proxy (Cloudflare Pages Functions in zero-cost cloud MVP; Vite `/api` proxy locally) or configured `HTTPS` custom subdomain. Backend CORS strictly allows configured origin(s), supports `allow_credentials=True` without wildcard `*`, and validates `X-Proxy-Secret` when running behind a shared cloud Pages proxy.
- **SEC-02 — Dataset Storage Safety, Quotas & Retention:** Uploaded CSVs are streamed to bounded temporary staging (`backend/tmp/` locally) and persisted after cleaning in private cloud object storage (Cloudflare R2, or local `backend/tmp/` in dev) under server-generated UUID keys—never raw client filenames. Access is bounded by tier upload size limits, per-user dataset count (`<= 3`) and byte quotas (`<= 25–50 MB`), global free-tier storage caps, automatic retention TTLs, and outbox-backed deletion on user delete or account deletion. `backend/data/Sample - Superstore.csv` remains read-only.
- **SEC-03 — Privacy-Safe Exports:**
  - All exported `.csv` files must neutralize CSV formula injection by prefixing non-numeric string cells that begin with `=`, `+`, `-`, `@`, `\t`, or `\r` with a leading apostrophe (`'`), while preserving legitimate negative numbers (`-12.06`) in numeric columns.
  - Exported reports must exclude internal filesystem paths, stack traces, and server configuration details, and clearly state the active filter scope.
- **SEC-04 — Secure Logging:** Structured logs write to `stdout` in cloud deployment (and rotating files in `backend/logs/` locally), recording timestamps, request IDs, opaque `user_id` and `dataset_id` UUIDs, auth/audit events (`REGISTER`, `EMAIL_VERIFIED`, `LOGIN_SUCCESS`, `LOGIN_FAILURE`, `LOGOUT`, `PASSWORD_CHANGE`, `PASSWORD_RESET`, `FORBIDDEN_ACCESS`, `ACCOUNT_DELETED`), validation/cleaning summary counts, and error codes. Logs must **never** record plaintext passwords, hashes, verification/reset tokens, session tokens, user email addresses, customer PII (`Customer Name`, `City`, `Postal Code`), or raw CSV rows.
- **SEC-05 — Strict Input Validation:** All API query parameters, filter payloads, auth credentials, profile updates, and simulation inputs are validated via strict typed schemas before processing.
- **SEC-06 — Authentication, Passphrase Policy, Cookies & CSRF Protection:**
  - **Passphrase Policy & Hashing:** Passwords require **`15–128` characters** (supporting long passphrases and internal spaces with **no mandatory character-composition rules**), reject whitespace-only strings, single-character repetition, context terms (`email`, email local-part, `full_name` tokens, `"profitlens"`), and any match in a **bundled offline common/compromised password blocklist** (`backend/app/core/`), and are hashed with **Argon2id** (`argon2-cffi`) under a concurrency cap (`MAX_CONCURRENT_AUTH_HASHES`).
  - **Host-Only Cookie & Environment Policy:** Auth uses opaque server-side tokens (`SHA-256` hashed in PostgreSQL `auth_sessions`) inside a **host-only** `HttpOnly`, `SameSite=Lax` cookie (`Path=/api`, no `Domain=` attribute). Local dev allows `COOKIE_SECURE=false` over `http://localhost`; production strictly requires `HTTPS` and enforces `COOKIE_SECURE=true` (fail-fast startup check).
  - **Email Verification & Password Reset Defense:** Verification (`24h`) and reset (`15m`) tokens are `256-bit` CSPRNG secrets stored as `SHA-256` hashes, consumed strictly via `POST` (immune to email link-scanner prefetching).
  - **CSRF, Proxy-Aware Rate Limiting & Timing Defense:** State-changing endpoints (`POST`/`PUT`/`PATCH`/`DELETE`) enforce `Origin`/`Referer` allowlist checks plus custom header verification (`X-ProfitLens-Client: 1`). Auth, registration, email-sending, and upload endpoints enforce PostgreSQL-backed sliding-window rate limits (`429`) using trusted-proxy IP extraction and a global daily email circuit breaker; failed logins execute constant-cost dummy Argon2 checks.
- **SEC-07 — Server-Side Ownership & Multi-User Resource Isolation:** Every dataset, analytics, detail, and export endpoint verifies `current_user` (`401`), verified email where required (`403`), and `dataset_sessions.owner_user_id == current_user.id` (`403` otherwise) before reading RAM caches or R2/local blobs. PostgreSQL enforces atomic per-user dataset/storage quotas and rate caps.

---

## 16. Measurable Acceptance Criteria

| ID | Criterion | Verification Method |
| :--- | :--- | :--- |
| **AC-01** | **Multi-Encoding & Schema Validation:** Valid CSVs in `UTF-8`, `UTF-8-SIG`, and `Windows-1252` (`cp1252`) with arbitrary row counts (`1` to `100,000+` within configurable size limit) pass validation; files missing required columns, having malformed row widths, or exceeding size limit are rejected with `413`/`422` and exact error details. | Automated API & unit tests with UTF-8, UTF-8-SIG, cp1252, and malformed CSV fixtures. |
| **AC-02** | **Critical Error vs. Warning Separation:** Unparseable required fields (`Order Date`, `Sales`, `Profit`, `Discount` outside `[0,1]`) trigger blocking `FAIL` errors; `cp1252` fallback, trailing spaces, 4-digit ZIPs, duplicates, and product-name collisions surface as `WARN` items without blocking load. | Automated validation test suite covering both error and warning fixtures. |
| **AC-03** | **Safe Cleaning & Non-Destructive Handling:** On `Sample - Superstore.csv`, cleaning normalizes `438` 4-digit ZIPs to 5 characters, trims `16` `Product Name` trailing spaces, replaces `0xA0` spaces, flags `1` exact duplicate pair (`Row ID 3406/3407`) without deletion, and flags `32` multi-name `Product ID`s. | Automated unit tests verifying exact transformation and flag counts. |
| **AC-04** | **KPI Mathematical Accuracy:** On unfiltered `Sample - Superstore.csv` (with flagged duplicate included), dynamic KPI computation matches ground truth within `0.01`: `Total Sales = $2,297,200.86`, `Total Order-Line Profit = $286,397.02`, `Profit Margin = 12.47%`, `Unique Orders = 5,009`, `Units Sold = 37,873`, `Loss-Making Lines = 1,871 (18.72%)`, plus accurately computed `Total Loss Amount` and `Loss-Making Orders`. | Automated KPI regression test against dynamically computed reference totals. |
| **AC-05** | **Product Grouping & Duplicate Toggle Integrity:** Grouping by `(Product ID, Product Name)` prevents merging distinct products sharing an ID; switching duplicate mode to `Exclude Flagged Exact Duplicates` decreases row count by `1` on the reference dataset and updates all KPIs and charts accordingly. | Automated API + UI integration tests. |
| **AC-06** | **Cross-Component Filter Consistency:** Applying any combination of filters updates KPI cards, monthly trends, category/region charts, discount tiers, loss-making tables, and **filtered report exports** so totals across all views reconcile identically. | End-to-end integration test comparing dashboard API totals vs. exported CSV/report totals under active filters. |
| **AC-07** | **Edge-Case & Export Safety:** Zero-matching filters and net-negative/zero sales slices (`Total Sales <= 0`) return `Margin = N/A` (no `NaN`, `500` error, or inverted positive margin); single-row CSV loads cleanly; CSV export neutralizes `=CMD(...)` formula payloads while keeping `-12.06` numeric intact. | Unit & API edge-case tests. |
| **AC-08** | **Source Integrity & Secure Logging:** Original `backend/data/Sample - Superstore.csv` retains exact byte size (`2,287,806` bytes) and SHA-256 hash before/after full workflow; `backend/logs/` contains structured event entries with zero customer PII. | Post-test file checksum verification and log-content assertion test. |
| **AC-09** | **V2 What-If Transparency:** What-If discount simulator displays explicit assumptions alongside projected numbers, never alters stored historical records, and reconciles `0%` change to `0.00` delta. | V2 functional & unit tests. |
| **AC-10** | **V3 Forecasting Validation:** Forecasting executes strict chronological train-test splits (no future leakage), computes `MAE`, `RMSE`, and `sMAPE`/`MAPE` alongside Seasonal Naive and Moving Average baselines, and displays the **Experimental** badge. | V3 automated backtest verification test. |
| **AC-11** | **Registration, Strong Password Policy & Login Security:** Valid registration hashes passwords with Argon2id (never plaintext), supports long passphrases (`15–128` chars) without forced composition rules, rejects `<15` / `>128`-char, context-matching, or offline-blocklisted compromised passwords (`422`), sets an `HttpOnly`, `SameSite=Lax` cookie on login, returns uniform `401` on bad email/password, and enforces `429` rate limiting on repeated failures. | Pytest auth API + security regression tests. |
| **AC-12** | **Endpoint Protection & Dataset Ownership Isolation:** Unauthenticated requests to `/api/datasets/*` return `401`; User B accessing, filtering, deleting, or exporting User A's `dataset_id` returns `403` without data leakage; loading `Sample - Superstore.csv` creates isolated per-user sessions without modifying the source CSV. | Pytest multi-user IDOR & export authorization tests. |
| **AC-13** | **Session Lifecycle, Email Verification & Password Recovery:** Unverified accounts cannot upload (`403`); verification (`24h`) and reset (`15m`) tokens work once via `POST` only and ignore email prefetchers; logout/password change/password reset revoke target/all `auth_sessions` in PostgreSQL; local CLI reset remains available in offline dev. | Pytest PostgreSQL auth & email mock tests. |
| **AC-14** | **CSRF, Host-Only Cookie Policy & Log Privacy:** Cross-origin/missing-header mutations and unauthenticated proxy-header spoofing are rejected (`403`); `COOKIE_SECURE=true` and `host-only` cookie (`no Domain=`) are enforced in production; logs contain zero secrets, tokens, or emails. | Pytest CSRF, proxy, config, and log-audit tests. |
| **AC-15** | **Quota Enforcement, Account Deletion & Storage Consistency:** Concurrent uploads respect per-user count/byte quotas in PostgreSQL; failed R2 deletes queue in `pending_blob_deletions` and clear on sweep; `DELETE /api/auth/account` cascades DB state and purges user blobs cleanly. | Pytest PostgreSQL + mocked/local blob consistency tests. |
| **AC-16** | **Tier Memory Verification (`CLOUD_512MB` vs `CLOUD_2GB`):** Runtime RSS stress test measures real peak RSS under concurrent auth, ingestion, and export and proves the deployed tier limits remain safely below container RAM without OOM kill. | Pytest / load-profile memory RSS benchmark. |

---

## 17. Project Limitations

- **LIM-01 — Not Company-Wide Net P&L:** Required retail schemas modeled on `Sample - Superstore.csv` lack COGS breakdown, fixed overhead, payroll, marketing spend, taxes, and return/refund flags. All profit metrics represent **order-line profit**, not GAAP net profit.
- **LIM-02 — Correlation vs. Causation:** Observed patterns (e.g., higher discount tiers coinciding with higher loss rates, or regional margin differences) indicate **statistical association only**, not proven causation; product mix, shipping distance, and discounting context may confound results.
- **LIM-03 — Historical Dataset Snapshot:** The built-in reference dataset spans `2014-01-03` to `2017-12-30` across `49` US jurisdictions (excluding `Alaska` and `Hawaii`, single country `United States`). Current-year business decisions require uploading recent data.
- **LIM-04 — What-If Simulation Assumptions (V2):** Discount-cap scenarios assume static order volume and unchanged list prices, ignoring real-world customer demand elasticity or promotional conversion effects.
- **LIM-05 — Forecasting Boundaries (V3):** Forecasts are **experimental** until validated against simple baselines on chronological holdout data, are restricted to aggregated monthly series (SKU-level daily series are too sparse), and carry no accuracy guarantees.
- **LIM-06 — Ambiguous Upstream Identifiers:** Flagged duplicates and `Product ID ↔ Product Name` collisions cannot be resolved with 100% certainty without upstream ERP context, so ProfitLens surfaces them for human review rather than guessing.
- **LIM-07 — Free-Tier Hosting & Transactional Email Constraints:** Without a purchased custom domain, free transactional email providers either restrict sending to the owner's inbox (`Resend` sandbox) or attach provider footer branding on shared sender infrastructure (`Brevo`); `512 MB` free compute tiers also enforce stricter upload/cache caps and ~`60s` cold starts after inactivity. Local offline dev retains `ConsoleEmailAdapter` and `cli.py reset-password`.

---

## 18. Feature Prioritization

| Version | Feature | Priority | Scope Rationale |
| :--- | :--- | :--- | :--- |
| **Version 1 — MVP** | Multi-user auth, email verification/reset, profile/password management & account deletion (`PostgreSQL` + `Argon2id` + host-only cookies) | **High** | Secures public accounts, datasets, quotas, and filtered exports per user |
| **Version 1 — MVP** | Durable cloud object storage (`R2` / local `tmp/` parity), reverse-proxy hosting & quotas | **High** | Preserves uploaded datasets across container restarts and prevents abuse |
| **Version 1 — MVP** | Built-in dataset loader & Schema-based CSV upload (`UTF-8`, `UTF-8-SIG`, `cp1252`) | **High** | Core data entry point without hardcoded file constraints |
| **Version 1 — MVP** | Dataset validation (Critical errors vs. Warnings) | **High** | Prevents corrupt inputs from producing silent wrong numbers |
| **Version 1 — MVP** | Safe data cleaning & duplicate/product-mapping flagging | **High** | Fixes encoding/ZIP/whitespace quirks non-destructively |
| **Version 1 — MVP** | Sales & order-line profit dashboard (mathematical KPIs + disclaimers) | **High** | Primary executive & analyst overview |
| **Version 1 — MVP** | Loss-making product & order detection (`(Product ID, Product Name)` safe grouping) | **High** | Core P&L diagnostic separating orders vs. lines |
| **Version 1 — MVP** | Category, sub-category & region analysis | **Medium** | Identifies geographic and product-line margin disparities |
| **Version 1 — MVP** | Discount tier analysis (observational, reconciled) | **Medium** | Surfaces margin patterns across discount levels |
| **Version 1 — MVP** | Monthly sales & order-line profit trends | **Medium** | Reveals growth and seasonality dynamically |
| **Version 1 — MVP** | Unified interactive filters (including duplicate toggle) | **High** | Ensures consistent slicing across every view |
| **Version 1 — MVP** | Privacy-safe filtered report export (CSV + summary report) | **Medium** | Enables auditable sharing matching active filters |
| **Version 2 — Advanced** | Persistent analysis history schema (`PostgreSQL` Alembic expansion) | **High (V2)** | Persists cleaned runs and duplicate decisions beyond temp TTL |
| **Version 2 — Advanced** | Analysis history | **Medium (V2)** | Lets users revisit and compare past CSV runs |
| **Version 2 — Advanced** | Evidence-based business recommendations (non-causal) | **Medium (V2)** | Surfaces threshold-backed review candidates safely |
| **Version 2 — Advanced** | What-If discount simulator with documented assumptions | **High (V2)** | Supports pricing scenario exploration transparently |
| **Version 3 — Intelligent** | Experimental monthly sales & order-line profit forecasting | **High (V3)** | Adds forward-looking time-series capability safely |
| **Version 3 — Intelligent** | Chronological train-test split evaluation (`MAE`, `RMSE`, `sMAPE`) | **High (V3)** | Prevents data leakage and quantifies forecast error |
| **Version 3 — Intelligent** | Baseline comparison (Seasonal Naive & Moving Average) | **High (V3)** | Proves whether forecasting models add real value |
| **Version 3 — Intelligent** | Advanced business insights (decomposition & anomalies) | **Low (V3)** | Deepens seasonal and anomaly diagnostics |

---

**Next Step:** Awaiting user review and approval of `docs/requirements.md` before proceeding to **Technology Stack Selection**.
