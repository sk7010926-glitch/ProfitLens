# ProfitLens – Comprehensive Risk-Based Testing Plan

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Phase:** Step 10 — Testing Plan  
**References:** `docs/project-rules.md`, `docs/data-quality.md`, `docs/requirements.md`, `docs/tech-stack.md`, `docs/architecture.md`, `docs/ui-ux-design.md`, `docs/api-database-design.md`  
**Execution Status:** **Phases 1–7 Tests Implemented & Passing** (`40` backend Pytest, `16` frontend Vitest, live isolated Chrome E2E verified per `phase-07-verification-report-r2.md`); **Phase 8, Phase 8B, V2 (`PF-01`/`PF-02`/`NF-03`–`07`/`FU-03`), V3 (`PF-03`), and Phase 11 Cloud Tests PLANNED ONLY.**

---

## 1. Testing Strategy

ProfitLens uses a **risk-based, multi-layer testing pyramid** prioritizing financial math correctness, data-integrity preservation, multi-user PostgreSQL/object-storage isolation, and container memory safety:

1. **Layer 1 — Pure Unit Tests (Fast, Deterministic):** Verify CSV encoding detection, cleaning normalizations, duplicate/collision flagging, zero-guarded KPI math, discount-tier aggregations, passphrase policy rules, and CSV formula-injection neutralization without network or database overhead.
2. **Layer 2 — PostgreSQL 16 Integration & API Contract Tests:** Execute **all** database, Alembic migration, authentication, email-verification, password-recovery, ownership (`401`/`403`/`404`), quota (`SELECT ... FOR UPDATE`), rate-limiting (`429`), CSRF/proxy-secret, and blob-deletion outbox tests against **real PostgreSQL 16** (Docker locally and `postgres:16` service container in GitHub Actions—never substituting SQLite for DB integration behavior).
3. **Layer 3 — Memory, Concurrency & Security Stress Tests:** Empirically measure peak process RSS (`psutil`/`tracemalloc`) for both `CLOUD_512MB_DEMO` (`5–10 MB` CSV + `19 MiB` Argon2id) and `CLOUD_2GB_PROD` (`25 MB` CSV + streaming exports) before permitting cloud promotion.
4. **Layer 4 — Frontend Component & State Tests (`Vitest` + RTL):** Test protected routing, auth/verification/reset flows, filter synchronization (`AbortController` + `requestSeq`), `401`/`403`/`404`/empty-filter/non-positive-sales states, disclaimers, and print layout classes.
5. **Layer 5 — Local Windows E2E & Online Staging Regression:** Verify single-command `npm run dev` on Windows (`concurrently`), Chrome/Edge/Safari host-only cookie behavior through Cloudflare Pages Functions `/api/*`, Render cold starts, and `Sample - Superstore.csv` SHA-256 immutability.

*(Notice: All test cases below represent planned verification specifications. None have been executed yet.)*

---

## 2. Testing Tools and Environments

| Scope | Tooling & Runtime | Target Environment |
| :--- | :--- | :--- |
| **Backend Unit & API** | `Pytest` + FastAPI `TestClient` (`httpx`) + `monkeypatch`/mock `EmailAdapter` & mock `BlobStore` | Local `backend/.venv` (`Python 3.13.7` Windows) & GitHub Actions Linux |
| **Backend DB & Migrations** | `Pytest` + `SQLAlchemy 2.x` + `Alembic` + **`PostgreSQL 16`** | Local Docker `postgres:16` & GitHub Actions `postgres:16` service |
| **Memory & Perf Profiling** | `Pytest` + `psutil` RSS sampler / `tracemalloc` + synthetic `5/10/25 MB` fixtures | Local Dev & `CLOUD_512MB_DEMO` container simulation |
| **Frontend Unit & UI** | `Vitest` + `@testing-library/react` + `@testing-library/jest-dom` + `jsdom` | `frontend/` (`Node v24.18.0` / `22.x`) |
| **E2E, Proxy & Browser Print** | Windows Edge / Chrome + Safari (macOS/iOS check if available) + Keyboard/AXE audit | `localhost:5173` (`Vite`) & Staging (`*.pages.dev` + Render + Neon + R2/Brevo) |
| **CI/CD Automation** | GitHub Actions | Triggered on Pull Requests & `main` branch pushes |

---

## 3. Requirements Traceability Matrix

