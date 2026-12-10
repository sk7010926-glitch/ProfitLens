# ProfitLens — Requirements Change Management & Planning Baseline Revision Report

**Date:** December 10, 2026  
**Baseline Preceding Revision:** Approved Development Phase 7 (`HEAD` `692f951`, verified by [phase-07-verification-report-r2.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-07-verification-report-r2.md)), Gap Analysis ([feature-gap-analysis.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/feature-gap-analysis.md)), and Project Directory Structure Audit  
**Authorization Scope:** Planning & documentation updates **only**. Zero application source modifications, zero dependency installs, zero DB migrations, zero dataset changes, and **Phase 8 has NOT started**.

---

## 1. Executive Summary

Following approval of Decisions **`D-01` through `D-06`**, all six core ProfitLens planning documents (`requirements.md`, `architecture.md`, `tech-stack.md`, `ui-ux-design.md`, `api-database-design.md`, and `testing-plan.md`) have been revised in lockstep to establish a single, contradiction-free baseline for the **15 approved features and updates** while strictly preserving implemented Phases 1–7 and all prior verification/remediation reports.

Key outcomes of this revision:
- **Exact 15-Feature Scope & Saved History Removal:** All 15 approved items (`NF-01`–`NF-07`, `NF-12`, `FU-01`–`FU-04`, `PF-01`–`PF-03`) are fully specified with unique Requirement IDs, API schemas, testing matrices, security rules, and acceptance criteria. Unapproved features—specifically previously drafted **Saved Analysis History (`analysis_runs` DB schema / `/api/history`)**—were cleanly removed across all planning specifications.
- **Shared-Engine Consolidation:** Three unified V2 deterministic backend engines (`DiagnosticInsightEngine`, `SimulationEngine`, `RecommendationRecoveryEngine`) plus a strictly gated conditional `TrueProfitCalculator` eliminate overlapping implementations between `NF-03`/`FU-03`/`NF-06`, `PF-02`/`NF-05`, and `PF-01`/`NF-07`.
- **Zero-Migration, `₹0`-Cost, `512 MB`-Safe Engineering:** `Alembic 001` & `002` satisfy Phases 8, 8B, V2, and V3 without unnecessary schema changes (`data_health`, `lineage`, and `column_mapping` persist cleanly in existing `metadata.json` sidecars). V3 Forecasting (`PF-03`) pivots to **lightweight pure NumPy/Pandas baselines & Holt-Winters smoothing (`0` heavy `scipy`/`statsmodels` tax)** on `CLOUD_512MB_DEMO` (`D-05`), restricting new dependencies solely to bounded **`openpyxl`** in Phase 8B (`NF-02`).

---

## 2. Approved Decisions Applied (`D-01`–`D-06`)

| Decision | Decision Summary | How Applied in Planning Baseline |
|---|---|---|
| **D-01** | Approve `NF-12` (Profitability Matrix), `FU-01` (Data Health Score), `FU-02` (Data Lineage), and `FU-04` (Responsive UI Optimization) for **Phase 8** | Added `FR-V1-17`–`19`, `NFR-07`, `AC-17`, `UX-AC-13`, `POST /api/datasets/{id}/matrix`, additive `data_health`/`lineage` payloads, and `TC-P8-01`–`04`. |
| **D-02** | Approve `NF-01` (Smart Column Mapping) and secure `NF-02` (Excel `.xlsx` Support) for **Phase 8B** | Added `FR-V1-20`–`21`, `AC-18`, `UX-AC-14`, `POST /api/datasets/inspect-columns`, ZIP/XML bomb & XXE rules, mandatory mapping confirmation modal, `openpyxl` dependency note, and `TC-P8B-01`–`02` / `MEM-TEST-EX-01`. |
| **D-03** | Approve **Shared-Engine Architecture** eliminating duplicate functionality | Defined `DiagnosticInsightEngine` (`NF-03`+`FU-03`+`NF-06`), `SimulationEngine` (`PF-01`+`NF-07`), and `RecommendationRecoveryEngine` (`PF-02`+`NF-05`) in `architecture.md` & `api-database-design.md`. |
| **D-04** | Approve conditional `NF-04` (True Profit Calculator) only with appropriate additional expense data & strict non-double-counting guard | Added `FR-V2-07`, `POST .../true-profit` requiring mapped expense columns OR incremental overhead + `confirm_expenses_not_already_deducted=true` (`422` block otherwise), prohibiting fabricated COGS on Superstore (`TC-V2-05`). |
| **D-05** | Approve **V3 Forecasting (`PF-03`)** with lightweight baseline models, chronological evaluation, & strict hosting memory limits | Updated `tech-stack.md`, `requirements.md`, and `testing-plan.md` to specify pure NumPy/Pandas `Seasonal Naive`, `Trailing Moving Average`, & lightweight exponential smoothing (`>= 18m` chronological holdout, zero `scipy`/`statsmodels` RSS overhead on `512 MB`, verified by `CLOUD-MEM-TEST-02`). |
| **D-06** | Planning document updates **only**; Phase 8 development **not** authorized | Only `docs/` planning files updated; source code, dependencies, DB migrations, and prior verification reports untouched. |

