@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    uv sync --locked || (pause & exit /b 1)
)
start "" ".venv\Scripts\pythonw.exe" main.py %*