| Spec Requirement / AC ID | Description Summary | Planned Test Case IDs |
| :--- | :--- | :--- |
| **FR-V1-01..03, VAL-01..07, DC-01..07, AC-01..03** | Built-in/CSV upload, encodings (`utf-8`, `utf-8-sig`, `cp1252`), `FAIL` vs `WARN`, ZIP/space/`_row_seq`/collision cleaning | `TC-VAL-01`–`TC-VAL-08` |
| **FR-V1-04..09, AC-04, AC-05** | KPI formulas, order vs line losses, duplicate toggle, `(Product ID, Product Name)` grouping, trends/breakdowns | `TC-KPI-01`–`TC-KPI-06` |
| **FR-V1-10, FR-V1-11, AC-06, AC-07, API-AC-03** | Unified `FilterState` parity across `/dashboard`, `/inspector` (`25|50|100`), `/export/csv`, `/export/json`; `Margin=N/A` zero-guards | `TC-KPI-05`, `TC-KPI-06`, `TC-EXP-01`–`TC-EXP-04` |
| **FR-V1-12..14, SEC-06, AC-11, AC-13, API-AC-01** | Register, `15–128` passphrase + offline blocklist, Argon2id, email verify (`POST`), forgot/reset password, profile, logout, CLI reset | `TC-AUTH-01`–`TC-AUTH-08` |
| **FR-V1-15, SEC-01, SEC-03, SEC-04, SEC-07, AC-08, AC-12, AC-14, API-AC-02** | Cross-user `401`/`403` isolation, CSRF, `X-Proxy-Secret`, host-only cookies, `429` rate limits, CSV formula safety, PII-free logs, raw CSV SHA-256 | `TC-SEC-01`–`TC-SEC-08` |
| **FR-V1-16, AC-15, DB-AC-01, DB-AC-02** | PostgreSQL 16 Alembic migrations, `SELECT ... FOR UPDATE` quotas, two-phase upload, failed delete retries, `DELETE /api/auth/account` outbox | `TC-DB-01`–`TC-DB-06` |
| **NFR-02, AC-16, MEM-TEST-01..04, CLOUD-MEM-TEST-01** | Upload `<= 5s`, query `<= 500ms`, upload bombs, `25 MB` & `512 MB` RSS bounds, LRU re-hydration, active-reader pins | `MEM-TEST-01`–`04`, `CLOUD-MEM-TEST-01`, `TC-RES-01`–`03` |
| **UX-AC-01..15, ERR-04** | Protected routes, auth/verify/reset/delete UI, race safety (`AbortController`/`requestSeq`), `401`/`403`/`404`/empty states, print, responsive & a11y, matrix/mapping/V2/V3 UI | `TC-FE-01`–`TC-FE-10` |
| **AC-17, AC-18 (`NF-12`, `FU-01`..`04`, `NF-01`, `NF-02`)** | Phase 8 Profitability Matrix, Data Health Score, Lineage & Responsive UI; Phase 8B Smart Column Mapping confirmation & `.xlsx` ZIP/XML bomb security | `TC-P8-01`–`TC-P8-04`, `TC-P8B-01`–`TC-P8B-04`, `MEM-TEST-EX-01` |
| **AC-09, AC-10 (`NF-03`..`07`, `PF-01`..`03`, `FU-03`)** | V2 Shared Insight/Recommendation/Simulation parity, MAD/IQR zero-MAD outliers, conditional True Profit double-count gate; V3 lightweight chronological forecasting vs baselines | `TC-V2-01`–`TC-V2-06`, `TC-V3-01`–`TC-V3-03`, `CLOUD-MEM-TEST-02` |
| **NFR-01, NFR-05** | Windows `npm run dev`, `cp313` wheels, Cloudflare Pages Function `/api/*` proxy, Neon wakeup & Render cold-start recovery | `TC-ENV-01`–`TC-ENV-04` |

---

## 4. Prioritized Test Cases (`PLANNED`)

### 4.1 Ingestion, Validation & Non-Destructive Cleaning (`Pytest`)

