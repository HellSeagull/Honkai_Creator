# Starts the Card Maker HSR server in the background (if not already running)
# and opens the generator in its own app window.
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Port = 8765
$Url = "http://localhost:$Port/"

function Test-Server {
  try { (Invoke-WebRequest "${Url}api/ping" -UseBasicParsing -TimeoutSec 1).StatusCode -eq 200 } catch { $false }
}

if (-not (Test-Server)) {
  Start-Process powershell -WindowStyle Hidden -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$Root\server.ps1`"", '-Port', $Port)
  for ($i = 0; $i -lt 50 -and -not (Test-Server); $i++) { Start-Sleep -Milliseconds 200 }
}

$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
# Open the app installed with Edge (its own taskbar entry and sharp icon).
# app/edge-app.txt holds its Windows app ID (from Get-StartApps); if missing or uninstalled,
# fall back to a plain Edge app window, then to the default browser.
$idFile = Join-Path $PSScriptRoot 'edge-app.txt'
$aumid = if (Test-Path $idFile) { (Get-Content $idFile -Raw).Trim() }
if ($aumid -and (Get-StartApps | Where-Object AppID -eq $aumid)) { Start-Process "shell:AppsFolder\$aumid" }
elseif ($edge) { Start-Process $edge "--app=$Url" }
else { Start-Process $Url }
