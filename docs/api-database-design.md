# ProfitLens – API and Database Design Specification

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Phase:** Step 9 — API and Database Design  
**References:** `docs/project-rules.md`, `docs/data-quality.md`, `docs/requirements.md`, `docs/tech-stack.md`, `docs/architecture.md`, `docs/ui-ux-design.md`  
**Status:** Design Specification for Review & Approval (no database file created; no dependencies installed; no code generated)

---

## 1. API Design Strategy and Rationale

### Architectural & Contract Principles
- **Resource-Oriented HTTP/JSON REST:** All routes live under `/api` and use Pydantic v2 schemas for strict typed validation (`SEC-05`) and predictable JSON errors (`ERR-01`).
- **`POST` Query Pattern for Complex Filter Payloads:** Dashboard snapshots, paginated inspector queries, and filtered exports accept an identical `FilterRequest` JSON body via `POST` rather than long URL query strings.
  - **Why:** Prevents URL-length truncation when selecting many `states[]` (`49` jurisdictions) or `sub_categories[]`, eliminates multi-value query-array parsing quirks, guarantees exact schema parity across `/dashboard`, `/inspector`, `/export/csv`, and `/export/json` (`AC-06`), and enforces `Origin` + `X-ProfitLens-Client: 1` CSRF validation on every analytical/export action.
  - **Read-Only `GET` Endpoints:** Health checks, session bootstrap (`/api/auth/me`), dataset listing/metadata, and the unfiltered `/export/cleaned-csv` stream use `GET` with zero side effects.
- **Resolving Step 8 Deferred Decisions:**
  1. **Pagination (`page_size`):** Default `page_size = 50`; server allows discrete enum values `25 | 50 | 100` (`422` otherwise) so arbitrarily large page sizes cannot spike memory/serialization.
  2. **State Breakdown Placement:** Returned inside the atomic `/dashboard` response as `by_state` (`<= 49` jurisdiction rows, `< 6 KB`), enabling the Dashboard's sortable State Breakdown Drawer without an extra round-trip.

---

## 2. Complete Endpoint Inventory

### 2.1 MVP (V1) Endpoints

| Domain | Method | Path | Auth & Guard | Purpose & Status Codes |
| :--- | :--- | :--- | :--- | :--- |
| **System** | `GET` | `/api/health` | Public | Fast liveness & runtime `max_upload_size_mb` check (no DB/storage I/O) (`200`) |
| **System** | `GET` | `/api/ready` | Public | PostgreSQL (`SELECT 1`) + blob-store readiness probe (`200`, `503`) |
| **Auth** | `POST` | `/api/auth/register` | Public + Proxy/CSRF + Rate Limit | Register (`email_verified=false`), queue `24h` verify email (`201`, `403`, `409`, `422`, `429`) |
| **Auth** | `POST` | `/api/auth/verify-email` | Public + Proxy/CSRF | Consume `24h` single-use verification token via `POST` (`200`, `400`, `403`) |
| **Auth** | `POST` | `/api/auth/resend-verification` | Public/Auth + Proxy/CSRF + Rate Limit | Resend `24h` verification link; uniform `200` (`200`, `403`, `429`) |
| **Auth** | `POST` | `/api/auth/login` | Public + Proxy/CSRF + Rate Limit | Verify Argon2id hash & set host-only session cookie (`200`, `401`, `403`, `422`, `429`) |
| **Auth** | `POST` | `/api/auth/forgot-password` | Public + Proxy/CSRF + Rate Limit | Send `15m` reset link; always uniform `200` (`200`, `403`, `429`) |
| **Auth** | `POST` | `/api/auth/reset-password` | Public + Proxy/CSRF + Rate Limit | Consume `15m` reset token, validate `15–128` passphrase, revoke ALL `auth_sessions` (`200`, `400`, `403`, `422`, `429`) |
| **Auth** | `POST` | `/api/auth/logout` | Proxy/CSRF | Revoke active `auth_session` & expire host-only cookie (`200`, `403`) |
| **Auth** | `GET` | `/api/auth/me` | `current_user` (`401`) | Return profile, `email_verified` & quota usage (`200`, `401`) |
| **Auth** | `PATCH` | `/api/auth/profile` | `current_user` + Proxy/CSRF | Update `full_name` (`200`, `401`, `403`, `422`) |
| **Auth** | `POST` | `/api/auth/change-password` | `current_user` + Proxy/CSRF + Rate Limit | Verify `current_password`, set `new_password`, revoke other sessions (`200`, `401`, `403`, `422`, `429`) |
| **Auth** | `DELETE` | `/api/auth/account` | `current_user` + Re-Auth + Proxy/CSRF | Verify `current_password`, cascade DB & queue R2 deletions (`200`, `401`, `403`, `422`) |
| **Datasets** | `GET` | `/api/datasets` | `current_user` | List active datasets & byte quota owned by `current_user` (`200`, `401`) |
| **Datasets** | `POST` | `/api/datasets/builtin` | `verified_user` + Proxy/CSRF | Load user-owned session of `Sample - Superstore.csv` (`201`, `401`, `403`, `409`, `500`) |
| **Datasets** | `POST` | `/api/datasets/upload` | `verified_user` + Proxy/CSRF + Rate Limit | Stream, validate, clean & store CSV within tier & quota limits (`201`, `400`, `401`, `403`, `409`, `413`, `422`, `429`) |
| **Datasets** | `GET` | `/api/datasets/{dataset_id}` | `owned_dataset` | Fetch metadata, quality report & `filter_bounds` (`200`, `401`, `403`, `404`) |
| **Datasets** | `DELETE` | `/api/datasets/{dataset_id}` | `owned_dataset` + Proxy/CSRF | Mark `pending_delete` & delete owned dataset + linked report (`200`, `401`, `403`, `404`) |
| **Datasets** | `GET` | `/api/datasets/error-reports` | `current_user` | List active validation error reports & quota owned by `current_user` (`200`, `401`) |
| **Datasets** | `GET` | `/api/datasets/error-reports/{report_id}` | `owned_error_report` + Rate Limit | Fetch grouped error summary + paginated error rows (`50`/page default) (`200`, `401`, `403`, `404`, `429`) |
| **Datasets** | `GET` | `/api/datasets/error-reports/{report_id}/download` | `owned_error_report` + Rate Limit | Stream complete formula-safe CSV error report (`200`, `401`, `403`, `404`, `429`) |
| **Datasets** | `DELETE` | `/api/datasets/error-reports/{report_id}` | `owned_error_report` + Proxy/CSRF | Delete owned validation error report & blobs (`200`, `401`, `403`, `404`) |
| **Analytics** | `POST` | `/api/datasets/{dataset_id}/dashboard` | `owned_dataset` + Proxy/CSRF | Atomic KPI + trends + category/region/state/segment/ship/discount snapshot (`200`, `401`, `403`, `404`, `422`, `503`) *(Implemented Phase 6)* |
| **Analytics** | `POST` | `/api/datasets/{dataset_id}/inspector` | `owned_dataset` + Proxy/CSRF | Server-paginated `loss_lines`, `net_loss_orders`, or `product_groups` (`200`, `401`, `403`, `404`, `422`, `503`) *(Implemented Phase 6)* |
| **Analytics** | `POST` | `/api/datasets/{dataset_id}/matrix` | `owned_dataset` + Proxy/CSRF | **Profitability Matrix (`NF-12`, Planned Phase 8):** 4-quadrant Sales × Margin product classifications & 2D Dimension Matrix (`200`, `401`, `403`, `404`, `422`, `503`) |
| **Exports** | `POST` | `/api/datasets/{dataset_id}/export/csv` | `owned_dataset` + Proxy/CSRF | Stream formula-safe filtered `.csv` attachment (`200`, `401`, `403`, `404`, `422`) *(Implemented Phase 6)* |
| **Exports** | `POST` | `/api/datasets/{dataset_id}/export/json` | `owned_dataset` + Proxy/CSRF | Download filtered `.json` summary + `FU-02` lineage (`200`, `401`, `403`, `404`, `422`) *(Implemented Phase 6; lineage additive Phase 8)* |
| **Exports** | `GET` | `/api/datasets/{dataset_id}/export/cleaned-csv` | `owned_dataset` | Stream full unfiltered cleaned `.csv` attachment (`200`, `401`, `403`, `404`) *(Implemented Phase 6)* |

