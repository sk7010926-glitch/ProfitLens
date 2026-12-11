# ProfitLens – UI/UX Design Specification

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Phase:** Step 8 — UI/UX Design  
**References:** `docs/project-rules.md`, `docs/data-quality.md`, `docs/requirements.md`, `docs/tech-stack.md`, `docs/architecture.md`  
**Status:** Design Specification (`Auth`, `Dataset Hub`, `Validation Error Reporting`, `Cleaning Summary`, & `Profile` views **IMPLEMENTED Phase 7**; `Dashboard`, `Inspector`, `Exports`, `Matrix`, `Health Score`, `Lineage`, `Phase 8B Mapping/Excel`, `V2 Shared Views`, and `V3 Experimental Forecasting` **PLANNED ONLY**)

---

## 1. Design Strategy and Rationale

### Candidate UI Approaches Evaluated

| Approach | Summary | Evaluation Against ProfitLens Requirements | Verdict |
| :--- | :--- | :--- | :--- |
| **Option A: Multi-Step Linear Wizard** | Forces users sequentially through Upload → Validate → Clean → View 1 Chart per step. | Slows down iterative exploration when analysts want to toggle filters, revisit Data Quality warnings, or compare categories quickly. | Rejected |
| **Option B: Single Infinite-Scroll Page** | Stacks upload, warnings, all KPIs, all charts, and raw tables on one long scrolling page. | Creates visual overload, mixes dataset onboarding with analytical drilldown, and makes Print-to-PDF layout cluttered. | Rejected |
| **Option C: Focused Analytical Workspace Shell** | Dedicated auth routes (`/login`, `/register`) + `<ProtectedRoute>` wrapping 3 analytical views (`/dataset`, `/dashboard`, `/inspector`) + `/profile`, synchronized sticky Filter Bar, and dedicated Print View. | Cleanly separates authentication, data onboarding/quality review, executive KPIs, paginated row inspection, and password management; uses `react-router-dom` for real protected routes and aligns directly with cookie sessions, ownership checks, server pagination, and `@media print`. | **Selected** |

### Guiding UX Principles
1. **Analytical Honesty Over Decoration:** Every profit figure displays clear **Order-Line Profit** labeling (`not company-wide Net P&L`), discount charts use strictly **observational** copy (`associated with`, never causal guarantees), and USD comparisons share uniform baselines without distorted dual axes.
2. **Data-Quality Visibility First:** Users see `Critical Errors (FAIL)` vs `Warnings (WARN)`, normalization counts (`cp1252`, whitespace, 5-digit ZIPs), and ambiguous duplicate/product-collision notices transparently without hidden row deletions.
3. **Synchronized Single-Filter Mental Model:** One global filter bar governs all dashboard KPIs, charts, paginated tables, and filtered exports identically, backed by `AbortController` + monotonic `requestSeq` guards.
4. **Clear Local Security & Privacy UX:** Protected routes redirect cleanly to `/login`, logout/expiration immediately wipes client analytical state, strong password requirements and offline CLI recovery boundaries are stated upfront, and Windows browser Print-to-PDF output omits auth/nav chrome.

---

## 2. Information Architecture and Sitemap

ProfitLens uses **`react-router-dom`** with public auth routes and a `<ProtectedRoute>` workspace shell organized around the authenticated user (`currentUser`) and their owned dataset session (`activeDatasetId`):

```mermaid
flowchart TB
    Router["React Router Shell"]
    Public["Public Routes: /login | /register"]
    Guard["<ProtectedRoute> (Requires Valid Auth Session)"]
    App["Protected ProfitLens Workspace Shell"]
    TopBar["Persistent Header (Dataset Badge, Duplicate Toggle, Print/Export, User Menu / Profile / Logout)"]

    Tab1["/dataset — Dataset & Quality Hub"]
    Tab2["/dashboard — Analytics Dashboard"]
    Tab3["/inspector — Loss & Product Inspector"]
    Profile["/profile — Profile & Password Management"]
    PrintView["Mode: Print-Ready Report Preview (@media print)"]

    FilterBar["Unified Global Filter Bar (Shared across /dashboard, /inspector & Filtered Exports)"]

    Router --> Public
    Router --> Guard
    Guard -->|"Authenticated"| App
    Guard -->|"Unauthenticated / 401"| Public

    App --> TopBar
    App --> Tab1
    App --> Profile
    App --> FilterBar
    FilterBar --> Tab2
    FilterBar --> Tab3
    App --> PrintView

    Tab1 --> LoadBuiltIn["Load Private Session of Sample Superstore (Read-Only Source)"]
    Tab1 --> UploadCSV["Drag & Drop / File Picker CSV Upload (<= 25 MB)"]
    Tab1 --> QualityReport["Validation Summary (FAIL vs WARN) & Cleaning Counts"]

    Tab2 --> KPIs["Order-Line P&L KPI Strip + Disclaimers"]
    Tab2 --> Trends["Monthly/Yearly Sales & Order-Line Profit Trends"]
    Tab2 --> CatReg["Category, Sub-Category, Region & Segment Breakdowns"]
    Tab2 --> Discount["Discount Tier Analysis (Observational)"]

    Tab3 --> LossLines["Paginated Loss-Making Lines Table"]
    Tab3 --> LossOrders["Paginated Net Loss-Making Orders Table"]
    Tab3 --> ProdGroups["Paginated (Product ID, Product Name) Matrix + Collisions"]
```

