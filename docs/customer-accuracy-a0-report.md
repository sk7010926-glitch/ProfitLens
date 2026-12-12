# ProfitLens Phase A0 · baseline and environment verification

12 December 2026 · Windows local · Additional spend ₹0

## 1. Environment verification

- Baseline commit `8297d28c940ee6f5ca5a55855557c718edad239e`. Initial Git status showed three pre-existing untracked documents, namely the accepted audit, the implementation plan and the Stage 9 independent verification report. No tracked changes were present at start.
- Reviewed the [project rules](project-rules.md), [accepted audit](customer-accuracy-research-audit.md), [implementation plan](customer-accuracy-implementation-plan.md), [Stage 9 verification](phase-09-verification-report.md), [architecture](architecture.md) and [testing plan](testing-plan.md). The conditional approval covers A0 only.
- Windows 11 build 26300. The Windows user token was medium integrity with the Administrators group marked deny-only, and the successful private-scratch runner confirmed `IsUserAnAdmin() == 0`. Python 3.13.7 and pytest 8.4.2 ran from the existing backend virtual environment. Node 24.18.0 and npm 11.16.0 were installed. Existing Python packages included FastAPI 0.165.0, SQLAlchemy 2.0.58, psycopg 3.3.9, pandas 2.3.3, NumPy 2.5.5, psutil 7.2.2, Alembic 1.20.1, openpyxl 3.1.5 and xlrd 2.0.2.
- Redacted configuration check confirmed development / `LOCAL_DEV` / local blob storage / console email. Runtime and migration configuration referred to the local development database. Explicit test configuration referred to a separate loopback PostgreSQL 16.16 database. The dedicated configured test role could connect but lacked database creation privilege. Test execution used or attempted isolated scratch resources and never used production credentials.

## 2. Windows permission diagnosis