### 2.2 Extension Endpoints (`Phase 8B` & `V2-A` Implemented; `V2-B`/`V2-C`/`V3` Planned — Saved History Excluded)

| Phase / Tier | Method | Path | Guard | Purpose & Status Codes |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 8B (`NF-01`, `NF-02`, Implemented)** | `POST` | `/api/datasets/inspect-columns` | `verified_user` + Proxy/CSRF + Rate Limit | Probe `.csv`/`.xlsx`/`.xlsm`/`.xls` headers, sheets (`NF-02`), candidate mapping confidence & ambiguities (`NF-01`), PII-redacted sample rows (`200`, `400`, `403`, `413`, `422`, `429`) |
| **Phase 8B (`NF-01`, `NF-02`, Implemented)** | `POST` | `/api/datasets/upload` *(extended multipart)* | `verified_user` + Proxy/CSRF + Rate Limit | Optional `sheet_name` & user-confirmed `column_mapping` JSON feeding canonical validation/cleaning (`201`, `400`, `401`, `403`, `409`, `413`, `422`, `429`) |
| **V2-A (`NF-03`, `FU-03`, `NF-06`, Implemented)** | `POST` | `/api/datasets/{dataset_id}/insights` | `owned_dataset` + Proxy/CSRF | Shared `DiagnosticInsightEngine`: Profit Doctor (`loss_diagnosis`), Business Insights (`driver_insight`), & Statistical Anomalies (`anomaly` via MAD/IQR) (`200`, `401`, `403`, `404`, `422`, `503`) |
| **V2-B/C (`PF-02`, `NF-05`, Planned)** | `POST` | `/api/datasets/{dataset_id}/recommendations` | `owned_dataset` + Proxy/CSRF | Shared `RecommendationRecoveryEngine`: ranked non-causal review candidates + static-volume recovery estimates (`200`, `401`, `403`, `404`, `422`, `503`) |
| **V2 (`PF-01`)** | `POST` | `/api/datasets/{dataset_id}/simulate/discount` | `owned_dataset` + Proxy/CSRF | Forward What-If discount-cap simulation (`SimulationEngine`) (`200`, `401`, `403`, `404`, `422`, `503`) |
| **V2 (`NF-07`)** | `POST` | `/api/datasets/{dataset_id}/simulate/reverse` | `owned_dataset` + Proxy/CSRF | Inverse target margin `%` / target profit solver (`SimulationEngine` parity) (`200`, `401`, `403`, `404`, `422`, `503`) |
| **V2 (`NF-04` Conditional)** | `POST` | `/api/datasets/{dataset_id}/true-profit` | `owned_dataset` + Proxy/CSRF | Adjusted profit using mapped cost columns OR incremental expenses + mandatory `confirm_expenses_not_already_deducted=true` (`200`, `400`, `401`, `403`, `404`, `422`, `503`) |
| **V3 (`PF-03`, V3 `FU-03`)** | `POST` | `/api/datasets/{dataset_id}/forecast` | `owned_dataset` + Proxy/CSRF | Lightweight NumPy/Pandas monthly forecasting + Seasonal Naive / Moving Average baselines (`>= 18m` check, `experimental: true`) (`200`, `400`, `401`, `403`, `404`, `422`, `503`) |

