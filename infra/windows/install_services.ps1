param(
    [string]$DeployDir = "C:\Apps\EdgePulse",
    [string]$LogsDir = "C:\Logs\EdgePulse",
    [string]$NssmPath = "nssm"
)

$ErrorActionPreference = "Stop"

function Invoke-Nssm {
    param([string[]]$Arguments)
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $global:LASTEXITCODE = 0
    try {
        & $NssmPath @Arguments
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevPref
    }
    if ($code -ne 0) {
        throw "nssm $($Arguments -join ' ') failed with exit code $code"
    }
    $global:LASTEXITCODE = 0
}

if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
}

$venvPy = Join-Path $DeployDir ".venv\Scripts\python.exe"
$nodeCmd = Get-Command node.exe -ErrorAction SilentlyContinue
$nodeExe = if ($nodeCmd) { $nodeCmd.Source } else { "C:\Program Files\nodejs\node.exe" }
if (-not (Test-Path $nodeExe)) {
    throw "node.exe not found at $nodeExe"
}

$services = @(
    @{
        Name    = "EdgePulse-API"
        Display = "EdgePulse AI FastAPI Core (8020)"
        App     = $venvPy
        Args    = "-m uvicorn app.main:app --host 127.0.0.1 --port 8020 --workers 1 --limit-concurrency 64 --timeout-keep-alive 15"
        Dir     = (Join-Path $DeployDir "backend")
        Env     = @("PYTHONUNBUFFERED=1", "PYTHONUTF8=1", "PYTHONOPTIMIZE=1")
    },
    @{
        Name    = "EdgePulse-Worker"
        Display = "EdgePulse AI ARQ Async Worker"
        App     = $venvPy
        Args    = "-m arq app.workers.arq_worker.WorkerSettings"
        Dir     = (Join-Path $DeployDir "backend")
        Env     = @("PYTHONUNBUFFERED=1", "PYTHONUTF8=1", "PYTHONOPTIMIZE=1")
    },
    @{
        Name    = "EdgePulse-TelegramBot"
        Display = "EdgePulse AI Aiogram 3 Telegram Bot"
        App     = $venvPy
        Args    = "-m bot.main"
        Dir     = (Join-Path $DeployDir "telegram-bot")
        Env     = @("PYTHONUNBUFFERED=1", "PYTHONUTF8=1", "PYTHONOPTIMIZE=1")
    },
    @{
        Name    = "EdgePulse-Web"
        Display = "EdgePulse AI Next.js 15 Frontend (3020)"
        App     = $nodeExe
        Args    = "node_modules\next\dist\bin\next start -H 127.0.0.1 -p 3020"
        Dir     = (Join-Path $DeployDir "frontend")
        Env     = @("NODE_ENV=production", "PORT=3020", "NODE_OPTIONS=--max-old-space-size=384")
    }
)

foreach ($svc in $services) {
    $svcName = $svc.Name
    $existing = Get-Service -Name $svcName -ErrorAction SilentlyContinue
    if (-not $existing) {
        Write-Host "Installing NSSM service: $svcName"
        Invoke-Nssm -Arguments @("install", $svcName, $svc.App, $svc.Args)
    } else {
        Write-Host "Updating existing NSSM service: $svcName"
        Invoke-Nssm -Arguments @("set", $svcName, "Application", $svc.App)
        Invoke-Nssm -Arguments @("set", $svcName, "AppParameters", $svc.Args)
    }

    $outLog = Join-Path $LogsDir "$svcName.out.log"
    $errLog = Join-Path $LogsDir "$svcName.err.log"

    Invoke-Nssm -Arguments @("set", $svcName, "DisplayName", $svc.Display)
    Invoke-Nssm -Arguments @("set", $svcName, "AppDirectory", $svc.Dir)
    Invoke-Nssm -Arguments @("set", $svcName, "Start", "SERVICE_AUTO_START")
    Invoke-Nssm -Arguments @("set", $svcName, "AppRestartDelay", "3000")
    Invoke-Nssm -Arguments @("set", $svcName, "AppStdout", $outLog)
    Invoke-Nssm -Arguments @("set", $svcName, "AppStderr", $errLog)
    Invoke-Nssm -Arguments @("set", $svcName, "AppRotateFiles", "1")
    Invoke-Nssm -Arguments @("set", $svcName, "AppRotateOnline", "1")
    Invoke-Nssm -Arguments @("set", $svcName, "AppRotateBytes", "10485760")
    Invoke-Nssm -Arguments (@("set", $svcName, "AppEnvironmentExtra") + $svc.Env)
}

Write-Host "All 4 EdgePulse NSSM services configured cleanly with 10MB log rotation."