*(Extension Roadmap Continuity: Top navigation accommodates Phase 8 `/dashboard` & `/inspector` + `Profitability Matrix` + `Health Score` & `Lineage`; Phase 8B adds `ColumnMappingModal` & `.xlsx`/`.xlsm`/`.xls` sheet picker inside `/dataset`; V2 adds unified `Insights & Profit Doctor` + `Simulator & Reverse Calculator` + `Recommendations & Recovery` + conditional `True Profit`; V3 adds `Forecasting (Experimental)`—with Saved History explicitly excluded.)*

---

## 3. User Journey Diagrams

### 3.1 Primary End-to-End Journey (Authenticate → Load/Upload → Inspect → Filter → Export)

```mermaid
flowchart LR
    Start["Open ProfitLens (localhost:5173)"] --> AuthCheck{"Authenticated Cookie?"}
    AuthCheck -->|"No"| LoginReg["/login or /register (Strong Password Check)"]
    LoginReg -->|"HTTP 200/201 + HttpOnly Cookie"| Choose
    AuthCheck -->|"Yes"| Choose{"Dataset Source (/dataset)"}

    Choose -->|"Built-In"| LoadRef["Click Load Sample Superstore (User-Owned Session)"]
    Choose -->|"Custom CSV"| Upload["Drop or Select .csv (<= 25 MB)"]

    LoadRef --> Validate["Backend Validation & Non-Destructive Cleaning"]
    Upload --> Validate

    Validate -->|"Critical Error (400/413/422)"| FixCSV["View Row/Column Error List & Retry Upload"]
    FixCSV --> Choose

    Validate -->|"PASS or WARN (200)"| ReviewDQ["Inspect Data Quality & Cleaning Summary"]
    ReviewDQ --> ToggleDup["Set Duplicate Mode (Include or Exclude Flagged)"]
    ToggleDup --> Dash["Explore /dashboard & /inspector"]
    Dash --> Filter["Apply Global Filters (Date, Region, Category, Discount, Profit)"]
    Filter -->|"0 Rows Match"| Empty["Empty State Banner + Reset Filters"]
    Empty --> Filter
    Filter -->|"Rows > 0"| ExportChoice["Authorized Export: CSV / JSON Summary or Print-to-PDF"]
```

### 3.2 Auth & Dataset Session Recovery Journeys

```mermaid
flowchart TD
    Active["Authenticated User Interacts with Workspace"] --> Request["Frontend Sends Protected API Request"]
    Request -->|"HTTP 200 (Fresh requestSeq)"| UpdateUI["Update KPIs, Charts & Tables"]
    Request -->|"HTTP 401 AUTH_SESSION_EXPIRED"| WipeAuth["Clear AuthContext, DatasetContext & FilterContext"]
    WipeAuth --> RedirectLogin["Redirect to /login with Session Expired Notice"]
    Request -->|"HTTP 403 DATASET_ACCESS_DENIED"| ClearDenied["Clear activeDatasetId & Alert Access Denied"]
    Request -->|"HTTP 404 SESSION_NOT_FOUND"| ClearID["Clear activeDatasetId in DatasetContext"]
    ClearID --> Banner["Display Dataset Expired Recovery Banner"]
    Banner --> Act1["1-Click: Reload Sample Superstore"]
    Banner --> Act2["1-Click: Go to /dataset CSV Upload"]
```

---

## 4. Page Responsibilities and Navigation Flow

### Navigation Rules
- **Authentication Gate (`<ProtectedRoute>`):** On app boot, `AuthContext` calls `GET /api/auth/me`. Unauthenticated visitors requesting `/`, `/dataset`, `/dashboard`, `/inspector`, or `/profile` are redirected to `/login` (preserving sanitized relative `returnTo` path only—external URLs rejected). Already-authenticated users visiting `/login` or `/register` redirect to `/dataset`.
- **Initial Workspace State (`/dataset`):** Once logged in (before loading a dataset), the user sees **View 1 (`Dataset & Quality Hub`)** with **Load Built-In `Sample - Superstore.csv` (Read-Only)** and **Upload Custom CSV**. `/dashboard` and `/inspector` links show a helpful disabled state until an owned `activeDatasetId` is loaded.
- **Post-Load Flow:** Once loaded cleanly (`PASS` or `WARN`), a concise **Dataset Loaded Summary Banner** appears with a primary button **"Open Analytics Dashboard →"**, keeping `Dataset & Quality` one click away in the top navigation.
- **Persistent Header Bar:** Always shows the active dataset filename/source badge (`Built-In Session` vs `Uploaded`), total loaded rows, active `Duplicate Mode` indicator, **Export / Print Report** triggers, and an **Account Menu** (`[User Name] | Profile | Logout`). Clicking **Logout** calls `POST /api/auth/logout`, revokes the cookie/DB session, clears all React contexts, and navigates to `/login`.

### View Responsibilities