---

## 3. Request and Response Contracts with Examples

### 3.1 Shared `FilterState` Request Schema
Used identically by `/dashboard`, `/inspector`, `/export/csv`, and `/export/json` (`pydantic` `extra="forbid"`):

```json
{
  "date_from": "2014-01-03",
  "date_to": "2017-12-30",
  "regions": ["West", "East"],
  "states": [],
  "categories": ["Furniture"],
  "sub_categories": [],
  "segments": [],
  "ship_modes": [],
  "discount_min": 0.0,
  "discount_max": 0.8,
  "profit_sign": "all",
  "duplicate_mode": "include"
}
```

- **Field Validation Rules:**
  - `date_from`, `date_to`: optional ISO `YYYY-MM-DD`; if both provided, `date_from <= date_to` (`422` otherwise).
  - `discount_min`, `discount_max`: float `0.0 <= min <= max <= 1.0`.
  - `profit_sign`: enum `"all" | "profitable" | "break_even" | "loss_making"`.
  - `duplicate_mode`: enum `"include" | "exclude"` (`"include"` default).

### 3.2 Authentication & Profile Contracts

#### `POST /api/auth/register` (`201 Created`)
```json
// Request
{
  "email": "analyst@company.com",
  "full_name": "Retail Analyst",
  "password": "quiet river maple lantern"
}

// Response (201) + Set-Cookie: profitlens_session=<opaque>; HttpOnly; SameSite=Lax; Path=/api (Secure in prod; NO Domain=)
{
  "user": {
    "id": "b7c9e2b4-2d1a-4b1e-9a4b-6f5d2c1b0a10",
    "email": "analyst@company.com",
    "full_name": "Retail Analyst",
    "email_verified": false,
    "created_at": "2026-12-02T16:25:00Z"
  },
  "verification_sent": true
}
```

#### `POST /api/auth/login` (`200 OK`) & `GET /api/auth/me` (`200 OK`)
- Request: `{ "email": "analyst@company.com", "password": "quiet river maple lantern" }`.
- Response (`200`): `{ "user": { "id": "...", "email": "...", "full_name": "...", "email_verified": true, "created_at": "..." } }`.
- Failure (`401`): `{ "code": "INVALID_CREDENTIALS", "message": "Invalid email or password.", "details": [] }`.

#### `POST /api/auth/verify-email`, `/forgot-password`, `/reset-password` & `DELETE /api/auth/account`
- `POST /api/auth/verify-email`: `{ "token": "..." }` → `200 { "message": "Email verified successfully." }`.
- `POST /api/auth/forgot-password`: `{ "email": "analyst@company.com" }` → always `200 { "message": "If an account exists for that email, a reset link has been sent." }`.
- `POST /api/auth/reset-password`: `{ "token": "...", "new_password": "..." }` → verifies `15m` token, validates passphrase, updates hash, revokes ALL user `auth_sessions` → `200 { "message": "Password reset complete. Please sign in." }`.
- `DELETE /api/auth/account`: `{ "current_password": "..." }` → cascades user DB rows, queues R2 deletions in `pending_blob_deletions`, clears cookies → `200 { "message": "Account permanently deleted." }`.

#### `PATCH /api/auth/profile` (`200 OK`) & `POST /api/auth/change-password` (`200 OK`)
- `PATCH /api/auth/profile` request: `{ "full_name": "Senior Retail Analyst" }` → `200 { "user": { ... } }`.
- `POST /api/auth/change-password` request: `{ "current_password": "...", "new_password": "..." }` → `200 { "message": "Password updated. Other active sessions were signed out.", "revoked_other_sessions": 1 }`.

#### `POST /api/auth/logout` (`200 OK`)
- Response (`200`, expires `profitlens_session` cookie): `{ "message": "Signed out successfully." }`.

### 3.3 Dataset Ingestion & Metadata Contracts

#### `POST /api/datasets/builtin` & `POST /api/datasets/upload` (`201 Created`)
- `upload` accepts `multipart/form-data` with field `file` (`.csv`, `<= 25 MB`).

```json
{
  "dataset_id": "4f8e0a12-71c3-43f9-b532-2e6d0d5e9114",
  "source_type": "builtin",
  "display_name": "Sample - Superstore.csv",
  "validation_status": "WARN",
  "encoding_used": "cp1252",
  "parse_time_ms": 142,
  "row_count": 9994,
  "cleaning_summary": {
    "postal_codes_padded": 438,
    "whitespace_cells_normalized": 16,
    "non_breaking_spaces_replaced": 0,
    "missing_text_defaulted_unknown": 0,
    "missing_ship_date_rows": 0,
    "row_id_warnings": 0,
    "exact_business_duplicate_pairs": 1,
    "exact_business_duplicate_rows_flagged": 1,
    "split_order_product_pairs": 7,
    "product_id_multi_name_count": 32,
    "product_name_multi_id_count": 16,
    "non_positive_sales_or_qty_rows": 0,
    "ship_before_order_rows": 0,
    "before_after": {
      "rows_before": 9994,
      "rows_after": 9994,
      "rows_deleted": 0
    }
  },
  "warnings": [
    {
      "code": "ENCODING_FALLBACK_CP1252",
      "severity": "WARN",
      "message": "Decoded using Windows-1252 (cp1252) fallback and normalized to UTF-8."
    }
  ],
  "filter_bounds": {
    "date_min": "2014-01-03",
    "date_max": "2017-12-30",
    "discount_min": 0.0,
    "discount_max": 0.8,
    "regions": ["Central", "East", "South", "West"],
    "states": ["Alabama", "Arizona", "..."],
    "categories": ["Furniture", "Office Supplies", "Technology"],
    "sub_categories": ["Accessories", "Appliances", "..."],
    "segments": ["Consumer", "Corporate", "Home Office"],
    "ship_modes": ["First Class", "Same Day", "Second Class", "Standard Class"]
  }
}
```
*(Numeric counts in examples illustrate schema shape; live responses always compute dynamically from the active dataset.)*

