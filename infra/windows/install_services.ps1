param(
    [string]$DeployDir = "C:\Apps\EdgePulse",
    [string]$LogsDir = "C:\Logs\EdgePulse",
    [string]$NssmPath = "nssm"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
}

$venvPy = Join-Path $DeployDir ".venv\Scripts\python.exe"
$npmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npmCmd) {
    $npmCmd = "C:\Program Files\nodejs\npm.cmd"
}

$services = @(
    @{
        Name    = "EdgePulse-API"
        Display = "EdgePulse AI FastAPI Core (8020)"
        App     = $venvPy
        Args    = "-m uvicorn app.main:app --host 127.0.0.1 --port 8020"
        Dir     = (Join-Path $DeployDir "backend")
    },
    @{
        Name    = "EdgePulse-Worker"
        Display = "EdgePulse AI ARQ Async Worker"
        App     = $venvPy
        Args    = "-m arq app.workers.arq_worker.WorkerSettings"
        Dir     = (Join-Path $DeployDir "backend")
    },
    @{
        Name    = "EdgePulse-TelegramBot"
        Display = "EdgePulse AI Aiogram 3 Telegram Bot"
        App     = $venvPy
        Args    = "-m bot.main"
        Dir     = (Join-Path $DeployDir "telegram-bot")
    },
    @{
        Name    = "EdgePulse-Web"
        Display = "EdgePulse AI Next.js 15 Frontend (3020)"
        App     = $npmCmd
        Args    = "run start -- -H 127.0.0.1 -p 3020"
        Dir     = (Join-Path $DeployDir "frontend")
    }
)

foreach ($svc in $services) {
    $svcName = $svc.Name
    $existing = Get-Service -Name $svcName -ErrorAction SilentlyContinue
    if (-not $existing) {
        Write-Host "Installing NSSM service: $svcName"
        & $NssmPath install $svcName $svc.App $svc.Args
        if ($LASTEXITCODE -ne 0) { throw "Failed to install service $svcName" }
    } else {
        Write-Host "Updating existing NSSM service: $svcName"
        & $NssmPath set $svcName Application $svc.App
        & $NssmPath set $svcName AppParameters $svc.Args
    }

    $outLog = Join-Path $LogsDir "$svcName.out.log"
    $errLog = Join-Path $LogsDir "$svcName.err.log"

    & $NssmPath set $svcName DisplayName $svc.Display
    & $NssmPath set $svcName AppDirectory $svc.Dir
    & $NssmPath set $svcName Start SERVICE_AUTO_START
    & $NssmPath set $svcName AppRestartDelay 3000
    & $NssmPath set $svcName AppStdout $outLog
    & $NssmPath set $svcName AppStderr $errLog
    & $NssmPath set $svcName AppRotateFiles 1
    & $NssmPath set $svcName AppRotateOnline 1
    & $NssmPath set $svcName AppRotateBytes 10485760
    & $NssmPath set $svcName AppEnvironmentExtra "PYTHONUNBUFFERED=1" "PYTHONUTF8=1"
}

Write-Host "All 4 EdgePulse NSSM services configured with 10MB log rotation."