| View / Route | Primary Purpose | Key Controls & Outputs |
| :--- | :--- | :--- |
| **0. `/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password` (Public)** | Account creation, verification, login, and email recovery. | `/register` enforces `15–128` char passphrases (no forced symbol/case rules, offline compromised check); `/verify-email` submits token via `POST` button (never bare `GET` mutation); `/login` shows uniform credential errors and *"Waking server..."* cold-start feedback; `/forgot-password` & `/reset-password` execute email recovery (with local dev CLI note in `ConsoleEmailAdapter` mode). |
| **1. `/dataset` — Dataset & Quality Hub** | Onboarding, schema validation visibility, quota tracking, and non-destructive cleaning transparency. | Shows email-verification gate banner (`Resend Verification`) if unverified; displays per-user storage quota (`N of 3 datasets / X MB`); built-in loader, CSV upload dropzone (reflecting tier max size), `FAIL`/`WARN` summary, Duplicate Mode toggle, **Delete Dataset**, and **Download Full Cleaned CSV (Unfiltered)**. |
| **2. `/dashboard` — Analytics Dashboard (`Planned Phase 8`)** | High-level order-line P&L health, trends, category/region disparities, discount behavior, profitability matrix, and exports. | Unified Global Filter Bar (`FU-04` collapsible on tablet/mobile), Order-Line Profit Disclaimer Banner, KPI Strip (`8` core metrics), Monthly/Yearly Trend Chart, Category/Sub-Category Chart, Region & State Views, Segment Breakdown, Discount Tier Chart/Table, and **Profitability Matrix (`NF-12`)** (`ScatterChart` + 2D grid). |
| **3. `/inspector` — Loss & Product Inspector (`Planned Phase 8`)** | Granular row, order, and product-group investigation backed by server pagination. | Same Unified Global Filter Bar + Tab Switcher (`Loss-Making Lines` / `Net Loss Orders` / `Product Groups`), table-local search box, column sort headers, collision badge on multi-name `Product ID`s, server pagination (`25 | 50 | 100`, default `50`), horizontal scroll wrapper (`FU-04`), and **Export Filtered CSV** button. |
| **3B. Spreadsheet Mapping Modal (`Phase 8B`)** | Safe `.xlsx`/`.xlsm`/`.xls` sheet selection (`NF-02`) & column mapping confirmation (`NF-01`). | Pre-upload modal surfaced whenever uploaded Excel (`.xlsx`, `.xlsm`, `.xls`) or non-standard CSV headers require worksheet selection or confirmation; displays candidate mappings, unmapped critical warnings, read-only macro non-execution notice on `.xlsm`, and requires explicit **Confirm Mapping** click before upload commits. |
| **3C. V2 Profit Intelligence & Simulator Views (`Planned Phase 9`)** | Unified V2 Profit Doctor (`NF-03`), Insights (`FU-03`), Anomalies (`NF-06`), Recommendations/Recovery (`PF-02`/`NF-05`), Forward/Reverse Simulator (`PF-01`/`NF-07`), and Conditional True Profit (`NF-04`). | Explicit observational / non-guaranteed recovery / static-demand assumptions; `True Profit` gated behind expense availability + non-double-count confirmation checkbox. |
| **3D. V3 Forecasting (`Planned Phase 10`)** | Monthly experimental forecasting (`PF-03`). | Prominent **`Experimental`** badge, chronological holdout metrics table (`MAE`, `RMSE`, `sMAPE` vs Seasonal Naive / Moving Average), and minimum-history insufficiency notice when `< 18` months. |
| **4. `/profile` — Profile, Password & Account Deletion** | Profile edits, passphrase rotation, and permanent account deletion. | Edit `full_name`; Change Password (`15–128` char passphrase, revokes other sessions); **Danger Zone: Delete Account** modal requiring `current_password` re-authentication. |
| **5. Print-Ready Report Mode** | Clean executive handout via Browser Print-to-PDF (`@media print`). | Triggered via **Print / Save PDF** button (`window.print()`): hides navigation tabs, account menu, filter inputs, search bars, and pagination buttons; prints a clean header (dataset name, export timestamp, active filter summary, duplicate mode), KPI grid, SVG charts, summary tables, and mandatory disclaimer. |

---

## 5. Low-Fidelity Wireframes

*(All numeric values below use structural placeholders—no hardcoded dataset results.)*

### 5.0 Public Auth & Protected Profile Views (`/login`, `/register`, `/profile`)

```text
+-----------------------------------------------------------------------------------+
| ProfitLens — Retail Profit & Loss Analytics                                       |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|   +-------------------------------------------+                                   |
|   | SIGN IN TO PROFITLENS                     |   (/register swaps in Full Name   |
|   | Email:    [ analyst@company.com        ]  |    & 15-128 char passphrase check  |
|   | Password: [ ••••••••••••••             ]  |    (no forced symbol/case rules)  |
|   | [ Sign In ]   Forgot password? ->   Create account ->                           |
|   +-------------------------------------------------------------------------------+
|   (/register uses 15-128 char passphrase guidance; /profile: Name | Password | Del) |
+-----------------------------------------------------------------------------------+
```

### 5.1 View 1 — Dataset & Quality Hub (`/dataset`, Desktop `>= 1280px`)

