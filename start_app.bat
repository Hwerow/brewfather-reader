@echo off
cd /d "%~dp0"

echo Checking Python environment...
if not exist ".venv" (
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment. Is Python installed and on PATH?
        pause
        exit /b 1
    )
    call .venv\Scripts\activate.bat
    if errorlevel 1 (
        echo [ERROR] Failed to activate virtual environment.
        pause
        exit /b 1
    )
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies from requirements.txt.
        pause
        exit /b 1
    )
) else (
    call .venv\Scripts\activate.bat
    if errorlevel 1 (
        echo [ERROR] Failed to activate existing virtual environment.
        pause
        exit /b 1
    )
)

start "Brewfather Server" cmd /k "cd /d ""%~dp0"" && call .venv\Scripts\activate.bat && uvicorn app:app --host 127.0.0.1 --port 8000 || pause"

echo Waiting for server on http://127.0.0.1:8000 ...
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/stats' -UseBasicParsing -TimeoutSec 1; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"

if errorlevel 1 (
    echo [ERROR] Server did not respond within 15 seconds. Check the "Brewfather Server" window for details.
    pause
    exit /b 1
)

REM Open in a standalone browser app window (Edge or Chrome), falling back to default browser
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
    start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" --app=http://127.0.0.1:8000 --new-window
) else if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
    start "" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" --app=http://127.0.0.1:8000 --new-window
) else if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
    start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app=http://127.0.0.1:8000 --new-window
) else (
    start "" "http://127.0.0.1:8000"
)