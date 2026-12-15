# Run only from a normal, non-elevated Windows PowerShell session.
$ErrorActionPreference = 'Stop'
$backend = $PSScriptRoot
$repo = Split-Path -Parent $backend
$python = Join-Path $backend '.venv\Scripts\python.exe'
$scratchParent = Join-Path $env:LOCALAPPDATA 'ProfitLens-A0-Scratch'
$runRoot = Join-Path $scratchParent ('run-' + [guid]::NewGuid().ToString('N'))
$expectedHash = '58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97'

if ($scratchParent -match '(?i)OneDrive') { throw 'Local scratch parent resolves inside OneDrive.' }
if (Test-Path -LiteralPath $runRoot) { throw 'Run directory already exists.' }
New-Item -ItemType Directory -Path $runRoot -ErrorAction Stop | Out-Null
$env:TEMP = (Resolve-Path -LiteralPath $runRoot).Path
$env:TMP = $env:TEMP

Write-Host "A0 evidence directory: $runRoot"
Write-Host ('Windows identity: ' + [System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
& $python --version
if ($LASTEXITCODE -ne 0) { throw 'Python version check failed.' }

$probe = @'
import os
from pathlib import Path
from uuid import uuid4
parent = Path(os.environ['TEMP'])
child = parent / ('probe-' + uuid4().hex)
child.mkdir(mode=0o700)
item = child / 'check.txt'
item.write_text('ok', encoding='utf-8')
assert item.read_text(encoding='utf-8') == 'ok'
assert [p.name for p in child.iterdir()] == ['check.txt']
item.unlink()
child.rmdir()
print('TEMP PROBE: PASS')
'@
$probe | & $python -
if ($LASTEXITCODE -ne 0) { throw 'Temporary-directory probe failed. No tests were run.' }

$databaseGuard = @'
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.core.config import get_database_url, get_migration_database_url

# Every database-backed pytest fixture first uses TEST_DATABASE_URL when present.
raw = os.getenv('TEST_DATABASE_URL')
assert raw, 'TEST_DATABASE_URL must be explicitly configured for this run'
test = make_url(raw)
app = make_url(get_database_url())
migration = make_url(get_migration_database_url())
assert test.get_backend_name() == 'postgresql', 'Expected PostgreSQL'
assert test.host in ('127.0.0.1', 'localhost'), 'Test database must be local'
assert test.database == 'profitlens_test', 'Unexpected test database name'
assert test.username and test.password, 'Dedicated test credentials required'
assert test.username not in (app.username, migration.username), 'Test role must differ from app and migrator roles'
assert test.password not in (app.password, migration.password), 'Test password must differ from app and migrator passwords'
assert test.database not in (app.database, migration.database), 'Test database must differ from app and migration databases'
assert test.password != 'CHANGE_ME', 'Placeholder test password'
engine = create_engine(test, connect_args={'connect_timeout': 10})
try:
    with engine.connect() as conn:
        name, user, superuser = conn.execute(text('SELECT current_database(), current_user, rolsuper FROM pg_roles WHERE rolname = current_user')).one()
        assert name == test.database and user == test.username, 'Connected target differs from configured test URL'
        assert not superuser, 'Test role must not be a PostgreSQL superuser'
    print('DATABASE GUARD: PASS; local database=' + name + '; role=' + user + '; superuser=false')
finally:
    engine.dispose()
'@
Push-Location $backend
try {
    $databaseGuard | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Database isolation guard failed. No tests were run.' }

    $dataset = Join-Path $backend 'data\Sample - Superstore.csv'
    $before = (Get-FileHash -LiteralPath $dataset -Algorithm SHA256).Hash
    if ($before -ne $expectedHash) { throw 'Dataset checksum failed before tests.' }
    Write-Host "DATASET BEFORE: $before"

    $targetTemp = Join-Path $runRoot ('pytest-target-' + [guid]::NewGuid().ToString('N'))
    if (Test-Path -LiteralPath $targetTemp) { throw 'Targeted pytest directory already exists.' }
    $targetWatch = [System.Diagnostics.Stopwatch]::StartNew()
    & $python -m pytest -q -s -p no:cacheprovider --basetemp $targetTemp tests/test_foundation.py tests/test_health_smoke.py *> (Join-Path $runRoot 'targeted.log')
    $code = $LASTEXITCODE
    $targetWatch.Stop()
    Get-Content (Join-Path $runRoot 'targeted.log') | Select-Object -Last 14
    if ($code -ne 0) { throw "Targeted tests failed; see $runRoot\targeted.log" }
    Write-Host ('TARGETED WALL SECONDS: ' + [math]::Round($targetWatch.Elapsed.TotalSeconds, 2))

    $fullTemp = Join-Path $runRoot ('pytest-full-' + [guid]::NewGuid().ToString('N'))
    if (Test-Path -LiteralPath $fullTemp) { throw 'Full-suite pytest directory already exists.' }
    $fullWatch = [System.Diagnostics.Stopwatch]::StartNew()
    & $python -m pytest -q -s -p no:cacheprovider --basetemp $fullTemp tests *> (Join-Path $runRoot 'backend-full.log')
    $code = $LASTEXITCODE
    $fullWatch.Stop()
    Get-Content (Join-Path $runRoot 'backend-full.log') | Select-Object -Last 22
    if ($code -ne 0) { throw "Backend suite failed; see $runRoot\backend-full.log" }
    Write-Host ('BACKEND WALL SECONDS: ' + [math]::Round($fullWatch.Elapsed.TotalSeconds, 2))
    Write-Host 'RESOURCE MARKERS FROM BACKEND TESTS:'
    Select-String -Path (Join-Path $runRoot 'backend-full.log') -Pattern 'rss_mb=|peak_rss_mb=|parse_ms=|elapsed_ms=' | ForEach-Object { $_.Line }

    $after = (Get-FileHash -LiteralPath $dataset -Algorithm SHA256).Hash
    if ($after -ne $expectedHash) { throw 'Dataset checksum failed after tests.' }
    Write-Host "DATASET AFTER: $after"
    Write-Host 'A0 BACKEND VERIFICATION: COMPLETE'
    Write-Host "Evidence directory: $runRoot"
}
finally {
    Pop-Location
}