| Test ID | Priority | Scope & Scenario |
| :--- | :--- | :--- |
| `TC-VAL-01` | **P0** | Multi-encoding decoding (`utf-8`, `utf-8-sig` BOM, `cp1252` fallback emitting `WARN` on `Sample - Superstore.csv`; undecodable binary fails `422`). |
| `TC-VAL-02` | **P0** | File gate rejects non-`.csv` (`400`), `0`-byte file (`400`), `> MAX_UPLOAD_SIZE_MB` (`413`), missing required columns (`422`), and mismatched row column width (`422`) without leaving DB rows or temp/R2 artifacts. |
| `TC-VAL-03` | **P0** | Critical field `FAIL` checks: empty `Order ID`/`Product ID`/`Category`, unparseable `Order Date`, non-numeric `Sales`/`Profit`, `Discount < 0` or `Discount > 1` return `422` with `page=1, page_size=50` preview and `error_report` metadata. |
| `TC-VAL-09` | **P0** | Unlimited error detection, pagination & CSV export: datasets with `0`, `50`, `51`, `60`, `200`, and `5,000+` errors record all discoverable errors (`csv_row_number`, reliable `excel_row_number`, redacted `invalid_value`, `error_code`, `suggested_correction`), paginate (`50`/page) with zero gaps/duplicates, and stream formula-safe CSV downloads even for rejected uploads. |
| `TC-VAL-10` | **P0** | Multiline CSV row alignment & incomplete structural scan: multiline quoted fields preserve exact physical vs. Excel row numbers; jagged/malformed CSVs flag `validation_incomplete=true` with clear reason, protect ownership/quotas/expiry/rate-limits, and stay within `CLOUD_512MB_DEMO` RSS bounds. |
| `TC-VAL-04` | **P1** | Non-critical `WARN` substitutions: missing `Customer Name`/`City`/`Product Name` render `"Unknown"` cleanly; missing `Ship Date` yields `N/A` `Shipping Lead Time`; `Ship Date < Order Date` and `Sales <= 0` / `Quantity <= 0` emit `WARN` counts without dropping rows. |
| `TC-VAL-05` | **P0** | Cleaning accuracy on `Sample - Superstore.csv`: pads `438` 4-digit US ZIPs to 5 chars (`str`), normalizes `0xA0` & `16` trailing `Product Name` spaces, retains `9,994` rows. |
| `TC-VAL-06` | **P0** | Duplicate & `Row ID` handling: flags exact duplicate pair `Row ID 3406/3407` without deleting, preserves `7` split `(Order ID, Product ID)` pairs, assigns `_row_seq` when custom CSVs have missing/non-int/duplicate `Row ID`s (`WARN`). |
| `TC-VAL-07` | **P1** | Product collision flags detect `32` multi-name `Product ID`s and `16` multi-ID `Product Name`s on reference dataset. |
| `TC-VAL-08` | **P1** | Single-row valid CSV loads cleanly (`PASS`/`WARN`, `row_count = 1`) and `Country` never reads `Order ID` prefixes (`CA-`/`US-`). |

### 4.2 Mathematical KPI Accuracy, Inspector & Exports (`Pytest`)

| Test ID | Priority | Scope & Scenario |
| :--- | :--- | :--- |
| `TC-KPI-01` | **P0** | Unfiltered `Sample - Superstore.csv` (`duplicate_mode="include"`) dynamically matches ground truth (`0.01` tolerance): `Sales=$2,297,200.86`, `Profit=$286,397.02`, `Margin=12.47%`, `Unique Orders=5,009`, `Units=37,873`, `Loss Lines=1,871 (18.72%)`, plus `Total Loss Amount` and `Break-Even=65`. |
| `TC-KPI-02` | **P0** | Switching `duplicate_mode="exclude"` reduces row count by `1` on reference dataset and updates KPIs/trends/breakdowns dynamically. |
| `TC-KPI-03` | **P0** | Separates `loss_making_lines`, `orders_with_any_loss_line`, and `net_loss_making_orders` accurately on multi-line mixed-profit order fixtures. |
| `TC-KPI-04` | **P0** | Zero & negative denominator guards (`ERR-03`): zero-row filter `|F|=0` and net-negative sales slice (`Total Sales <= 0`, `Total Profit < 0`) return `profit_margin_pct = null` (never positive inverted `%`, `NaN`, or `500`), setting `contains_non_positive_rows = true`. |
| `TC-KPI-05` | **P0** | Grouping by `(Product ID, Product Name)` never merges distinct products sharing a `Product ID` in `/dashboard` or `/inspector`; `/inspector` rejects disallowed `sort_by` and `page_size` outside `{25, 50, 100}`. |
| `TC-KPI-06` | **P0** | Cross-component reconciliation (`AC-06`): applying multi-dimensional `FilterState` across `/dashboard`, `/inspector`, `/export/csv`, and `/export/json` yields identical totals and row counts. |
| `TC-EXP-01` | **P0** | CSV formula-injection guard: string cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` (e.g., `=CMD(...)`) export prefixed with `'`, while numeric negatives (`-12.06`) remain unquoted numeric decimals. |
| `TC-EXP-02` | **P1** | JSON summary export contains active `filter_echo`, KPI values, breakdown arrays, and mandatory order-line profit & observational discount disclaimers without internal paths/config. |
| `TC-EXP-03` | **P1** | Streaming unfiltered `/export/cleaned-csv` streams all cleaned rows (preserving `"06824"` leading ZIP zeros) only for the authenticated dataset owner. |
| `TC-EXP-04` | **P1** | Performance benchmark (`NFR-02`): `9,994`-row validation+cleaning finishes `<= 5s`, and filtered `/dashboard` query finishes `<= 500 ms` locally. |

### 4.3 Authentication, Verification, Recovery & Ownership (`Pytest` on PostgreSQL 16)

