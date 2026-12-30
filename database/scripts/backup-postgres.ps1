param(
  [string]$PgBin = $(if ($env:OBSIDIAN_PG_BIN) { $env:OBSIDIAN_PG_BIN } elseif (Test-Path "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe") { "C:\Program Files\PostgreSQL\18\bin" } elseif (Test-Path "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe") { "C:\Program Files\PostgreSQL\17\bin" } else { "C:\Program Files\PostgreSQL\18\bin" }),
  [string]$EnvFile = $(Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "backend\.env"),
  [string]$BackupDir = $(Join-Path (Split-Path -Parent $PSScriptRoot) "backups")
)

$resolvedBackupDir = [System.IO.Path]::GetFullPath($BackupDir)
$pgDump = Join-Path $PgBin "pg_dump.exe"

if (-not (Test-Path $pgDump)) {
  Write-Error "pg_dump.exe not found at $pgDump. Set OBSIDIAN_PG_BIN or pass -PgBin."
  exit 1
}

$hostName = "localhost"
$port = 5433
$username = "obsidian_user"
$database = "obsidian_ai"
$previousPgPassword = $env:PGPASSWORD
$setTempPassword = $false

if (Test-Path $EnvFile) {
  $dbLine = Get-Content $EnvFile | Where-Object { $_ -match "^DATABASE_URL=" } | Select-Object -First 1
  if ($dbLine) {
    $rawUrl = ($dbLine -replace "^DATABASE_URL=", "").Trim().Trim('"').Trim("'")
    if ($rawUrl -match "^postgres(?:ql)?(?:\+psycopg)?://([^:]+):([^@]+)@([^:/]+):(\d+)/([^?]+)") {
      $username = $Matches[1]
      if (-not $env:PGPASSWORD) {
        $env:PGPASSWORD = $Matches[2]
        $setTempPassword = $true
      }
      $hostName = $Matches[3]
      $port = [int]$Matches[4]
      $database = $Matches[5]
    }
  }
}

New-Item -ItemType Directory -Force -Path $resolvedBackupDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outFile = Join-Path $resolvedBackupDir "${database}_${timestamp}.dump"

try {
  Write-Output "Creating logical backup at $outFile ..."
  & $pgDump -h $hostName -p $port -U $username -F c -f $outFile $Database
  if ($LASTEXITCODE -ne 0) {
    if (Test-Path $outFile) { Remove-Item $outFile -Force -ErrorAction SilentlyContinue }
    Write-Error "pg_dump failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
  }
  Write-Output "Backup created successfully: $outFile"
  exit 0
} finally {
  if ($setTempPassword) {
    $env:PGPASSWORD = $previousPgPassword
  }
}