```text
+-----------------------------------------------------------------------------------+
| ProfitLens | [Dataset*] [Dashboard] [Inspector] | [Print/Export] | [User v][Logout]|
+-----------------------------------------------------------------------------------+
| LOAD OR UPLOAD RETAIL ORDER-LINE CSV                                              |
| +---------------------------------------+ +-------------------------------------+ |
| | Built-In Reference Dataset            | | Upload Custom CSV                   | |
| | Sample - Superstore.csv (Read-Only)   | | [ Drag & drop .csv here or Browse ] | |
| | [ Load Built-In Dataset ]             | | Max size: 25 MB | UTF-8 / cp1252    | |
| +---------------------------------------+ +-------------------------------------+ |
|                                                                                   |
| VALIDATION & DATA QUALITY SUMMARY        Status: [WARN - Loaded with Notices]     |
| Encoding Detected: [encoding] | Rows: [N] | Columns: 21 | Parse Time: [X ms]      |
| *(On FAIL `422`: displays total errors, affected rows, column/type groupings,      |
|   incomplete-scan banner if applicable, 50/page paginated error table with CSV    |
|   vs. Excel row numbers & suggested fixes, and [Download Full Error Report CSV])* |
| +-------------------------------------------------------------------------------+ |
| | Non-Critical Warnings & Safe Cleaning Applied                                 | |
| | - Postal codes zero-padded (4 -> 5 digits): [count] rows                      | |
| | - Whitespace / non-breaking spaces normalized: [count] cells                  | |
| | - Missing text fields defaulted to "Unknown" / missing Ship Date: [count]     | |
| | - Row ID missing/non-int/duplicate warnings (_row_seq assigned): [count]      | |
| | - Flagged exact business duplicates (excl. Row ID): [count] pairs             | |
| | - Split (Order ID, Product ID) lines: [count] pairs (retained)                | |
| | - Product ID <-> Name collisions: [count] IDs / [count] Names                 | |
| | - Non-positive Sales/Qty or Ship Date < Order Date rows: [count] rows         | |
| +-------------------------------------------------------------------------------+ |
| Duplicate Handling: (o) Include Flagged Exact Duplicates  ( ) Exclude Flagged     |
| [ Open Analytics Dashboard -> ]            [ Download Full Cleaned CSV (All) ]    |
+-----------------------------------------------------------------------------------+
```

### 5.2 View 2 — Analytics Dashboard & Unified Filter Bar (Desktop `>= 1280px`)

```text
+-----------------------------------------------------------------------------------+
| ProfitLens | Dataset: [name] | [Dataset & Quality] [Dashboard*] [Loss Inspector]  |
|                                     [Export Filtered CSV] [Export JSON] [PrintPDF]|
+-----------------------------------------------------------------------------------+
| FILTERS: Date [From..To] | Region [All v] | State [All v] | Category [All v]      |
| Sub-Cat [All v] | Segment [All v] | Ship [All v] | Disc [0%-80%] | Profit [All v] |
| Duplicate Mode: [Include Flagged v]   Active Chips: [None]        [Reset Filters] |
+-----------------------------------------------------------------------------------+
| [i] Note: Figures show Order-Line Profit (excludes COGS breakdown & company OpEx).|
| [!] (Shown only if active slice has Sales<=0 / Qty<=0): Includes return/credit rows|
+-----------------------------------------------------------------------------------+
| KPI ROW 1 (Financial):                                                            |
| [Total Sales: $X] [Order-Line Profit: $X] [Profit Margin: X% / N/A] [Total Loss:$X]|
| KPI ROW 2 (Volume & Loss Scope):                                                  |
| [Unique Orders: N] [Units Sold: N] [Loss Lines: N (X%)] [Net Loss Orders: N (X%)] |
|                    (Secondary card note: Orders w/ Any Loss Line: N (X%))         |
+-----------------------------------------------------------------------------------+
| +---------------------------------------+ +-------------------------------------+ |
| | Monthly Sales & Order-Line Profit     | | Category & Sub-Category Performance | |
| | [Toggle: USD Series | Margin % Trend] | | [Horizontal Diverging Profit Bars]  | |
| | (Shared USD Y-Axis Line/Bar Chart)    | | + Sales vs Margin Summary           | |
| +---------------------------------------+ +-------------------------------------+ |
| +---------------------------------------+ +-------------------------------------+ |
| | Discount Tier Analysis (Observational)| | Regional & Segment Performance      | |
| | [Sales & Profit by Discount Tier]     | | [Region Profit Bars + Segment Split]| |
| | * Correlation only, not causal *      | | [View State Breakdown Table ->]     | |
| +---------------------------------------+ +-------------------------------------+ |
+-----------------------------------------------------------------------------------+
```

### 5.3 View 3 — Loss & Product Inspector (Desktop `>= 1280px`)

```text
+-----------------------------------------------------------------------------------+
| [Unified Global Filter Bar — Synchronized with Dashboard]                         |
+-----------------------------------------------------------------------------------+
| Tabs: [ Loss-Making Lines (N) ]  [ Net Loss Orders (N) ]  [ Product Groups (N) ]  |
| Search Table: [ Search Order ID, Product ID, Product Name, State... ]  Sort:[v]   |
+-----------------------------------------------------------------------------------+
| Order ID   | Date       | Product (ID + Name)      | Disc | Sales | Profit  |Flag |
|------------|------------|--------------------------|------|-------|---------|-----|
| [Order ID] | YYYY-MM-DD | [ID] [Name] [!Collision] | [X%] | [$X]  | [-$X]   |[Dup]|
| ... (50 rows per page, server-sorted & server-paginated)                          |
+-----------------------------------------------------------------------------------+
| Showing [1-50] of [N] matching rows            [ < Prev ] Page [1] of [P] [ Next >]|
+-----------------------------------------------------------------------------------+
```

### 5.4 Mobile Layout (`< 768px` Stacked Behavior)

```text
+----------------------------------+
| ProfitLens            [Menu / =] |
| Dataset: [name]   [Export/Print] |
+----------------------------------+
| [ Filters (Collapsed) (3)  v ]   |
+----------------------------------+
| [i] Order-Line Profit Disclaimer |
+----------------------------------+
| [ Total Sales ]                  |
| [ Order-Line Profit ]            |
| [ Profit Margin % ]              |
| [ Total Loss Amount ]            |
| ... (1-col KPI stack)            |
+----------------------------------+
| [ Monthly Trend Chart (100% w) ] |
+----------------------------------+
| [ Category / Sub-Cat Chart ]     |
+----------------------------------+
| [ Table (Horizontal scroll wrap) ]|
+----------------------------------+
```