| Test ID | Priority | Scope & Scenario |
| :--- | :--- | :--- |
| `TC-AUTH-01` | **P0** | Modern passphrase policy (`15–128` chars): accepts all-lowercase multi-word passphrases with spaces (`"quiet river maple lantern"`) and `128`-char passphrases; rejects `<15` chars, `>128` chars, whitespace-only, single-char repeats, email/name/`"profitlens"` matches, and offline-blocklisted compromised passwords (`422`). |
| `TC-AUTH-02` | **P0** | Registration stores Argon2id PHC hash (`never plaintext`), handles duplicate email (`409`), sets `email_verified=false`, creates `24h` `SHA-256`-hashed token, and queues email via mock `EmailService`. |
| `TC-AUTH-03` | **P0** | Email verification security: `GET` with token does **not** verify (scanner safe); `POST /api/auth/verify-email` verifies once and rejects replay (`400`); unverified users receive `403 EMAIL_NOT_VERIFIED` on `/datasets/upload` & `/datasets/builtin`. |
| `TC-AUTH-04` | **P0** | Login returns uniform `401 INVALID_CREDENTIALS` for both unknown email and wrong password, executes dummy Argon2 verify on unknown emails, and sets host-only `HttpOnly; SameSite=Lax; Path=/api` cookie (`no Domain=`). |
| `TC-AUTH-05` | **P0** | Password recovery: `/forgot-password` always returns `200` (existing or non-existent email); `/reset-password` enforces `15m` expiry + single-use token + `15–128` policy and **revokes ALL `auth_sessions`** in Postgres. |
| `TC-AUTH-06` | **P0** | Profile & password change: `/profile` updates `full_name`; `/change-password` requires `current_password`, rejects `new == current`, updates hash, and revokes all *other* sessions. |
| `TC-AUTH-07` | **P1** | Logout revokes active session (`401` thereafter) and clears cookie; idle (`>120m`) & absolute (`>24h`) expired sessions return `401`. |
| `TC-AUTH-08` | **P1** | Local dev CLI (`cli.py reset-password`): prompts via hidden `getpass` (rejects CLI password arg), updates Argon2id hash, and revokes all `auth_sessions`. |

### 4.4 Security, Isolation, DB Outbox & Resource Limits (`Pytest` on PostgreSQL 16)

| Test ID | Priority | Scope & Scenario |
| :--- | :--- | :--- |
| `TC-SEC-01` | **P0** | Ownership isolation (IDOR): unauthenticated `/api/datasets/*` returns `401`; User B accessing, filtering, inspecting, exporting, or deleting User A's `dataset_id` returns `403 DATASET_ACCESS_DENIED`. |
| `TC-SEC-02` | **P0** | Built-in dataset isolation & immutability: User A and User B loading `Sample - Superstore.csv` get separate `dataset_id`s; original CSV keeps exact size (`2,287,806` bytes) and `SHA-256` hash. |
| `TC-SEC-03` | **P0** | CSRF & CORS: mutating requests missing `X-ProfitLens-Client: 1` or carrying disallowed `Origin` fail (`403`); CORS never uses `*` with credentials. |
| `TC-SEC-04` | **P0** | Proxy guard & prod cookie config: with `REQUIRE_PROXY_SECRET=true`, missing/wrong `X-Proxy-Secret` returns `403` (prevents `X-Forwarded-For` spoofing); `ENVIRONMENT=production` fails startup if `COOKIE_SECURE=false`. |
| `TC-SEC-05` | **P0** | PostgreSQL rate limits (`429` + `Retry-After`) & email circuit breaker: blocks `>5` failed logins/min, `>3` registrations/hr/IP, `>3` emails/hr, `>10` uploads/hr, and halts at `MAX_DAILY_EMAILS`. |
| `TC-SEC-06` | **P0** | Log privacy audit (`SEC-04`): capture logs across register/login/upload/error/403/delete and assert zero plaintext passwords, hashes, tokens, emails, `Customer Name`, `City`, `Postal Code`, or raw CSV rows. |
| `TC-DB-01` | **P0** | PostgreSQL 16 `alembic upgrade head` & `downgrade` verify clean schema, FKs, constraints, and indexes (`DB-AC-01`). |
| `TC-DB-02` | **P0** | Concurrent upload quota lock (`SELECT ... FOR UPDATE`): parallel upload attempts beyond `MAX_USER_DATASETS=3` or `MAX_USER_STORAGE_MB` reject excess with `409 QUOTA_EXCEEDED`. |
| `TC-DB-03` | **P0** | Two-phase upload & orphan sweep: simulated blob-upload failure leaves `'uploading'` row that orphan cleanup purges cleanly; no `'active'` phantom rows exist. |
| `TC-DB-04` | **P0** | Failed delete retry & account deletion (`DB-AC-02`): simulated R2 failure on `DELETE /api/datasets/{id}` marks `delete_failed`; `DELETE /api/auth/account` requires password, cascades DB, queues `pending_blob_deletions`, and clears on retry sweep. |
| `MEM-TEST-01` | **P0** | Baseline footprint: `Sample - Superstore.csv` loads with DataFrame memory `< 30 MB` and intermediate `raw_df` freed. |
| `MEM-TEST-02` | **P0** | `25 MB` (`~100k` rows) stress & streaming export on `LOCAL_DEV` / `CLOUD_2GB_PROD`: stays within `MAX_SINGLE_DF_MEMORY_MB = 300`, exports in `5,000`-row chunks with flat RSS, records observed peak RSS. |
| `MEM-TEST-03` | **P1** | LRU eviction & typed re-hydration: loading `3` datasets keeps RAM `<= 2` datasets & `<= MAX_CACHE_MEMORY_MB`; evicted 1st session reloads from R2/local blob with identical KPIs and 5-digit ZIP strings. |
| `MEM-TEST-04` | **P1** | Active-reader pin & wide-cell/bomb abort: `active_readers > 0` defers eviction (`pending_delete`); `>1 MB` cell, `>150k` rows, or `> MAX_SINGLE_DF_MEMORY_MB` aborts mid-parse (`413`/`422`) with zero orphaned temp/R2/DB rows. |
| `CLOUD-MEM-TEST-01` | **P0** | **Empirical `512 MB` Profile Verification:** Simulates `CLOUD_512MB_DEMO` (`5 MB` & `10 MB` CSV + `19 MiB` Argon2id + `2` concurrent analytics queries + streaming export) and measures real peak OS process RSS; must stay safely `< 512 MB` (target `< 400 MB`) before allowing `10 MB` on free tier. |
| `TC-RES-01` | **P1** | Semaphore concurrency saturation (`MAX_CONCURRENT_INGESTIONS=1`, `MAX_CONCURRENT_AUTH_HASHES`, `MAX_CONCURRENT_ANALYTICS`) degrades gracefully (`503 SERVICE_BUSY` + `Retry-After`) without crashing or corrupting state. |

