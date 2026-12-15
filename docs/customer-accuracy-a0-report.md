# Customer accuracy A0 — baseline and environment verification

15 December 2026 · **BLOCKED** · Additional spend ₹0

## Baseline and controls

- Repository HEAD: `498a11a5805056aacc0cdb86a45fa3b1696ab4e5`. No application logic changed.
- Source: `backend/data/Sample - Superstore.csv`; SHA-256 `58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97` before and after testing.
- Independent stdlib CSV/Decimal read using Windows-1252: 9,994 lines, 5,009 distinct orders, 1,871 loss lines, exact Sales 2,297,200.8603 and Profit 286,397.0217. These agree with the accepted raw controls.
- Windows test identity: current non-elevated runner; Python 3.13.7, pytest 8.4.2, Node 24.18.0. PostgreSQL is running locally. Tests use the repository virtual environment and existing dependencies; no paid service or external resource was added.

## Windows fixture recovery

With the same Python interpreter and token, a fresh `mode=0o700` directory under both `backend/tmp` and the user temp root could be created but writing a file inside it raised `PermissionError [Errno 13]`. This reproduces the Python 3.13/pytest `tmp_path` access failure on a newly named path. The targeted command, run from `backend/`, was:

```text
TEMP=<resolved backend/tmp> TMP=<resolved backend/tmp> .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_foundation.py tests/test_health_smoke.py
```

Result: **3 passed, 6 setup errors** in 83.18 s. All six required fixture-dependent tests remain unexecuted. No ACL, sandbox, security assertion, or application behavior was changed. The plan's recovery gate is therefore blocked under this runner; an approved normal developer or isolated CI identity with a verified private scratch root is required.

### Follow-up environment investigation

Read-only inspection in the same managed runner showed the current Windows SID `S-1-5-21-1261794692-3897149401-2058776226-1001` (`MSI\sathish M`) at medium integrity; the Administrators group is deny-only, consistent with a non-elevated token. The failed fresh workspace child is owned by that same account. Its ACL contains owner full control and inherited account full control, plus an inherited `Everyone` deny for `DeleteSubdirectoriesAndFiles`. This ACL does not by itself explain a denied file write. Python 3.13's `mode=0o700` creation and the managed execution context may interact; the evidence cannot isolate either as the sole cause. A normal non-elevated terminal must repeat the same create/list/write/read/remove probe under a local non-synced scratch parent before pytest is run. No ACL edits or sandbox changes are authorized.

The owner subsequently reported that this private-directory probe **passed** in normal non-elevated Windows PowerShell with Python 3.13.7. This narrows the problem to the managed execution context or its effective permissions; it does not yet prove a specific sandbox or ACL mechanism. Targeted pytest and the full regression have not yet been rerun under that successful identity. The owner report is recorded separately from tool-verified test results.

The follow-up runner `backend/a0-verify.ps1` is prepared but has **not been executed**. It pipes multiline Python through stdin, checks the configured `TEST_DATABASE_URL` rather than constructing a URL by changing only the database name, verifies a distinct local test role and live database identity without printing credentials, rechecks a fresh private temp child, and gives each pytest run a unique nonexistent `--basetemp` path. It checks each native exit code immediately and stops on failure. Its full-suite log captures existing resource-test markers. A subsequent review found no completed `run-*` evidence directory or targeted/full backend result in the normal-terminal scratch location. This preparation does not change the BLOCKED status.

## Test and build results

| Check | Result |
| --- | --- |
| Backend targeted foundation and health | 3 passed, 6 setup errors; BLOCKED |
| Backend complete suite | 8 passed, 39 setup errors in 66.14 s; BLOCKED |
| Frontend complete suite | First concurrent run: 22 passed, 2 dashboard loading wait timeouts. Standalone rerun: 24 passed across 9 files in 10.22 s |
| Frontend production build | Passed, Vite build 6.87 s |

## Resource baseline and limits

One independent source-control pass took 0.7292 s wall, 0.3125 s process CPU and ended at 20.83 MiB RSS. This is a raw CSV/Decimal read, not the required application ingest/query or peak-RSS profile. The required ten cold and ten warm dashboard, matrix, inspector and insights measurements, concurrent behavior, 5/10 MB upload peak RSS, and response/export size controls remain unverified. The <512 MB hard ceiling and <400 MB target therefore cannot be certified in A0.

The accepted Stage 9 independent report at commit `8297d28` provides a historical Windows `CLOUD_512MB_DEMO` reference: ten cold dashboard trials (median 203.58 ms, max 306.83 ms), ten warm trials (median 59.83 ms, max 123.01 ms), and observed process RSS 184.18 MB. These are reusable historical controls, not a fresh A0 run or evidence for the additional matrix, inspector, insights, CPU, and workload profiles in the current plan. The prepared full-suite run will capture the existing 5.5 MB CSV, workbook, and other resource assertions if the database and temp gates pass.

## Exit decision

**BLOCKED.** Section 5 requires nine executed targeted tests and a repeatable full backend/frontend/build baseline. Fixture-dependent security tests have not executed in this runner. The frontend suite and production build passed on the final run, and the source checksum remained unchanged. No A1 work was started. Stop at A0 pending an isolated Windows test identity and a clean verification rerun.