---

## 6. Dashboard Layout and Chart Selection Rationale

### 6.1 KPI Hierarchy (2-Tier Grid)
- **Tier 1 (Primary Financial Health):**
  1. `Total Sales` ($\sum \text{Sales}$)
  2. `Total Order-Line Profit` ($\sum \text{Profit}$, color-coded positive/negative with explicit sign)
  3. `Profit Margin (%)` (returns `N/A` when $\sum \text{Sales} \le 0$ per `requirements.md` Section 11)
  4. `Total Loss Amount` ($\sum_{\text{Profit}<0} |\text{Profit}|$, explicitly quantifying magnitude of line losses)
- **Tier 2 (Order & Line Volume Separation):**
  5. `Unique Orders` ($|O(F)|$, paired with `AOV` secondary caption)
  6. `Units Sold` ($\sum \text{Quantity}$)
  7. `Loss-Making Order Lines` (Count & %, with Break-Even count caption)
  8. `Loss-Making Orders` — Displays **Net Loss-Making Orders** (Count & %) alongside **Orders with Any Loss-Making Line** (Count & %) so order-level vs. line-level risk is never conflated.

### 6.2 Chart Selection & Anti-Misleading Safeguards

| Analytical Requirement | Chosen Visualization (`Recharts`) | Why Chosen & Anti-Misleading Safeguard |
| :--- | :--- | :--- |
| **Monthly Sales & Profit Trends (`FR-V1-09`)** | **Shared-Axis `ComposedChart` / `LineChart`** (`Monthly \| Yearly` granularity + `USD \| Margin %` view toggle) | Both `Sales` and `Order-Line Profit` are USD; placing them on a **single shared USD Y-axis** with a zero baseline avoids the classic dual-axis distortion where profit looks bigger than sales. Users can switch granularity (`Monthly` / `Yearly`) and toggle `Margin %` as a separate percentage view. |
| **Category & Sub-Category (`FR-V1-07`)** | **Horizontal Sorted `BarChart` with Zero Baseline** | `17` Sub-Category labels read cleanly horizontally without angled/truncated X-axis text. Negative-profit sub-categories extend left of `0` in loss color, instantly separating profitable from loss-making lines. |
| **Region & State Analysis (`FR-V1-07`)** | **Region `BarChart` + Searchable/Sortable State Table** | `4` regions compare cleanly via vertical bars (with `Avg Discount %` in tooltip/table). Using a sortable `49`-row State table instead of a US choropleth map avoids adding extra geo-map dependencies (`d3-geo`/`topojson`) and prevents tiny East Coast states (RI, DE, DC) from disappearing visually. |
| **Segment & Ship Mode (`FR-V1-07`)** | **Compact Horizontal Bar / Summary Table** | `3` segments and `4` ship modes fit cleanly as compact comparative bars with Sales, Profit, Margin %, and Avg Lead Time (excluding `N/A` missing `Ship Date` rows safely). |
| **Discount Tier Analysis (`FR-V1-08`)** | **Grouped/Stacked Tier `BarChart` + Reconciled Summary Table** | Plots Total Sales and Total Order-Line Profit across discrete discount tiers (`0%`–`80%` or active dataset buckets) with exact Loss-Making Line Rate % in the table and a mandatory caption: *"Observed historical association only; correlation does not prove causation."* |
| **Loss-Making Products (`FR-V1-06`)** | **Server-Paginated Table grouped by `(Product ID, Product Name)`** | Prevents silently merging unrelated products that share a `Product ID`; flags colliding IDs/names with an inline badge. |

---

## 7. Design System Specifications

### 7.1 Visual Style & Color Palette (WCAG 2.1 AA Compliant)
Designed as a clean, light-first analytical workspace with restrained semantic accents (colorblind-safe: never rely on red/green hue alone—always pair with `+/-` signs, directional icons, or text labels):

| Token | Hex | Role |
| :--- | :--- | :--- |
| `--bg-canvas` | `#F8FAFC` | Application background |
| `--bg-surface` | `#FFFFFF` | Cards, panels, tables, filter bar |
| `--border-subtle` | `#E2E8F0` | Card dividers and table hairlines |
| `--text-primary` | `#0F172A` | Headings, primary KPI numbers (`>= 12:1` on white) |
| `--text-secondary` | `#475569` | Labels, table headers, subtitles (`>= 7:1` on white) |
| `--accent-primary` | `#1D4ED8` | Primary buttons, active tab, Sales series (Blue) |
| `--profit-positive` | `#0F766E` | Positive profit / favorable margin (Teal-700, distinct from red/blue) |
| `--loss-negative` | `#B91C1C` | Negative profit / critical `FAIL` errors (Red-700, paired with `-` sign) |
| `--warn-amber` | `#B45309` | Non-critical `WARN` badges, non-positive row alert (Amber-700 + `#FFFBEB` bg) |

### 7.2 Typography & Numeric Formatting
- **UI Font Stack:** `Inter, "Segoe UI", system-ui, -apple-system, sans-serif` (native Windows rendering via Segoe UI fallback, zero external font network dependency).
- **Tabular Numerics:** Apply `font-variant-numeric: tabular-nums` on all KPI cards, chart tooltips, and table numeric columns so currency and percentages align vertically.
- **Scale:** Page Title `20px / 600`, Section Heading `16px / 600`, KPI Value `24px / 700`, Body/Table `14px / 400`, Captions/Disclaimers `12px / 500`.

