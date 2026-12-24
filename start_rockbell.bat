@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PYEXE=.venv\Scripts\python.exe"
) else if exist "..\.venv\Scripts\python.exe" (
    set "PYEXE=..\.venv\Scripts\python.exe"
) else (
    set "PYEXE=python"
)
echo [Rockbell] Starting SolidWorks Studio (100%% Offline Local Mode) on http://127.0.0.1:8788 ...
"%PYEXE%" app.py --port 8788 --app-window
pause