### 3.4 Atomic Dashboard Snapshot (`POST /api/datasets/{dataset_id}/dashboard`)

- Request: `{ "filters": <FilterState>, "trend_granularity": "monthly" }` (`"monthly" | "yearly"`).
- Response (`200 OK`):

```json
{
  "dataset_id": "4f8e0a12-71c3-43f9-b532-2e6d0d5e9114",
  "filter_echo": { "...": "..." },
  "row_count": 2121,
  "contains_non_positive_rows": false,
  "kpis": {
    "total_sales": 741999.80,
    "total_order_line_profit": 18451.27,
    "profit_margin_pct": 2.49,
    "total_loss_amount": 60924.05,
    "unique_orders": 1764,
    "units_sold": 8028,
    "aov": 420.63,
    "simple_mean_discount_pct": 17.39,
    "break_even_lines": 18,
    "loss_making_lines": 714,
    "loss_making_line_rate_pct": 33.66,
    "orders_with_any_loss_line": 620,
    "orders_with_any_loss_rate_pct": 35.15,
    "net_loss_making_orders": 512,
    "net_loss_making_order_rate_pct": 29.02
  },
  "trends": [
    { "period": "2014-01", "sales": 6242.52, "profit": 805.47, "profit_margin_pct": 12.90, "orders": 20 }
  ],
  "by_category": [
    { "category": "Furniture", "sales": 741999.80, "profit": 18451.27, "profit_margin_pct": 2.49, "loss_amount": 60924.05, "avg_discount_pct": 17.39, "line_count": 2121 }
  ],
  "by_sub_category": [ "..." ],
  "by_region": [ "..." ],
  "by_state": [ "..." ],
  "by_segment": [ "..." ],
  "by_ship_mode": [
    { "ship_mode": "Standard Class", "sales": 0.0, "profit": 0.0, "profit_margin_pct": null, "avg_lead_time_days": 5.01, "line_count": 0 }
  ],
  "by_discount_tier": [
    { "tier_label": "0%", "discount_min": 0.0, "discount_max": 0.0, "sales": 0.0, "profit": 0.0, "profit_margin_pct": null, "loss_line_count": 0, "line_count": 0, "loss_line_rate_pct": null }
  ],
  "by_product": [
    { "product_id": "TEC-MA-10000418", "product_name": "Cubify CubeX 3D Printer Double Head Print", "category": "Technology", "sub_category": "Machines", "has_id_collision": false, "has_name_collision": false, "line_count": 1, "units_sold": 3, "total_sales": 4499.98, "total_profit": -6599.98, "profit_margin_pct": -146.67, "avg_discount_pct": 50.0, "loss_line_count": 1 }
  ],
  "disclaimers": {
    "profit_scope": "All profit values reflect order-line profit from transaction records, not company-wide Net P&L (excludes COGS breakdown, fixed OpEx, marketing, payroll, and taxes).",
    "discount_causality": "Discount-tier comparisons show observed historical association only; correlation does not prove causation."
  }
}
```
- **Zero-Guard Contract (`ERR-03`):** Whenever `total_sales <= 0` or any rate/average denominator is `0` (`row_count == 0`, `unique_orders == 0`), the API returns `null` (rendered `"N/A"` in UI)—never `NaN`, `Infinity`, or `500`.

### 3.5 Server-Paginated Inspector (`POST /api/datasets/{dataset_id}/inspector`)
- Request:
```json
{
  "view": "product_groups",
  "search": "Table",
  "sort_by": "total_profit",
  "sort_dir": "asc",
  "page": 1,
  "page_size": 50,
  "filters": { "...": "..." }
}
```
- `view` enum: `"loss_lines" | "net_loss_orders" | "product_groups"`.
- `sort_by`: strictly allowlisted per view (prevents arbitrary column injection/errors).
- Response (`200 OK`): `{ "view": "product_groups", "page": 1, "page_size": 50, "total_items": 185, "total_pages": 4, "items": [ { "product_id": "FUR-TA-...", "product_name": "...", "has_id_collision": true, "has_name_collision": false, "line_count": 12, "units_sold": 45, "total_sales": 12500.00, "total_profit": -3420.15, "profit_margin_pct": -27.36, "avg_discount_pct": 31.2 } ] }`.

### 3.6 Planned Extension Contracts (`Phase 8`, `Phase 8B`, `V2`, `V3` — Not Yet Implemented)
- **Additive Dataset Detail Fields (`FU-01`, `FU-02` — Phase 8):**
  - `data_health`: `{ "overall_score": 96.4, "grade": "Strong", "sub_scores": { "completeness": 100.0, "encoding_hygiene": 95.0, "key_integrity": 92.5, "domain_validity": 98.0 }, "note": "Measures structural data quality only, not profitability." }`
  - `lineage`: `[{ "stage": "ingest|mapping|cleaning|export", "timestamp": "...", "source_sha256": "...", "sheet_name": null, "rows_in": 9994, "rows_out": 9994, "summary": {...} }]` *(PII-free)*.