The previous six errors occurred during `tmp_path` fixture setup. Planning reproduced Windows error 5 when listing the existing per-user pytest directory. A0 reproduced error 5 with a fresh `0700` child under the Windows local temp parent inside the managed sandbox, including a failed initial cleanup. Python 3.13 applies a special ACL on Windows for this creation mode, and installed pytest uses it for temporary directories. The difference between managed and normal non-elevated execution is directly observed. The precise effective ACL/token interaction and ownership of the old pytest directory remain unverified. [Phase A plan](customer-accuracy-implementation-plan.md#5-implementation-sequence-and-windows-verification-recovery), [Python Windows mkdir behavior](https://docs.python.org/3.13/library/os.html#os.mkdir).

## 3. Resolution and supporting evidence

The approved normal Windows runner created a uniquely named private directory beneath local AppData Temp outside OneDrive. The same non-elevated interpreter verified empty listing, file creation, readback and deletion under `0700`. Its pytest child used that directory via `TEMP`, `TMP` and `PYTEST_DEBUG_TEMPROOT`. All nine targeted foundation and health tests passed in 7.26 seconds, including the six previously blocked fixtures. The scratch tree was removed and the earlier empty probe was recovered separately. Test assertions, ACLs, security settings and dependencies were preserved. The only warning was the existing Starlette TestClient deprecation.

The isolated integration fixtures applied committed migrations in a private, disposable PostgreSQL 16.16 cluster. It listened only on loopback, used a one-time SCRAM credential and was stopped and removed after verification. Pre-existing databases and committed schema definitions were untouched. The first cluster launch stalled while the Windows launcher held an output pipe open despite the database reaching readiness. A file-backed launcher log resolved the orchestration issue. The stalled private instance was stopped and its scratch directory removed before the successful retry.

The first integration run also exposed a separate path-length problem. The private temp directory, pytest's per-user/numbered nesting and deep atomic blob paths combined to produce Windows error 206, and file creation beyond that path boundary also produced file-not-found errors. A representative failing atomic blob path was 293 characters. A shorter private directory name and a fresh explicit pytest `--basetemp` child reduced the equivalent path to 230 characters by removing the default per-user/numbered nesting. This change stays local to the test process.

## 4. Regression and build results

The first isolated full backend attempt ran 47 tests and produced 20 passes and 27 failures in 113.09 seconds with the long scratch path. The frontend suite then passed 24/24 in 5.38 seconds. Vite 8.4.1 built 454 modules in 2.94 seconds and generated 760,773 bytes of files in scratch. The dashboard bundle was 442.70 kB (113.17 kB gzip). The external outDir warning was expected for the fresh disposable output directory.

The short-path retry completed the following sequence. Backend pytest emitted the same Starlette deprecation warning. The temporary build output was removed with the private scratch tree.

| Check | Final result | Duration |
| --- | --- | ---: |
| Targeted foundation and health | 9 passed | 7.26 s |
| Full backend on isolated PostgreSQL | 47 passed, zero failures or skips | 172.49 s |
| Full frontend | 24 passed across nine files | 5.13 s |
| Vite production build | 454 modules, 760,773 output bytes | 2.97 s |
| Existing financial reconciliation tests | 3 passed, zero failures or skips | 13.86 s |
| API benchmark and independent reconciliation | Exit 0 | See measurements below |

## 5. Financial reconciliation

Independent read-only stdlib CSV and Decimal calculations used the original Windows-1252 file. The filtered reference kept the first occurrence of each exact business row excluding Row ID, then selected West and Furniture. These are source-level controls. API-to-control findings are reported separately.

| Scope | Lines / orders | Exact sales | Exact order-line profit | Loss lines / exact gross loss | Exact >20% discount profit |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 9,994 / 5,009 | 2,297,200.8603 | 286,397.0217 | 1,871 / 156,131.2857 | −135,376.0560 |
| West + Furniture + exclude | 707 / 595 | 252,612.7435 | 11,504.9503 | 155 / 12,657.9337 | −8,200.5820 |

The three existing checks covered Superstore KPI and duplicate controls, filter/inspector/export parity and V2-A diagnostic reconciliation. An additional authenticated API run compared dashboard and matrix totals, JSON totals and independently summed CSV rows to the Decimal source controls at cent precision. Both slices had zero sales and profit variance. The inspector loss-line counts agreed exactly. Dashboard gross loss and the insights discount cohort also matched the independent amounts.

| Scope | Reconciled sales | Reconciled profit | Gross loss / loss lines | >20% discount profit | JSON / CSV export bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 2,297,200.86 | 286,397.02 | 156,131.29 / 1,871 | −135,376.06 | 43,432 / 2,507,063 |
| West + Furniture + exclude | 252,612.74 | 11,504.95 | 12,657.93 / 155 | −8,200.58 | 28,978 / 180,849 |

## 6. Performance and resource baseline

The benchmark used the existing `CLOUD_512MB_DEMO` test settings with local blobs, a 5 MB upload limit, 10,000-row chunks, an 80 MB single-dataset and cache limit, one cached dataset, and two analytics slots. It made authenticated FastAPI TestClient calls against the real app and local isolated PostgreSQL process. Ingest ran on the complete 9,994-line reference file. The analytics workload used West + Furniture + duplicate exclusion and the default inspector page and matrix limit. Cold means evicted application DataFrame cache before each request. Warm means one discarded priming call and a resident DataFrame. Filesystem and database caches were available throughout. The initial benchmark stopped at fixture registration because the reserved `.test` domain was rejected by the application's email schema. The successful run used an example.com fixture address and the same local console adapter.

| Operation | n | Min ms | Median ms | p95/max ms | Process CPU total ms | One-core-equivalent CPU | Response bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Built-in ingest | 3 | 2,111.118 | 2,175.619 | 2,189.484 | 6,125.000 | 94.6% | 6,134 |
| Dashboard cold | 10 | 88.605 | 96.267 | 176.377 | 1,156.250 | 102.5% | 17,767 |
| Dashboard warm | 10 | 18.948 | 21.679 | 34.543 | 250.000 | 107.2% | 17,767 |
| Inspector cold | 10 | 93.861 | 123.892 | 199.334 | 1,296.875 | 98.3% | 23,403 |
| Inspector warm | 10 | 23.234 | 38.346 | 63.203 | 406.250 | 101.3% | 23,403 |
| Matrix cold | 10 | 91.135 | 103.473 | 236.067 | 1,171.875 | 96.5% | 86,013 |
| Matrix warm | 10 | 18.375 | 22.010 | 34.513 | 203.125 | 90.8% | 86,013 |
| Insights cold | 10 | 93.911 | 118.099 | 166.662 | 1,234.375 | 98.1% | 16,211 |
| Insights warm | 10 | 23.154 | 24.182 | 29.885 | 234.375 | 94.3% | 16,211 |

CPU is Windows Python-process user plus system time across each series, divided by total series wall time for the one-core equivalent. It includes TestClient and worker-thread overhead and excludes the separate PostgreSQL process. Values above 100% can occur with more than one active thread and coarse Windows accounting. Nearest-rank p95 equals the maximum at these sample counts. Response size is the materialized body without transport overhead.

- All observed ingests met the 5-second target. All measured analytics requests met 500 ms.
- Windows peak process working set before the separate reconciliation was 211,628,032 bytes (201.82 MiB), below the 512 MB ceiling and 400 MB headroom target for this workload. At the checkpoint the working set was 184,958,976 bytes (176.39 MiB). The host reported 12 logical CPUs, eight physical cores and 16,869,146,624 bytes RAM. PostgreSQL RSS is outside the app process reading.
- Original source 2,287,806 bytes. Stored artifacts totaled 1,160,629 bytes including source gzip 548,909, cleaned gzip 604,552, metadata 6,605, error gzip 71 and error summary 492. One resident DataFrame occupied 6,108,946 bytes according to cache accounting.
- These measurements cover the local reference workload. They establish an A0 comparison baseline for later changes. Linux cloud behavior and peak concurrency at the hosting boundary remain future verification.

### Reproduction

Use a short, fresh private local AppData Temp child outside OneDrive and verify the non-elevated identity can create, list, write, read and remove files in it under `0700`. Set `$a0Scratch` to this root. Initialize the installed PostgreSQL 16 with `initdb -D <scratch>/pgdata -U a0_runner --auth=scram-sha-256 --pwfile <private-one-use-file> -E UTF8 --no-locale`. Use a regenerated test-only password and remove the password file after initialization. Start using `pg_ctl -D <scratch>/pgdata -l <scratch>/postgres.log -o "-h 127.0.0.1 -p <unused-port>" -w -t 30 start`. Redirect launcher output to a private file on Windows. Verify the PostgreSQL version and loopback address, then create `profitlens_a0` inside the disposable instance. In the test child process, bind `TEST_DATABASE_URL`, `DATABASE_URL` and `MIGRATION_DATABASE_URL` exclusively to this instance. Set `ENVIRONMENT=test`, `STORAGE_BACKEND=local`, `EMAIL_BACKEND=console`, and set `TEMP`, `TMP`, `LOCAL_STORAGE_DIR` and `LOG_DIR` to private scratch locations. Keep URLs and credentials out of output.

From the repository root, run sequentially. Each pytest base must be a unique, nonexistent child of scratch.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path $a0Scratch 'h') tests/test_foundation.py tests/test_health_smoke.py
.\.venv\Scripts\python.exe -m pytest -q --tb=line -p no:cacheprovider --basetemp (Join-Path $a0Scratch 't') tests
Pop-Location
npm.cmd --prefix frontend test -- --reporter=dot
npm.cmd --prefix frontend run build -- --outDir (Join-Path $a0Scratch 'frontend-dist')
Push-Location backend
$a0Reconciliation = @(
  'tests/test_cleaning_analytics_and_exports.py::test_superstore_cleaning_kpis_breakdowns_and_duplicate_toggle_tc_kpi_01_02'
  'tests/test_cleaning_analytics_and_exports.py::test_filter_reconciliation_exports_formula_guard_and_ownership_tc_kpi_06_exp_sec'
  'tests/test_v2_a_insights_and_anomalies.py::test_shared_insights_profit_doctor_reconciliation_and_security_tc_v2_01'
)
.\.venv\Scripts\python.exe -m pytest -q --tb=line -p no:cacheprovider --basetemp (Join-Path $a0Scratch 'r') @a0Reconciliation
Pop-Location
```

Apply committed migrations only in the disposable test instance before benchmarking. From `backend/`, run the following timing and resource harness with `.\.venv\Scripts\python.exe -` and `A0_SCRATCH` set to the verified short private root. Use a fresh fixture user and scratch storage directory.

```python
import math, os, statistics, time
from pathlib import Path
import psutil
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from app.main import create_app
from tests.test_cleaning_analytics_and_exports import (
    CSRF_HEADERS, _register_and_verify, _settings,
)