### 7.3 Spacing, Radii & Print Tokens
- **Spacing Scale:** `4px` base grid (`8px`, `12px`, `16px`, `24px` card padding/gaps).
- **Border Radius:** `8px` cards/containers, `6px` inputs/buttons, `9999px` filter chips & status pills.
- **Print Stylesheet (`@media print`):** White `#FFFFFF` page background, `10mm` margins, `break-inside: avoid` on KPI cards and chart containers, hide interactive controls (`.no-print`), and reveal `.print-only` report metadata header (dataset name, date/time generated, active filters, duplicate toggle state, and order-line profit disclaimer).

---

## 8. Reusable Component Inventory

Maps directly to `frontend/src/components/` from `docs/architecture.md`:

- **Routing, Auth & Layout:** `AuthContext`, `ProtectedRoute`, `LoginPage`, `RegisterPage`, `VerifyEmailPage`, `ForgotPasswordPage`, `ResetPasswordPage`, `ProfilePage`, `DeleteAccountModal`, `PasswordPolicyChecklist`, `AuthUserMenu` (`Profile`, `Logout`), `AppHeader`, `WorkspaceTabs`, `DisclaimerBanner`, `ErrorBoundary`
- **Dataset & Quality:** `BuiltInDatasetCard`, `CsvUploadDropzone`, `ValidationErrorPanel` (`FAIL`), `DataQualitySummary` (`WARN` + cleaning metrics), `DuplicateModeToggle`
- **Filtering:** `GlobalFilterBar` (date range, region/state/category/sub-category/segment/ship-mode selects, discount bounds, profit sign `All / Profitable / Break-Even / Loss-Making`), `ActiveFilterChips`, `ResetFiltersButton`
- **Analytics Display:** `KpiCard`, `KpiSummaryGrid`, `ChartCard` (title, info tooltip, loading/empty wrapper, SVG container), `MonthlyTrendChart`, `CategoryBreakdownChart`, `RegionBreakdownChart`, `DiscountTierPanel`
- **Tables & Pagination:** `DataTable` (sortable headers, empty state, horizontal scroll wrapper), `TableSearchInput` (debounced), `PaginationControls` (`Prev`, `Next`, page indicator), `CollisionBadge`
- **States & Export:** `LoadingSkeleton`, `EmptyFilterState`, `AuthExpiredBanner` (`401` / `403` alerts), `SessionExpiredBanner` (`404` dataset recovery), `ExportActionMenu` (Filtered CSV, Filtered JSON Summary, Print Report, Full Cleaned CSV), `PrintReportHeader`

---

## 9. Interaction and Application State Specifications

### 9.1 Core UI States & Feedback

| State | Trigger | Exact UI Behavior |
| :--- | :--- | :--- |
| **Unauthenticated (`/login`)** | Initial open without valid cookie or after `POST /api/auth/logout` | Protected routes immediately redirect to `/login`; all `DatasetContext` & `FilterContext` values remain empty/cleared. |
| **Auth Error (`401`/`409`/`422`/`429`)** | Bad login, duplicate email, weak password, or burst failure limit | `401` renders uniform *"Invalid email or password."* (`role="alert"`); `422` highlights unmet password policy rule; `429` temporarily disables submit with cooldown notice. |
| **Idle (Logged In, No Dataset)** | Authenticated landing on `/dataset` | `Dataset & Quality Hub` active; `Dashboard` and `Loss Inspector` nav items disabled with *"Load a dataset first"* hint. |
| **Uploading / Validating** | File drop or built-in click | Progress indicator + disabled upload button (`aria-busy="true"`). |
| **Critical Error (`400`/`413`/`422`)** | Invalid ext, size `> 25 MB`, missing cols, bad critical types | Red alert banner with plain-English message + structured row/column error table (capped preview); prior valid session (if any) is not corrupted. |
| **Loaded with Warnings (`WARN`)** | `cp1252` fallback, padded ZIPs, duplicates, non-positive rows | Amber expandable `Data Quality Summary` showing exact transformation counts and warnings; dataset remains fully usable. |
| **Updating Filters (In-Flight)** | User changes any filter or `duplicateMode` | Aborts prior in-flight request (`AbortController`), increments `requestSeq`, shows subtle top progress bar / `opacity: 0.7` transition on charts (avoids jarring layout collapse), and ignores any stale late responses (`seq !== latestSeq`). |
| **Empty Filter Result (`|F| == 0`)** | Filter combination matches `0` rows | KPIs show `$0.00` / `0` (`Profit Margin = N/A`), charts/tables replaced by `EmptyFilterState` with **Reset Filters** button. |
| **Non-Positive Sales Slice (`Total Sales <= 0`)** | Active slice includes returns/credits making $\sum \text{Sales} \le 0$ | Persistent informational banner (*"Includes non-positive sales/quantity rows"*) and `Profit Margin` displays `N/A` with explanatory tooltip (*"Margin undefined when Total Sales <= 0"*). |
| **Unverified Email (`403 EMAIL_NOT_VERIFIED`)** | Newly registered user opens `/dataset` before verifying | Informational amber banner blocks Built-In/Upload actions with 1-click **Resend Verification Email** (`429` cooldown feedback). |
| **Cold-Start / Waking Backend** | Initial request hits spun-down `Render Free` server (`> 3s`) | Non-blocking spinner message: *"Waking analytics server (up to ~60s on free tier)..."* with retry-safe feedback. |
| **Auth Session Expired (`401`)** | Cookie/DB auth session idle (`120m`), absolute (`24h`), or revoked on another device | Immediately wipes `AuthContext`, `DatasetContext`, and `FilterContext`, redirects to `/login`, and shows *"Your session has expired. Please sign in again."* |
| **Dataset Access Denied (`403`)** | User attempts to access/export a `dataset_id` owned by another user | Clears stale `activeDatasetId`, displays `role="alert"` *"You do not have permission to access this dataset."*, and links back to `/dataset`. |
| **Dataset Session Expired (`404 SESSION_NOT_FOUND`)** | Owned dataset TTL (`120m`) or per-user/disk eviction | Clears `activeDatasetId`, disables filter bar, displays `SessionExpiredBanner` with 1-click **Reload Sample Superstore** and **Upload CSV** buttons. |

