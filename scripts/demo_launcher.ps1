param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("start", "stop", "check-backend", "check-frontend")]
    [string]$Action,

    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot,

    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$PidFile = Join-Path $Root ".demo_launcher_pids.json"
$BackendUrl = "http://127.0.0.1:8000"
$BackendHealthUrl = "http://127.0.0.1:8000/api/health"
$FrontendUrl = "http://127.0.0.1:5173"

function Get-PortListeners {
    param([int]$Port)
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if (-not $conns) { return @() }
    $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
    $result = @()
    foreach ($p in $pids) {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $p" -ErrorAction SilentlyContinue
        $result += [PSCustomObject]@{
            Pid         = [int]$p
            Name        = if ($proc) { $proc.Name } else { "unknown" }
            CommandLine = if ($proc) { [string]$proc.CommandLine } else { "" }
        }
    }
    return $result
}

function Test-BackendHealth {
    try {
        $resp = Invoke-RestMethod -Uri $BackendHealthUrl -Method Get -TimeoutSec 3
        if ($resp.status -eq "ok" -and $resp.dataset -eq "OULAD" -and $resp.models_loaded -eq $true) {
            return @{ State = "OULAD_OK"; Info = $resp }
        }
        if ($resp.is_demo_model -eq $true -or $resp.model_version -eq "v1.0.0") {
            return @{ State = "LEGACY_PHASE1"; Info = $resp }
        }
        return @{ State = "DEGRADED"; Info = $resp }
    } catch {
        return @{ State = "UNREACHABLE"; Info = $_.Exception.Message }
    }
}

function Test-FrontendUp {
    try {
        $resp = Invoke-WebRequest -Uri $FrontendUrl -Method Get -UseBasicParsing -TimeoutSec 3
        if ($resp.StatusCode -eq 200) {
            $body = [string]$resp.Content
            if ($body -match "vite|root|Academic|AcademiXAI") {
                return @{ State = "VITE_OK"; Status = 200 }
            }
            return @{ State = "OTHER_HTTP"; Status = 200 }
        }
        return @{ State = "OTHER_HTTP"; Status = $resp.StatusCode }
    } catch {
        return @{ State = "UNREACHABLE"; Status = 0 }
    }
}

function Save-PidRecord {
    param(
        [int]$BackendPid,
        [string]$BackendCmd,
        [int]$FrontendPid,
        [string]$FrontendCmd
    )
    $existing = @{
        project_root  = $Root
        saved_at_utc  = (Get-Date).ToUniversalTime().ToString("o")
        backend_pid   = $null
        backend_cmd   = ""
        frontend_pid  = $null
        frontend_cmd  = ""
    }
    if (Test-Path -LiteralPath $PidFile) {
        try {
            $prev = Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json
            if ($prev.project_root -eq $Root) {
                $existing.backend_pid = $prev.backend_pid
                $existing.backend_cmd = [string]$prev.backend_cmd
                $existing.frontend_pid = $prev.frontend_pid
                $existing.frontend_cmd = [string]$prev.frontend_cmd
            }
        } catch { }
    }
    if ($BackendPid -gt 0) {
        $existing.backend_pid = $BackendPid
        $existing.backend_cmd = $BackendCmd
    }
    if ($FrontendPid -gt 0) {
        $existing.frontend_pid = $FrontendPid
        $existing.frontend_cmd = $FrontendCmd
    }
    $existing | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $PidFile -Encoding UTF8
}

