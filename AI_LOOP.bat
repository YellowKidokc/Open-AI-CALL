@echo off
setlocal
cd /d "%~dp0"
if exist "Backside\.loops-env\Scripts\python.exe" (
    "Backside\.loops-env\Scripts\python.exe" -m Controller.gui
) else (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m Controller.gui
    ) else (
        py -3 -m Controller.gui
    )
)
if errorlevel 1 pause