- **Profitability Matrix (`POST /api/datasets/{id}/matrix` — `NF-12`, Phase 8):** Request `{ "filters": <FilterState>, "sales_threshold": null, "margin_threshold_pct": 0.0, "limit": 250 }` -> `{ "thresholds": { "sales": 450.0, "margin_pct": 0.0 }, "quadrant_counts": { "stars": ..., "bleeders": ..., "niche": ..., "drag": ... }, "points": [...], "matrix_2d": [...] }`.
- **Smart Mapping Probe (`POST /api/datasets/inspect-columns` — `NF-01`/`NF-02`, Phase 8B):** Accepts `.csv`, `.xlsx`, `.xlsm`, or `.xls` multipart file (+ optional `sheet_name`) -> `{ "file_format": "xlsx|xlsm|xls|csv", "sheets": ["Orders"], "selected_sheet": "Orders", "source_columns": [...], "required_columns": [...], "suggested_mapping": { "Order ID": "Order_Ref", ... }, "confidence": { "Order ID": 0.94 }, "ambiguous_fields": ["Order Date"], "missing_required_columns": [...], "formula_errors_detected": [...], "requires_confirmation": true, "sample_rows": [...] }`.
- **Shared V2 Contracts (Phase 9):**
  - `POST .../insights` -> `{ "findings": [{ "id": "...", "kind": "loss_diagnosis|driver_insight|anomaly", "severity": "critical|warning|info", "title": "...", "observation": "...", "metrics": {...} }], "disclaimers": {...} }`
  - `POST .../recommendations` -> `{ "items": [{ "rank": 1, "target_scope": "...", "observed_loss_usd": ..., "hypothetical_cap_pct": 20.0, "estimated_profit_delta_usd": ..., "assumptions": [...], "disclaimer": "Estimated exposure under static demand; not guaranteed." }] }`
  - `POST .../simulate/discount` & `POST .../simulate/reverse` -> Shared `{ "baseline_kpis": ..., "projected_kpis": ..., "delta_profit": ..., "solved_discount_cap_pct": ..., "feasible": true|false, "assumptions": [...] }` (`AC-09` guarded).
  - `POST .../true-profit` -> Requires `{ "filters": <FilterState>, "expense_mode": "mapped_columns|incremental_overhead", "fixed_overhead_usd": 0.0, "payment_fee_pct": 0.0, "ad_spend_usd": 0.0, "confirm_expenses_not_already_deducted": true }` (rejects `false` or unmapped cost requests with `422`).
- **V3 Forecasting (`POST .../forecast` — `PF-03`, Phase 10):** Request `{ "filters": <FilterState>, "horizon_months": 6, "holdout_months": 6 }` -> `{ "experimental": true, "sufficient_history": true, "min_months_required": 18, "metrics": { "model": { "mae": ..., "rmse": ..., "smape": ... }, "seasonal_naive": {...}, "moving_average": {...} }, "beats_baselines": true|false, "series": [...] }` (returns clean insufficient-history notice when `< 18` monthly buckets).

### 3.7 Standardized Error Response Schema (`ERR-01`)
```json
{
  "code": "VALIDATION_FAILED",
  "message": "CSV upload rejected due to critical validation errors.",
  "details": [
    { "row": 18, "column": "Discount", "issue": "Value 1.50 outside valid range [0, 1]." }
  ],
  "request_id": "req_9f18c4a2b7"
}
```

---

## 4. Authentication and Authorization Contracts

### 4.1 Modern Passphrase Policy (`SEC-06`, Aligned Across Docs)
Evaluated deterministically in `auth_service.validate_password(password, email, full_name)`:
1. **Length Bounds:** `15 <= len(password) <= 128` characters (also check UTF-8 byte length reasonable, `<= 512` bytes). No mandatory uppercase, lowercase, digit, or symbol composition rules; spaces inside passphrases are allowed.
2. **Quality & Context Rules:** Reject strings containing only whitespace (`password.strip() == ""`), single-character repetition (`len(set(password)) <= 1`), the user's normalized email/local-part (`>= 4` chars), `full_name` tokens (`>= 4` chars), or `"profitlens"` (case-insensitive substring match).
3. **Offline Compromised/Common Password Check:** Reject if `password.lower().strip()` matches a bundled offline blocklist file (`backend/app/core/common_passwords.txt` — top `10,000+` commonly leaked/compromised passwords shipped in the repository for 100% offline enforcement).
4. **Password Rotation Guard:** On `/api/auth/change-password`, reject if `new_password == current_password`.

### 4.2 Host-Only Cookie, Proxy Secret, CORS, CSRF & Rate-Limit Contract
- **Host-Only Session Cookie (`profitlens_session`):**
  - Attributes: `HttpOnly=True`, `SameSite="lax"`, `Path="/api"`, `Max-Age = AUTH_ABSOLUTE_TTL_HOURS * 3600` (`86400s`), and **no `Domain=` attribute** (strictly host-only cookie bound to the proxy/origin host—never shared across sibling subdomains!).
  - `Secure` flag: `COOKIE_SECURE = False` allowed only when `ENVIRONMENT == "development"`; when `ENVIRONMENT == "production"`, startup **requires HTTPS** and forces `COOKIE_SECURE = True` (failing fast if misconfigured).
- **CORS & Shared-Proxy Guard (`SEC-01`):** `allow_origins` strictly lists configured frontend origin(s) (`http://localhost:5173`, `https://<app>.pages.dev`), `allow_credentials=True`, `allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"]`, `allow_headers=["Content-Type", "X-ProfitLens-Client"]`. When `REQUIRE_PROXY_SECRET=true` (cloud behind Cloudflare Pages Functions), incoming `/api/*` requests must carry `X-Proxy-Secret` matching `TRUSTED_PROXY_SECRET` (`403` otherwise), allowing safe extraction of `CF-Connecting-IP` / `X-Forwarded-For` without client IP spoofing!
- **CSRF Middleware / Dependency (`verify_csrf`):** Runs on all `POST`, `PATCH`, `PUT`, and `DELETE` requests:
  1. Verifies `X-ProfitLens-Client == "1"` header is present (`403 CSRF_HEADER_MISSING` otherwise).
  2. Verifies `Origin` (or `Referer` host fallback when `Origin` is absent) matches an allowed origin (`403 CSRF_ORIGIN_REJECTED` otherwise).