function Stop-TrackedPid {
    param(
        [string]$Label,
        [object]$SavedPid,
        [string]$ExpectedToken
    )
    if ($null -eq $SavedPid -or [int]$SavedPid -le 0) {
        Write-Host "[$Label] No launcher-tracked PID recorded."
        return
    }
    $pidInt = [int]$SavedPid
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $pidInt" -ErrorAction SilentlyContinue
    if (-not $proc) {
        Write-Host "[$Label] PID $pidInt is already stopped."
        return
    }
    $cmdLine = [string]$proc.CommandLine
    if ($ExpectedToken -and ($cmdLine -notlike "*$ExpectedToken*")) {
        Write-Host "[$Label] SKIPPED PID $pidInt because its command line no longer matches the launcher service (safety guard)."
        Write-Host "          Detected: $cmdLine"
        return
    }
    Write-Host "[$Label] Stopping launcher process tree PID $pidInt..."
    & taskkill.exe /PID $pidInt /T /F | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[$Label] Stopped PID $pidInt cleanly."
    } else {
        Write-Host "[$Label] Warning: taskkill returned exit code $LASTEXITCODE for PID $pidInt."
    }
}

if ($Action -eq "stop") {
    Write-Host "========================================"
    Write-Host "STOPPING ACADEMIC PERFORMANCE SYSTEM"
    Write-Host "========================================"
    Write-Host ""
    if (-not (Test-Path -LiteralPath $PidFile)) {
        Write-Host "No launcher PID file found (.demo_launcher_pids.json)."
        Write-Host "This script only stops processes started by run_demo.bat."
        Write-Host ""
        Write-Host "Manual safe shutdown procedure:"
        Write-Host "  1. Close the 'Academic Backend (Port 8000)' and 'Academic Frontend (Port 5173)' terminal windows."
        Write-Host "  2. Or inspect ports in PowerShell:"
        Write-Host "       Get-NetTCPConnection -LocalPort 8000,5173 -State Listen | Select-Object LocalPort,OwningProcess"
        Write-Host "     Then stop only verified PIDs: taskkill /PID <pid> /T /F"
        exit 0
    }
    $data = Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json
    Stop-TrackedPid -Label "Backend"  -SavedPid $data.backend_pid  -ExpectedToken "uvicorn app.main:app"
    Stop-TrackedPid -Label "Frontend" -SavedPid $data.frontend_pid -ExpectedToken "5173"
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host ""
    Write-Host "Launcher-tracked services processed. Unrelated Python and Node.js processes were not touched."
    exit 0
}