---

## 3. Updated Documents and Change Summary

| Document Path | Key Revisions Applied | Preserved Baseline |
|---|---|---|
| [requirements.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/requirements.md) | Updated Scope to v4.0 separating Implemented Phases 1–7 from Planned Phase 8/8B/V2/V3; added `FR-V1-17`–`21`, revised `FR-V2-01`–`07`, revised `FR-V3-01`–`04`, `NFR-07`, `AC-09`–`10`, `AC-17`–`18`, and updated Section 18; explicitly excluded Saved History. | Preserved `FR-V1-01`–`16`, `Section 11` KPIs, `DC-01`–`07`, `VAL-01`–`07`, `SEC-01`–`07`, `AC-01`–`08`, `AC-11`–`16`. |
| [architecture.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/architecture.md) | Updated Mermaid extension seams, Phase 8 `cleaning_service`/`analytics_service`/`export_service` notes (`FU-01`, `FU-02`, `NF-12`), `.xlsx` ZIP/XML bomb bounds (`Section 7.1`), shared-engine contracts (`Section 9.2`), and full sequential **Development Roadmap** (removing Saved History). | Preserved Modular Monolith, PostgreSQL+R2 outbox, `LOCAL_DEV`/`CLOUD_512MB_DEMO`/`CLOUD_2GB_PROD` profiles, and Phase 1–7 boundaries. |
| [tech-stack.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/tech-stack.md) | Added `openpyxl` strictly for Phase 8B (`NF-02`); updated V3 Forecasting comparison & dependency plan to pure NumPy/Pandas (`D-05`) saving `~80–150 MB` RSS (`statsmodels`/`scikit-learn` deferred strictly to verified `CLOUD_2GB_PROD` optional only); removed Saved History DB notes. | Preserved React 18 + Vite + Recharts, FastAPI, PostgreSQL 16 (`Neon`), R2/tmp/, Brevo/Resend, `concurrently`. |
| [ui-ux-design.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/ui-ux-design.md) | Tagged Implemented Phase 7 vs Planned Phase 8/8B/V2/V3 routes & modals (`Matrix`, `ColumnMappingModal`, shared `Insights & Profit Doctor`, `Simulator & Reverse Calculator`, `Conditional True Profit`, `Experimental Forecast`); added `UX-AC-13`–`15`. | Preserved WCAG 2.1 AA tokens, `@media print`, Global Filter Bar mental model, `UX-AC-01`–`12`. |
| [api-database-design.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/api-database-design.md) | Added Phase 8 `POST /matrix` + additive `data_health`/`lineage`; replaced `/api/history` with Phase 8B `/inspect-columns` + V2 shared endpoints (`/insights`, `/recommendations`, `/simulate/discount`, `/simulate/reverse`, `/true-profit`) + V3 `/forecast`; documented **zero-new-migration** decision for V1–V3. | Preserved all implemented V1 routes, `FilterState`, `ERR-01`–`03`, passphrase/CSRF/cookie contracts, and `Alembic 001`–`002` DDL. |
| [testing-plan.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/testing-plan.md) | Updated execution status to distinguish verified Phase 1–7 suites (`40` backend / `16` frontend) from planned tests; added `TC-P8-01`–`04`, `TC-P8B-01`–`02`, `MEM-TEST-EX-01`, `TC-V2-01`–`05`, `TC-V3-01`–`02`, and `CLOUD-MEM-TEST-02`. | Preserved all existing `TC-VAL-*`, `TC-KPI-*`, `TC-AUTH-*`, `TC-SEC-*`, `TC-DB-*`, `MEM-TEST-01`–`04`, `CLOUD-MEM-TEST-01`, and `TC-FE-*`. |

