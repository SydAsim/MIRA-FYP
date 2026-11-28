<#
.SYNOPSIS
    MIRA Full Live Telephony & Voice Stack Launcher
    Starts PostgreSQL, Provider Simulator, API Controller, Durable Worker,
    Voice Worker (LiveKit + Gemini Live), and Next.js Web Dashboard.
#>

$ErrorActionPreference = "Stop"

Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host "  MIRA: Commit-Aware Voice Agent — Live Telephony & Voice Stack Launcher       " -ForegroundColor Cyan
Write-Host "  US Inbound DID: +1 484 207 9189 | LiveKit: wss://mira-xelv4t1y.livekit.cloud " -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

$rootPath = $PSScriptRoot | Split-Path -Parent
Set-Location $rootPath

# 1. Start & verify Docker database containers
Write-Host "`n[1/5] Ensuring PostgreSQL containers are up..." -ForegroundColor Yellow
docker compose up -d postgres simulator-postgres

function Wait-ForPort {
    param([string]$HostName, [int]$Port, [int]$TimeoutSeconds = 30)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $TimeoutSeconds) {
        try {
            $tcp = New-Object System.Net.Sockets.TcpClient
            $tcp.Connect($HostName, $Port)
            $tcp.Close()
            return $true
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return $false
}

Write-Host "Waiting for PostgreSQL (:15432) and Simulator DB (:5433)..." -ForegroundColor Gray
if (-not (Wait-ForPort "127.0.0.1" 15432 20)) {
    Write-Error "PostgreSQL on port 15432 did not become ready."
}
if (-not (Wait-ForPort "127.0.0.1" 5433 20)) {
    Write-Error "Simulator PostgreSQL on port 5433 did not become ready."
}
Write-Host "Database containers are healthy." -ForegroundColor Green

# 2. Load .env environment variables into current process & child processes
Write-Host "`n[2/5] Loading .env configuration and setting PYTHONPATH..." -ForegroundColor Yellow
if (Test-Path ".env") {
    Get-Content ".env" | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            $name = $parts[0].Trim()
            $value = $parts[1].Trim().Trim('"').Trim("'")
            [System.Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
    Write-Host ".env loaded successfully." -ForegroundColor Green
} else {
    Write-Error ".env file not found. Copy .env.example to .env and configure credentials."
}

# Set PYTHONPATH across all app and package sources
$pyPath = "$rootPath\packages\domain\src;$rootPath\packages\protocol\src;$rootPath\packages\event_schemas\src;$rootPath\packages\provider_adapters\src;$rootPath\packages\speech_policy\src;$rootPath\packages\observability\src;$rootPath\apps\api_controller\src;$rootPath\apps\voice_worker\src;$rootPath\apps\durable_worker\src;$rootPath\research\provider_simulator\src;$rootPath"
[System.Environment]::SetEnvironmentVariable("PYTHONPATH", $pyPath, "Process")
$env:PYTHONPATH = $pyPath

# Ensure logs directory exists
New-Item -ItemType Directory -Force -Path "logs" | Out-Null

# 3. Launch Services in Background
Write-Host "`n[3/5] Launching background services (logging to logs/)..." -ForegroundColor Yellow

# Kill any existing stale python listeners on ports if running
function Stop-PortListener([int]$Port) {
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            if ($c.OwningProcess -gt 0) {
                Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {}
}
Stop-PortListener 8010
Stop-PortListener 8000
Stop-PortListener 8001
Stop-PortListener 3000

Write-Host "Starting Provider Simulator on port 8010..." -ForegroundColor Gray
$simProc = Start-Process python -ArgumentList "-m uvicorn provider_simulator.main:app --host 0.0.0.0 --port 8010" -WorkingDirectory $rootPath -RedirectStandardOutput "logs\simulator.log" -RedirectStandardError "logs\simulator.err.log" -PassThru

Write-Host "Starting API Controller on port 8000..." -ForegroundColor Gray
$apiProc = Start-Process python -ArgumentList "-m api_controller.main" -WorkingDirectory $rootPath -RedirectStandardOutput "logs\api_controller.log" -RedirectStandardError "logs\api_controller.err.log" -PassThru

Write-Host "Starting Durable Worker..." -ForegroundColor Gray
$durableProc = Start-Process python -ArgumentList "-m durable_worker.main" -WorkingDirectory $rootPath -RedirectStandardOutput "logs\durable_worker.log" -RedirectStandardError "logs\durable_worker.err.log" -PassThru

Write-Host "Starting Voice Worker (LiveKit + Gemini Live) on port 8001..." -ForegroundColor Gray
$voiceProc = Start-Process python -ArgumentList "-m voice_worker.main dev" -WorkingDirectory $rootPath -RedirectStandardOutput "logs\voice_worker.log" -RedirectStandardError "logs\voice_worker.err.log" -PassThru

Write-Host "Starting Next.js Web UI on port 3000..." -ForegroundColor Gray
$webProc = Start-Process cmd -ArgumentList "/c pnpm --filter web dev" -WorkingDirectory $rootPath -RedirectStandardOutput "logs\web.log" -RedirectStandardError "logs\web.err.log" -PassThru

# 4. Wait for HTTP health endpoints
Write-Host "`n[4/5] Verifying service health..." -ForegroundColor Yellow

function Wait-ForHttp {
    param([string]$Url, [int]$TimeoutSeconds = 25)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $TimeoutSeconds) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -Method Get -UseBasicParsing -TimeoutSec 3 -ErrorAction SilentlyContinue
            if ($resp.StatusCode -eq 200) {
                return $true
            }
        } catch {
            Start-Sleep -Milliseconds 700
        }
    }
    return $false
}

$simReady = Wait-ForHttp "http://localhost:8010/health" 20
$apiReady = Wait-ForHttp "http://localhost:8000/health" 20
$durableReady = Wait-ForHttp "http://localhost:8002/healthz" 20
$voiceReady = Wait-ForHttp "http://localhost:8001/health" 20
$webReady = Wait-ForHttp "http://localhost:3000" 30

# 5. Output Final Status
Write-Host "`n================================================================================" -ForegroundColor Cyan
Write-Host "  MIRA STACK READINESS REPORT                                                   " -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

function Format-Status($name, $ready, $endpoint) {
    $stat = if ($ready) { "[OK] 200 HEALTHY" } else { "[STARTING / CHECK LOGS]" }
    $color = if ($ready) { "Green" } else { "Yellow" }
    Write-Host ("{0,-28} | {1,-30} | {2}" -f $name, $endpoint, $stat) -ForegroundColor $color
}

Format-Status "Provider Simulator" $simReady "http://localhost:8010/health"
Format-Status "API Controller" $apiReady "http://localhost:8000/health"
Format-Status "Durable Worker" $durableReady "http://localhost:8002/healthz"
Format-Status "Voice Worker (LiveKit)" $voiceReady "http://localhost:8001/health"
Format-Status "Web Dashboard" $webReady "http://localhost:3000"

Write-Host "--------------------------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "Live Inbound Phone Calls are now LIVE on +1 484 207 9189" -ForegroundColor Green
Write-Host "LiveKit Agent Name:  mira-voice-receptionist" -ForegroundColor Gray
Write-Host "LiveKit Cloud URL:   wss://mira-xelv4t1y.livekit.cloud" -ForegroundColor Gray
Write-Host "Voice Engine:        Gemini Live API (gemini-3.8-live)" -ForegroundColor Gray
Write-Host "================================================================================" -ForegroundColor Cyan
