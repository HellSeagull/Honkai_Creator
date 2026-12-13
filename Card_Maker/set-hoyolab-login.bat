@echo off
rem Saves your HoYoLAB login, encrypted for your Windows account only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0set-hoyolab-login.ps1"
pause
