param(
    [string]$SourceDir = (Resolve-Path "$PSScriptRoot\..\..").Path,
    [string]$DeployDir = "C:\Apps\EdgePulse",
    [string]$BackupDir = "C:\Backups\EdgePulse",
    [string]$LogsDir = "C:\Logs\EdgePulse",
    [string]$CommitSha = "manual"
)

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ErrorActionPreference = "Stop"
$env:PATH = "C:\Program Files\Git\cmd;C:\Program Files\PostgreSQL\16\bin;" + $env:PATH

function Invoke-NativeCommand {
    param(
        [scriptblock]$Command,
        [string]$ErrorMessage = "Native command failed",
        [switch]$CaptureOutput,
        [int[]]$AllowedExitCodes = @(0)
    )
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $global:LASTEXITCODE = 0
    $capturedText = ""
    try {
        if ($CaptureOutput) {
            $rawOut = & $Command 2>&1
            $exitCode = $LASTEXITCODE
            $capturedText = ($rawOut | ForEach-Object { "$_" }) -join "`n"
        } else {
            & $Command
            $exitCode = $LASTEXITCODE
        }
    } finally {
        $ErrorActionPreference = $prevPref
    }
    if ($AllowedExitCodes -notcontains $exitCode) {
        if ($capturedText) { Write-Host $capturedText }
        throw "$ErrorMessage (exit code $exitCode)"
    }
    $global:LASTEXITCODE = 0
    return $capturedText
}

function Read-DotEnvFile {
    param([string]$Path)
    $map = @{}
    if (-not (Test-Path $Path)) {
        throw "Production .env file missing at $Path"
    }
    Get-Content -Path $Path -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $kv = $line.Split("=", 2)
            $key = $kv[0].Trim()
            $val = $kv[1].Trim().Trim('"').Trim("'")
            $map[$key] = $val
        }
    }
    return $map
}

function Send-AdminTelegramAlert {
    param(
        [hashtable]$EnvMap,
        [string]$MessageText
    )
    $botToken = $EnvMap["TELEGRAM_BOT_TOKEN"]
    $adminId = $EnvMap["ADMIN_TELEGRAM_ID"]
    if (-not $botToken -or -not $adminId) { return }
    try {
        $uri = "https://api.telegram.org/bot$botToken/sendMessage"
        $payload = @{
            chat_id    = $adminId
            text       = $MessageText
            parse_mode = "HTML"
        } | ConvertTo-Json -Compress
        Invoke-RestMethod -Uri $uri -Method Post -ContentType "application/json; charset=utf-8" -Body ([System.Text.Encoding]::UTF8.GetBytes($payload)) -TimeoutSec 15 | Out-Null
    } catch {
        Write-Warning "Telegram deploy alert failed: $_"
    }
}

