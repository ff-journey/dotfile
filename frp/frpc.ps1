# frpc.ps1 — frp client: start/stop with optional auto-start
# Usage: .\frpc.ps1 start | stop
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("start", "stop")]
    [string]$Action
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ConfigFile = "$ScriptDir\frpc.toml"
$PidFile    = "$ScriptDir\frpc.pid"
$LogFile    = "$ScriptDir\frpc.log"
$ErrLog     = "$ScriptDir\frpc-err.log"
$TaskName   = "frpc-dotfiles"

# ── Locate frpc binary ──────────────────────────────────────────────────────
$FrpcBin = Get-Command frpc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $FrpcBin) {
    # fallback: common install locations
    $candidates = @(
        "$env:ProgramFiles\frp\frpc.exe",
        "$env:LOCALAPPDATA\frp\frpc.exe",
        "G:\tool\frp\frp_0.68.0_windows_amd64\frpc.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { $FrpcBin = $c; break }
    }
}
if (-not $FrpcBin) {
    Write-Host "ERROR: frpc binary not found. Install frp or add it to PATH." -ForegroundColor Red
    exit 1
}

# ── Check config ─────────────────────────────────────────────────────────────
if (-not (Test-Path $ConfigFile)) {
    Write-Host "ERROR: $ConfigFile not found." -ForegroundColor Red
    Write-Host "  Copy frpc.toml.example to frpc.toml and fill in auth.token" -ForegroundColor Yellow
    exit 1
}

switch ($Action) {
    "start" {
        # Check if frpc is actually running (verify process name to avoid PID-reuse false positives)
        $running = Get-Process -Name "frpc" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($running) {
            if (-not (Test-Path $PidFile) -or ((Get-Content $PidFile -ErrorAction SilentlyContinue) -ne "$($running.Id)")) {
                $running.Id | Set-Content $PidFile
            }
            Write-Host "frpc is already running (PID: $($running.Id))" -ForegroundColor DarkGray
            exit 0
        }
        if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }

        Write-Host "Starting frpc..." -ForegroundColor Cyan
        $proc = Start-Process -FilePath $FrpcBin `
            -ArgumentList "-c", $ConfigFile `
            -RedirectStandardOutput $LogFile `
            -RedirectStandardError $ErrLog `
            -WindowStyle Hidden -PassThru
        $proc.Id | Set-Content $PidFile
        Write-Host "  frpc started (PID: $($proc.Id))" -ForegroundColor Green

        # ── Register scheduled task for auto-start + 5-min watchdog ──────
        $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if (-not $existing) {
            Write-Host "  Registering auto-start & 5-min watchdog task '$TaskName'..." -ForegroundColor Cyan
            $scriptPath = "$ScriptDir\frpc.ps1"
            gsudo -- pwsh -NoProfile -Command "
                `$ta = New-ScheduledTaskAction -Execute 'pwsh.exe' -Argument '-NoProfile -WindowStyle Hidden -File `"$scriptPath`" start' -WorkingDirectory '$ScriptDir'
                `$tLogon = New-ScheduledTaskTrigger -AtLogon
                `$tWatch = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
                `$tp = New-ScheduledTaskPrincipal -UserId `"`$env:USERDOMAIN\`$env:USERNAME`" -LogonType S4U -RunLevel Highest
                `$ts = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
                Register-ScheduledTask -TaskName '$TaskName' -Action `$ta -Trigger @(`$tLogon, `$tWatch) -Principal `$tp -Settings `$ts -Force | Out-Null
            "
            if ($LASTEXITCODE -eq 0) {
                Write-Host "  Auto-start & 5-min watchdog registered." -ForegroundColor Green
            } else {
                Write-Host "  Failed to register auto-start. You can do it manually via Task Scheduler." -ForegroundColor Yellow
            }
        } else {
            Write-Host "  Auto-start task already exists." -ForegroundColor DarkGray
        }
    }

    "stop" {
        # Stop all frpc processes (even if PID file is stale)
        $procs = Get-Process -Name "frpc" -ErrorAction SilentlyContinue
        if ($procs) {
            foreach ($p in $procs) {
                Write-Host "Stopping frpc (PID: $($p.Id))..." -ForegroundColor Cyan
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            }
            Write-Host "  frpc stopped." -ForegroundColor Green
        } else {
            Write-Host "  frpc is not running." -ForegroundColor DarkGray
        }
        if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }

        # Remove scheduled task
        $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($existing) {
            Write-Host "  Removing auto-start task '$TaskName'..." -ForegroundColor Cyan
            gsudo -- pwsh -Command {
                param($TaskName)
                Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
            } -args $TaskName
            Write-Host "  Auto-start removed." -ForegroundColor Green
        }
    }
}
