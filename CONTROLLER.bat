@echo off
setlocal
cd /d "%~dp0"
if exist Backside\.loops-env\Scripts\python.exe (
    Backside\.loops-env\Scripts\python.exe -m Controller %*
    goto done
)
where py >nul 2>&1
if errorlevel 1 (
    python -m Controller %*
) else (
    py -3 -m Controller %*
)
:done
set "result=%errorlevel%"
pause
exit /b %result%