### 9.2 Filter Synchronization & Table-Local Controls
- **Global Filter Bar:** Any change immediately triggers a synchronized dashboard snapshot fetch and resets table pagination to `page = 1`.
- **Table-Local Search & Sort (`Loss & Product Inspector`):** Search input (`300 ms` debounce) and column sort headers query the paginated detail endpoint *on top of* the active `filterState`—explicitly labeled *"Search within filtered results"* so users know table search does not alter top-level dashboard KPIs.
- **Export Consistency:** Clicking **Export Filtered CSV** or **Export Filtered JSON Summary** disables the button briefly during stream download and passes the exact current `filterState` + `duplicateMode`. **Download Full Cleaned CSV** is placed in `Dataset & Quality Hub` with an explicit *(Unfiltered — All Cleaned Rows)* label.

---

## 10. Responsive and Accessibility Guidelines

### 10.1 Responsive Breakpoints
- **Desktop (`>= 1280px`):** Full 4-column KPI grid (2 rows), 2-column chart grid, multi-row compact horizontal filter bar.
- **Tablet (`768px – 1279px`):** 2-column KPI grid, 1-column full-width chart stack, collapsible 2-column filter drawer.
- **Mobile (`< 768px`):** 1-column stacked KPI cards, collapsible filter accordion with active count badge (`Filters (N)`), full-width charts, and `overflow-x: auto` table wrapper so wide order tables never break viewport width.

### 10.2 Accessibility (WCAG 2.1 AA Baseline)
- **Keyboard Navigation:** Logical tab order across header tabs, filter inputs, duplicate toggle, sort buttons, pagination controls, and export menu; visible `:focus-visible` `2px` outline on all interactive controls; `Esc` closes dropdowns/popovers.
- **Screen Reader Semantics:** Semantic landmarks (`<header>`, `<nav>`, `<main>`), `<th scope="col">` and `aria-sort` on sortable tables, `role="alert"` on critical upload/session errors, and `aria-live="polite"` announcement when filter updates complete (e.g., *"Dashboard updated: N matching order lines"*).
- **Chart Accessibility:** Every `ChartCard` provides descriptive `aria-label` summaries and/or toggleable accessible data-table values (or paired summary table as in Discount Tiers and State Breakdown) so insights never depend solely on visual SVG hover tooltips.

---

## 11. UI/UX Acceptance Criteria

