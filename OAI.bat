@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -m Backside.hub OAI
) else (
    py -3 -m Backside.hub OAI
)
set "result=%errorlevel%"
pause
exit /b %result%
