param(
    [switch]$Check
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$pythonPath = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$requirementsPath = Join-Path $PSScriptRoot "requirements.txt"
$appUrl = "http://127.0.0.1:8501"

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Program,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed (exit $LASTEXITCODE): $Program $($Arguments -join ' ')"
    }
}

function Install-Requirements {
    Write-Host "[Setup] Installing required packages. Please wait..." -ForegroundColor Yellow
    Invoke-Checked -Program $script:pythonPath -Arguments @("-m", "pip", "install", "--upgrade", "pip")
    Invoke-Checked -Program $script:pythonPath -Arguments @("-m", "pip", "install", "-r", $script:requirementsPath)
}

try {
    Write-Host ""
    Write-Host "==================================================" -ForegroundColor DarkRed
    Write-Host "             Bazi Report Workspace" -ForegroundColor DarkYellow
    Write-Host "==================================================" -ForegroundColor DarkRed
    Write-Host ""

    if (-not (Test-Path -LiteralPath $pythonPath)) {
        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if (-not $pyLauncher) {
            throw "Python launcher py.exe was not found. Install Python 3.11 or newer first."
        }

        Write-Host "[First run] Creating the local Python environment..." -ForegroundColor Yellow
        Invoke-Checked -Program $pyLauncher.Source -Arguments @("-m", "venv", ".venv")
        Install-Requirements
    }

    $verify = @"
import sys
from importlib.metadata import version
from pathlib import Path
if sys.version_info < (3, 11):
    print('unsupported')
else:
    try:
        pins = (line.split('==') for line in Path('requirements.txt').read_text().splitlines() if '==' in line)
        print('ok' if all(version(pkg) == wanted for pkg, wanted in pins) else 'repair')
    except ModuleNotFoundError:
        print('repair')
"@
    $state = & $pythonPath -c $verify
    if ($state -eq "unsupported") { throw "Python 3.11 or newer is required." }
    if ($state -ne "ok") { Install-Requirements }
    Invoke-Checked -Program $pythonPath -Arguments @("-c", "import streamlit, lunar_python, reportlab, requests, tzdata, numpy, opencc")

    if ($Check) {
        Write-Host "[OK] Python environment and required packages are ready." -ForegroundColor Green
        exit 0
    }

    $portInUse = $false
    $tcpClient = New-Object System.Net.Sockets.TcpClient
    try {
        $connect = $tcpClient.BeginConnect("127.0.0.1", 8501, $null, $null)
        if ($connect.AsyncWaitHandle.WaitOne(750)) {
            $tcpClient.EndConnect($connect)
            $portInUse = $true
        }
    }
    catch {
        $portInUse = $false
    }
    finally {
        $tcpClient.Close()
    }

    if ($portInUse) {
        throw "Port 8501 is used by another program. Close it, then run run.bat again."
    }

    Write-Host "[Starting] Your browser will open $appUrl" -ForegroundColor Green
    Write-Host "Keep this window open. Press Ctrl+C or close it to stop the service."
    Write-Host ""
    Invoke-Checked -Program $pythonPath -Arguments @(
        "-m", "streamlit", "run", "app.py",
        "--server.address", "127.0.0.1",
        "--server.port", "8501",
        "--browser.gatherUsageStats", "false"
    )
}
catch {
    Write-Host ""
    Write-Host "[Startup failed] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