foreach ($dir in @($DeployDir, $BackupDir, $LogsDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
}

$envPath = Join-Path $DeployDir ".env"
$envMap = Read-DotEnvFile -Path $envPath
foreach ($k in $envMap.Keys) {
    [Environment]::SetEnvironmentVariable($k, $envMap[$k], "Process")
}

$shortSha = if ($CommitSha.Length -ge 7) { $CommitSha.Substring(0, 7) } else { $CommitSha }
Write-Host "Deploying EdgePulse AI commit $shortSha into $DeployDir (preserving .env and venv)"

# 1. Pre-migration online PostgreSQL snapshot via pg_dump -> .sql.gz + 7-day pruning (BEFORE stopping services)
$pgDump = "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
if (-not (Test-Path $pgDump)) {
    $cmdPg = Get-Command pg_dump.exe -ErrorAction SilentlyContinue
    if ($cmdPg) { $pgDump = $cmdPg.Source }
}
if (-not (Test-Path $pgDump)) {
    throw "pg_dump.exe not found at C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
}

$ts = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")
$rawSql = Join-Path $BackupDir "pre_deploy_${shortSha}_${ts}.sql"
$gzPath = "${rawSql}.gz"

$dbSyncUrl = $envMap["DATABASE_URL_SYNC"]
if (-not $dbSyncUrl) { throw "DATABASE_URL_SYNC missing in $envPath" }

try {
    Invoke-NativeCommand -ErrorMessage "pg_dump pre-migration backup failed" -Command {
        & $pgDump "--dbname=$dbSyncUrl" --no-owner --no-privileges "--file=$rawSql"
    }
} catch {
    Send-AdminTelegramAlert -EnvMap $envMap -MessageText "❌ <b>EdgePulse Deploy Aborted</b> ($shortSha)`npg_dump pre-migration backup failed."
    throw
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

# Prune backups older than 7 days
Get-ChildItem -Path $BackupDir -Filter "*.sql.gz" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item -Force

# 2. Stop all existing EdgePulse NSSM services and wait up to 10s to prevent Windows file locks (EBUSY / WinError 5)
$stopOrder = @("EdgePulse-Web", "EdgePulse-TelegramBot", "EdgePulse-Worker", "EdgePulse-API")
foreach ($name in $stopOrder) {
    $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($svc -and $svc.Status -ne "Stopped") {
        Write-Host "Stopping NSSM service: $name"
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & nssm stop $name
            $stopExit = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevPref
            $global:LASTEXITCODE = 0
        }
        if ($stopExit -ne 0) {
            Stop-Service -Name $name -Force -ErrorAction SilentlyContinue
        }
    }
}

$deadline = (Get-Date).AddSeconds(10)
foreach ($name in $stopOrder) {
    while ((Get-Date) -lt $deadline) {
        $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
        if (-not $svc -or $svc.Status -eq "Stopped") { break }
        Start-Sleep -Milliseconds 250
    }
    $svcFinal = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($svcFinal -and $svcFinal.Status -ne "Stopped") {
        Write-Warning "Force-stopping lingering service $name"
        Stop-Service -Name $name -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
    }
}

# 3. Sync repository files without touching .env or existing .venv/node_modules
Invoke-NativeCommand -AllowedExitCodes @(0, 1, 2, 3, 4, 5, 6, 7) -ErrorMessage "Robocopy repository sync failed" -Command {
    & robocopy $SourceDir $DeployDir /MIR `
        /XD ".git" ".venv" "venv" "node_modules" ".next" "audit_exports" "__pycache__" ".pytest_cache" `
        /XF ".env" ".env.*" "*.log" "*.sql" "*.sql.gz" `
        /NFL /NDL /NJH /NJS /NP
}

# 4. Ensure Python venv and install packages without pip cache (disk hygiene)
$venvDir = Join-Path $DeployDir ".venv"
$venvPy = Join-Path $venvDir "Scripts\python.exe"
$venvPip = Join-Path $venvDir "Scripts\pip.exe"
$venvAlembic = Join-Path $venvDir "Scripts\alembic.exe"

if (-not (Test-Path $venvPy)) {
    Invoke-NativeCommand -ErrorMessage "python -m venv failed" -Command { & python -m venv $venvDir }
}
Invoke-NativeCommand -ErrorMessage "pip install failed" -Command {
    & $venvPip install --no-cache-dir -r (Join-Path $DeployDir "backend\requirements.txt") -r (Join-Path $DeployDir "telegram-bot\requirements.txt")
}

# 5. Run Alembic migrations against online Supabase PostgreSQL (safely handling stderr INFO logs)
$alembicRev = "unknown"
Push-Location (Join-Path $DeployDir "backend")
try {
    try {
        Invoke-NativeCommand -ErrorMessage "alembic upgrade head failed" -Command {
            & $venvAlembic upgrade head
        }
    } catch {
        Send-AdminTelegramAlert -EnvMap $envMap -MessageText "❌ <b>EdgePulse Migration Failed</b> ($shortSha)`nalembic upgrade head aborted. Backup saved: $(Split-Path $gzPath -Leaf)"
        throw
    }

    $rawAlembicCur = Invoke-NativeCommand -CaptureOutput -ErrorMessage "alembic current failed" -Command {
        & $venvAlembic current
    }
    $revLine = ($rawAlembicCur -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -match "^[0-9a-zA-Z_]+(\s+\(head\))?$" } | Select-Object -Last 1)
    if ($revLine) {
        $alembicRev = $revLine
    } else {
        $alembicRev = ($rawAlembicCur -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("INFO") } | Select-Object -Last 1)
    }
    if (-not $alembicRev) { $alembicRev = "head" }
} finally {
    Pop-Location
}