### 4.5 Frontend, Accessibility, Print & Deployment Environments (`Vitest` + E2E)

| Test ID | Priority | Scope & Scenario |
| :--- | :--- | :--- |
| `TC-FE-01` | **P0** | `<ProtectedRoute>` redirects unauthenticated visits (`/dataset`, `/dashboard`, `/inspector`, `/profile`) to `/login`; rejects external `http://` / `//` `returnTo` values; no TOTP/passphrase-generator controls rendered in MVP. |
| `TC-FE-02` | **P0** | Auth UI flows: `/register` passphrase length feedback (`<15` blocked, spaces/all-lowercase `>=15` accepted), `/verify-email` `POST`-only confirm button, `/forgot-password` uniform alert, `/reset-password`, and **Logout** wiping `AuthContext`/`DatasetContext`/`FilterContext`. |
| `TC-FE-03` | **P0** | `/profile` updates `full_name`, rotates password, and `DeleteAccountModal` requires `current_password` re-auth and resets session; `/dataset` shows unverified banner (`403`) & user storage quota. |
| `TC-FE-04` | **P0** | Data quality & analytical honesty UI (`UX-AC-02..04`): displays `FAIL` vs `WARN` counts, Order-Line Profit disclaimer, observational Discount caption, separate Loss Lines vs Net Loss Orders vs Any-Loss Orders cards, and `(Product ID, Name)` `CollisionBadge`. |
| `TC-FE-05` | **P0** | Filter & async race safety (`UX-AC-05`): rapid filter toggles trigger `AbortController` and discard out-of-order late responses (`requestSeq`); table search (`300ms` debounce) scopes only Inspector table. |
| `TC-FE-06` | **P0** | Edge states (`UX-AC-06`, `UX-AC-10`): `|F|=0` empty state + **Reset Filters**; `Total Sales <= 0` renders `Margin = N/A` + non-positive notice; `401` redirects to `/login`; `403` alerts & clears stale `datasetId`; `404` offers 1-click reload; `>3s` cloud wake shows *"Waking server..."*. |
| `TC-FE-07` | **P1** | Inspector pagination (`25 | 50 | 100`, default `50`) resets to page `1` on filter changes and renders `POST` CSV/JSON download requests cleanly. |
| `TC-FE-08` | **P1** | Print-to-PDF CSS (`UX-AC-08`): `.no-print` hides tabs/filters/account controls; `.print-only` renders dataset metadata, active filters, and disclaimers; verified visually in Windows Chrome/Edge print preview. |
| `TC-FE-09` | **P1** | Responsive & WCAG 2.1 AA check: Desktop (`1280px`), Tablet (`768px`), Mobile (`375px` horizontal table wrapper, collapsed filter drawer), keyboard tab order, `:focus-visible`, `aria-sort`, `role="alert"`, `aria-live="polite"`. |
| `TC-ENV-01` | **P0** | Windows local dev (`npm run dev` with `concurrently`): starts FastAPI + Vite cleanly in one terminal, `Ctrl+C` terminates both processes cleanly without orphan listeners. |
| `TC-ENV-02` | **P0** | Python `3.13.7` (`cp313` `win_amd64` & Linux) `--only-binary :all:` wheel install check and Node `react@^18.3.1` peer check. |
| `TC-ENV-03` | **P0** | Cloudflare Pages Function `/api/*` proxy E2E (`*.pages.dev` staging): `Set-Cookie` host-only `Secure; HttpOnly; SameSite=Lax` persists across reloads and `POST` `10 MB` CSV upload/export streams cleanly within `10 ms` CPU / `128 MB` isolate bounds on Chrome, Edge, and Safari. |
| `TC-ENV-04` | **P1** | Online resiliency regression: Neon `5 min` auto-suspend wakeup query (`pool_pre_ping`) succeeds transparently; Render `15 min` spin-down wakes cleanly (`~60s`) with R2 datasets still accessible afterward. |

