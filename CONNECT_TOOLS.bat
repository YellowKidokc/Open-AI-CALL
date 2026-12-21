@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -m Backside.loops.resources
) else (
    py -3 -m Backside.loops.resources
)
set "result=%errorlevel%"
pause
exit /b %result%
