@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>&1 || (echo Install Node.js LTS, then reopen this file. & pause & exit /b 1)
where py >nul 2>&1
if errorlevel 1 (
    python -m venv Backside\.loops-env
) else (
    py -3 -m venv Backside\.loops-env
)
if errorlevel 1 goto failed
Backside\.loops-env\Scripts\python.exe -m pip install -r Backside\loops\requirements.txt || goto failed
Backside\.loops-env\Scripts\python.exe -m playwright install chromium || goto failed
echo Ready. Open AI_LOOP.bat for the desktop or LOOPS.bat for the console.
pause
exit /b 0
:failed
echo Setup failed. Check Python and network access.
pause
exit /b 1
