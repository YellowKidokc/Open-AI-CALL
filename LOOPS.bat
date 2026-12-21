@echo off
setlocal
cd /d "%~dp0"
if exist Backside\.loops-env\Scripts\python.exe (
    Backside\.loops-env\Scripts\python.exe -m Backside.loops %*
    goto done
)
where py >nul 2>&1
if errorlevel 1 (
    python -m Backside.loops %*
) else (
    py -3 -m Backside.loops %*
)
:done
set "result=%errorlevel%"
pause
exit /b %result%
