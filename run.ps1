$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$Processes = @()

$Services = @(
    @{
        Name = "Knowledge Brain"
        Directory = "$Root\task1-knowledge-brain"
        Executable = "$Root\task1-knowledge-brain\venv\Scripts\python.exe"
        Arguments = "-m uvicorn app.main:app --host 127.0.0.1 --port 8081"
        Port = 8081
        Health = "http://127.0.0.1:8081/docs"
    },
    @{
        Name = "Inbox Agent"
        Directory = "$Root\task2-inbox-agent"
        Executable = "node.exe"
        Arguments = "dist/server.js"
        Port = 3000
        Health = "http://127.0.0.1:3000/health"
    },
    @{
        Name = "Meeting-to-Scope"
        Directory = "$Root\task3-meeting-to-scope"
        Executable = "$Root\venv\Scripts\python.exe"
        Arguments = "-m uvicorn app.main:app --host 127.0.0.1 --port 8083"
        Port = 8083
        Health = "http://127.0.0.1:8083/health"
    },
    @{
        Name = "Frontend"
        Directory = "$Root\frontend"
        Executable = "node.exe"
        Arguments = "node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort"
        Port = 5173
        Health = "http://127.0.0.1:5173"
    }
)

function Wait-ForService {
    param(
        $Service,
        $Process
    )

    for ($Attempt = 1; $Attempt -le 120; $Attempt++) {

        $Process.Refresh()

        if ($Process.HasExited) {
            throw "$($Service.Name) exited during startup."
        }

        try {
            $Response = Invoke-WebRequest `
                -Uri $Service.Health `
                -UseBasicParsing `
                -TimeoutSec 2

            if ($Response.StatusCode -eq 200) {
                Write-Host "[READY] $($Service.Name)" `
                    -ForegroundColor Green
                return
            }
        }
        catch {
            Start-Sleep -Seconds 1
        }
    }

    throw "$($Service.Name) failed readiness check."
}

try {
    Clear-Host

    Write-Host "===================================="
    Write-Host " AI TECH CONSULTANT - STARTUP"
    Write-Host "===================================="

    # Prevent duplicate startup
    foreach ($Service in $Services) {

        $Existing = Get-NetTCPConnection `
            -LocalPort $Service.Port `
            -State Listen `
            -ErrorAction SilentlyContinue

        if ($Existing) {
            throw "Port $($Service.Port) is already occupied."
        }
    }

    # Verify prerequisites
    Get-Command node.exe -ErrorAction Stop | Out-Null

    foreach ($Service in $Services) {

        if (-not (Test-Path $Service.Directory)) {
            throw "Missing directory: $($Service.Directory)"
        }

        if ($Service.Executable -ne "node.exe") {
            if (-not (Test-Path $Service.Executable)) {
                throw "Missing Python environment."
            }
        }
    }

    if (-not (Test-Path "$Root\task2-inbox-agent\dist\server.js")) {
        throw "Inbox Agent build missing. Run npm run build."
    }

    if (-not (Test-Path "$Root\frontend\node_modules\vite\bin\vite.js")) {
        throw "Frontend dependencies missing. Run npm install."
    }

    # Disable automatic email delivery during demo
    $env:AUTONOMOUS_SENDING_ENABLED = "false"

    # Start services
    foreach ($Service in $Services) {

        Write-Host "[STARTING] $($Service.Name)" `
            -ForegroundColor Cyan

        $Process = Start-Process `
            -FilePath $Service.Executable `
            -ArgumentList $Service.Arguments `
            -WorkingDirectory $Service.Directory `
            -NoNewWindow `
            -PassThru

        $Processes += $Process

        Wait-ForService `
            -Service $Service `
            -Process $Process
    }

    Write-Host ""
    Write-Host "====================================" `
        -ForegroundColor Green
    Write-Host " ALL SERVICES ARE RUNNING" `
        -ForegroundColor Green
    Write-Host "===================================="
    Write-Host "Frontend: http://127.0.0.1:5173"
    Write-Host "Knowledge Brain: http://127.0.0.1:8081"
    Write-Host "Inbox Agent: http://127.0.0.1:3000"
    Write-Host "Meeting-to-Scope: http://127.0.0.1:8083"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop all services."

    while ($true) {

        foreach ($Process in $Processes) {

            $Process.Refresh()

            if ($Process.HasExited) {
                throw "A service stopped unexpectedly."
            }
        }

        Start-Sleep -Seconds 2
    }
}
finally {

    Write-Host ""
    Write-Host "Stopping application services..." `
        -ForegroundColor Yellow

    foreach ($Process in $Processes) {

        $Process.Refresh()

        if (-not $Process.HasExited) {
            Stop-Process `
                -Id $Process.Id `
                -Force `
                -ErrorAction SilentlyContinue
        }
    }

    Write-Host "Shutdown completed."
}