param(
  [string]$PgBin = $(if ($env:OBSIDIAN_PG_BIN) { $env:OBSIDIAN_PG_BIN } elseif (Test-Path "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe") { "C:\Program Files\PostgreSQL\18\bin" } elseif (Test-Path "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe") { "C:\Program Files\PostgreSQL\17\bin" } else { "C:\Program Files\PostgreSQL\18\bin" }),
  [string]$DataDir = $(if ($env:OBSIDIAN_PG_DATA) { $env:OBSIDIAN_PG_DATA } elseif (-not (Test-Path "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe") -and (Test-Path (Join-Path (Split-Path -Parent $PSScriptRoot) "data-pg17"))) { Join-Path (Split-Path -Parent $PSScriptRoot) "data-pg17" } else { Join-Path (Split-Path -Parent $PSScriptRoot) "data" }),
  [string]$LogFile = $(if ($env:OBSIDIAN_PG_LOG) { $env:OBSIDIAN_PG_LOG } else { Join-Path (Split-Path -Parent $PSScriptRoot) "logs\startup.log" }),
  [int]$TimeoutSeconds = 20
)

$resolvedDataDir = [System.IO.Path]::GetFullPath($DataDir)
$resolvedLogFile = [System.IO.Path]::GetFullPath($LogFile)
$pgCtl = Join-Path $PgBin "pg_ctl.exe"
$pgIsReady = Join-Path $PgBin "pg_isready.exe"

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

# Spawn pg_ctl via WMI Win32_Process.Create so postgres.exe is detached from temporary terminal job objects.
$cmdLine = "`"$pgCtl`" -D `"$resolvedDataDir`" -l `"$resolvedLogFile`" -w start"
$spawned = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmdLine } -ErrorAction SilentlyContinue
if (-not $spawned -or $spawned.ReturnValue -ne 0) {
  # Fallback to direct pg_ctl if WMI is unavailable
  & $pgCtl -D $resolvedDataDir -l $resolvedLogFile -w start
  if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to start PostgreSQL (exit code $LASTEXITCODE). Check $resolvedLogFile."
    exit $LASTEXITCODE
  }
}

# Bounded readiness check
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$ready = $false
while ((Get-Date) -lt $deadline) {
  & $pgCtl -D $resolvedDataDir status *> $null
  if ($LASTEXITCODE -eq 0) {
    if (Test-Path $pgIsReady) {
      & $pgIsReady -h 127.0.0.1 -p 5433 -q
      if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
      }
    } else {
      $ready = $true
      break
    }
  }
  Start-Sleep -Milliseconds 300
}

if (-not $ready) {
  Write-Error "PostgreSQL did not become ready on port 5433 within ${TimeoutSeconds}s. Check $resolvedLogFile."
  exit 1
}

& $pgCtl -D $resolvedDataDir status
exit $LASTEXITCODE
