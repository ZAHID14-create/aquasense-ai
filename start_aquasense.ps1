# AquaSense AI V2 - Windows Startup Script

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"

$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$NodeModules = Join-Path $FrontendDir "node_modules"

$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $BackendDir ".env.example"

$WqDataset = Join-Path $ProjectRoot "datasets\water_quality\CLEANED_combined_water_quality_by_district.xlsx"
$PurDataset = Join-Path $ProjectRoot "datasets\purification_knowledge\AquaSense_AI_Master_Purification_Knowledge.csv"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "       AquaSense AI V2 - Local Startup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# Check backend virtual environment
if (-not (Test-Path $VenvPython)) {
    throw "Backend virtual environment not found: $VenvPython"
}

# Check frontend dependencies
if (-not (Test-Path $NodeModules)) {
    throw "Frontend node_modules not found. Run npm install inside frontend."
}

# Check environment configuration
if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvFile
        Write-Host "[INFO] Created backend/.env from .env.example." -ForegroundColor Yellow
        Write-Host "[INFO] Review security settings before using the application." -ForegroundColor Yellow
    }
    else {
        throw "Backend .env and .env.example are both missing."
    }
}

# Check datasets
if (-not (Test-Path $WqDataset)) {
    throw "Water quality dataset is missing."
}

if (-not (Test-Path $PurDataset)) {
    throw "Purification knowledge dataset is missing."
}

Write-Host "[OK] Backend environment found." -ForegroundColor Green
Write-Host "[OK] Frontend dependencies found." -ForegroundColor Green
Write-Host "[OK] Environment configuration found." -ForegroundColor Green
Write-Host "[OK] Both datasets found." -ForegroundColor Green

# Stop any stale processes listening on ports 8000 or 5173
foreach ($port in @(8000, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            Write-Host "[INFO] Stopping existing process (PID $($c.OwningProcess)) on port $port..." -ForegroundColor Yellow
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
}
Start-Sleep -Milliseconds 500

# Start backend
Write-Host "[STARTING] FastAPI backend..." -ForegroundColor Cyan

$BackendCmd = "Set-Location '$BackendDir'; & '$VenvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendCmd

# Start frontend
Write-Host "[STARTING] React/Vite frontend..." -ForegroundColor Cyan

$FrontendCmd = "Set-Location '$FrontendDir'; npm run dev -- --host 127.0.0.1 --port 5173"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendCmd

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "AquaSense AI V2 is starting!" -ForegroundColor Green
Write-Host "Frontend: http://127.0.0.1:5173" -ForegroundColor White
Write-Host "Backend:  http://127.0.0.1:8000" -ForegroundColor White
Write-Host "API Docs: http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "Close both launched PowerShell windows to stop the services." -ForegroundColor Gray
Write-Host "============================================================" -ForegroundColor Green
