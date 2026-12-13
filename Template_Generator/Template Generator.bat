@echo off
rem Starts the Template Generator with the Python that ships with GIMP 3.
cd /d "%~dp0"
set "GIMP_PY=C:\Program Files\GIMP 3\bin\pythonw.exe"
if not exist "%GIMP_PY%" (
  echo GIMP 3 was not found in "C:\Program Files\GIMP 3".
  pause
  exit /b 1
)
start "" "%GIMP_PY%" "%~dp0template_gui.py"
