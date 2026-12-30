param(
  [string]$PgBin = $(if ($env:OBSIDIAN_PG_BIN) { $env:OBSIDIAN_PG_BIN } elseif (Test-Path "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe") { "C:\Program Files\PostgreSQL\18\bin" } elseif (Test-Path "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe") { "C:\Program Files\PostgreSQL\17\bin" } else { "C:\Program Files\PostgreSQL\18\bin" }),
  [string]$DataDir = $(if ($env:OBSIDIAN_PG_DATA) { $env:OBSIDIAN_PG_DATA } elseif (-not (Test-Path "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe") -and (Test-Path (Join-Path (Split-Path -Parent $PSScriptRoot) "data-pg17"))) { Join-Path (Split-Path -Parent $PSScriptRoot) "data-pg17" } else { Join-Path (Split-Path -Parent $PSScriptRoot) "data" })
)

$resolvedDataDir = [System.IO.Path]::GetFullPath($DataDir)
$pgCtl = Join-Path $PgBin "pg_ctl.exe"

if (-not (Test-Path $pgCtl)) {
  Write-Error "pg_ctl.exe not found at $pgCtl. Set OBSIDIAN_PG_BIN or pass -PgBin."
  exit 1
}

# Fast mode cleanly disconnects active clients and flushes checkpoints before stopping
& $pgCtl -D $resolvedDataDir -m fast stop
exit $LASTEXITCODE
