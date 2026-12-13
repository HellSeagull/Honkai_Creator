@echo off
rem Pulls the latest game data (new characters, light cones, relics) from GitHub.
rem The app keeps working without this: run it only when a new game version is out.
cd /d "%~dp0data\StarRailRes" && git pull --depth 1
cd /d "%~dp0data\enka-api-docs" && git pull --depth 1
pause
