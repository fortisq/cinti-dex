# Cinti DEX watchdog.
# Keeps the DEX server (uvicorn app:app on port 8765) answering.
#
# Why: on 2026-12-10 a WinError 64 during accept() stopped asyncio's accept loop on Windows.
# The python process stayed alive and "responding", but nothing listened on 8765 any more.
#
# Policy:
#   * no server process            -> start it
#   * connection refused 3x in 10s -> restart (the dead-listener failure)
#   * slow / timing out            -> restart only after 5 consecutive bad minutes
#     (a busy server is left alone; build routes run in the threadpool, not on the event loop)
#   * a new process gets a 90 s start-up grace period
#   * C:\DEX\server\watchdog.pause exists -> do nothing (use it for deliberate maintenance)
#
# Old uvicorn logs are rotated into server\logs\ before every start, never overwritten.
# Run by the scheduled task "Cinti DEX Watchdog"; only one copy runs at a time (named mutex).

param(
    [int]$IntervalSeconds = 60,
    [int]$SlowLimit = 5,
    [switch]$Once
)

$ErrorActionPreference = 'Stop'
$ServerDir = $PSScriptRoot
$LogDir    = Join-Path $ServerDir 'logs'
$Python    = (Get-Command python.exe).Source
$Port      = 8765
$HealthUrl = "http://127.0.0.1:$Port/health"
$PauseFile = Join-Path $ServerDir 'watchdog.pause'
$KeepLogs  = 20

New-Item -ItemType Directory -Force $LogDir | Out-Null
$WatchLog = Join-Path $LogDir 'watchdog.log'

function Write-WatchLog([string]$Message) {
    $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Message
    Add-Content -LiteralPath $WatchLog -Value $line
    if ((Get-Item -LiteralPath $WatchLog).Length -gt 5MB) {
        Move-Item -LiteralPath $WatchLog -Destination "$WatchLog.1" -Force
    }
}

function Get-DexServerProcess {
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
        Where-Object { $_.CommandLine -match 'uvicorn\s+app:app' -and $_.CommandLine -match "--port\s+$Port\b" }
}

function Test-DexHealth {
    # Returns ok | refused | timeout | error
    try {
        $r = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 10
        if ($r.StatusCode -eq 200) { return 'ok' }
        return 'error'
    } catch {
        $e = $_.Exception
        while ($e) {
            if ($e -is [System.Net.Sockets.SocketException] -and
                $e.SocketErrorCode -eq [System.Net.Sockets.SocketError]::ConnectionRefused) { return 'refused' }
            if ($e -is [System.TimeoutException] -or $e -is [System.Threading.Tasks.TaskCanceledException]) { return 'timeout' }
            $e = $e.InnerException
        }
        if ($_.Exception.Message -match 'refused') { return 'refused' }
        if ($_.Exception.Message -match 'time(d)? ?out|canceled') { return 'timeout' }
        return 'error'
    }
}

function Move-DexLogs {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    foreach ($kind in 'out', 'err') {
        $src = Join-Path $ServerDir "uvicorn.$kind.log"
        if ((Test-Path -LiteralPath $src) -and (Get-Item -LiteralPath $src).Length -gt 0) {
            Move-Item -LiteralPath $src -Destination (Join-Path $LogDir "uvicorn.$stamp.$kind.log")
        }
        Get-ChildItem -LiteralPath $LogDir -Filter "uvicorn.*.$kind.log" |
            Sort-Object LastWriteTime -Descending | Select-Object -Skip $KeepLogs |
            Remove-Item -Force
    }
}

function Start-DexServer {
    Move-DexLogs
    $env:PYTHONUNBUFFERED = '1'
    $p = Start-Process -FilePath $Python `
        -ArgumentList '-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', "$Port" `
        -WorkingDirectory $ServerDir `
        -RedirectStandardOutput (Join-Path $ServerDir 'uvicorn.out.log') `
        -RedirectStandardError (Join-Path $ServerDir 'uvicorn.err.log') `
        -WindowStyle Hidden -PassThru
    Write-WatchLog "started server pid $($p.Id)"
    foreach ($i in 1..30) {
        Start-Sleep -Seconds 2
        if ((Test-DexHealth) -eq 'ok') { Write-WatchLog "server pid $($p.Id) healthy after $($i * 2)s"; return }
    }
    Write-WatchLog "server pid $($p.Id) not healthy after 60s"
}

function Restart-DexServer([string]$Reason) {
    $procs = @(Get-DexServerProcess)
    Write-WatchLog "restarting: $Reason; stopping pid(s) $(($procs.ProcessId) -join ',')"
    foreach ($proc in $procs) { Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
    Start-DexServer
}

function Invoke-DexWatchCycle([ref]$SlowCount) {
    if (Test-Path -LiteralPath $PauseFile) { return }

    $procs = @(Get-DexServerProcess)
    if ($procs.Count -eq 0) {
        Write-WatchLog 'no server process'
        Start-DexServer
        $SlowCount.Value = 0
        return
    }

    $newest = ($procs | Sort-Object CreationDate -Descending | Select-Object -First 1).CreationDate
    if (((Get-Date) - $newest).TotalSeconds -lt 90) { return }

    $state = Test-DexHealth
    if ($state -eq 'ok') { $SlowCount.Value = 0; return }

    if ($state -eq 'refused') {
        foreach ($i in 1..2) {
            Start-Sleep -Seconds 5
            $state = Test-DexHealth
            if ($state -ne 'refused') { break }
        }
        if ($state -eq 'refused') {
            Restart-DexServer 'connection refused 3 times in 10s (listener dead)'
            $SlowCount.Value = 0
            return
        }
        if ($state -eq 'ok') { $SlowCount.Value = 0; return }
    }

    $SlowCount.Value++
    Write-WatchLog "health $state ($($SlowCount.Value)/$SlowLimit)"
    if ($SlowCount.Value -ge $SlowLimit) {
        Restart-DexServer "health $state for $SlowLimit checks in a row"
        $SlowCount.Value = 0
    }
}

$mutex = New-Object System.Threading.Mutex($false, 'Global\CintiDexWatchdog')
if (-not $mutex.WaitOne(0)) { exit 0 }
try {
    Write-WatchLog "watchdog started (pid $PID, interval ${IntervalSeconds}s)"
    $slow = 0
    do {
        try { Invoke-DexWatchCycle ([ref]$slow) }
        catch { Write-WatchLog "watchdog error: $($_.Exception.Message)" }
        if (-not $Once) { Start-Sleep -Seconds $IntervalSeconds }
    } while (-not $Once)
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