### 4.6 Planned Extension Test Suites (`Phase 8`, `Phase 8B`, `V2`, `V3` — Not Yet Implemented)

| Test ID | Phase | Priority | Scope & Acceptance Verification |
| :--- | :--- | :--- | :--- |
| `TC-P8-01` | Phase 8 | **P0** | **Profitability Matrix (`NF-12`):** Quadrant classification & 2D matrix totals reconcile identically against `/dashboard` product groups under `FilterState`; points capped cleanly (`<= 250`). |
| `TC-P8-02` | Phase 8 | **P0** | **Data Health Score (`FU-01`):** Computes deterministic weighted `0–100` sub-scores from existing `validation_summary` & `cleaning_summary` without re-scanning CSV or altering raw warning counts. |
| `TC-P8-03` | Phase 8 | **P1** | **Data Lineage (`FU-02`):** `metadata.json` & `/api/datasets/{id}` + `export/json` trace SHA-256 input fingerprint, stage counts, and `filter_echo` cleanly with zero customer PII. |
| `TC-P8-04` | Phase 8 | **P0** | **Responsive Analytical UI (`FU-04`):** Chrome verification at `1280px`, `768px`, and `375px` confirms mobile filter drawer, Recharts responsiveness, zero horizontal overflow, and clean `@media print`. |
| `TC-P8B-01` | Phase 8B | **P0** | **Smart Column Mapping (`NF-01`):** `/inspect-columns` identifies renamed headers, flags ambiguous mappings (`score < 0.7`), redacts PII preview cells/logs, and rejects uploads bypassing explicit user confirmation (`422`). |
| `TC-P8B-02` | Phase 8B | **P0** | **Excel Format, Security & Parity (`NF-02`):** Accepts multi-sheet `.xlsx`, `.xlsm` (`read_only=True, data_only=True, keep_vba=False` without macro execution), and `.xls` (`xlrd on_demand=True`), normalizing to UTF-8 CSV while preserving leading 5-digit ZIP zeros and yielding identical KPI totals across `CSV / XLSX / XLSM / XLS`; rejects encrypted `.xls`, signature-spoofed workbooks, VBA/unexpected `.bin` in `.xlsx`, ZIP/XML/cell bombs (`413`), XXE/external links, and financial `#REF!`/`#DIV/0!` formula error cells (`422`). |
| `MEM-TEST-EX-01` | Phase 8B | **P0** | **Excel RSS Budget (`NF-02`):** Measures peak RSS on multi-MB `.xlsx`, `.xlsm`, and `.xls` workloads under `CLOUD_512MB_DEMO` (`openpyxl read_only=True` / `xlrd on_demand=True` + resource release prior to Pandas load) and verifies peak RSS remains safely `< 512 MB`. |
| `TC-V2-01` | V2 | **P0** | **Shared Insights & Profit Doctor (`NF-03`, `FU-03`):** Single `DiagnosticInsightEngine` emits identical evidence metrics across `loss_diagnosis` and `driver_insight` with strictly observational (zero-causal) text. |
| `TC-V2-02` | V2 | **P1** | **Statistical Anomalies (`NF-06`):** Modified Z-score (`MAD > 0`) and `IQR` fallback (`MAD == 0`, `n >= 12`) detect outlier lines/months read-only without deleting rows or failing on zero-MAD discount slices. |
| `TC-V2-03` | V2 | **P0** | **Forward & Reverse Simulator Parity (`PF-01`, `NF-07`):** `0%` discount cap produces exact `$0.00` delta (`AC-09`); `abs(Forward(Reverse(target)) - target) <= 0.01`; `Discount = 1.0` & infeasible targets return clean responses (`ERR-03`). |
| `TC-V2-04` | V2 | **P0** | **Recommendations & Profit Recovery (`PF-02`, `NF-05`):** Ranked review candidates match filtered loss exposure and call `SimulationEngine` for conditional static-demand delta estimates without guaranteed-recovery claims. |
| `TC-V2-05` | V2 | **P0** | **Conditional True Profit Gate (`NF-04`):** Rejects (`422`) attempts to run without additional expense data or with `confirm_expenses_not_already_deducted=false`, blocks COGS fabrication on Superstore, and applies incremental expenses cleanly when confirmed. |
| `TC-V3-01` | V3 | **P0** | **Chronological Split & Minimum History (`PF-03`):** Rejects/warns gracefully when `< 18` contiguous monthly points exist; verifies holdout split has zero future data leakage (`AC-10`). |
| `TC-V3-02` | V3 | **P0** | **Lightweight Baselines & Metrics (`PF-03`):** Compares pure-NumPy Exponential Smoothing vs `Seasonal Naive` and `Trailing Moving Average` using zero-guarded `MAE`/`RMSE`/`sMAPE` and surfaces `experimental: true`. |
| `CLOUD-MEM-TEST-02` | V3 | **P0** | **V3 `512 MB` Profile RSS Gate (`D-05`):** Measures peak RSS executing V3 lightweight forecasting alongside active `SessionStore` under `CLOUD_512MB_DEMO` (`< 512 MB`, zero heavy `scipy` OOM risk). |