# 6. Frontend production sync & build cache hygiene
$deployFrontend = Join-Path $DeployDir "frontend"
$sourceNext = Join-Path $SourceDir "frontend\.next"
$deployNext = Join-Path $deployFrontend ".next"

Push-Location $deployFrontend
try {
    if (Test-Path $sourceNext) {
        Invoke-NativeCommand -AllowedExitCodes @(0, 1, 2, 3, 4, 5, 6, 7) -ErrorMessage "Robocopy .next failed" -Command {
            & robocopy $sourceNext $deployNext /MIR /XD "cache" /NFL /NDL /NJH /NJS /NP
        }
        Invoke-NativeCommand -ErrorMessage "npm ci --omit=dev failed" -Command { & npm ci --omit=dev }
    } else {
        Invoke-NativeCommand -ErrorMessage "npm ci failed" -Command { & npm ci }
        Invoke-NativeCommand -ErrorMessage "npm run build failed" -Command { & npm run build }
    }
    $nextCache = Join-Path $deployNext "cache"
    if (Test-Path $nextCache) {
        Remove-Item -Recurse -Force $nextCache
    }
    Invoke-NativeCommand -AllowedExitCodes @(0, 1) -ErrorMessage "npm cache clean failed" -Command { & npm cache clean --force } | Out-Null
} finally {
    Pop-Location
}

# 7. Always sync NSSM service definitions (direct node.exe for EdgePulse-Web) & start all 4 services
& (Join-Path $PSScriptRoot "install_services.ps1") -DeployDir $DeployDir -LogsDir $LogsDir

$startOrder = @("EdgePulse-API", "EdgePulse-Worker", "EdgePulse-TelegramBot", "EdgePulse-Web")
foreach ($name in $startOrder) {
    Write-Host "Starting service: $name"
    Invoke-NativeCommand -ErrorMessage "nssm start $name failed" -Command { & nssm start $name }
}

# 8. Live HTTP health smoke tests (up to 30s retry)
$apiHealthy = $false
$webHealthy = $false
for ($i = 0; $i -lt 15; $i++) {
    if (-not $apiHealthy) {
        try {
            $apiResp = Invoke-RestMethod -Uri "http://127.0.0.1:8020/api/v1/health" -TimeoutSec 4
            if ($apiResp.success -and $apiResp.data.status -eq "healthy") {
                $apiHealthy = $true
            }
        } catch {
            # retry
        }
    }
    if (-not $webHealthy) {
        try {
            $webResp = Invoke-WebRequest -Uri "http://127.0.0.1:3020/" -UseBasicParsing -TimeoutSec 4
            if ($webResp.StatusCode -ge 200 -and $webResp.StatusCode -lt 400) {
                $webHealthy = $true
            }
        } catch {
            # retry
        }
    }
    if ($apiHealthy -and $webHealthy) { break }
    Start-Sleep -Seconds 2
}

$freeGb = [math]::Round(((Get-PSDrive C).Free / 1GB), 2)
$ramFreeMb = 0
$ramTotalMb = 0
try {
    $osMem = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
    $ramFreeMb = [math]::Round(($osMem.FreePhysicalMemory / 1024), 0)
    $ramTotalMb = [math]::Round(($osMem.TotalVisibleMemorySize / 1024), 0)
} catch {
    # fallback silently if WMI/CIM restricted
}
$statusEmoji = if ($apiHealthy -and $webHealthy) { "✅" } else { "⚠️" }
$msg = "$statusEmoji <b>EdgePulse AI Deploy Report</b>`n" +
       "• Commit: <code>$shortSha</code>`n" +
       "• Alembic: <code>$alembicRev</code>`n" +
       "• API (8020): <b>$apiHealthy</b> | Web (3020): <b>$webHealthy</b>`n" +
       "• RAM Free: <b>${ramFreeMb} MB / ${ramTotalMb} MB</b> | Disk Free (C:\): <b>${freeGb} GB</b>"

Send-AdminTelegramAlert -EnvMap $envMap -MessageText $msg

if (-not ($apiHealthy -and $webHealthy)) {
    throw "Health smoke test failed (API=$apiHealthy, Web=$webHealthy)"
}
Write-Host "Deploy completed successfully!"
