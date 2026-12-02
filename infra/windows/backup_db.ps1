param(
    [string]$DeployDir = "C:\Apps\EdgePulse",
    [string]$BackupDir = "C:\Backups\EdgePulse",
    [int]$RetentionDays = 7
)

$ErrorActionPreference = "Stop"
$env:PATH = "C:\Program Files\PostgreSQL\16\bin;" + $env:PATH

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
}

$envPath = Join-Path $DeployDir ".env"
if (-not (Test-Path $envPath)) {
    throw "Missing .env at $envPath"
}

$envMap = @{}
Get-Content -Path $envPath -Encoding UTF8 | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $kv = $line.Split("=", 2)
        $envMap[$kv[0].Trim()] = $kv[1].Trim().Trim('"').Trim("'")
    }
}

$dbSyncUrl = $envMap["DATABASE_URL_SYNC"]
if (-not $dbSyncUrl) { throw "DATABASE_URL_SYNC missing in .env" }

$pgDump = "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
if (-not (Test-Path $pgDump)) {
    $cmdPg = Get-Command pg_dump.exe -ErrorAction SilentlyContinue
    if ($cmdPg) { $pgDump = $cmdPg.Source }
}
if (-not (Test-Path $pgDump)) {
    throw "pg_dump.exe not found"
}

$ts = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")
$rawSql = Join-Path $BackupDir "daily_${ts}.sql"
$gzPath = "${rawSql}.gz"

& $pgDump "--dbname=$dbSyncUrl" --no-owner --no-privileges "--file=$rawSql"
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

$inStream = [System.IO.File]::OpenRead($rawSql)
try {
    $outStream = [System.IO.File]::Create($gzPath)
    try {
        $gzStream = New-Object System.IO.Compression.GZipStream($outStream, [System.IO.Compression.CompressionLevel]::Optimal)
        try {
            $inStream.CopyTo($gzStream)
        } finally {
            $gzStream.Dispose()
        }
    } finally {
        $outStream.Dispose()
    }
} finally {
    $inStream.Dispose()
}
Remove-Item -Path $rawSql -Force

Get-ChildItem -Path $BackupDir -Filter "*.sql.gz" | Where-Object {
    $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays)
} | Remove-Item -Force

Write-Host "Backup complete: $gzPath"