if ($Action -eq "start") {
    if (-not $PythonExe) {
        Write-Error "Missing -PythonExe argument."
        exit 1
    }

    Write-Host "[2/4] Starting backend..."
    $beListeners = @(Get-PortListeners -Port 8000)
    $beStartedPid = 0
    $beCmdToken = "uvicorn app.main:app --host 127.0.0.1 --port 8000"

    if ($beListeners.Count -gt 0) {
        $health = Test-BackendHealth
        if ($health.State -eq "OULAD_OK") {
            Write-Host "      Backend is already running on port 8000 (OULAD models loaded). Skipping duplicate launch."
        } elseif ($health.State -eq "LEGACY_PHASE1") {
            $pidList = ($beListeners | ForEach-Object { "$($_.Pid) ($($_.Name))" }) -join ", "
            Write-Host "ERROR: Port 8000 is occupied by an OLDER Phase 1 demo backend (v1.0.0 synthetic demo)."
            Write-Host "       PID(s): $pidList"
            Write-Host "       To avoid killing unrelated processes, this launcher did NOT stop it automatically."
            Write-Host "       Please close that older backend window or run:"
            foreach ($l in $beListeners) {
                Write-Host "         taskkill /PID $($l.Pid) /T /F"
            }
            Write-Host "       Then double-click run_demo.bat again."
            exit 10
        } else {
            $pidList = ($beListeners | ForEach-Object { "$($_.Pid) ($($_.Name))" }) -join ", "
            Write-Host "ERROR: Port 8000 is already occupied by another process or unhealthy service."
            Write-Host "       PID(s): $pidList"
            Write-Host "       Health check state: $($health.State)"
            Write-Host "       Free port 8000 safely and re-run run_demo.bat."
            exit 11
        }
    } else {
        $beInner = "title Academic Backend (Port 8000) && `"$PythonExe`" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
        $beProc = Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", $beInner) -WorkingDirectory $BackendDir -PassThru
        $beStartedPid = [int]$beProc.Id
        Write-Host "      Launched backend window (PID $beStartedPid). Loading 8 OULAD pipelines..."
    }

    Write-Host "[3/4] Starting frontend..."
    $feListeners = @(Get-PortListeners -Port 5173)
    $feStartedPid = 0
    $feCmdToken = "npm.cmd run dev -- --host 127.0.0.1 --port 5173"

    if ($feListeners.Count -gt 0) {
        $feCheck = Test-FrontendUp
        if ($feCheck.State -eq "VITE_OK") {
            Write-Host "      Frontend is already running on port 5173. Skipping duplicate launch."
        } else {
            $pidList = ($feListeners | ForEach-Object { "$($_.Pid) ($($_.Name))" }) -join ", "
            Write-Host "ERROR: Port 5173 is already occupied by another process."
            Write-Host "       PID(s): $pidList"
            Write-Host "       Close that process and re-run run_demo.bat."
            if ($beStartedPid -gt 0) {
                Save-PidRecord -BackendPid $beStartedPid -BackendCmd $beCmdToken -FrontendPid 0 -FrontendCmd ""
            }
            exit 12
        }
    } else {
        $feInner = "title Academic Frontend (Port 5173) && npm.cmd run dev -- --host 127.0.0.1 --port 5173"
        $feProc = Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", $feInner) -WorkingDirectory $FrontendDir -PassThru
        $feStartedPid = [int]$feProc.Id
        Write-Host "      Launched frontend window (PID $feStartedPid)."
    }

    if ($beStartedPid -gt 0 -or $feStartedPid -gt 0) {
        Save-PidRecord -BackendPid $beStartedPid -BackendCmd $beCmdToken -FrontendPid $feStartedPid -FrontendCmd $feCmdToken
    }

    Write-Host ""
    Write-Host "Verifying backend health (timeout 90s)..."
    $beReady = $false
    $lastBeState = "UNREACHABLE"
    $beDeadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $beDeadline) {
        $h = Test-BackendHealth
        $lastBeState = $h.State
        if ($h.State -eq "OULAD_OK") {
            $beReady = $true
            break
        }
        if ($h.State -eq "DEGRADED") {
            Write-Host "ERROR: Backend responded with degraded status (OULAD models did not load)."
            Write-Host "       Details: $($h.Info | ConvertTo-Json -Compress)"
            Write-Host "       Check the 'Academic Backend (Port 8000)' window for full traceback."
            exit 20
        }
        Start-Sleep -Seconds 2
    }
    if (-not $beReady) {
        Write-Host "ERROR: Backend health check timed out after 90s (last state: $lastBeState)."
        Write-Host "       Check the 'Academic Backend (Port 8000)' window for startup errors."
        exit 21
    }
    Write-Host "      Backend health OK: OULAD models loaded at $BackendHealthUrl"

    Write-Host "Verifying frontend response (timeout 45s)..."
    $feReady = $false
    $feDeadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $feDeadline) {
        $f = Test-FrontendUp
        if ($f.State -eq "VITE_OK") {
            $feReady = $true
            break
        }
        Start-Sleep -Seconds 2
    }
    if (-not $feReady) {
        Write-Host "ERROR: Frontend did not respond with HTTP 200 at $FrontendUrl within 45s."
        Write-Host "       Check the 'Academic Frontend (Port 5173)' window for Vite errors."
        exit 22
    }
    Write-Host "      Frontend OK at $FrontendUrl"

    Write-Host "[4/4] Opening application..."
    Start-Process $FrontendUrl | Out-Null
    Write-Host ""
    Write-Host "Backend: $BackendUrl"
    Write-Host "Frontend: $FrontendUrl"
    Write-Host "Health:   $BackendHealthUrl"
    Write-Host ""
    Write-Host "Application is ready."
    Write-Host "Keep the backend and frontend terminal windows open while using the app."
    Write-Host "To stop services launched by this script, double-click stop_demo.bat."
    exit 0
}

