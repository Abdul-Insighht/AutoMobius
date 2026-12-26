$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$pythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"

# Stop any older process on port 8000
$conns = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
foreach ($c in $conns) {
    if ($c.OwningProcess -gt 0) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}

Start-Sleep -Milliseconds 500

# Start gateway with uvicorn in background
$process = Start-Process -FilePath $pythonExe -ArgumentList "scripts\run_gateway.py" -WorkingDirectory $RootDir -WindowStyle Hidden -PassThru
Write-Host "Started Artemis WebSocket Gateway PID: $($process.Id)"