---

## 5. Selected Reference Test Inputs & Expected Outputs

| Test Case | Input Fixture / Action | Expected System Output |
| :--- | :--- | :--- |
| `TC-KPI-01` | `POST /api/datasets/builtin` → `POST /dashboard` (no filters, `duplicate_mode="include"`) | `row_count=9994`, `total_sales=2297200.86`, `total_order_line_profit=286397.02`, `profit_margin_pct=12.47`, `unique_orders=5009`, `units_sold=37873`, `loss_making_lines=1871`. |
| `TC-KPI-04` | Custom CSV where filtered slice has `Sales = -120.00`, `Profit = -45.00` | `200 OK`, `contains_non_positive_rows=true`, `profit_margin_pct=null` (UI shows `N/A`), **never** `+37.5%`. |
| `TC-EXP-01` | CSV row with `Customer Name = "=HYPERLINK(\"http://evil\")"`, `Profit = -12.06` | Exported CSV cell reads `'=HYPERLINK("http://evil")` while `Profit` exports `-12.06` without `'`. |
| `TC-AUTH-01` | `password = "summer garden bicycle"` (`21` chars, all lowercase + spaces) vs `"Password123!"` (`12` chars) vs `"correct horse battery staple"` (if in blocklist) | `21`-char passphrase → `201 Created`; `12`-char password → `422 PASSWORD_POLICY_FAILED`; blocklisted passphrase → `422 PASSWORD_POLICY_FAILED`. |
| `TC-SEC-01` | User B calls `POST /api/datasets/<user_a_id>/export/csv` with valid session + CSRF header | `403 DATASET_ACCESS_DENIED`, zero bytes streamed, `FORBIDDEN_ACCESS` logged with opaque IDs only. |

---

## 6. Pass/Fail Criteria

- **Case Pass:** Actual HTTP status, JSON schema, numerical values (`<= 0.01` currency/percent rounding tolerance), database state, blob storage state, UI DOM assertions, and log contents match expected outputs with zero unhandled exceptions or console errors.
- **Case Fail:** Any KPI mismatch `> 0.01`, unhandled `500`, cross-user data leak, un-neutralized CSV formula cell, PII/secret found in logs, stale filter race overwrite, OOM exit (`137`), or failed Alembic migration.

---

## 7. Test Dataset and Fixture Strategy

- **Protected Reference Fixture:** `backend/data/Sample - Superstore.csv` opened **strictly read-only**; `SHA-256` hash (`2,287,806` bytes) verified before and after the entire test suite (`AC-08`).
- **Synthetic Test Fixtures (generated in `backend/tests/fixtures/` during implementation, never modifying `backend/data/`):**
  - `valid_utf8.csv`, `valid_utf8_bom.csv`, `valid_cp1252.csv`
  - `missing_columns.csv`, `bad_row_width.csv`, `invalid_discount_range.csv`, `invalid_dates.csv`
  - `warnings_unknown_and_dates.csv`, `negative_sales_returns.csv`, `duplicate_row_ids.csv`
  - `product_collisions.csv`, `formula_injection.csv`, `single_row.csv`
  - `stress_5mb.csv` (`~20k` rows), `stress_10mb.csv` (`~40k` rows), `stress_25mb.csv` (`~100k` rows), `bomb_1mb_cell.csv`

---

## 8. Security and Performance Testing

- **Security Suite:** Automated `Pytest` tests covering OWASP ASVS essentials relevant to MVP: Argon2id verification + dummy unknown-email timing balance, host-only `HttpOnly; SameSite=Lax; Secure` cookie attributes, `X-ProfitLens-Client: 1` + `Origin` CSRF checks, `X-Proxy-Secret` anti-spoofing, `POST`-only email verification tokens, single-use `15m` reset tokens, IDOR across all dataset/export endpoints, rate limiting (`429`), CSV formula sanitization, and log scrubbing (`SEC-04`).
- **Performance & Memory Gate:** Automated timings confirm `<= 5s` load and `<= 500 ms` filtered query on `Sample - Superstore.csv`; **`CLOUD-MEM-TEST-01`** empirically determines whether `5 MB` or `10 MB` is the safe upper `MAX_UPLOAD_SIZE_MB` ceiling for `512 MB` containers before online launch.

