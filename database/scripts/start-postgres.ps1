param(
  [string]$PgBin = $(if ($env:OBSIDIAN_PG_BIN) { $env:OBSIDIAN_PG_BIN } else { "C:\Program Files\PostgreSQL\18\bin" }),
  [string]$DataDir = $(if ($env:OBSIDIAN_PG_DATA) { $env:OBSIDIAN_PG_DATA } else { Join-Path (Split-Path -Parent $PSScriptRoot) "data" }),
  [string]$LogFile = $(if ($env:OBSIDIAN_PG_LOG) { $env:OBSIDIAN_PG_LOG } else { Join-Path (Split-Path -Parent $PSScriptRoot) "logs\startup.log" })
)

$resolvedDataDir = [System.IO.Path]::GetFullPath($DataDir)
$resolvedLogFile = [System.IO.Path]::GetFullPath($LogFile)
$pgCtl = Join-Path $PgBin "pg_ctl.exe"

if (-not (Test-Path $pgCtl)) {
  Write-Error "pg_ctl.exe not found at $pgCtl. Set OBSIDIAN_PG_BIN or pass -PgBin."
  exit 1
}

if (-not (Test-Path $resolvedDataDir)) {
  Write-Error "PostgreSQL data directory not found at $resolvedDataDir. Set OBSIDIAN_PG_DATA or pass -DataDir."
  exit 1
}

# Guard against starting a duplicate PostgreSQL instance on the same data directory
& $pgCtl -D $resolvedDataDir status *> $null
if ($LASTEXITCODE -eq 0) {
  Write-Output "Dedicated OBSIDIAN AI PostgreSQL instance is already running ($resolvedDataDir)."
  exit 0
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $resolvedLogFile) | Out-Null

& $pgCtl -D $resolvedDataDir -l $resolvedLogFile -w start
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}
& $pgCtl -D $resolvedDataDir status
exit $LASTEXITCODE
