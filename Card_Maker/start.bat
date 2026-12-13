@echo off
rem Starts the Card Maker HSR server and opens it in the default browser.
cd /d "%~dp0"
start "" http://localhost:8765/
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0server.ps1"
