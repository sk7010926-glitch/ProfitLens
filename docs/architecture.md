# ProfitLens – System Architecture Design

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Phase:** Step 7 — System Architecture  
**References:** `docs/project-rules.md`, `docs/data-quality.md`, `docs/requirements.md`, `docs/tech-stack.md`  
**Status:** Architecture Specification for Review & Approval (no directories created, no dependencies installed, no code generated)

---

## 1. Architecture Recommendation and Rationale

### Candidate Approaches Evaluated

| Approach | Summary | Evaluation Against ProfitLens Requirements | Verdict |
| :--- | :--- | :--- | :--- |
| **Option A: Server-Rendered Monolith** (`FastAPI + Jinja2`) | Python renders HTML templates directly. | Weak fit for interactive multi-filter React dashboards, dynamic Recharts SVG charts, and `frontend/` isolation in `docs/project-rules.md`. | Rejected |
| **Option B: Modular Client-Server Monolith** (`React/Vite SPA` + `Layered FastAPI Service`) | Clear separation between `frontend/` UI and `backend/` REST API + modular Python services. | Simplest architecture satisfying `project-rules.md` (`frontend/` vs `backend/`), `npm run dev` (`concurrently`), `<= 500 ms` local queries, single-source-of-truth KPI math, and clean seams for V2 SQLite & V3 Forecasting. | **Selected** |
| **Option C: Distributed / Worker-Queue Architecture** (`FastAPI + Celery + Redis + Postgres`) | Separate async job workers, message broker, and external DB daemon. | Unnecessary operational complexity on Windows for `<= 25 MB` (`~10k–100k` rows) local CSVs; breaks zero-setup offline simplicity. | Rejected |

### Core Rationale
- **Single Source of Truth for Business Math:** All CSV validation, cleaning, filtering, KPI formulas (`Section 11` of `docs/requirements.md`), order-vs-line loss calculations, and exports execute in the Python backend (`backend/`). The React frontend (`frontend/`) never duplicates aggregation logic—guaranteeing dashboard KPIs, charts, tables, and exported reports always reconcile (`AC-06`).
- **Simple Local Monolith:** A single-process FastAPI server (`uvicorn --workers 1` in V1) paired with a React/Vite SPA provides fast local HTTP/JSON communication (`NFR-05`) with zero cloud or broker overhead.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TB
    User["User Browser (Chrome / Edge on Windows)"]

    subgraph FE["frontend/ - React + Vite SPA + Pages Proxy (Cloudflare Pages / localhost:5173)"]
        UI["Auth (/login, /register, /verify-email, /forgot-password, /reset-password, /profile) + Protected Workspace"]
        State["React Contexts (AuthContext, DatasetContext, FilterContext)"]
        Print["Print-to-PDF View (@media print CSS)"]
        Proxy["Same-Origin /api Reverse Proxy (Vite dev / Cloudflare Pages Function + X-Proxy-Secret)"]
        UI --> State
        State --> Proxy
        UI --> Print
    end

    subgraph BE["backend/ - FastAPI Modular Monolith (Render / Railway / 127.0.0.1:8000)"]
        API["API Router + Host-Only Cookie/CSRF/Proxy/Ownership Guards"]
        Auth["Auth & Session Service (Argon2id, Email Tokens, Rate Limit)"]
        Ingest["Ingestion & Schema Validation Service (FAIL vs WARN)"]
        Clean["Non-Destructive Cleaning & Flagging Service"]
        Engine["Unified Filter & Analytics Engine (KPIs, Charts, Tables)"]
        Export["Safe Export Service (CSV Formula Guard + JSON Summary)"]
        Session["Session & Blob Store Manager (RAM LRU + DatasetBlobStore + Outbox Sync)"]
        Email["EmailService (Brevo / Resend / Console Dev)"]
        Logger["Structured PII-Free JSON Logger (stdout in cloud / logs/ locally)"]

        API --> Auth
        API --> Ingest
        Ingest --> Clean
        Clean --> Session
        API --> Engine
        Engine --> Session
        API --> Export
        Export --> Engine
        Auth --> Email
        Auth --> Logger
        Ingest --> Logger
        Clean --> Logger
        Export --> Logger
    end

    subgraph Storage["Durable & Local Storage Boundaries"]
        RawData[("backend/data/Sample - Superstore.csv (Read-Only)")]
        DB[("PostgreSQL 16+ (Neon Prod / Local Postgres Dev+CI via SQLAlchemy + Alembic)")]
        Blobs[("Cloudflare R2 Private Bucket (Prod) / backend/tmp/ (Local Dev)")]
        LogOut[("Cloud stdout / backend/logs/ (Structured Audit Logs, No PII)")]
    end

    subgraph Extensions["Planned Extension Seams (Phase 8B, V2 & V3 — Saved History Excluded)"]
        P8B["Phase 8B: Smart Column Mapping & Secure Excel (.xlsx) Stage"]
        V2Ins["V2 Shared Insight Engine (Profit Doctor + Insights + MAD/IQR Anomalies)"]
        V2Rec["V2 Shared Recommendation & Recovery Engine"]
        V2Sim["V2 Shared Simulation Engine (What-If + Reverse Profit) + Conditional True Profit"]
        V3Fcst["V3 Lightweight Experimental Forecasting & Baselines (512 MB Safe)"]
    end

    User --> UI
    Proxy -->|"HTTPS /api + Host-Only Cookie"| API
    Auth <--> DB
    Ingest -->|"Read-Only Open"| RawData
    Session <--> DB
    Session <--> Blobs
    Logger --> LogOut
    P8B -.->|"Confirmed 21-Col CSV Stage"| Ingest
    Engine -.->|"Phase 8B"| P8B
    Engine -.->|"V2 Seam"| V2Ins
    Engine -.->|"V2 Seam"| V2Rec
    Engine -.->|"V2 Seam"| V2Sim
    V2Sim -.->|"Hypothetical Deltas"| V2Rec
    Engine -.->|"V3 Seam"| V3Fcst