- **PostgreSQL-Backed Rate Limiting & Timing Defense:**
  - Sliding-window / bucketed counters stored in PostgreSQL `rate_limit_buckets` enforce: `3` registrations/hr & `10`/day per IP; `5` failed logins/min per `(ip, email)`; `3` verification/forgot-password emails/hr; `10` uploads/hr/user; and global daily email circuit breaker (`MAX_DAILY_EMAILS = 80 | 250`) → `429 TOO_MANY_REQUESTS` + `Retry-After`.
  - Unknown-email logins execute a dummy `argon2.verify()` (`MAX_CONCURRENT_AUTH_HASHES` semaphore) to keep failure latency uniform.

### 4.3 Ownership & Email Verification Dependencies
- **`get_current_user`:** Reads `profitlens_session` cookie → hashes with `SHA-256` → queries PostgreSQL `auth_sessions JOIN users` → verifies `user.is_active == TRUE`, `revoked_at IS NULL`, `now() < expires_at`, and `now() - last_seen_at <= 120m` → updates `last_seen_at` (throttled `>= 60s`). Failure clears cookie and raises `401`.
- **`require_verified_user`:** Wraps `get_current_user` and enforces `user.email_verified == TRUE` (`403 EMAIL_NOT_VERIFIED` otherwise) on `/api/datasets/upload` and `/api/datasets/builtin`.
- **`require_owned_dataset(dataset_id, current_user)`:** Queries PostgreSQL `dataset_sessions` for `dataset_id`:
  - Missing, `'uploading'`, `'pending_delete'`, `'delete_failed'`, or expired → `404 SESSION_NOT_FOUND`.
  - `dataset.owner_user_id != current_user.id` → logs `FORBIDDEN_ACCESS` (`user_id`, `dataset_id`, zero PII) and raises `403 DATASET_ACCESS_DENIED`.

---

## 5. Database Schema and ER Diagram (PostgreSQL 16+)