| ID | Criterion | Verification Method |
| :--- | :--- | :--- |
| **UX-AC-01** | **Protected Routes & Auth Redirects:** Unauthenticated visits to `/dataset`, `/dashboard`, `/inspector`, or `/profile` redirect to `/login`; authenticated users navigate freely and open `/dataset` by default. | Vitest / React Testing Library router tests. |
| **UX-AC-02** | **Error vs. Warning Clarity:** Uploading an invalid CSV displays plain-English `FAIL` row/column errors; loading a dataset with `cp1252`, padded ZIPs, duplicates, or non-positive rows displays `WARN` counts without blocking dashboard navigation. | Component + mock API tests. |
| **UX-AC-03** | **Order-Line Profit & Non-Causal Disclaimers:** Every view displaying profit shows the **Order-Line Profit (not Net P&L)** disclaimer, and Discount Tier view shows the **observational / non-causal** notice. | Vitest assertion tests across dashboard views. |
| **UX-AC-04** | **Order vs. Line Metric Separation:** KPI strip visibly distinguishes `Loss-Making Order Lines` from `Loss-Making Orders` (`Net Loss Orders` and `Orders with Any Loss Line`). | Component render test. |
| **UX-AC-05** | **Filter & Stale-Response Safety:** Rapidly changing filters invokes `AbortController` and ignores superseded responses (`requestSeq`), keeping KPIs, charts, paginated tables, and filtered export parameters synchronized. | Vitest async race-condition test. |
| **UX-AC-06** | **Edge States (`|F| == 0`, `Total Sales <= 0`, `404`):** Zero-row filter shows `EmptyFilterState` + **Reset Filters**; `Total Sales <= 0` renders `Margin = N/A`; `404` triggers `SessionExpiredBanner` with one-click recovery. | Vitest state-transition tests. |
| **UX-AC-07** | **Server Pagination & Collision Badges:** `Loss & Product Inspector` requests `page_size = 50`, preserves `(Product ID, Product Name)` grouping, and renders collision badges when flagged. | Component + pagination interaction test. |
| **UX-AC-08** | **Print & Accessibility Baseline:** `@media print` hides `.no-print` controls and renders `.print-only` metadata/disclaimer; all interactive controls are keyboard-focusable with proper `<label>`/`aria-sort`/`role="alert"` attributes. | Accessibility audit & print-mode DOM test. |
| **UX-AC-09** | **Registration, Login, Passphrase Policy & Logout Cleanup:** `/register` accepts valid `15–128` char passphrases without symbol/case restrictions and warns cleanly on `<15` chars or API blocklist rejections; `/login` displays uniform invalid-credential alert, and **Logout** clears `AuthContext`/`DatasetContext`/`FilterContext`. | Vitest auth form & state-reset tests. |
| **UX-AC-10** | **Profile, Auth `401` Expiry & Ownership `403` Handling:** `/profile` updates `full_name` and rotates passwords; receiving `401` clears client state and redirects to `/login`; receiving `403` clears stale `activeDatasetId` and renders access-denied/unverified alerts cleanly. | Vitest mock-API & context integration tests. |
| **UX-AC-11** | **Email Verification, Password Reset & Cold-Start UX:** `/verify-email` submits tokens via `POST` button (never auto-mutating on `GET` render); `/forgot-password` shows uniform confirmation; `/reset-password` completes reset; slow initial cloud responses render a clear waking-server message. | Vitest flow & state tests. |
| **UX-AC-12** | **Quotas & Self-Service Account Deletion:** `/dataset` displays remaining user dataset/byte quota; **Delete Account** modal requires `current_password` re-auth and wipes client session on completion. | Vitest component & modal tests. *(Verified Phase 7)* |
| **UX-AC-13** | **Responsive Analytics & Profitability Matrix (`FU-04`, `NF-12`, `FU-01`, `FU-02` — Phase 8):** Global Filter Bar collapses cleanly below `1280px`; Recharts trends/matrix maintain crisp aspect ratios without horizontal overflow across `1280px`/`768px`/`375px`; Data Health gauge & Lineage timeline display zero PII and exact reconciliation. | Vitest + Chrome responsive E2E tests. *(Planned Phase 8)* |
| **UX-AC-14** | **Ambiguous Mapping Confirmation & Sheet Picker (`NF-01`, `NF-02` — Phase 8B):** Non-standard CSV/Excel (`.xlsx`, `.xlsm`, `.xls`) headers open `ColumnMappingModal` requiring explicit user confirmation before upload proceeds; sheet dropdown lists worksheet names cleanly, clarifies `.xlsm` macros are ignored read-only, and surfaces `#REF!`/size/security errors clearly. | Vitest + Chrome upload E2E tests. |
| **UX-AC-15** | **V2/V3 Analytical Transparency (`NF-03`–`NF-07`, `FU-03`, `PF-01`–`PF-03`):** Profit Doctor/Insights/Recommendations avoid causal claims and recovery guarantees; Forward & Reverse Simulators show static-demand assumptions; True Profit blocks activation without extra expenses + double-count confirmation; Forecasting displays **`Experimental`** badge & baseline holdout comparison. | V2/V3 Vitest + Chrome tests. *(Planned Phases 9–10)* |

---

## 12. Design Trade-Offs, Risks, and Unresolved Decisions

### Trade-Offs & Flagged Alignments
- **Protected Routes via `react-router-dom` vs. Router-Free Tabs:** Adding `react-router-dom` (updating `docs/tech-stack.md`) provides clean URL-level route protection (`/login`, `/register`, `/dataset`, `/dashboard`, `/inspector`, `/profile`) and browser history support for authenticated workflows.
- **Region Bar Chart + Sortable State Table vs. US Choropleth Map:** Avoids extra geo/topojson dependencies and preserves legibility for small states (`DC`, `RI`, `DE`), at the trade-off of not having a visual US map in MVP.
- **Table-Local Search vs. Global Filter Bar:** Keeping keyword search inside `Loss & Product Inspector` avoids overloading global dashboard KPIs while allowing fast SKU/Order lookups (`page_size=50`).
- **Offline Password Recovery Notice:** Explicitly informing users on `/login` that local offline MVP uses host CLI password reset avoids broken "Forgot Password" links or false SMTP expectations.

### Risks & Mitigations
- **Browser Print-to-PDF Chart Clipping:** Fixed SVG container dimensions (`ResponsiveContainer` inside print-safe fixed-height wrappers) and `break-inside: avoid` CSS rules must be verified visually in Windows Chrome and Edge during implementation.
- **Filter Bar Density on Smaller Screens:** 9 global filter controls can feel cramped on laptops `< 1280px`; mitigated by grouping primary filters (`Date`, `Region`, `Category`, `Discount`, `Duplicate Mode`) in row 1 and secondary/collapsible filters in row 2 or a mobile filter drawer.

### Unresolved Decisions (Resolved / Deferred to Implementation)
1. **Pagination & State Table Placement (Resolved in `docs/api-database-design.md`):** Default `page_size = 50` (selectable `25 | 50 | 100`); `by_state` (`<= 49` rows) returns in `/dashboard` for a Dashboard State Drawer.
2. **`512 MB` Free-Tier Upload Cap Verification (Deferred to Implementation):** `CLOUD_512MB_DEMO` starts conservatively at `5 MB` (`10 MB` pending empirical `CLOUD-MEM-TEST-01` RSS measurement).

---

**Next Step:** Awaiting explicit user approval of `docs/ui-ux-design.md` before proceeding to **Step 9 — API and Database Design**.