---

## 9. Defect Severity and Reporting Standards

| Severity | Definition | Release Impact |
| :--- | :--- | :--- |
| **S1 — Critical / Blocker** | Security breach (IDOR, auth bypass, PII/secret in logs, missing CSRF), wrong KPI math, data corruption, `Sample - Superstore.csv` mutation, or `512 MB` OOM crash. | **Blocks MVP release**; must fix & add regression test. |
| **S2 — High** | Broken upload/export flow, failed Alembic migration, orphaned R2 blobs after delete, UI filter desync, or broken host-only cookie on Cloudflare proxy. | **Blocks MVP release**. |
| **S3 — Medium** | Non-blocking UI layout overlap on tablet/mobile, unclear warning message, print pagination split inside card. | Must fix or document workaround prior to release. |
| **S4 — Low** | Minor copy polish or cosmetic alignment issue with zero functional/a11y impact. | Can defer cleanly to backlog. |

**Bug Report Standard:** Every logged defect must record `Test ID`, `Environment/Profile` (`LOCAL_DEV` / `CLOUD_512MB` / `CI`), `Steps to Reproduce`, `Expected vs. Actual Result`, `Request ID` / sanitized console output (no PII/secrets), and `Severity`.

---

## 10. Test Execution Sequence (Implementation Phase)

1. **Preflight Environment Check:** Verify `Python 3.13` wheels (`--only-binary :all:`), `React 18` peer tree, and PostgreSQL 16 service startup (`TC-ENV-01`, `TC-ENV-02`).
2. **Backend Static & Unit Suite:** Run lint/schema checks + `TC-VAL-*`, `TC-KPI-*`, `TC-EXP-01..02`.
3. **PostgreSQL 16 Integration & Security Suite:** Run `alembic upgrade head` + `TC-AUTH-*`, `TC-SEC-*`, `TC-DB-*`.
4. **Memory & Concurrency Benchmark Gate:** Execute `MEM-TEST-01..04` + `CLOUD-MEM-TEST-01` + `TC-RES-01`.
5. **Frontend Unit & Build Suite:** Run `Vitest` (`TC-FE-01..07`) + `npm --prefix frontend run build`.
6. **Local Windows & Print E2E:** Test full user workflow via `npm run dev` on Chrome/Edge (`TC-FE-08`, `TC-FE-09`, `TC-ENV-01`).
7. **Cloud Staging Smoke & Proxy Cookie Verification:** Deploy staging branch (`Cloudflare Pages` + `Render` + `Neon` + `Brevo` + `R2`/`ephemeral`) and run `TC-ENV-03`, `TC-ENV-04`, and `Sample - Superstore.csv` checksum check.

---

## 11. MVP Release-Readiness Criteria

ProfitLens MVP is **Release-Ready** only when **all** gates pass:
- `100%` of **P0** tests (`TC-VAL`, `TC-KPI`, `TC-EXP`, `TC-AUTH`, `TC-SEC`, `TC-DB`, `TC-FE`, `TC-ENV`, `MEM-TEST`, `CLOUD-MEM-TEST-01`) pass in CI and staging with **0 open S1/S2 defects**.
- `backend/data/Sample - Superstore.csv` SHA-256 checksum matches original (`2,287,806` bytes).
- Empirical `CLOUD-MEM-TEST-01` RSS measurement verifies chosen `CLOUD_512MB_DEMO` upload limit fits safely below `512 MB` (or deployment uses a verified `1–2 GB` instance).
- End-to-end host-only `HttpOnly; Secure; SameSite=Lax` cookie, email verification (`POST`), password recovery, and filtered CSV/JSON/Print exports are verified live on staging.

---

## 12. Remaining Risks and Implementation-Time Verification Requirements

- **Remaining Unverified Pre-Implementation Risks:**
  1. Actual peak RSS under `CLOUD_512MB_DEMO` (`~310–365 MB` planning estimate) must be measured via `CLOUD-MEM-TEST-01` to lock the safe free-tier upload ceiling (`5 MB` vs `10 MB`).
  2. Exact prebuilt `cp313` Windows/Linux wheels (`psycopg[binary,pool]`, `argon2-cffi`, `pandas`, `numpy`) and React `18.3.x` peer compatibility remain unverified until dependency installation.
  3. Cloudflare Pages Function streaming proxy latency/memory on Render `~60s` cold starts and Brevo no-custom-domain inbox placement must be verified on live staging (`TC-ENV-03`, `TC-ENV-04`).
- **Pre-Development Readiness:** All planning phases (Dataset Validation, SRS, Tech Stack, Architecture, UI/UX, API & Database Design, and Testing Plan) are now complete, consistent, and ready for **Step 11 — Project Initialization & MVP Implementation** upon explicit approval.

---

**Next Step:** Awaiting explicit user approval of the scope corrections and `docs/testing-plan.md` before beginning project initialization or implementation.