*(Note: No separate standalone roadmap file existed in `docs/`; the consolidated Updated Development Roadmap lives cleanly in [architecture.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/architecture.md#L360-L378) and [requirements.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/requirements.md#L310-L319) as well as Section 6 below.)*

---

## 4. Final Approved Feature Scope (15 Selected Features + Protected Core)

- **Retained Core Functionality (Phases 1–7 Implemented; Phase 8 Planned):** Auth (`register`, `verify`, `login`, `forgot/reset`, `profile`, `change-password`, `delete-account`), CSRF/IDOR/Rate Limits, Dataset Hub (`Sample - Superstore.csv` read-only + CSV upload + unlimited paginated error reports + cleaning + cleaned CSV export), Analytics Dashboard (`/dashboard`, `FR-V1-05`–`10`), Loss & Product Inspector (`/inspector`), Filtered Exports (`csv`, `json`, `@media print`, `FR-V1-11`).
- **8 Approved New Features:** `NF-01` (Smart Column Mapping), `NF-02` (Excel `.xlsx` Support), `NF-03` (Profit Doctor), `NF-04` (Conditional True Profit Calculator), `NF-05` (Profit Recovery Engine), `NF-06` (Anomaly Detection), `NF-07` (Reverse Profit Calculator), `NF-12` (Profitability Matrix).
- **4 Approved Existing Feature Updates:** `FU-01` (Data Health Score), `FU-02` (Data Lineage), `FU-03` (Automated Business Insights), `FU-04` (Responsive UI Optimization).
- **3 Retained Planned Features:** `PF-01` (Discount What-if Simulator), `PF-02` (Business Recommendations), `PF-03` (Lightweight Experimental Forecasting).
- **Explicitly Excluded:** Saved Analysis History (`analysis_runs` / `/api/history`), TOTP/MFA & passphrase generators (previously deferred), paid AI APIs, and unapproved features.

---

## 5. Requirements Traceability Matrix (All 15 Selected Features)

| Feature | Target Phase | Requirement ID(s) | Shared / Core Backend Module | API Contract | UI Acceptance | Planned Verification Test IDs |
|---|---|---|---|---|---|---|
| **NF-12** Profitability Matrix | Phase 8 | `FR-V1-17`, `AC-17` | `analytics_service.py` | `POST /api/datasets/{id}/matrix` | `UX-AC-13` | `TC-P8-01` |
| **FU-01** Data Health Score | Phase 8 | `FR-V1-18`, `AC-17` | `cleaning_service.py` | `DatasetDetailResponse.data_health` | `UX-AC-13` | `TC-P8-02` |
| **FU-02** Data Lineage | Phase 8 | `FR-V1-19`, `AC-17` | `cleaning_service.py`, `export_service.py` | `DatasetDetailResponse.lineage`, `export/json` | `UX-AC-13` | `TC-P8-03` |
| **FU-04** Responsive UI | Phase 8 | `NFR-07`, `AC-17` | Frontend CSS & Responsive Containers | Existing APIs | `UX-AC-08`, `UX-AC-13` | `TC-FE-09`, `TC-P8-04` |
| **NF-01** Smart Column Mapping | Phase 8B | `FR-V1-20`, `AC-18` | `validation_service.py` + mapping probe | `POST /api/datasets/inspect-columns`, `POST /upload` | `UX-AC-14` | `TC-P8B-01` |
| **NF-02** Excel Support | Phase 8B | `FR-V1-21`, `AC-18` | `excel_ingestor.py` -> `validation_service.py` | `POST /inspect-columns`, `POST /upload` | `UX-AC-14` | `TC-P8B-02`, `MEM-TEST-EX-01` |
| **NF-03** Profit Doctor | V2 (Phase 9) | `FR-V2-01`, `AC-09` | `extensions/insight_engine.py` *(Shared)* | `POST /api/datasets/{id}/insights` | `UX-AC-15` | `TC-V2-01` |
| **FU-03** Automated Business Insights | V2 (+V3 residual) | `FR-V2-02`, `FR-V3-04` | `extensions/insight_engine.py` *(Shared)* | `POST /api/datasets/{id}/insights` | `UX-AC-15` | `TC-V2-01` |
| **NF-06** Anomaly Detection | V2 (+V3 residual) | `FR-V2-03`, `FR-V3-04` | `extensions/insight_engine.py` / `anomaly_service.py` | `POST /api/datasets/{id}/insights` | `UX-AC-15` | `TC-V2-02` |
| **PF-01** Discount What-If Simulator | V2 (Phase 9) | `FR-V2-04`, `AC-09` | `extensions/simulation_service.py` *(Shared)* | `POST /api/datasets/{id}/simulate/discount` | `UX-AC-15` | `TC-V2-03` |
| **NF-07** Reverse Profit Calculator | V2 (Phase 9) | `FR-V2-05`, `AC-09` | `extensions/simulation_service.py` *(Shared)* | `POST /api/datasets/{id}/simulate/reverse` | `UX-AC-15` | `TC-V2-03` |
| **PF-02** Business Recommendations | V2 (Phase 9) | `FR-V2-06`, `AC-09` | `extensions/recommendations_service.py` *(Shared)* | `POST /api/datasets/{id}/recommendations` | `UX-AC-15` | `TC-V2-04` |
| **NF-05** Profit Recovery Engine | V2 (Phase 9) | `FR-V2-06`, `AC-09` | `extensions/recommendations_service.py` *(Shared)* | `POST /api/datasets/{id}/recommendations` | `UX-AC-15` | `TC-V2-04` |
| **NF-04** True Profit Calculator *(Cond.)* | V2 (Phase 9) | `FR-V2-07`, `AC-09` | `extensions/true_profit_service.py` | `POST /api/datasets/{id}/true-profit` | `UX-AC-15` | `TC-V2-05` |
| **PF-03** Experimental Forecasting | V3 (Phase 10) | `FR-V3-01`–`03`, `AC-10` | `extensions/forecast_service.py` | `POST /api/datasets/{id}/forecast` | `UX-AC-15` | `TC-V3-01`, `TC-V3-02`, `CLOUD-MEM-TEST-02` |

---

## 6. Updated Development Roadmap (`PLANNED ONLY` Beyond Phase 7)

1. **Phases 1–7 *(Implemented & Approved — Locked)*:** Project setup, PostgreSQL 16 (`001`–`002`), FastAPI core, Auth/CSRF, Dataset Upload/Validation/Error Reports, Cleaning/Analytics/Exports, Auth/Dataset Hub/Profile UI (`phase-07-verification-report-r2.md`).
2. **Phase 8 — V1 Dashboard, Inspector, Exports & Approved Phase 8 Updates:** Core `/dashboard` & `/inspector` (`FR-V1-05`–`11`), **`NF-12`** Profitability Matrix, **`FU-01`** Data Health Score, **`FU-02`** Data Lineage, and **`FU-04`** Responsive UI Optimization.
3. **Phase 8B — Flexible Spreadsheet Onboarding:** **`NF-01`** Smart Column Mapping (with mandatory user confirmation UI) + **`NF-02`** Secure `.xlsx` Support (`openpyxl` + ZIP/XML bomb & XXE guards).
4. **Phase 9 (V2) — Shared Deterministic Profit Intelligence & Simulation:** Shared `DiagnosticInsightEngine` (**`NF-03`**, **`FU-03`**, **`NF-06`** MAD/IQR outliers), Shared `SimulationEngine` (**`PF-01`**, **`NF-07`**), Shared `RecommendationRecoveryEngine` (**`PF-02`**, **`NF-05`**), and Conditional **`NF-04`** True Profit Calculator.
5. **Phase 10 (V3) — Lightweight Experimental Forecasting:** **`PF-03`** pure NumPy/Pandas `Seasonal Naive`, `Trailing Moving Average`, & `Holt-Winters` ES + chronological holdout evaluation + V3 seasonal residual insights (`FU-03`/`NF-06`).
6. **Complete Frontend–Backend Integration Verification:** Cross-feature reconciliation across V1–V3 under live Vite/FastAPI/PostgreSQL proxy sessions.
7. **Full Application Testing & Independent Verification Gate:** Full `pytest`, `vitest`, `vite build`, Chrome CDP responsive/accessibility sweeps (`1280/768/375`), `npm audit`, and `Sample - Superstore.csv` SHA-256 verification.
8. **Online Deployment (Phase 11) & Final Documentation:** Cloudflare Pages + `/api/*` Pages Function Proxy, Neon PostgreSQL, Render (`CLOUD_512MB_DEMO` / `CLOUD_2GB_PROD`), R2, Brevo/Resend, GitHub Actions CI/CD, runtime `CLOUD-MEM-TEST-01`/`02` verification, and final user/deployment documentation.

---

## 7. Shared-Engine Architecture Decisions (`D-03`)

- **`DiagnosticInsightEngine` (`NF-03` + `FU-03` + `NF-06`):** Single backend pass computes KPI anomalies, negative-margin clusters, discount cliffs, Pareto share, and MAD/IQR outliers (`kind="loss_diagnosis" | "driver_insight" | "anomaly"`), eliminating discordant rules or duplicate frontend copy.
- **`SimulationEngine` (`PF-01` + `NF-07`):** Single forward list-price projection (`L_i = Sales_i / (1 - Discount_i)` for `D_i < 1`, constant residual) reused by an inverse solver so Forward and Reverse scenarios reconcile within `$0.01`.
- **`RecommendationRecoveryEngine` (`PF-02` + `NF-05`):** Single service ranks review targets by observed loss and invokes `SimulationEngine` for conditional static-volume deltas, avoiding competing priority rankings or recovery guarantees.
- **Zero-Redundancy V1 Primitives (`FU-01`, `FU-02`):** Health scores derive strictly from existing validation/cleaning accumulators (`cleaning_service.py`), and lineage manifests extend `metadata.json` rather than rescanning CSVs or adding V1 database tables.

---

## 8. Dependency and Database Impact

- **Python Dependencies (`backend/requirements.txt`):**
  - Phase 8 & V2 (`NF-03`–`NF-07`, `NF-12`, `FU-01`–`04`, `PF-01`–`02`): **Zero new dependencies** (`Pandas` + `NumPy` + stdlib).
  - Phase 8B (`NF-02`): Add **`openpyxl>=3.1.5`** (MIT license) strictly with `read_only=True, data_only=True, keep_vba=False` and `zipfile` bomb pre-checks.
  - Phase 10 V3 (`PF-03`, `D-05`): **Zero mandatory heavy packages** on `CLOUD_512MB_DEMO` — pure NumPy/Pandas baselines & exponential smoothing protect the `512 MB` budget (`statsmodels`/`scikit-learn` remain optional for verified `CLOUD_2GB_PROD` only).
- **Frontend Dependencies (`frontend/package.json`):** **Zero new packages** across Phases 8–10 (`recharts ^2.13.3` already covers Matrix `<ScatterChart>` & Forecast CI bands).
- **Database Impact (`Alembic 001` & `002`):** **Zero new database migrations required** across Phase 8, Phase 8B, V2, and V3 because `.xlsx` normalizes to `'utf-8'` CSV during staging, `data_health`/`lineage`/`column_mapping` store cleanly inside `metadata.json` sidecars, and Saved History (`analysis_runs`) is excluded (`Section 7`).

---

## 9. Cost & Resource Assessment (`₹0` & `512 MB` Compliance)

- **Financial Cost:** **`₹0`** across development, libraries (all MIT/BSD open-source), testing, and zero-cost hosting target (`Cloudflare Pages` + `Neon Free` + `Render Free 512 MB` / `Brevo` / `R2` or ephemeral). Zero paid AI/LLM APIs introduced.
- **Memory & CPU Safeguards:**
  - `Phase 6 Verified Local Baseline:` Ingest Peak RSS = `159.19 MB` (`task-1830`); `CLOUD-MEM-TEST-01` (`architecture.md:278`) = `195.61 MB`.
  - Phase 8 & V2 pure NumPy/Pandas calculations add `< 15 MB` transient memory (`<= 500 ms` local latency preserved).
  - Phase 8B `.xlsx` limits uncompressed XML size (`<= 50 MB` on `CLOUD_512MB_DEMO`, `<= 150 MB` prod) before `openpyxl` opens the archive.
  - Phase 10 V3 pure NumPy/Pandas forecasting avoids `~80–150 MB` `scipy`/`statsmodels` permanent RSS overhead on `CLOUD_512MB_DEMO`. Runtime `CLOUD_MEM_TEST` measurements remain mandatory during Phase 8B, V3, and Phase 11 cloud deployment—untested cloud estimates are never treated as verified.

---

## 10. Security & Financial Accuracy Requirements Embedded

- **Excel (`NF-02`):** Pre-parse `zipfile` uncompressed XML inspection, macro/XXE/external-link rejection (`keep_vba=False`), `.xls` rejection, formula error cell blocking (`#REF!`, `#DIV/0!`, `#VALUE!`), and preserved `neutralize_csv_cell()` (`SEC-03`).
- **Smart Mapping (`NF-01`):** Mandatory explicit user confirmation for ambiguous headers; PII columns (`Customer Name`, `Customer ID`, `City`, `Postal Code`) redacted in preview and banned from logs (`SEC-04`).
- **Financial Accuracy:** Zero missing value fabrication; `Margin = N/A` when `Total Sales <= 0` (`ERR-03`); `NF-04` True Profit disabled on datasets lacking explicit cost columns unless user provides incremental overhead + confirms no double-counting (`422` otherwise); `NF-07` guards `Discount = 1.0`; `PF-02`/`NF-05`/`NF-03`/`FU-03` ban causal claims and profit-recovery guarantees; `PF-03` enforces chronological holdouts + `>= 18` monthly periods.
- **Auth & Ownership:** Preserves existing Argon2id passphrases, host-only cookies, CSRF `X-ProfitLens-Client: 1` + proxy secret, `require_verified_user` (`403` on `/inspect-columns` & `/upload`), and `require_owned_dataset` (`401`/`403`/`404`).

---

## 11. Cross-Document Consistency Results

Ran automated cross-document keyword & requirement ID scan (`task-1973`, `task-1976`, `task-1995`) across all 6 edited specs:
- **15 Approved Features Covered Consistently:** `NF-01`–`NF-07`, `NF-12`, `FU-01`–`FU-04`, and `PF-01`–`PF-03` align identically across `requirements.md`, `architecture.md`, `tech-stack.md`, `ui-ux-design.md`, `api-database-design.md`, and `testing-plan.md`.
- **Zero Conflicting Saved History / Heavy V3 Mandates:** Scan confirmed zero active `/api/history` or `analysis_runs` endpoints/tables remain anywhere (explicit exclusion notes only), and `tech-stack.md` aligns cleanly with `D-05` lightweight forecasting.
- **Zero Premature Code or Untouched Baseline Violations:** `git status --short` confirms ONLY the 6 planned docs (`M`) plus this report (`??`) were touched; `Sample - Superstore.csv` retains exact `SHA-256: 58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`; Phases 1–7 verification/remediation reports remain completely intact.

---

## 12. Risks and Remaining Limitations

1. **Live Cloud Container Behavior Deferred:** `CLOUD_512MB_DEMO` RSS for `.xlsx` (`MEM-TEST-EX-01`), V3 lightweight forecasting (`CLOUD-MEM-TEST-02`), Cloudflare Pages Functions streaming latency, and Render cold-start timing remain planning safeguards until empirical testing in Phase 8B/10/11.
2. **Custom Dataset History Sufficiency (`PF-03`):** Uploaded retail CSVs covering fewer than `18` contiguous monthly periods cannot run meaningful seasonal (`period=12`) holdout benchmarks and will display explicit insufficiency notices rather than forcing misleading forecasts.
3. **Optional Post-Line Overhead Judgment (`NF-04`):** Even with the double-deduction checkbox, users supplying external overhead remain responsible for ensuring entered monthly expenses correspond to the uploaded dataset's time window and active filter scope (UI warning required).

---

## 13. Project Directory Compliance

Re-verified cleanly against [project-rules.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/project-rules.md):
- Zero files moved, renamed, or created outside `docs/` (`backend/`, `frontend/`, `backend/data/`, and root configs remain completely untouched).
- Planned Phase 8B (`excel_ingestor.py`), V2 (`backend/app/extensions/*.py`), and UI additions map strictly inside `backend/` and `frontend/`.

---

## 14. Phase 8 Readiness Assessment

- **Status:** **READY FOR EXPLICIT HUMAN GO-AHEAD** *(Not Started)*
- **Why Ready:** Phase 7 passed independent re-audit (`APPROVED` in [phase-07-verification-report-r2.md](file:///c:/Users/sathish%20M/OneDrive/Documents/ProfitLens/docs/phase-07-verification-report-r2.md)), Directory Structure Audit passed cleanly (`0` violations), and all 6 planning specs now cleanly anchor **Phase 8** (`Core Dashboard`, `Inspector`, `Exports`, **`NF-12`** Profitability Matrix, **`FU-01`** Data Health Score, **`FU-02`** Data Lineage, and **`FU-04`** Responsive UI) without breaking changes or extra dependencies.
- **Open Approval Gate:** Explicit project-owner authorization is required to begin **Development Phase 8** implementation.