root = Path(os.environ["A0_SCRATCH"])
url = os.environ["TEST_DATABASE_URL"]
assert url == os.environ["DATABASE_URL"] == os.environ["MIGRATION_DATABASE_URL"]
target = make_url(url)
assert target.host == "127.0.0.1" and target.database == "profitlens_a0"
assert target.username == "a0_runner" and not target.query
settings = _settings(root / "bench", url, "CLOUD_512MB_DEMO")
app = create_app(settings)
proc = psutil.Process()

def cpu_time():
    times = proc.cpu_times()
    return times.user + times.system

def measure(call):
    wall, cpu = time.perf_counter(), cpu_time()
    response = call()
    sample = ((time.perf_counter() - wall) * 1000,
              (cpu_time() - cpu) * 1000, len(response.content))
    assert response.is_success, response.status_code
    return response, sample

def report(label, samples):
    wall, cpu, size = zip(*samples)
    print(label, len(wall), min(wall), statistics.median(wall),
          sorted(wall)[math.ceil(0.95 * len(wall)) - 1], max(wall),
          sum(cpu), 100 * sum(cpu) / sum(wall), min(size), max(size))

with TestClient(app) as client:
    _register_and_verify(client, app, email="a0-bench@example.com",
                         full_name="A0 Fixture",
                         passphrase="A0 private benchmarking passphrase 2026")
    ingest = []
    for index in range(3):
        app.state.session_store.clear_all()
        response, sample = measure(
            lambda: client.post("/api/datasets/builtin", headers=CSRF_HEADERS))
        ingest.append(sample)
        route = "/api/datasets/" + response.json()["dataset_id"]
        if index < 2:
            assert client.delete(route, headers=CSRF_HEADERS).is_success
    report("ingest", ingest)

    filters = {"regions": ["West"], "categories": ["Furniture"],
               "duplicate_mode": "exclude"}
    for endpoint in ("dashboard", "inspector", "matrix", "insights"):
        def post():
            return client.post(route + "/" + endpoint, headers=CSRF_HEADERS,
                               json={"filters": filters})
        for cold in (True, False):
            app.state.session_store.clear_all()
            if not cold:
                assert post().is_success
            samples = []
            for _ in range(10):
                if cold:
                    app.state.session_store.clear_all()
                    assert app.state.session_store.cache_count == 0
                _, sample = measure(post)
                assert app.state.session_store.cache_count == 1
                samples.append(sample)
            report(f"{endpoint} {'cold' if cold else 'warm'}", samples)
    print("working set", proc.memory_info().peak_wset, proc.memory_info().rss)
    print("cache", app.state.session_store.snapshot_stats())
    print("stored bytes", [(p.name, p.stat().st_size)
                           for p in settings.local_storage_dir.rglob("*") if p.is_file()])
```

Stop the disposable cluster with `pg_ctl -D <scratch>/pgdata -m fast -w -t 30 stop`, verify the stopped state and remove the verified scratch tree. Hash the original file with `Get-FileHash -Algorithm SHA256 -LiteralPath 'backend/data/Sample - Superstore.csv'`.

## 7. Dataset checksum

Pre-run, post-benchmark and final SHA-256 of `backend/data/Sample - Superstore.csv` matched the Stage 9 reference `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97`.

## 8. Remaining blockers

No mandatory A0 blockers remain. Future Windows runs should retain the verified non-elevated identity and short private scratch configuration. The exact ACL detail behind the managed-runner access denial remains undetermined. The Starlette TestClient deprecation remains a nonblocking warning.

## 9. A0 acceptance verdict

**PASSED.** The nine targeted tests, sequential isolated regression and build, focused financial checks, Decimal/API reconciliation, measured performance baseline and dataset integrity check all completed. The report is the only new workspace deliverable. A1–A6, public demo and hosting remain outside this task and require owner direction.
