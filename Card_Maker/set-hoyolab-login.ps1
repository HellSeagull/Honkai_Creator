# Stores your HoYoLAB login cookies, encrypted with Windows DPAPI:
# only your Windows account on this PC can decrypt secrets\hoyolab.dat.
#
# Where to find the values:
#   1. Log in on https://www.hoyolab.com in your browser.
#   2. Press F12 > Application (Chrome/Edge) or Storage (Firefox) > Cookies > https://www.hoyolab.com
#   3. Copy the values of ltoken_v2, ltuid_v2 and ltmid_v2.
# Run again whenever they expire (HoYoLAB asks you to log in again).
# To remove the login: delete secrets\hoyolab.dat.

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dir = Join-Path $Root 'secrets'
New-Item -ItemType Directory -Force $Dir | Out-Null

function Read-Secret([string]$label) {
  $s = Read-Host "$label" -AsSecureString
  $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b).Trim() }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

Write-Host 'Paste each cookie value (input is hidden), then press Enter.'
$ltoken = Read-Secret 'ltoken_v2'
$ltuid  = Read-Secret 'ltuid_v2'
$ltmid  = Read-Secret 'ltmid_v2'
if (-not $ltoken -or -not $ltuid -or -not $ltmid) { throw 'All three values are needed.' }

$cookie = "ltoken_v2=$ltoken; ltuid_v2=$ltuid; ltmid_v2=$ltmid"
$secure = ConvertTo-SecureString $cookie -AsPlainText -Force
# Without -Key, ConvertFrom-SecureString encrypts with DPAPI for the current Windows user.
ConvertFrom-SecureString $secure | Set-Content -Path (Join-Path $Dir 'hoyolab.dat') -Encoding ASCII
Write-Host "Saved, encrypted, to $Dir\hoyolab.dat"
