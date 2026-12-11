# ProfitLens – Technology Stack Selection

**Project Name:** ProfitLens – Retail Profit & Loss Analytics  
**Phase:** Step 6 — Technology Stack Selection  
**References:** `docs/project-rules.md`, `docs/data-quality.md`, `docs/requirements.md`  
**Status:** Proposal for User Review & Approval (no dependencies installed; no frameworks initialized; no code generated)

---

## 1. Recommended Technology Stack by Application Layer

| Layer | Recommended Choice | Version Tier | Primary Justification |
| :--- | :--- | :--- | :--- |
| **Frontend UI** | **React.js + Vite + JavaScript + CSS** | MVP (V1) | Matches `docs/project-rules.md` (`frontend/`), fast local HMR on Windows, modular components, and zero TypeScript build complexity. |
| **Frontend Routing** | **React Router (`react-router-dom`)** | MVP (V1) | Supports public auth routes (`/login`, `/register`), protected workspace routes (`<ProtectedRoute>`), and clean unauthenticated redirects. |
| **State Management** | **React Built-in State (`useState` / `useReducer` / `Context`)** | MVP (V1) | Zero extra dependencies; cleanly manages `AuthContext`, active dataset ID, unified filter state, duplicate toggle, and API responses. |
| **Visualization** | **Recharts** | MVP (V1) | Declarative React SVG charts for monthly trends, category/region bars, and discount charts; prints cleanly in browser print-to-PDF. |
| **Frontend Hosting (Online)** | **Cloudflare Pages** (Free `$0/mo` + Pages Function `/api/*` proxy) | MVP (V1) | Commercial use allowed on Free tier; unlimited static asset bandwidth; Node `22.x`/`24.x` support; zero-cost same-origin `/api` proxy on `*.pages.dev`. *(Vercel Hobby rejected: non-commercial only.)* |
| **Backend API** | **Python + FastAPI (+ Uvicorn)** on **Render** (`Free` `$0` demo / `1c-2g` `$25/mo` prod) or **Railway Hobby** (`$5/mo+`) | MVP (V1) | Matches `docs/project-rules.md` (`backend/`), built-in Pydantic validation (`SEC-05`), cookie auth dependencies, `UploadFile` streaming, and native Python `3.13` PaaS deployment. |
| **Auth & Hashing** | **Host-Only `HttpOnly` Cookie Sessions + `argon2-cffi` + `email-validator`** | MVP (V1) | OWASP-recommended Argon2id (`passlib` rejected due to Python `3.13` breakage), server-side session revocation, and modern `15–128` char passphrase validation (`TOTP` / `2FA` deferred to future versions). |
| **Data Processing** | **Pandas + NumPy** (+ **`openpyxl` & `xlrd`** in Phase 8B for `.xlsx`/`.xlsm`/`.xls`) | MVP (V1 / Phase 8B) | Handles `utf-8`, `utf-8-sig`, and `cp1252` CSV decoding, string-typed 5-digit ZIP padding, whitespace cleanup, vectorized KPI/groupby math, read-only `.xlsx`/`.xlsm` worksheet conversion (`openpyxl`, `keep_vba=False`), and bounded read-only legacy `.xls` BIFF conversion (`xlrd`, `on_demand=True`) (`NF-02`). |
| **Report Export** | **Server-safe CSV / JSON + Browser Print-to-PDF (`@media print`)** | MVP (V1) | Zero extra PDF binary dependencies; keeps vector Recharts sharp and guarantees authorized exports match filtered dashboard state (`FR-V1-11`, `SEC-03`). |
| **Primary Database** | **PostgreSQL 16+** (**Neon** Free `$0/mo` cloud; local Docker/Postgres dev & CI) via **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary]`** | MVP (V1)–V3 | Durable multi-user ACID storage across PaaS restarts (`Render Free DB` 30-day delete & `Supabase` 7-day manual pause rejected); supports real PostgreSQL integration tests in CI/local dev. |
| **Dataset Blob Storage** | **Cloudflare R2** (`$0/mo` up to `10 GB`, card required) via `boto3`, or **Local `backend/tmp/`** (dev) / **Ephemeral Fallback** | MVP (V1) | Preserves cleaned datasets across ephemeral container restarts (`$0` egress); card-free demos fallback to container temp + `404` re-upload recovery. |
| **Transactional Email** | **Resend** (verified custom domain, `3,000/mo` free) or **Brevo** (`300/day` free without custom domain) + `ConsoleEmailAdapter` (dev) | MVP (V1) | Supports `24h` email verification and `15m` password recovery cleanly across no-domain (`Brevo`) and custom-domain (`Resend`) setups. |
| **Forecasting & Evaluation** | **Lightweight Pure NumPy / Pandas Forecasting & Baselines** *(Seasonal Naive, Moving Average, Holt-Winters ES)* | V3 | Zero heavy `scipy`/`statsmodels` RSS tax (`~80–150 MB` saved), keeping `CLOUD_512MB_DEMO` well under `512 MB` RAM while supporting chronological splits (`MAE`, `RMSE`, `sMAPE`) and uncertainty intervals (`D-05`). *(Optional `statsmodels`/`scikit-learn` deferred strictly unless `CLOUD_2GB_PROD` tier is selected.)* |
| **Testing & CI/CD** | **Pytest (`httpx` + PostgreSQL 16)**, **Vitest + RTL**, **GitHub Actions** | MVP–V3 | Runs real PostgreSQL integration tests and React build/unit tests on PRs before auto-deploying `main`. |
| **Dev Orchestration** | **Concurrently** (root `npm run dev`) | MVP (V1) | Explicitly required by `docs/project-rules.md` Rule 6 to launch `frontend/` and `backend/` from one Windows terminal. |
| **Version Control** | **Git + GitHub** | MVP–V3 | Tracks documentation, modular source code, and regression fixtures while ignoring `.venv/`, `node_modules/`, logs, temp files, and local `.db` files. |

---

## 2. Comparison of Relevant Alternatives and Reasons for Selection

### 2.1 Backend Framework: FastAPI vs. Flask

| Criterion | FastAPI (Selected) | Flask |
| :--- | :--- | :--- |
| **SRS Alignment (`SEC-05`, `ERR-01`)** | Built-in Pydantic validation for filters, query params, and typed JSON error payloads. | Requires third-party extensions (`marshmallow`/`pydantic`, `flask-cors`) wired manually. |
| **File Upload & Docs** | Native `UploadFile` + automatic `/docs` OpenAPI UI for local API debugging. | Basic `request.files`; no built-in OpenAPI schema generation. |
| **Windows & Learning Curve** | Runs cleanly via `uvicorn` on Windows; clean Python type-hint syntax. | Slightly simpler for tiny hello-world scripts, more boilerplate for typed APIs. |
| **Rule Alignment** | Explicitly named in `docs/project-rules.md` Rule 2 (`FastAPI routes`). | Not referenced in project rules. |

**Decision:** **FastAPI** — eliminates manual request-validation boilerplate while directly satisfying `SEC-05`, `ERR-01`, and `docs/project-rules.md`.

---

### 2.2 Data Processing: Pandas + NumPy vs. Polars

| Criterion | Pandas + NumPy (Selected) | Polars |
| :--- | :--- | :--- |
| **Expected Scale (`<= 25 MB`, `~10k–100k` rows)** | Processes `9,994` rows in tens of milliseconds (well under `5s` load and `500ms` query targets in `NFR-02`). | Faster on multi-million-row datasets, which is unnecessary optimization for `<= 25 MB` local CSVs. |
| **CSV & Quirks (`VAL-02`, `DC-01`–`DC-03`)** | Mature `encoding=` support (`utf-8-sig`, `utf-8`, `cp1252`), `dtype={"Postal Code": str}`, and simple `.str` cleaning. | Polars `read_csv` primarily targets UTF-8/UTF-8-lossy and often requires decoding `cp1252` in Python first. |
| **V3 Forecasting Integration** | Direct NumPy/Pandas series arrays power lightweight `Seasonal Naive`, `Moving Average`, and `Holt-Winters` forecasting (`D-05`) without extra heavy imports on `512 MB` tiers. | Requires `.to_pandas()` or custom array conversion before series modeling. |
| **Learning Curve & Ecosystem** | Industry-standard tabular API with broad debugging examples. | Expression API is great for big data, steeper for simple retail aggregations. |

**Decision:** **Pandas + NumPy** — simplest, best-aligned fit for `cp1252`/ZIP cleaning, `<= 100k`-row performance, and V3 statistical integration.

---

### 2.3 Frontend Visualization: Recharts vs. Chart.js

| Criterion | Recharts (Selected) | Chart.js (`chart.js` + `react-chartjs-2`) |
| :--- | :--- | :--- |
| **React Integration** | Native React JSX components (`<BarChart>`, `<LineChart>`, `<Tooltip>`) matching React state updates cleanly. | Wrapper around imperative HTML5 `<canvas>` instances. |
| **Rendering & Print-to-PDF** | Vector **SVG** output stays sharp at any zoom level and prints cleanly in Browser Print-to-PDF. | Rasterized `<canvas>` can blur on high-DPI print/PDF unless manually scaled. |
| **Data Points in ProfitLens** | Aggregated series (`48` months, `17` sub-categories, `49` states, `12` discount tiers) — SVG is fast and responsive. | Better for plotting `10,000+` raw unaggregated points (not needed in our aggregated charts). |
| **Dependency Footprint** | Single main package (`recharts`). | Requires two packages (`chart.js` + `react-chartjs-2`) and explicit Chart.js element registration. |

**Decision:** **Recharts** — cleaner React composition, crisp SVG printing, and simpler dependency setup. *(Compatibility note: pair with React `18.3.x` or verify React 19 peer dependency compatibility before installation.)*

---

### 2.4 State Management: React Built-In State vs. Zustand

| Criterion | React Built-in State (Selected for MVP) | Zustand (Optional for V2/V3) |
| :--- | :--- | :--- |
| **MVP Complexity** | `useState` / `useReducer` / `Context` cleanly holds dataset metadata, global filter object, and duplicate toggle. | Adds an extra dependency for a small set of shared values. |
| **Learning Curve** | Zero external library concepts; standard React hooks only. | Very small API, useful mainly when many independent widgets subscribe to frequent updates. |

**Decision:** **React built-in state** for MVP (`V1`), keeping the door open to introduce **Zustand** in `V2`/`V3` only if simulator sliders and forecasting controls create nested state complexity.

---

### 2.5 Report Export: Browser Print-to-PDF vs. Client-Side vs. Server-Side PDF

| Criterion | Browser Print-to-PDF + Safe CSV/JSON (Selected) | Client-Side PDF (`jsPDF` / `html2canvas`) | Server-Side PDF (`WeasyPrint` / `ReportLab`) |
| :--- | :--- | :--- | :--- |
| **Windows Compatibility** | 100% native in Chrome/Edge on Windows; zero native OS binaries. | Works in browser, zero OS dependencies. | `WeasyPrint` needs GTK/Pango/Cairo DLLs on Windows (frequent install friction). |
| **Visual & Data Fidelity** | Exact vector Recharts SVG + CSS `@media print` page layout + active filter header + disclaimer. | `html2canvas` screenshots can clip tables or blur text across page breaks. | `ReportLab` requires rebuilding every chart/table separately in Python, duplicating UI code. |
| **Dependencies & Maintenance** | `0` extra PDF packages; CSV safety handled in pure Python (`SEC-03`). | Extra frontend bundle size and layout debugging. | Heavy server dependencies and dual chart maintenance. |

**Decision:** **Server-generated formula-safe `.csv` + `.json` exports combined with Browser Print-to-PDF (`@media print` stylesheet)** for MVP.

---

### 2.6 Primary Database for Cloud Multi-User MVP & Local Dev: PostgreSQL vs. SQLite vs. MySQL

| Criterion | PostgreSQL (`Neon` Cloud + Local Postgres) (**Selected**) | SQLite | MySQL |
| :--- | :--- | :--- | :--- |
| **Cloud Container Compatibility** | Connects over TLS (`DATABASE_URL`) cleanly across ephemeral containers, zero-downtime redeploys, and multiple workers. | File-based DB wiped on free PaaS container restarts; requires paid single-instance block disks. | Client-server daemon; fewer permanent `$0` serverless Postgres-like free tiers than Neon. |
| **Free Tier & Persistence (`Neon`)** | `Neon Free`: `$0/mo`, `1 GB` storage, `100 CU-hrs/mo`, scales to zero after `5 min` idle, `6h` PITR, no 30-day expiry. *(Render Free DB expires/deletes in `30` days; Supabase Free pauses after `7` days inactivity requiring manual resume.)* | Local-only file (`backend/db/`). | N/A |
| **Access Layer & Testing Parity** | **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary]`** (official `cp313` wheels on Windows & Linux). All DB integration tests run on **real PostgreSQL 16** (Docker locally, service container in GitHub Actions). *(Supersedes Step 9's local-only `sqlite3` decision.)* | Pure unit tests without DB can still run standalone, while DB integration tests target Postgres directly. | Requires separate driver. |

**Decision:** **PostgreSQL 16+ (`Neon` in cloud; Docker/local Postgres in dev & CI)** accessed via **`SQLAlchemy 2.x` + `Alembic` + `psycopg[binary]`**.

---

### 2.10 Cloud Hosting, Blob Storage & Transactional Email Comparison

| Layer | Selected Option | Verified Free-Tier Terms & Caveats | Rejected Alternatives & Why |
| :--- | :--- | :--- | :--- |
| **Frontend Static + Same-Origin Proxy** | **Cloudflare Pages + Pages Functions** | `$0/mo`, commercial use allowed, unlimited static bandwidth, `10 ms` CPU / `128 MB` isolate / `100 MB` body on Functions (`await fetch()` I/O wait excluded from CPU limit), Node `22`/`24`. Enables host-only cookies on `*.pages.dev` without custom domain purchase. | **Vercel Hobby:** Explicitly restricts free tier to non-commercial personal use (`100 GB` transfer). |
| **Backend Compute** | **Render Free** (demo `$0`) → **Railway Hobby** (`$5/mo+`) / **Render `1c-2g`** (`$25/mo`) | **Render Free:** `$0/mo`, no card, `512 MB` RAM, `0.1` CPU, `750` hrs/mo, `5 GB/mo` bandwidth, `15 min` spin-down (`~60s` cold start), Python `3.13` supported. | **Render Starter (`0.5c-512mb`, `$7/mo`):** Still `512 MB` RAM—does not solve Pandas OOM headroom (`1–2 GB` needed for `25 MB` CSVs). |
| **Object Storage** | **Cloudflare R2** (`boto3`) *(or Local Disk / Card-Free Ephemeral)* | `$0/mo` up to `10 GB` storage, `1M` Class A / `10M` Class B ops, `$0` egress—**requires credit/debit card on file** (may preauthorize). Card-free demos can run `ephemeral` container disk with `404` re-upload recovery. | Storing raw `25 MB` CSVs directly inside `1 GB` Neon Free Postgres (`BYTEA`) would quickly exhaust the DB quota. |
| **Transactional Email** | **Brevo** (no custom domain) or **Resend** (custom domain) | **Brevo:** `300/day` free without custom domain, includes *"Sent with Brevo"* footer. **Resend:** `3,000/mo` (`100/day`) unbranded, **restricted to account owner's email unless custom domain DNS is verified**. | **Gmail SMTP:** Account reputation / automated block risk (`~100/day` external limit) for public multi-user apps. |

---

### 2.7 Forecasting for V3: Lightweight NumPy/Pandas vs. Heavy `statsmodels`/`scikit-learn` (`D-05`)

| Criterion | Lightweight NumPy / Pandas (Selected for V3 Base) | `statsmodels` + `scikit-learn` |
| :--- | :--- | :--- |
| **`512 MB` Free-Tier RAM (`CLOUD_512MB_DEMO`)** | Adds **`0` extra dependencies** and **`< 5 MB` transient RSS** on top of existing Phase 6 baseline (`159–196 MB`). Keeps free-tier hosting OOM-safe. | Importing `statsmodels` + `scipy` + `scikit-learn` adds `~80–150 MB` permanent RSS (`~315–350 MB`), risking Render Free `512 MB` OOM kills. |
| **Algorithm Clarity (`FR-V3-01`–`03`)** | Implements transparent **Seasonal Naive** ($y_{t-12}$), **Trailing Moving Average**, pure-NumPy **Holt-Winters / Exponential Smoothing**, and zero-guarded `MAE`/`RMSE`/`sMAPE` cleanly for monthly series (`>= 18` months). | Useful only if advanced SARIMAX is explicitly promoted later on `CLOUD_2GB_PROD` (`1–2 GB` tier) after `CLOUD-MEM-TEST-02`. |

**Decision (`D-05`):** **Lightweight pure NumPy/Pandas forecasting and baselines** as the V3 baseline so `CLOUD_512MB_DEMO` (`₹0`) remains safe without heavy `scipy`/`statsmodels` imports. *(Full `statsmodels`/`scikit-learn` remains optional/deferred strictly to `CLOUD_2GB_PROD` if warranted.)*

---

### 2.8 Testing & Dev Orchestration

- **Backend Testing:** **Pytest** + FastAPI `TestClient` (`httpx`) — concise fixtures for testing `cp1252`/`UTF-8`/`UTF-8-SIG` parsing, ZIP padding, KPI math (`AC-04`), CSV formula neutralization (`AC-07`), auth/IDOR/CSRF/session revocation (`AC-11`–`AC-14`), and chronological splits (`AC-10`).
- **Frontend Testing:** **Vitest + React Testing Library** — shares Vite's exact config without Jest/Babel ESM friction on Windows.
- **Orchestration & VCS:** **Concurrently** (root `npm run dev`) + **Git / GitHub**.

---

### 2.9 Authentication Mechanism & Password Hashing Selection

| Decision Area | Selected Choice | Rejected Alternatives & Technical Rationale |
| :--- | :--- | :--- |
| **Session Mechanism** | **Opaque Server-Side Token (`secrets.token_urlsafe(32)`, SHA-256 hashed in SQLite `auth_sessions`) via `HttpOnly`, `SameSite=Lax` Cookie** | **`localStorage` JWT (`PyJWT` / `python-jose`) rejected:** `localStorage` exposes tokens to XSS; stateless JWTs cannot revoke sessions immediately on logout or password change without a DB blocklist anyway; cookie auth also authorizes streaming `GET`/browser CSV downloads without buffering 25 MB Blobs in JS. |
| **Password Hashing** | **`argon2-cffi` (`Argon2id`)** | **`passlib` explicitly rejected:** Unmaintained (`1.7.4`), breaks on Python `3.13` due to removed `crypt` stdlib module and `bcrypt >= 4.1` attribute removals. **`argon2-cffi`** provides OWASP-standard Argon2id memory-hard hashing. *(Fallback if `cp313` wheel fails at install: stdlib `hashlib.scrypt` or direct `bcrypt >= 4.2` with 72-byte length guard.)* |
| **Email Validation** | **`email-validator` (via Pydantic `EmailStr`)** | Standardizes RFC syntax validation alongside normalized lowercase trimming (`strip().lower()`). |

---

## 3. Separate Dependencies by Version (MVP, V2, V3)

No dependencies are installed in this phase. Below is the planned separation so MVP stays lean:

### Version 1 — MVP Dependencies
- **Root (`package.json`):**
  - `concurrently` (devDependency) — runs frontend and backend together locally via `npm run dev`.
- **Frontend (`frontend/package.json`):**
  - Runtime: `react`, `react-dom`, `react-router-dom`, `recharts`
  - Dev/Test: `vite`, `@vitejs/plugin-react`, `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`
- **Backend (`backend/requirements.txt`):**
  - Runtime: `fastapi`, `uvicorn[standard]` (or `uvicorn`), `python-multipart`, `pandas`, `numpy`, `sqlalchemy`, `alembic`, `psycopg[binary,pool]`, `argon2-cffi`, `email-validator`, `boto3` (Cloudflare R2 S3 client), `httpx` (also used for Resend/Brevo REST email API calls)
  - Test: `pytest`, `httpx` (required by FastAPI `TestClient`)

### Version 1 — Phase 8B Extension Dependencies
- **Backend (`backend/requirements.txt`):**
  - **`openpyxl>=3.1.5,<4.0.0`** (MIT, `₹0`) — strictly for bounded read-only `.xlsx` and `.xlsm` (`read_only=True, data_only=True, keep_vba=False`) worksheet conversion in `NF-02` without executing macros.
  - **`xlrd>=2.0.1,<3.0.0`** (BSD-3-Clause, `₹0`) — pure-Python read-only legacy BIFF `.xls` (`on_demand=True`) worksheet conversion with strict OLE2 signature, row/col/cell caps, encrypted-file rejection, and non-execution of macros/links.

### Version 2 — Additional Dependencies (Shared Engines)
- **Backend:** **None (`0` extra packages)** — `NF-03` (`Profit Doctor`), `FU-03` (`Business Insights`), `NF-06` (`MAD/IQR Anomalies`), `PF-01` + `NF-07` (`Simulator` + `Reverse Solver`), `PF-02` + `NF-05` (`Recommendations` + `Recovery`), and `NF-04` (`Conditional True Profit`) run entirely on existing **NumPy + Pandas**. *(Saved Analysis History DB schema is excluded per owner decision.)*
- **Frontend:** **None (`0` extra packages)** — React state/Context + Recharts handle all V2 UI views.

### Version 3 — Additional Dependencies (Lightweight Forecasting — `D-05`)
- **Backend:** **None required by default** — Lightweight baselines (`Seasonal Naive`, `Trailing Moving Average`) and pure-NumPy `Holt-Winters` / seasonal residual decomposition execute using existing **NumPy + Pandas** to protect the `512 MB` demo profile. *(Heavier `statsmodels`/`scikit-learn` remain optional for verified `CLOUD_2GB_PROD` instances only.)*

---

## 4. Required Development Tools and Compatible Version Recommendations

### Verified Facts (Observed on Local Machine)
The following base tools were verified via read-only version checks on this Windows environment:
- **Python:** `3.13.7` (includes standard-library `sqlite3` and `hashlib.scrypt`)
- **Node.js:** `v24.18.0` (verified installed)
- **npm:** `11.16.0` (verified installed)
- **Git:** `2.54.0.windows.1` (verified installed)

### Implementation-Time Verification Required (Unverified Until Install)
Because no packages have been installed yet, exact version pins, `win_amd64` prebuilt wheel availability (`--only-binary :all:`), and peer dependency compatibility for **Python 3.13.7** (`cp313`) and **Node v24.18.0** **must be verified during implementation setup**:
- **Node / Frontend Tooling:**
  - `vite` (`^6.x` or `^5.4+`, Node 24 compatible) + `@vitejs/plugin-react`
  - `react` & `react-dom`: **Recommend `^18.3.1`** (verified target compatibility with `recharts ^2.12+`, `react-router-dom ^6.x`/`^7.x`, and React Testing Library—must verify peer dependencies at install time).
  - `concurrently`: `^9.x` (Node 24 & Windows PowerShell/CMD compatible).
- **Python / Backend Tooling:**
  - Use a dedicated local virtual environment inside `backend/.venv/` (never global Python installs) and pin `PYTHON_VERSION` (`.python-version` = `3.13.x`) for Render/Railway cloud builds.
  - `fastapi` (`>=0.115`), `uvicorn` (`>=0.32`), `pydantic` (`>=2.9`, Python 3.13 compatible).
  - `pandas` (`>=2.2.3`) & `numpy` (`>=2.1.0`) — verify prebuilt Windows `cp313` `win_amd64` wheels so no Microsoft C++ Build Tools compiler is needed.
  - `sqlalchemy` (`>=2.0.36`), `alembic` (`>=1.14`), `psycopg[binary,pool]` (`>=3.2`, official `cp313` Windows & Linux binary wheels verified in docs; verify install-time).
  - `argon2-cffi` (`>=23.1.0`), `email-validator` (`>=2.2.0`), `boto3` (`>=1.35`) — verify `cp313` `win_amd64` wheels at install time (documented Argon2 fallback: stdlib `hashlib.scrypt` or `bcrypt >= 4.2`).
  - **`openpyxl`** (`>= 3.1.5`) & **`xlrd`** (`>= 2.0.1`) for Phase 8B `.xlsx`/`.xlsm`/`.xls` parsing — pure-Python wheels on Windows/Linux (`₹0` open source) *(zero extra V2/V3 ML dependencies required on `CLOUD_512MB_DEMO` per `D-05`; `statsmodels`/`scikit-learn` remain optional for verified `CLOUD_2GB_PROD` only)*.
- **Database & Hosting Verification:** Verify local PostgreSQL 16+ (Docker Desktop or native Windows Postgres) for integration tests, plus Cloudflare Pages `NODE_VERSION=24.18.0` (or `22.x` fallback) and Render/Railway deploy build logs.

---

## 5. Proposed Frontend and Backend Communication Approach

Communication uses authenticated **HTTP/JSON REST** over same-origin `/api` proxying (`HttpOnly` host-only cookie session model; no GraphQL, WebSockets, or `localStorage` tokens):

- **Same-Origin Proxy, Host-Only Cookies & CORS (`SEC-01`, `SEC-06`):**
  - **Local Dev:** Vite dev server (`http://localhost:5173`) proxies `/api/*` → `http://127.0.0.1:8000` with `COOKIE_SECURE=false`.
  - **Zero-Cost Online MVP:** Cloudflare Pages (`https://<app>.pages.dev`) serves static assets and proxies `/api/*` via a Pages Function (`frontend/functions/api/[[path]].js`, streaming Web Streams with `X-Proxy-Secret`) to Render/Railway backend (`HTTPS`), allowing **host-only** cookies (`HttpOnly; Secure; SameSite=Lax; Path=/api`, no `Domain=` attribute) with zero custom-domain purchase. *(Optional custom-domain upgrade: `https://app.<domain>` + `https://api.<domain>`.)*
  - Frontend sends `credentials: "include"` and custom CSRF header `X-ProfitLens-Client: 1` on state-changing requests (`POST`/`PATCH`/`DELETE`). Backend CORS strictly allows configured frontend origins with `allow_credentials=True` (never `*`).
- **High-Level Data Flow:**
  1. **Auth, Verification & Password Reset:** `/api/auth/register` triggers verification email; `/api/auth/login` verifies password and sets the host-only `profitlens_session` cookie; `/api/auth/me` restores user state.
  2. **Protected Dataset Load / Upload (`owner_user_id` bound):** Authenticated & verified user triggers built-in load or CSV upload; backend validates/cleans and persists durable blobs (R2 in cloud; `backend/tmp/` locally) + PostgreSQL metadata/quotas.
  3. **Unified Filtered Analytics & Authorized Exports:** Frontend passes identical `FilterState` JSON bodies (`POST`) with cookie auth; backend checks ownership and streams formula-safe `.csv`/`.json` responses.
  4. **Errors (`ERR-01`):** Structured JSON (`{ "code", "message", "details", "request_id" }`) across `400`/`401`/`403`/`404`/`409`/`413`/`422`/`429`/`500`/`503`.

---

## 6. Single-Command Development Workflow (`npm run dev`)

Per `docs/project-rules.md` Rule 6 & Rule 7, the root directory (`ProfitLens/`) will contain a minimal `package.json` using `concurrently` (installed later only after user approval) without duplicating `frontend/` or `backend/` folders:

- **Planned Root Workflow (`npm run dev`):**
  - Starts **Backend**: runs `backend\.venv\Scripts\python.exe -m uvicorn ...` (or compatible Windows cross-platform invocation) on `127.0.0.1:8000`.
  - Starts **Frontend**: runs `npm --prefix frontend run dev` (Vite dev server) on `localhost:5173`.
  - Uses `concurrently` flags (`--kill-others-on-fail` or labeled prefixes `[API]` and `[WEB]`) tested directly in Windows PowerShell/CMD so `Ctrl+C` cleanly stops both processes without leaving orphaned Python/Node processes.
- **Folder Compliance:**
  - `ProfitLens/package.json` (shared dev runner only)
  - `ProfitLens/frontend/` (all React/Vite/CSS/Vitest files & `node_modules/`)
  - `ProfitLens/backend/` (all FastAPI/Pandas/Pytest files, `.venv/`, `data/Sample - Superstore.csv`, `logs/`, `tmp/`, and V2 SQLite DB)
  - `ProfitLens/docs/` (all planning & documentation files)

---

## 7. Technical Trade-Offs, Risks, Assumptions, and Unresolved Decisions

### Trade-Offs
- **JavaScript vs. TypeScript:** Choosing JavaScript reduces setup friction and learning curve for MVP, at the trade-off of relying on disciplined JSDoc/Prop validation and runtime API tests instead of compile-time frontend types.
- **Pandas vs. Polars:** Pandas adds a slightly larger memory footprint than Polars, which is negligible for `<= 25 MB` CSVs while providing far simpler `cp1252` handling and direct V3 `statsmodels` compatibility.
- **Host-Only `HttpOnly` Cookie Sessions via Same-Origin Reverse Proxy vs. Broad Parent-Domain Cookies / `localStorage` JWT:** Proxying `/api/*` through Vite locally and Cloudflare Pages Functions on `*.pages.dev` eliminates mandatory custom-domain purchases and allows strict **host-only** cookies (`no Domain=`), preventing cross-subdomain cookie injection while blocking XSS token theft.
- **PostgreSQL (`Neon`) + `SQLAlchemy` + Cloudflare R2 (vs. SQLite + Container Local Disk):** Cloud PaaS containers wipe local disks on deploy/spin-down. Moving primary relational state to Neon PostgreSQL and cleaned CSV artifacts to Cloudflare R2 (`LocalDiskBlobStore` in local dev) ensures zero data loss while keeping `Alembic` migrations and integration tests strictly PostgreSQL-backed.
- **Render Free (`512 MB`) Demo Profile vs. Paid `1–2 GB` Tier:** Free hosting saves `$0/mo` for portfolio demos at the explicit trade-off of `~60s` cold starts (`15 min` spin-down), `5 GB/mo` Render bandwidth, and smaller upload/cache budgets (`<= 5–10 MB` pending RSS verification) compared to `25 MB` on `1–2 GB` instances.
- **Browser Print-to-PDF vs. Server PDF:** Avoids Linux/Windows GTK/Cairo native binary headaches and keeps charts vector-sharp.

### Risks & Mitigations
- **`512 MB` Container OOM Risk:** Never assume `512 MB` handles `25 MB` CSVs safely. Mitigate with a `CLOUD_512MB_DEMO` resource profile (`5–10 MB` upload cap, `19 MiB` Argon2id, `1` concurrent hash/ingestion, `<= 80 MB` DF/cache cap) and mandatory runtime RSS stress benchmarks before production promotion.
- **Cloudflare R2 Credit Card Gate & Brevo Email Branding:** Documented explicitly so card-free portfolio demos can fall back to `ephemeral` temp blobs (`404` graceful re-upload) + `Brevo` (`300/day` without custom domain, includes Brevo footer), upgrading cleanly to `R2` + `Resend` when a card/domain is added.
- **Python 3.13 & React 18 Peer Compatibility:** Exclude `passlib`, verify `cp313` binary wheels (`psycopg[binary]`, `argon2-cffi`, `pandas`, `numpy`) and `react@^18.3.1` + `recharts` + `react-router-dom` at install time.

### Decision Status & Remaining Items
1. **Exact React Version (`18.3.x` vs `19.x`):** Open until install-time verification (`18.3.x` recommended default).
2. **Primary DB Access Layer (Updated Decision):** **PostgreSQL 16+ via `SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]`** (superseding Step 9's local-only `sqlite3` selection).
3. **Zero-Cost Reverse Proxy & Host-Only Cookies (Resolved):** Vite `/api` proxy locally; Cloudflare Pages Functions `/api/*` proxy (`X-Proxy-Secret`) online.

---

## 8. Final Technology Stack Recommendation

| Tier | Final Approved Candidate Stack |
| :--- | :--- |
| **MVP (V1 — Phases 1–8 & 8B)** | **Frontend:** React `18.3.1` + `react-router-dom` + Vite + JS + CSS + Recharts + `@media print`, hosted on **Cloudflare Pages** (`/api/*` Proxy)<br>**Backend:** Python `3.13.7` + FastAPI + Uvicorn + **PostgreSQL 16 (`Neon` / local)** + `SQLAlchemy 2.x` + `Alembic` + `psycopg[binary,pool]` + `argon2-cffi` + `email-validator` + `boto3` + **Brevo/Resend** + Pandas + NumPy + `python-multipart` *(+ **`openpyxl`** & **`xlrd`** in Phase 8B for `.xlsx`/`.xlsm`/`.xls`)* |
| **Advanced (V2 — Shared Engines)** | **Zero new packages** (`NumPy` + `Pandas` shared `insight_engine`, `recommendations_service`, `simulation_service`, `true_profit_service`; Saved History excluded) |
| **Intelligent (V3 — Lightweight Forecasting)** | **Zero new mandatory packages** (`NumPy` + `Pandas` Seasonal Naive, Moving Average & lightweight Holt-Winters protecting `512 MB` RAM; `statsmodels`/`scikit-learn` optional on `CLOUD_2GB_PROD` only) |

This stack is the simplest, Windows-safe, offline-capable architecture that satisfies every V1–V3 requirement in `docs/requirements.md` and every rule in `docs/project-rules.md` without premature complexity.

---

**Next Step:** Awaiting explicit user approval of `docs/tech-stack.md` before proceeding to **Step 7 — System Architecture**.
