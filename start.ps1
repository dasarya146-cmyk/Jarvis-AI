Write-Host "Starting JARVIS Backend (port 8000) and Frontend (port 5173)..." -ForegroundColor Cyan

$backendCmd = "Set-Location d:\Jarvis\backend; .\ .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000".Replace(".\ .venv", ".\.venv")
$frontendCmd = "Set-Location d:\Jarvis\frontend; npm run dev"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd

Start-Sleep -Seconds 2
Start-Process "http://localhost:5173"