Primary database: **PostgreSQL 16+** (**Neon** in cloud; local Docker/Postgres 16 in dev & CI integration tests).  
**Migration Boundary Decision:** Completed **Alembic `001_initial_mvp` and `002_validation_error_reports`** satisfy **Phases 1–8, Phase 8B, V2, and V3 with ZERO additional database migrations required**:
- `NF-02` Excel uploads convert safely to canonical UTF-8 CSV during staging (`encoding_used='utf-8'`, existing `dataset_sessions` CHECK constraints preserved).
- `FU-01` Data Health Score, `FU-02` Lineage Manifest, and `NF-01` Confirmed Column Mapping persist cleanly inside the per-dataset `metadata.json` blob sidecar alongside `cleaned.csv.gz`.
- Saved Analysis History (`analysis_runs`) is explicitly excluded from scope per owner directive (*"Do not introduce Saved History or other unapproved features"*).

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : "has"
    USERS ||--o{ EMAIL_VERIFICATION_TOKENS : "verifies"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "resets"
    USERS ||--o{ DATASET_SESSIONS : "owns"

    USERS {
        UUID id PK
        TEXT email UK "Normalized lowercase, max 254"
        TEXT full_name "1-100 chars"
        TEXT password_hash "Argon2id PHC"
        BOOLEAN email_verified "Default false"
        BOOLEAN is_active "Default true"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    AUTH_SESSIONS {
        UUID id PK
        TEXT token_hash UK "Hex SHA-256"
        UUID user_id FK "-> users.id CASCADE"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ last_seen_at
        TIMESTAMPTZ expires_at
        TIMESTAMPTZ revoked_at "Nullable"
    }

    DATASET_SESSIONS {
        UUID dataset_id PK
        UUID owner_user_id FK "-> users.id CASCADE"
        TEXT source_type "'builtin' | 'upload'"
        TEXT display_name
        TEXT encoding_used "'utf-8' | 'utf-8-sig' | 'cp1252'"
        INTEGER row_count
        BIGINT compressed_size_bytes
        TEXT blob_key "R2/local key"
        TEXT status "'uploading'|'active'|'pending_delete'|'delete_failed'"
        INTEGER retry_count
        TIMESTAMPTZ next_retry_at
        TIMESTAMPTZ last_accessed_at
        TIMESTAMPTZ expires_at
    }

    PENDING_BLOB_DELETIONS {
        UUID id PK
        TEXT blob_key UK
        INTEGER retry_count
        TIMESTAMPTZ next_retry_at
        TIMESTAMPTZ created_at
    }
```

### Canonical PostgreSQL DDL (`Alembic 001_initial_mvp`)

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE,
    full_name VARCHAR(100) NOT NULL CHECK (length(btrim(full_name)) BETWEEN 1 AND 100),
    password_hash TEXT NOT NULL,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE auth_sessions (
    id UUID PRIMARY KEY,
    token_hash CHAR(64) NOT NULL UNIQUE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL
);

CREATE TABLE email_verification_tokens (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE password_reset_tokens (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE dataset_sessions (
    dataset_id UUID PRIMARY KEY,
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_type VARCHAR(16) NOT NULL CHECK (source_type IN ('builtin', 'upload')),
    display_name VARCHAR(255) NOT NULL CHECK (length(btrim(display_name)) BETWEEN 1 AND 255),
    encoding_used VARCHAR(16) NOT NULL CHECK (encoding_used IN ('utf-8', 'utf-8-sig', 'cp1252')),
    row_count INTEGER NOT NULL CHECK (row_count >= 1),
    compressed_size_bytes BIGINT NOT NULL DEFAULT 0 CHECK (compressed_size_bytes >= 0),
    blob_key VARCHAR(512) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'uploading'
        CHECK (status IN ('uploading', 'active', 'pending_delete', 'delete_failed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_accessed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE pending_blob_deletions (
    id UUID PRIMARY KEY,
    blob_key VARCHAR(512) NOT NULL UNIQUE,
    retry_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rate_limit_buckets (
    bucket_key VARCHAR(128) PRIMARY KEY,
    count INTEGER NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);

-- Alembic 002_validation_error_reports
CREATE TABLE validation_error_reports (
    report_id UUID PRIMARY KEY,
    owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dataset_id UUID NULL REFERENCES dataset_sessions(dataset_id) ON DELETE SET NULL,
    source_type VARCHAR(16) NOT NULL CHECK (source_type IN ('builtin', 'upload')),
    display_name VARCHAR(255) NOT NULL CHECK (length(btrim(display_name)) BETWEEN 1 AND 255),
    validation_status VARCHAR(16) NOT NULL CHECK (validation_status IN ('PASS', 'WARN', 'FAIL')),
    validation_incomplete BOOLEAN NOT NULL DEFAULT FALSE,
    incomplete_reason TEXT NULL,
    total_errors INTEGER NOT NULL CHECK (total_errors >= 0),
    affected_rows INTEGER NOT NULL CHECK (affected_rows >= 0),
    compressed_size_bytes BIGINT NOT NULL DEFAULT 0 CHECK (compressed_size_bytes >= 0),
    blob_key VARCHAR(512) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'pending_delete', 'delete_failed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);
```

---

## 6. Database Access-Layer Decision and Justification

*(Superseding Step 9's local-only `sqlite3` selection following the online PostgreSQL pivot)*

| Criterion | **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]`** (**Selected**) | Raw `sqlite3` / Raw `psycopg` Strings |
| :--- | :--- | :--- |
| **Online & Local Parity** | Targets **Neon PostgreSQL 16** in cloud and **PostgreSQL 16 (Docker/local)** in dev & GitHub Actions integration tests—eliminating SQLite-vs-Postgres dialect drift (`%s` vs `?`, `TIMESTAMPTZ`, `UUID`, `FOR UPDATE`). | Requires maintaining dual SQL dialects manually or losing SQLite parity. |
| **Python `3.13` Binary Support** | `psycopg[binary,pool]` ships official `cp313` wheels on both Windows and Linux without MSVC build tools. | N/A |
| **Serverless Neon Resilience** | Built-in `pool_pre_ping=True`, `pool_recycle=300`, and typed `Alembic` transactional DDL migrations. | Manual reconnect and schema-diff tracking. |

**Final Decision:** Adopt **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]`** with **PostgreSQL 16+** as primary database for production, local integration testing, and CI (`postgres:16` service container). *(Pure DB-free unit tests remain runnable without Postgres.)*

---

## 7. Constraints, Indexes, Transactions, and Migration Strategy

### Indexes
- `users(email)` & `auth_sessions(token_hash)` & `email_verification_tokens(token_hash)` & `password_reset_tokens(token_hash)`: unique indexes for fast token/email lookups.
- `CREATE INDEX idx_auth_sessions_user_id ON auth_sessions(user_id);`
- `CREATE INDEX idx_dataset_sessions_owner_status ON dataset_sessions(owner_user_id, status, last_accessed_at);` (fast quota sums, user listing, and LRU eviction).
- `CREATE INDEX idx_dataset_sessions_cleanup ON dataset_sessions(status, expires_at, next_retry_at);`
- `CREATE INDEX idx_val_reports_owner_status ON validation_error_reports(owner_user_id, status, created_at);`
- `CREATE INDEX idx_val_reports_cleanup ON validation_error_reports(status, expires_at, next_retry_at);`
- `CREATE INDEX idx_pending_blob_deletions_retry ON pending_blob_deletions(next_retry_at);`

### Transactions & Atomic Concurrency Controls
- **Quota Reservation (`SELECT ... FOR UPDATE`):** Before admitting an upload, transaction locks the user row (`SELECT id FROM users WHERE id = :uid FOR UPDATE`), checks `COUNT(*)` (`< 3`) and `SUM(compressed_size_bytes) + estimated <= MAX_USER_STORAGE_MB`, and inserts `'uploading'` atomically.
- **Account Deletion Outbox:** Copies user `blob_key`s into `pending_blob_deletions`, revokes sessions, and deletes `users` (`CASCADE`) in one PostgreSQL transaction before invoking R2 deletes.
- **Migrations (`Alembic`):** `alembic upgrade head` runs in CI/CD pre-deploy before container rollout; every migration script is tested forward/rollback against PostgreSQL 16 in CI.

---

## 8. Dataset, Auth Lifecycle, Retention & Backup Specifications

1. **Auth & Token Retention:** Idle sessions expire at `120m`; absolute sessions expire at `24h`. Verification tokens expire at `24h` (`POST`-only); reset tokens expire at `15m` and revoke all `auth_sessions`. Revoked/expired tokens & sessions older than `7 days` are pruned periodically.
2. **DB ↔ R2 Deletion Recovery & Orphan Cleanup:** Transient R2 delete failures keep rows in `'delete_failed'` or `pending_blob_deletions` with exponential backoff retries (`next_retry_at`); `'uploading'` rows older than `15m` (crashed uploads) are swept and any partial R2 key removed; an R2 bucket `7-day` expiration lifecycle rule acts as final orphan defense.
3. **Backups & Monitoring:** Neon PITR (`6h` Free / `7–30d` Paid) + scheduled encrypted `pg_dump` backup action; `/api/health` (liveness) + `/api/ready` (`SELECT 1` + R2 `HeadBucket` readiness).

---

## 9. Error Handling and Security Requirements

| Code | HTTP Status | Trigger Condition |
| :--- | :--- | :--- |
| `MALFORMED_CSV` / `INVALID_TOKEN` | `400` | Invalid `.csv`, empty file, expired/used email verify or reset token |
| `AUTH_REQUIRED` / `AUTH_SESSION_EXPIRED` / `INVALID_CREDENTIALS` | `401` | Missing/expired cookie (`401` wipes client contexts); wrong email or password (uniform message) |
| `CSRF_FAILED` / `PROXY_AUTH_FAILED` / `EMAIL_NOT_VERIFIED` / `DATASET_ACCESS_DENIED` | `403` | Bad `Origin`/`X-ProfitLens-Client`/`X-Proxy-Secret`; unverified upload attempt; cross-user `dataset_id` |
| `SESSION_NOT_FOUND` | `404` | Owned `dataset_id` expired, deleted, or missing |
| `EMAIL_ALREADY_EXISTS` / `QUOTA_EXCEEDED` | `409` | Duplicate email; user dataset count (`3`) or storage MB cap reached |
| `UPLOAD_TOO_LARGE` | `413` | Exceeds tier upload size (`5–10 MB` demo / `25 MB` prod) |
| `VALIDATION_FAILED` / `PASSWORD_POLICY_FAILED` | `422` | CSV critical errors, invalid filters/page_size, or `15–128` / compromised password failure |
| `TOO_MANY_REQUESTS` | `429` | Auth, registration, email, or upload rate limit / global daily email cap hit |
| `INTERNAL_ERROR` / `SERVICE_UNAVAILABLE` | `500` / `503` | Unexpected failure or DB/readiness/concurrency busy (`Retry-After`) |

---

## 10. API and Database Acceptance Criteria

| ID | Criterion | Verification Method |
| :--- | :--- | :--- |
| **API-AC-01** | **Auth, Modern Passphrase Policy, Email Verification & Reset:** `/register` accepts valid `15–128` char passphrases without symbol/case rules, blocks compromised/context passwords (`422`), sends `24h` verification (`POST`-only, blocks unverified uploads `403`), sends `15m` reset links (uniform `200`, revokes all `auth_sessions`), and enforces uniform `401` + `429` limits. | Pytest PostgreSQL auth & email mock tests (`AUTH-TEST-01`, `03`). |
| **API-AC-02** | **Ownership, Proxy Secret, CSRF & Host-Only Cookies:** All `/api/datasets/*` endpoints enforce `401`/`403`; cross-origin/missing-header/missing-proxy-secret requests fail (`403`); production sets `Secure; HttpOnly; SameSite=Lax` cookies with **no `Domain=`** attribute. | Pytest multi-user IDOR, proxy & CSRF suite (`AUTH-TEST-02`, `04`). |
| **API-AC-03** | **Atomic Dashboard, Zero-Guards & Filter Parity:** `/dashboard`, `/inspector`, `/export/csv`, and `/export/json` share `FilterState`, reconcile identically (`AC-06`), guard zero denominators (`null`), and enforce `page_size` in `{25, 50, 100}`. | Pytest KPI, pagination & export tests. |
| **DB-AC-01** | **PostgreSQL Constraints, Migrations & Integration Tests:** `alembic upgrade head` passes cleanly on PostgreSQL 16; `SELECT ... FOR UPDATE` prevents quota races; `DELETE /api/auth/account` cascades rows and queues `pending_blob_deletions`. | Pytest against PostgreSQL 16 container (`AUTH-TEST-05`). |
| **DB-AC-02** | **Outbox Deletion Retry & Orphan Cleanup:** Transient blob-delete failures transition to `delete_failed` / `pending_blob_deletions` and clear on sweep; stalled `'uploading'` rows (`> 15m`) are purged cleanly. | Pytest storage outbox & recovery tests. |

---

## 11. Design Risks, Trade-Offs, and Implementation-Time Verification Requirements

- **Pages Function Proxy Trade-Off:** Using `frontend/functions/api/[[path]].js` achieves true `$0` host-only same-origin cookies without buying a domain, while proxied responses still count against Render's `5 GB/mo` bandwidth and `15m` cold-start (`~60s`) behavior; upgrading later to `app.<domain>` + `api.<domain>` eliminates the extra hop cleanly.
- **`512 MB` Profile Uncertainty:** Peak RSS under `CLOUD_512MB_DEMO` (`~310–365 MB` unverified estimate for `5–10 MB` CSV) **must be verified empirically via `CLOUD-MEM-TEST-01`** before enabling `10 MB` uploads on `512 MB` containers.
- **No-Domain Email Branding:** Using `Brevo` Free (`300/day`) works without a custom domain (`Resend` sandbox cannot email arbitrary public users without one), at the trade-off of Brevo footer branding and shared-domain spam sensitivity.

### Implementation-Time Verification Requirements
1. **Binary Wheel & Dependency Verification:** Confirm `pip install --only-binary :all:` for `psycopg[binary,pool]`, `sqlalchemy`, `alembic`, `argon2-cffi`, `boto3`, `email-validator`, `pandas`, `numpy` on `Python 3.13` (`Windows` + `Linux`), and `react@^18.3.1` + `react-router-dom` + `recharts` peer checks.
2. **PostgreSQL 16 CI Integration Suite:** Run `AUTH-TEST-01`–`05`, `API-AC-01`–`03`, `DB-AC-01`–`02`, and `MEM-TEST-01`–`04` against real PostgreSQL 16 (`postgres:16` service container).
3. **Runtime `512 MB` Memory & Cloud Proxy Cookie Audit:** Run `CLOUD-MEM-TEST-01` RSS measurement, verify Cloudflare Pages Function Web Stream passthrough on CSV upload/export, verify `X-Proxy-Secret` enforcement, and verify host-only `HttpOnly; Secure; SameSite=Lax` cookies on Chrome, Edge, and Safari.

---

**Next Step:** Awaiting explicit user approval of all updated planning documents before proceeding to **Step 10 — Testing Plan**.
