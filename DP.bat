@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -m Backside.hub DP
) else (
    py -3 -m Backside.hub DP
)
set "result=%errorlevel%"
pause
exit /b %result%
