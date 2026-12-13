@echo off
rem One-time setup: Python environment + "Honkai Recorder" shortcuts. Afterwards, use the shortcut.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Creating virtual environment...
    python -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make_shortcuts.ps1"
echo Done. Launch "Honkai Recorder" from the Desktop or Start menu.
pause