```

---

## 3. Component and Module Responsibilities

### 3.1 Frontend (`frontend/`)
- **Routing, Auth State & Protected Shell (`react-router-dom`):** Manages `AuthContext` (`currentUser`, email-verified flag, auth bootstrap via `GET /api/auth/me`, login/register/verify-email/forgot-password/reset-password/logout/account-delete actions) and wraps workspace routes (`/dataset`, `/dashboard`, `/inspector`, `/profile`) in `<ProtectedRoute>`, redirecting unauthenticated visits to `/login` (rejecting non-relative `returnTo` targets).
- **Same-Origin Reverse Proxy (`frontend/functions/api/[[path]].js` & `vite.config.js`):** In local dev, Vite proxies `/api/*` → `127.0.0.1:8000`. In zero-cost online deployment (`*.pages.dev`), a Cloudflare Pages Function streams `/api/*` requests via Web Streams (`ReadableStream` passthrough keeping memory `<< 128 MB` and CPU `< 10 ms`) to the backend while injecting `X-Proxy-Secret` and forwarding client IP headers—eliminating cross-site cookies without buying a custom domain.
- **App Shell, Dataset & API Client:** Holds `activeDataset`, `filterState`, and `requestSeq`; uses `credentials: "include"`, `X-ProfitLens-Client: 1`, `AbortController`, cold-start friendly loading indicators, `@media print` report view, and clears all contexts on `401` or logout.

### 3.2 Backend (`backend/`)
- **Core Configuration & Logging (`core/`):**
  - Environment-profiled settings (`DEPLOYMENT_PROFILE = "LOCAL_DEV" | "CLOUD_512MB_DEMO" | "CLOUD_2GB_PROD"`, `ENVIRONMENT = "development" | "production"`, `DATABASE_URL` pointing to PostgreSQL, `STORAGE_BACKEND = "local" | "r2" | "ephemeral"`, `EMAIL_BACKEND = "console" | "brevo" | "resend"`, `COOKIE_SECURE`, `TRUSTED_PROXY_SECRET`, `AUTH_IDLE_TTL_MINUTES = 120`, `AUTH_ABSOLUTE_TTL_HOURS = 24`, per-user quotas `MAX_USER_DATASETS = 3`, `MAX_USER_STORAGE_MB`, daily email circuit breaker `MAX_DAILY_EMAILS`).
  - Structured PII-free JSON logger writing to `stdout` in cloud (`backend/logs/` rotating file in local dev) recording opaque `user_id` and `dataset_id` UUIDs plus auth/audit events without ever logging secrets, tokens, user emails, or CSV customer PII (`SEC-04`).
- **PostgreSQL Persistence Layer (`db/` via `SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]`):**
  - Manages `users`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `dataset_sessions`, `validation_error_reports`, `pending_blob_deletions`, and `rate_limit_buckets` with pooled TLS connections (`pool_pre_ping=True`, `pool_recycle=300` for Neon auto-suspend wakeups).
- **Authentication, Email & Local CLI Service (`services/auth_service.py`, `email_service.py`):**
  - Enforces modern passphrase policy (`15–128` chars, long-passphrase & space support without forced character-composition rules, offline compromised-password blocklist, context checks), hashes with `Argon2id` (`argon2-cffi`) gated by `MAX_CONCURRENT_AUTH_HASHES`, and executes dummy Argon2 checks on unknown emails.
  - Manages single-use `24h` email verification tokens (`POST`-only), `15m` password-reset tokens (revoking all `auth_sessions`), PostgreSQL-backed proxy-aware rate limits (`429`), and local dev `cli.py reset-password`.
- **Blob Store & Lifecycle Manager (`services/blob_store.py`, `services/session_store.py`):**
  - `DatasetBlobStore` abstraction persists cleaned gzipped CSV + JSON metadata in **Cloudflare R2** (`boto3`, cloud prod), `backend/tmp/` (local dev), or card-free `ephemeral` temp disk, backed by a Postgres outbox (`pending_blob_deletions`) for reliable deletion retries and orphan sweeps.
- **API Router, Validation, Cleaning, Analytics & Export Services:**
  - Enforces `verify_proxy_and_csrf`, `get_current_user` (`401`), `require_verified_user` (`403` for uploads), and `require_owned_dataset` (`403` / `404`), plus identical single-pipeline filtering, zero-guard KPIs, server pagination (`25|50|100`), and formula-safe streaming `.csv`/`.json` exports.
- **Ingestion & Validation Service (`services/validation_service.py`):**
  - Streams uploads in chunks to enforce `.csv` extension and `MAX_UPLOAD_SIZE_MB` before parsing, gated by `MAX_CONCURRENT_INGESTIONS = 1`.
  - Performs a **header-first pre-check** (bounded `csv.field_size_limit` line read verifying exact 21 columns) and **chunked Pandas parsing** (`chunksize=25_000`, explicit `dtype` hints, cumulative expanded-byte check against `MAX_SINGLE_DF_MEMORY_MB=300`) so malformed or abnormally wide/high-memory CSVs abort mid-parse before exhausting RAM.
  - Decodes `utf-8-sig` → `utf-8` → `cp1252` (`VAL-02`), maps physical CSV lines vs. Excel rows across multiline cells, detects all discoverable critical errors without a 50-error cap (streaming `errors.jsonl.gz` + grouped summary counts), flags incomplete scans on broken structure, and classifies `Critical Errors (FAIL)` vs `Non-Critical Warnings (WARN)` (`VAL-01`–`VAL-07`).
- **Data Cleaning & Flagging Service (`services/cleaning_service.py`):**
  - Non-destructively replaces `0xA0` non-breaking spaces, trims string whitespace (`DC-02`), zero-pads 1–4 digit US `Postal Code` strings (`DC-03`), parses dates/numerics (`DC-04`), assigns internal `_row_seq`, and tags `is_exact_business_duplicate`, `is_split_order_line`, `is_non_positive_sale_or_qty`, and `(Product ID, Product Name)` collision flags (`DC-05`, `DC-06`).
  - *(Phase 8 Plan `FU-01` & `FU-02`):* Computes deterministic `0–100` `data_health` sub-scores directly from existing summary counters (zero extra CSV scan) and writes PII-free transformation `lineage` stages into `metadata.json`.
  - Uses memory-compact dtypes (`category` for low-cardinality dimensions, `str` for IDs/ZIPs, `float64`/`int32`) and frees intermediate raw DataFrames (`del`) immediately after cleaning.
- **Session & Temp Store Manager (`services/session_store.py`):**
  - Manages immutable cleaned datasets keyed by server-generated UUID (`dataset_id`) across a two-tier store: a bounded in-memory LRU cache (`MAX_MEMORY_DATASETS=2`, `MAX_CACHE_MEMORY_MB=512`) backed by `backend/tmp/<uuid>/` atomic disk persistence (`cleaned.csv`, `metadata.json`, and `.last_accessed` sentinel).
  - Uses a `threading.Lock`, per-session `active_readers` pin count, `pending_delete` flag, and typed `CLEANED_CSV_DTYPES` re-hydration so disk-evicted or `--reload`-interrupted sessions reload identically without mutating `cleaned.csv` or `metadata.json`.
- **Unified Filter & Analytics Engine (`services/analytics_service.py`):**
  - **Single filtering pipeline** consumed by aggregated dashboard snapshots, paginated detail tables, filtered exports, and planned V1/V2/V3 extensions: applies `duplicateMode` + all global filters once to produce filtered subset $F$.
  - Dynamically computes all Section 11 KPIs with safe zero/non-positive-denominator guards (`ERR-03`), separates line losses from order losses, and aggregates by `(Product ID, Product Name)`, Category, Sub-Category, Region, State, Discount Tier, and Month *(extending cleanly to 2D Profitability Matrix quadrants `NF-12` in Phase 8)*.
- **Safe Export Service (`services/export_service.py`):**
  - Reuses the exact filter pipeline from `analytics_service.py`, streams filtered `.csv` rows via `StreamingResponse` with formula-injection neutralization (`SEC-03`), appends `FU-02` export lineage stamps (`filter_echo`), and bundles mandatory disclaimers into `.json` summary exports.

---

## 4. Project Directory Structure

> **Implementation Status:** `backend/` core modules (Phases 2–6) and `frontend/src/` (Phase 7 auth, Dataset & Quality Hub, error reporting, cleaning summary, profile) are **IMPLEMENTED & VERIFIED**; Phase 8 (`/dashboard`, `/inspector`, `NF-12`, `FU-01`, `FU-02`, `FU-04`), Phase 8B (`NF-01`, `NF-02`), V2 shared engines (`backend/app/extensions/`), V3 lightweight forecasting (`PF-03`), and Phase 11 (`frontend/functions/` + `.github/workflows/`) remain **PLANNED ONLY**.

```text
ProfitLens/
├── .github/workflows/                  # CI/CD (Phase 11): Postgres tests, Vitest, Alembic, deploy
├── package.json                        # Root dev runner only (concurrently: npm run dev)
├── .gitignore                          # Excludes node_modules/, .venv/, tmp/, logs/, .env*
├── docs/                               # All planning & design docs (project-rules.md Rule 4)
│   ├── project-rules.md
│   ├── data-quality.md
│   ├── requirements.md
│   ├── tech-stack.md
│   ├── architecture.md
│   ├── ui-ux-design.md
│   └── api-database-design.md
├── frontend/                           # Isolated React + Vite app (Rule 1)
│   ├── package.json
│   ├── vite.config.js                  # Local /api proxy to 127.0.0.1:8000
│   ├── functions/api/[[path]].js       # Cloudflare Pages Function reverse proxy (Phase 11)
│   ├── index.html
│   └── src/
│       ├── main.jsx
│       ├── App.jsx
│       ├── api/                        # Fetch client (credentials: include, CSRF header)
│       ├── context/                    # AuthContext, DatasetContext & FilterContext
│       ├── components/                 # UI primitives, layout shell, routing, auth, dataset, profile
│       ├── pages/                      # Auth, Verify/Reset, Profile, Dataset Hub, Phase 8 stubs
│       ├── styles/                     # Design tokens, App CSS & @media print stylesheet
│       ├── utils/                      # Formatters, returnTo sanitizer, passphrase policy helper
│       └── tests/                      # Vitest + React Testing Library tests
└── backend/                            # Isolated Python + FastAPI app (Rule 2)
    ├── requirements.txt                # MVP Python dependencies (V2/V3 added per phase)
    ├── alembic.ini                     # Alembic PostgreSQL migrations config
    ├── data/                           # Immutable datasets (Rule 3 & Rule 8)
    │   └── Sample - Superstore.csv     # Original read-only dataset
    ├── tmp/                            # Local dev/staging temp uploads & cleaned caches
    ├── logs/                           # Local dev PII-free audit logs (stdout in cloud)
    ├── app/
    │   ├── main.py                     # FastAPI app, CORS, proxy/CSRF/auth setup, lifecycle cleanup
    │   ├── cli.py                      # Local dev host admin CLI (getpass password reset)
    │   ├── core/                       # Config profiles, error types, rate limiter, JSON logger
    │   ├── db/                         # SQLAlchemy models, Postgres session/pool, Alembic migrations
    │   ├── api/                        # Auth, dataset, analytics, export, health/ready routers
    │   ├── services/                   # Auth, Email, Validation, Cleaning, BlobStore, Analytics, Export
    │   └── extensions/                 # V2 shared engines & V3 lightweight forecasting seams
    └── tests/                          # Pytest unit, Postgres integration, security, RSS & API tests
```

---

## 5. End-to-End Data Flow Diagram

```mermaid
flowchart TD
    SourceA["Built-In Sample - Superstore.csv (Read-Only)"] --> Gate
    SourceB["User CSV Upload (Multipart Stream)"] --> Gate["1. Extension & Size Gate (<= MAX_UPLOAD_SIZE_MB)"]

    Gate -->|"Invalid Ext / Size > Limit"| ErrReject["Reject: HTTP 400 / 413"]
    Gate -->|"Pass"| Decode["2. Decode Check (utf-8-sig -> utf-8 -> cp1252)"]

    Decode -->|"Decode Fails"| ErrDecode["Reject: HTTP 422"]
    Decode -->|"Decoded (Warn if cp1252)"| Schema["3. Schema & Critical Field Validation"]

    Schema -->|"Missing Columns / Invalid Critical Types"| ErrSchema["Reject: HTTP 422 (Row/Col Errors)"]
    Schema -->|"Valid Critical Fields"| Clean["4. Safe Non-Destructive Cleaning & Flagging"]

    Clean -->|"Whitespace, 0xA0, 5-Digit ZIP, _row_seq, Dup & Product Flags"| Store["5. Session Store (Memory + backend/tmp/UUID)"]
    Store -->|"Returns dataset_id + Quality Report + Filter Bounds"| Filter["6. Unified Filter Pipeline (Global Filters + duplicate_mode)"]

    Filter -->|"Filtered Subset F"| Calc["7. Dynamic KPI & Breakdown Engine (Zero-Guards)"]
    Calc -->|"JSON Payloads"| Dash["8. React Dashboard & Recharts SVG"]
    Calc -->|"Formula-Safe Stream"| Exp["9. Filtered CSV & Summary Report Export"]
    Dash --> Print["10. Browser Print-to-PDF (@media print)"]
```

---

## 6. Authenticated CSV Upload and Analytics Sequence Diagram

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React SPA + /api Proxy
    participant API as FastAPI Auth, Proxy & Ownership Guard
    participant DB as PostgreSQL (Neon / Local Postgres)
    participant VAL as Validation & Cleaning
    participant STORE as Session Store (RAM + R2 / tmp/)
    participant ENG as Filter & Analytics Engine

    U->>FE: Log in (/login)
    FE->>API: POST /api/auth/login (credentials: include, CSRF + Proxy header)
    API->>DB: Verify Argon2id hash & insert SHA-256 auth_session
    API-->>FE: HTTP 200 + Host-Only Cookie profitlens_session (HttpOnly, SameSite=Lax)

    U->>FE: Select CSV file & click Upload
    FE->>API: POST /api/datasets/upload (cookie + CSRF header)
    API->>DB: Verify current_user (401), email_verified (403) & reserve quota ('uploading')
    API->>VAL: Stream check size & decode (utf-8-sig / utf-8 / cp1252)

    alt Critical Validation Error (FAIL)
        VAL-->>API: ValidationException (missing cols / bad critical values)
        API->>DB: Roll back 'uploading' quota reservation
        API-->>FE: HTTP 413 / 422 {code, message, details}
        FE-->>U: Show plain-English error list (nothing stored)
    else Valid with Optional Warnings (PASS / WARN)
        VAL->>VAL: Clean text/ZIPs, assign _row_seq, flag duplicates & product collisions
        VAL->>STORE: Save compressed blob (R2 in cloud / tmp/ locally) + RAM cache
        STORE->>DB: Promote dataset_sessions row to 'active' with compressed_size_bytes
        STORE-->>API: dataset_id, validation summary, filter bounds
        API-->>FE: HTTP 200 {dataset_id, quality_report, filter_bounds}
        FE->>API: Request dashboard data (dataset_id + active filters)
        API->>DB: Verify current_user (401) & owner_user_id == current_user.id (403/404)
        API->>ENG: Apply unified filter pipeline (duplicate_mode + global filters)
        ENG->>STORE: Read immutable cleaned DataFrame
        ENG-->>API: Synchronized KPIs, trends, categories, regions, discounts, loss tables
        API-->>FE: HTTP 200 Analytics JSON
        FE-->>U: Render dashboard + Data Quality warnings + Profit disclaimer
    end

    U->>FE: Click Export Filtered CSV
    FE->>API: Request export with cookie + active filter params
    API->>DB: Verify current_user (401) & dataset ownership (403/404)
    API->>ENG: Re-run unified filter pipeline for subset F
    ENG-->>API: Filtered rows + active filter metadata
    API-->>FE: Stream RFC 4180 formula-safe CSV attachment
```

---

## 7. Dataset Lifecycle and State Management Strategy

### 7.1 Realistic Memory Budgets, Concurrency Limits & Tier Profiles

To ensure `512 MB` free-tier PaaS containers are **never assumed safe without runtime verification**, memory limits are explicitly broken down per runtime component *(all MB figures below are **unverified planning estimates** until measured by `MEM-TEST-*` / `CLOUD-MEM-TEST`)*:

| Memory Component | `CLOUD_512MB_DEMO` (e.g., Render Free `512 MB`) | `LOCAL_DEV` / `CLOUD_2GB_PROD` (e.g., `2 GB` Container) |
| :--- | :--- | :--- |
| **Python `3.13` + FastAPI + SQLAlchemy + Pandas + Boto3 Baseline RSS** | `~110–155 MB` | `~110–155 MB` |
| **Max Upload Size (`MAX_UPLOAD_SIZE_MB`)** | **`5 MB` initial (up to `10 MB` only if verified)** | **`25 MB`** |
| **CSV Streaming Buffer + Transient Pandas Parse Spike** (`~3–6x` raw text) | `<= 60 MB` (`chunksize = 10_000`) | `<= 200 MB` (`chunksize = 25_000`) |
| **Resident DataFrame RAM Cache (`MAX_CACHE_MEMORY_MB` / `MAX_MEMORY_DATASETS`)** | **`80 MB` / `1` dataset** (`MAX_SINGLE_DF_MEMORY_MB = 80`) | **`512 MB` / `2` datasets** (`MAX_SINGLE_DF_MEMORY_MB = 300`) |
| **Argon2id Auth Hashing (`MAX_CONCURRENT_AUTH_HASHES` × `memory_cost`)** | **`1` × `19 MiB`** (`m=19456, t=2, p=1` OWASP min) = `~20 MB` | **`2` × `46–64 MiB`** = `~92–128 MB` |
| **Concurrent Analytics Queries (`MAX_CONCURRENT_ANALYTICS`) + Export Stream** | **`2` concurrent** (`~30–40 MB`) + `~10 MB` stream | **`4` concurrent** (`~60–80 MB`) + `~15 MB` stream |
| **Estimated Worst-Case Peak RSS (`~310–365 MB`) / Verified Phase 6 Benchmark** | **Measured `CLOUD-MEM-TEST-01` (`5.5 MB` E2E): `195.61 MB` Peak RSS** (`<= 512 MB` ceiling; `MEM-TEST-01` DF: `5.83 MB`) | **`~0.65–0.95 GB` ceiling (`MEM-TEST-02` `100k` rows E2E: `261.66 MB` Peak RSS)** |

- **Global Concurrency, Quotas & Abuse Limits:**
  - Semaphores enforce `MAX_CONCURRENT_INGESTIONS = 1` and tier-profile `MAX_CONCURRENT_AUTH_HASHES` + `MAX_CONCURRENT_ANALYTICS` (returning `503 SERVICE_BUSY` with `Retry-After` if queue timeout expires).
  - Header-first `csv` check (`csv.field_size_limit = 1 MB`), `MAX_ROWS = 150_000`, cumulative chunked byte abort (`MAX_SINGLE_DF_MEMORY_MB`), and *(Phase 8B `NF-02`)* `.xlsx` ZIP/XML decompression bomb caps (`<= 50 MB` uncompressed XML on `CLOUD_512MB_DEMO` / `<= 150 MB` prod, read-only no-macro `openpyxl`) block expansion bombs before full allocation.
  - Per-user quotas enforced atomically in PostgreSQL: `MAX_USER_DATASETS = 3`, `MAX_USER_STORAGE_MB = 25 (demo) | 50 (prod)` compressed blob bytes, `MAX_GLOBAL_STORAGE_MB = 5000` (free-tier R2 guard).
  - Abuse & Email limits (stored in PostgreSQL `rate_limit_buckets` with trusted-proxy IP parsing): `3` registrations/hr & `10`/day per IP; `5` failed logins/min per IP+email; `3` verification/forgot-password emails/hr; `10` uploads/hr/user; and global `MAX_DAILY_EMAILS = 80 (Resend) | 250 (Brevo)` circuit breaker.

### 7.2 Auth, Blob Storage Outbox & Deletion Consistency Lifecycle
1. **Authentication, Email Verification & Password Reset (`PostgreSQL`):**
   - **Registration & Verification:** Account starts `email_verified = false`; unverified users are blocked from `/datasets/upload` & `/datasets/builtin` (`403 EMAIL_NOT_VERIFIED`). `24h` single-use verification tokens (`SHA-256` hashed) are submitted strictly via `POST /api/auth/verify-email`.
   - **Sessions & Password Reset:** `profitlens_session` cookie is **host-only** (`no Domain=`), `HttpOnly`, `SameSite=Lax`, `Path=/api`, `Secure=true` in production (`120m` idle / `24h` absolute). `POST /api/auth/forgot-password` (uniform `200`) issues a `15m` single-use `POST` reset token; `/reset-password` or `/change-password` updates Argon2id hash and atomically revokes **all** (or all other) `auth_sessions`.
2. **Database ↔ Object Storage Two-Phase Commit & Deletion Outbox (`R2` / `backend/tmp/`):**
   - **Upload Two-Phase Sync:** Reserve user quota by inserting `dataset_sessions` with `status = 'uploading'` in PostgreSQL → stream-clean & upload gzipped CSV + metadata (`datasets/{user_id}/{dataset_id}/cleaned.csv.gz`, `metadata.json`) to `DatasetBlobStore` → update row to `'active'` with exact `compressed_size_bytes`. Failed/crashed `'uploading'` rows older than `15 min` are purged by orphan cleanup.
   - **Single Dataset Delete (`DELETE /api/datasets/{id}`) & Failed Delete Retries:** Marks `'pending_delete'` in Postgres (immediately inaccessible), waits/defers RAM cache eviction until `active_readers == 0`, calls `blob_store.delete_prefix()`, and deletes the Postgres row only after blob deletion succeeds. If R2 deletion fails transiently, row transitions to `'delete_failed'` (`retry_count`, `next_retry_at`) and retries on startup/periodic sweeps.
   - **Account Deletion (`DELETE /api/auth/account`):** Requires fresh `current_password`. Inside one DB transaction: copies user's active blob keys to **`pending_blob_deletions`**, deletes `users` (`ON DELETE CASCADE` wipes `auth_sessions`, `dataset_sessions`, verification/reset tokens), and commits! Then deletes blobs synchronously and removes completed rows from `pending_blob_deletions`; any transient R2 failure stays queued in `pending_blob_deletions` for automatic sweep retries (plus R2 bucket `7-day` object expiration safety rule).

### 7.3 Cache Re-Hydration, Monitoring, Backups & Retention
- **Typed Cache Re-Hydration (`CLEANED_CSV_DTYPES`):** When a dataset is evicted from the RAM LRU cache or a container spins down/restarts, `SessionStore` downloads `cleaned.csv.gz` from R2 (or local `tmp/`), decompresses, and re-hydrates using `CLEANED_CSV_DTYPES` identically to initial load.
- **Retention & Cleanup:** Auth/verification/reset expired records are pruned after `7 days`; temporary datasets expire per `TMP_TTL_MINUTES` (`120m` default, max `24h` retention in R2 lifecycle).
- **Backups & Monitoring:** Neon provides `6h` free (`7–30d` paid) Point-in-Time Recovery supplemented by scheduled encrypted `pg_dump` workflow backups. `GET /api/health` checks app liveness; `GET /api/ready` checks PostgreSQL `SELECT 1` and storage reachability.

### 7.4 Restart Recovery & Invalidation Handling
- **Container Restarts / Spin-Downs:** PostgreSQL + R2 persist all users, verified sessions, and uploaded datasets across Render `15m` spin-downs or deploys. (In card-free `ephemeral` fallback mode, `reconcile_on_startup()` purges stale DB dataset rows missing from local disk so the UI cleanly shows `404` 1-click reload/re-upload.)
- **Frontend Auth vs. Dataset Error Recovery:** `401 AUTH_SESSION_EXPIRED` clears all contexts → `/login`; `403 EMAIL_NOT_VERIFIED` links to resend verification; `403 DATASET_ACCESS_DENIED` resets `activeDatasetId`; `404 SESSION_NOT_FOUND` shows 1-click Built-In reload or Re-upload.

### 7.5 Concurrent Requests, Stale Responses & Filter Consistency
- **Frontend Request Ordering:** Rapid filter or `duplicateMode` changes use `AbortController` to cancel superseded `fetch` calls plus a monotonic `requestSeq` guard so out-of-order late responses never overwrite newer UI state (`AC-06`).
- **Coarse Atomic Dashboard Snapshot:** Primary KPIs, monthly trends, category/region breakdowns, and discount tiers are fetched in **one synchronized dashboard request** for a given `filterState`, while detail loss tables are server-paginated (`page_size=50`) and bound to the same `filterState` / `requestSeq`.
- **Backend Threadpool & Immutability:** CPU-bound Pandas routes run as synchronous `def` endpoints (FastAPI threadpool) reading immutable DataFrame snapshots (`df.loc[mask]`), while `SessionStore` map/eviction operations synchronize under `threading.Lock`.

### 7.6 Business Rules for Non-Positive Sales/Quantity, Returns & Duplicate `Row ID`s
- **Non-Positive Sales or Quantity (`VAL-06` `WARN`):** Rows with `Sales <= 0` or `Quantity <= 0` (possible returns/credit memos in custom CSVs) are retained (never silently dropped) and flagged with `is_non_positive_sale_or_qty = true`.
  - Standard `Section 11` sums (`Total Sales`, `Total Profit`, `Units Sold`) include active filtered rows consistently, and responses return `contains_non_positive_rows: true` so the UI displays an informational notice.
  - **Safe Margin Guard:** `Profit Margin (%)` is computed **only when $\sum \text{Sales} > 0$**. When $\sum \text{Sales} \le 0$ (zero or net-negative sales), the backend returns `null` (`"N/A"` in UI with *"Margin undefined when Total Sales <= 0"*), preventing misleading positive margin percentages when both Sales and Profit are negative.
- **Duplicate `Row ID`s in Custom CSVs (`VAL-07` `WARN`):** Cleaning assigns a unique internal `_row_seq` (`0..N-1`) for row indexing while preserving original `Row ID` for display and exports.

---

## 8. Security, Error Handling, and Performance Considerations

### 8.1 Security & Privacy Controls
- **Same-Origin Proxy, Host-Only Cookies & Restricted CORS (`SEC-01`, `SEC-06`):** Production runs strictly over `HTTPS`. Frontend proxies `/api/*` via Cloudflare Pages Functions (`X-Proxy-Secret` checked by backend) or custom subdomain; local dev uses Vite `/api` proxy. Auth sets a **host-only** `HttpOnly`, `SameSite=Lax`, `Path=/api` cookie (`no Domain=` attribute; `COOKIE_SECURE=true` enforced in production). Backend CORS explicitly allows only configured origin(s) with `allow_credentials=True` (never `*`).
- **CSRF & Proxy-Header Defense-in-Depth (`SEC-06`):** State-changing endpoints (`POST`/`PUT`/`PATCH`/`DELETE`) validate `Origin` (or `Referer` fallback) + custom header `X-ProfitLens-Client: 1`. Trusted client IP extraction trusts `X-Forwarded-For` / `CF-Connecting-IP` **only** when `X-Proxy-Secret` or trusted reverse-proxy hop matches.
- **Passphrase Policy & Rate Limiting (`SEC-06`):** Passwords require `15–128` chars (long-passphrase & space support without forced composition rules), rejecting whitespace-only, single-char repeats, email/`full_name`/`"profitlens"` matches, and offline-blocklisted compromised passwords. Hashing uses `Argon2id` gated by `MAX_CONCURRENT_AUTH_HASHES`. PostgreSQL `rate_limit_buckets` throttle logins, registrations, emails, and uploads (`429`).
- **Server-Side Ownership Enforcement (`SEC-07`):** Every `/api/datasets/{dataset_id}/*` endpoint enforces `get_current_user` (`401`), `email_verified` (`403` on load/upload), and `dataset.owner_user_id == current_user.id` (`403` on cross-user access).
- **Storage Safety & Privacy-Safe Exports (`SEC-02`, `SEC-03`):** Private Cloudflare R2 keys (or local `backend/tmp/`) always use server UUIDs—never client filenames. CSV exports escape leading `=`, `+`, `-`, `@`, `\t`, `\r` in strings while preserving numeric negatives (`-12.06`).
- **PII-Free Structured Logging (`SEC-04`):** Logs emit JSON events to `stdout` in cloud (`backend/logs/` locally) containing request ID, status, opaque `user_id` & `dataset_id`, and event codes—never passwords, hashes, verification/reset tokens, user emails, customer PII, or CSV rows.

### 8.2 Error Handling & Failure Recovery Strategy
- **Centralized Exception Mapping (`ERR-01`, `ERR-02`):** Custom exceptions map cleanly to `400`, `401`, `403`, `404`, `409`, `413`, `422`, `429`, `500`, and `503` without stack traces.
- **Upload, Outbox & Account Deletion Recovery:** Any failure during upload or DB registration cleans staging files and marks/rolls back `'uploading'` rows; failed R2 deletes persist in `pending_blob_deletions` / `'delete_failed'` for background/startup retry sweeps.
- **Frontend Resilience (`ERR-04`):** Handles cold-start waking spinners cleanly, `401` → `/login`, `403 EMAIL_NOT_VERIFIED`, `403 DATASET_ACCESS_DENIED`, `404` dataset recovery, and `0`-row empty filter states.

### 8.3 Performance, CI/CD Deployment & Verification Tests
- **GitHub Actions CI/CD Workflow:** Pull requests & `main` commits run: (1) Backend `Pytest` against a real **`postgres:16` service container** (never SQLite-only for integration tests!), (2) Frontend `Vitest` + `vite build`, (3) `alembic upgrade head` pre-deploy database migration, and (4) auto-deploy `frontend/` to Cloudflare Pages and `backend/` to Render/Railway (with `secrets` injected via platform env vars).
- **Required Implementation-Time Memory, DB & Security Tests (`Pytest`):**
  - `MEM-TEST-01`–`04`: Baseline (`< 30 MB` DF), `25 MB` stress & chunked streaming export (measured on `CLOUD_2GB_PROD` / local dev), LRU eviction + typed R2/disk re-hydration, active-reader pinning & `MAX_SINGLE_DF_MEMORY_MB` early abort.
  - `CLOUD-MEM-TEST-01`: Empirical RSS measurement under `CLOUD_512MB_DEMO` (`5 MB` & `10 MB` CSV + `19 MiB` Argon2id + concurrent queries + export) verifying peak RSS remains safely below `512 MB` before approving `10 MB` limit.
  - `AUTH-TEST-01`–`05` (on **PostgreSQL 16**): Passphrase policy (`15–128` chars, offline blocklist, no composition rules), cross-user `401`/`403` IDOR isolation, email verification `POST`-only enforcement & unverified upload block, `15m` password reset + full session revocation, proxy-secret + CSRF validation, registration/email rate limits (`429`), and `DELETE /api/auth/account` + `pending_blob_deletions` retry cleanup.

---

## 9. MVP Architecture and Future Extension Strategy

### 9.1 Single-Command Windows Dev Workflow (`npm run dev`)
- Root `package.json` uses `concurrently` to start both isolated stacks from `ProfitLens/`:
  - **Backend (`[API]`):** `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app --workers 1`
  - **Frontend (`[WEB]`):** `npm --prefix frontend run dev`
- **Single-Process Limitations (`--workers 1`) & Mitigation:**
- **Deployment Profiles & Multi-Worker Note:** Free/single-instance deployments use `--workers 1` with `SQLAlchemy` connection pooling (`pool_size=5`, `pool_pre_ping=True`) to Neon PostgreSQL and durable R2 blob storage. Because auth sessions, rate limits, and dataset ownership live in PostgreSQL (and blobs in R2), scaling to `> 1` worker later requires zero database refactoring (only moving the small in-memory DataFrame cache to worker-local LRU or Redis if needed).
  - Scoping `--reload-dir app` locally prevents `backend/tmp/` and `backend/logs/` writes from restarting Uvicorn mid-request.

### 9.2 Shared-Engine Extension Strategy & Updated Development Roadmap (`D-01`–`D-06`)

Completed **Phases 1–7 remain sealed and untouched**. Remaining work is ordered by technical dependency with **Saved Analysis History explicitly excluded** and zero duplicate business logic:

#### Shared Engines (Eliminating Overlapping Logic)
1. **`DiagnosticInsightEngine` (`app/extensions/insight_engine.py` — `NF-03` + `FU-03` + `NF-06`):** Single rule + statistical outlier pass over filtered `DashboardResponse` & pinned DataFrame returning `ObservationFinding` items (`kind = "loss_diagnosis" | "driver_insight" | "anomaly"`).
2. **`SimulationEngine` (`app/extensions/simulation_service.py` — `PF-01` + `NF-07`):** Single forward discount-cap projection kernel (`L_i = Sales_i / (1 - D_i)` for `D_i < 1`, constant residual) wrapped by an inverse bisection/closed-form solver so `Forward(Reverse(target)) == target` identically.
3. **`RecommendationRecoveryEngine` (`app/extensions/recommendations_service.py` — `PF-02` + `NF-05`):** Generates threshold-backed non-causal review candidates paired with bounded hypothetical deltas from `SimulationEngine`.
4. **`TrueProfitCalculator` (`app/extensions/true_profit_service.py` — `NF-04`):** Strictly gated calculator active only when additional expense columns (`NF-01`) or explicit incremental overhead inputs + `confirm_expenses_not_already_deducted=true` are provided.

#### Revised Development Roadmap (`PLANNED ONLY` Beyond Phase 7)

| Phase | Target Scope & Features | Prerequisites | Key Verification Gate |
|---|---|---|---|
| **Phases 1–7** *(Completed)* | Repo setup, PostgreSQL schema (`001`–`002`), FastAPI foundation, Auth/CSRF, Upload/Validation/Error Reports, Cleaning/Analytics/Exports, Auth & Dataset Hub UI | Verified (`phase-07-verification-report-r2.md`) | **APPROVED (Locked)** |
| **Phase 8** *(Planned)* | Core `/dashboard`, `/inspector`, Filtered CSV/JSON/Print Exports + **`NF-12`** (Profitability Matrix), **`FU-01`** (Data Health Score), **`FU-02`** (Data Lineage), **`FU-04`** (Responsive UI) | Phase 7 approved + Phase 8 go-ahead | `AC-04`–`07`, `AC-17`, `UX-AC-01`–`13`, Chrome `1280/768/375` |
| **Phase 8B** *(Planned)* | **`NF-01`** (Smart Column Mapping w/ confirmation) & **`NF-02`** (Secure `.xlsx` Support via `openpyxl` w/ ZIP/XML bomb & XXE checks) | Phase 8 complete | `AC-18`, ZIP-bomb / `#REF!` / ambiguous-mapping & `512 MB` RSS tests |
| **Phase 9 (V2)** *(Planned)* | Shared V2 Engines: **`NF-03`**, **`FU-03`** (V2 tier), **`NF-06`** (MAD/IQR), **`PF-02` + `NF-05`**, **`PF-01` + `NF-07`**, conditional **`NF-04`** *(No Saved History DB tables)* | Phase 8 & Phase 8B complete | `AC-09`, math solver parity, double-count rejection, zero-MAD & RSS tests |
| **Phase 10 (V3)** *(Planned)* | **`PF-03`** Lightweight NumPy/Pandas Forecasting (`Seasonal Naive`, `Moving Average`, pure-NumPy `Holt-Winters` ES) + V3 seasonal residuals (`FU-03`/`NF-06`) | Phase 9 complete | `AC-10`, chronological holdout (`>= 18m`), `512 MB` RSS ceiling (`CLOUD-MEM-TEST-02`) |
| **Integration & Full Verification** | Complete E2E integration across V1–V3, full regression, security, contrast/responsive Chrome E2E, SHA-256 dataset integrity | Phase 10 complete | Zero open `S1`/`S2` defects |
| **Online Deployment (Phase 11)** | Cloudflare Pages + `/api/*` Pages Function Proxy, Neon Postgres, Render (`CLOUD_512MB_DEMO` / `CLOUD_2GB_PROD`), R2, Brevo/Resend, GitHub Actions CI/CD, Final Docs | Full Verification passed | `TC-ENV-03`–`04`, live `CLOUD-MEM-TEST-01`/`02` RSS verification |

---

## 10. Architectural Trade-Offs, Risks, Assumptions, and Unresolved Decisions

### Key Trade-Offs
- **Server-Side Aggregation vs. Browser-Side Analytics:** Keeps all KPI formulas in one tested Python codebase and avoids browser RAM pressure on `25 MB` uploads, at the cost of local HTTP round-trips on filter changes (negligible `< 500 ms` on `localhost`).
- **Normalized CSV + JSON Sidecar in `backend/tmp/` vs. Parquet:** Avoids adding `pyarrow` to MVP dependencies (`docs/tech-stack.md` Section 3) while still allowing V1 session recovery across `--reload` restarts.
- **Single-Worker Uvicorn (`--workers 1`) vs. Multi-Worker:** Simplifies local Windows development and avoids multi-process cache sync issues; sufficient for single-user local analytics.

### Reconciled Cross-Document Decisions
1. **Primary Database & Storage Architecture (`docs/tech-stack.md`, `docs/api-database-design.md`):** Superseded local-only `sqlite3` with **PostgreSQL 16+** (`Neon` cloud / local Postgres dev & CI) via **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]`**, paired with `DatasetBlobStore` (`Cloudflare R2` in cloud / `backend/tmp/` locally) and `pending_blob_deletions` outbox recovery.
2. **Zero-Cost Online Proxy & Host-Only Cookies (`docs/requirements.md`, `docs/tech-stack.md`):** Cloudflare Pages Serves SPA + Functions `/api/*` reverse proxy (`X-Proxy-Secret`) so host-only `HttpOnly; Secure; SameSite=Lax` cookies work on `*.pages.dev` without custom domain purchase.
3. **Auth Features & Passphrase Standard:** MVP includes `15–128` char passphrases (no forced composition rules, offline compromised blocklist), email verification (`24h` `POST`), email password recovery (`15m` `POST` + local dev CLI fallback), and self-service account deletion *(TOTP 2FA, MFA recovery codes, and passphrase generators deferred to future versions)*.
4. **Tiered Memory Profiles:** `CLOUD_512MB_DEMO` tightens upload/DF/cache/Argon2 limits (`5–10 MB` / `80 MB` / `19 MiB` / `1` concurrent hash) and remains **unverified until runtime `CLOUD-MEM-TEST-01` confirms peak RSS `< 512 MB`**; `LOCAL_DEV` and `CLOUD_2GB_PROD` run full `25 MB` / `300 MB` / `512 MB` budgets.
5. **Preserved Core Analytical Rules:** `Row ID` warnings with `_row_seq`, `Profit Margin = N/A` when $\sum \text{Sales} \le 0$, `(Product ID, Product Name)` grouping, and read-only `Sample - Superstore.csv` remain unchanged.

### Risks & Mitigations
- **`512 MB` Container OOM Risk:** Never assume `512 MB` safely processes `25 MB` CSVs; mitigate via `CLOUD_512MB_DEMO` caps + mandatory runtime `CLOUD-MEM-TEST-01` RSS measurement, or deploy on `1–2 GB` tier (`Railway Hobby` / `Render 1c-2g`).
- **R2 Card Requirement & No-Domain Email Footer:** Card-free demos can configure `STORAGE_BACKEND=ephemeral` (graceful `404` re-upload) + `Brevo` (`300/day` without custom domain, includes Brevo footer) until upgrading to `R2` + `Resend` with a custom domain.
- **Orphaned Blobs / Account Deletion Failures:** Mitigated by two-phase `'uploading'` → `'active'` commits and `pending_blob_deletions` retry outbox + R2 lifecycle rule.
- **Cross-User IDOR, CSRF & Proxy Spoofing:** Mitigated by `require_owned_dataset`, host-only cookies, `X-ProfitLens-Client: 1`, `X-Proxy-Secret`, and Postgres rate limits.

### Assumptions & Implementation-Time Verification
- **Assumptions:** Demo/initial beta traffic remains within free quotas (Neon `1 GB` / `100 CU-hrs/mo`, Render `5 GB/mo` bandwidth, Brevo `300/day` or Resend `3,000/mo`, R2 `10 GB`); `CLOUD_512MB_DEMO` RSS (`~310–365 MB`) and `CLOUD_2GB_PROD` RSS (`~0.65–0.95 GB`) are **unverified planning estimates** pending `CLOUD-MEM-TEST-01` / `MEM-TEST-02`.
- **Next Steps:** API & PostgreSQL/Alembic DDL contracts are updated in `docs/api-database-design.md`, and comprehensive verification is deferred to **Step 10 — Testing Plan**.

---

**Next Step:** Awaiting explicit user approval of `docs/architecture.md` before proceeding to **Step 8 — UI/UX Design**.
