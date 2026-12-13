# Card Maker HSR - local server
# Serves the app and the local game data, and fetches your characters from HoYoLAB
# (saving each fetch under saves/hoyolab so it stays available offline).
param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnkaDir = Join-Path $Root 'saves\enka'
$BuildDir = Join-Path $Root 'saves\builds'
New-Item -ItemType Directory -Force $EnkaDir, $BuildDir | Out-Null
Add-Type -AssemblyName System.Net.Http

$Mime = @{
  '.html' = 'text/html; charset=utf-8'; '.js' = 'text/javascript; charset=utf-8'
  '.css' = 'text/css; charset=utf-8'; '.json' = 'application/json; charset=utf-8'
  '.png' = 'image/png'; '.jpg' = 'image/jpeg'; '.webp' = 'image/webp'; '.svg' = 'image/svg+xml'
  '.webmanifest' = 'application/manifest+json'; '.ttf' = 'font/ttf'; '.woff' = 'font/woff'; '.woff2' = 'font/woff2'; '.ico' = 'image/x-icon'
}

# UseCookies = false, otherwise .NET silently drops the Cookie header we set for HoYoLAB
$handler = New-Object System.Net.Http.HttpClientHandler
$handler.UseCookies = $false
$http = New-Object System.Net.Http.HttpClient($handler)
$http.Timeout = [TimeSpan]::FromSeconds(20)
$http.DefaultRequestHeaders.UserAgent.ParseAdd('CardMakerHSR/1.0')

function Send-Bytes($ctx, [byte[]]$bytes, [string]$type, [int]$status = 200) {
  $res = $ctx.Response
  $res.StatusCode = $status
  $res.ContentType = $type
  $res.Headers['Cache-Control'] = 'no-cache'
  $res.ContentLength64 = $bytes.Length
  $res.OutputStream.Write($bytes, 0, $bytes.Length)
  $res.OutputStream.Close()
}
function Send-Text($ctx, [string]$text, [string]$type = 'application/json; charset=utf-8', [int]$status = 200) {
  Send-Bytes $ctx ([Text.Encoding]::UTF8.GetBytes($text)) $type $status
}
function Send-Json($ctx, $obj, [int]$status = 200) {
  # -InputObject keeps empty and one-item lists as JSON arrays
  Send-Text $ctx (ConvertTo-Json -InputObject $obj -Depth 4 -Compress) 'application/json; charset=utf-8' $status
}

function Get-SafePath([string]$base, [string]$rel) {
  $full = [IO.Path]::GetFullPath((Join-Path $base ($rel -replace '/', '\')))
  if (-not $full.StartsWith([IO.Path]::GetFullPath($base), [StringComparison]::OrdinalIgnoreCase)) { return $null }
  return $full
}

# ---------- HoYoLAB Battle Chronicle (your own account, login stored encrypted) ----------
$HoyoDir = Join-Path $Root 'saves\hoyolab'
$SecretFile = Join-Path $Root 'secrets\hoyolab.dat'
New-Item -ItemType Directory -Force $HoyoDir | Out-Null

function Get-HoyoCookie {
  if (-not (Test-Path $SecretFile)) { throw 'No HoYoLAB login saved. Run set-hoyolab-login.bat first.' }
  $secure = Get-Content $SecretFile | ConvertTo-SecureString   # DPAPI: only works for your Windows account
  $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

function Get-HoyoDS {
  # "Dynamic secret" header the HoYoLAB website sends with its requests
  $salt = '6s25p5ox5y14umn1p61aqyyvbvvl3lrt'
  $t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
  $r = -join ((1..6) | ForEach-Object { 'abcdefghijklmnopqrstuvwxyz0123456789'[(Get-Random -Maximum 36)] })
  $md5 = [Security.Cryptography.MD5]::Create()
  $hash = -join ($md5.ComputeHash([Text.Encoding]::UTF8.GetBytes("salt=$salt&t=$t&r=$r")) | ForEach-Object { $_.ToString('x2') })
  return "$t,$r,$hash"
}

function Invoke-Hoyo([string]$url) {
  $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $url)
  $req.Headers.Add('Cookie', (Get-HoyoCookie))
  $req.Headers.Add('DS', (Get-HoyoDS))
  $req.Headers.Add('x-rpc-app_version', '1.5.0')
  $req.Headers.Add('x-rpc-client_type', '5')
  $req.Headers.Add('x-rpc-language', 'en-us')
  $req.Headers.Add('Origin', 'https://act.hoyolab.com')
  $req.Headers.Add('Referer', 'https://act.hoyolab.com/')
  $r = $http.SendAsync($req).GetAwaiter().GetResult()
  return $r.Content.ReadAsStringAsync().GetAwaiter().GetResult()
}

# Diagnostic: which cookies are present (names and lengths only, never values) and how HoYoLAB answers.
function Invoke-HoyoDiag($ctx, [string]$uid) {
  $out = [ordered]@{}
  $cookie = Get-HoyoCookie
  $out.cookies = @($cookie -split ';\s*' | ForEach-Object {
    $k, $v = $_ -split '=', 2
    [ordered]@{ name = $k; length = "$v".Length; startsWith_v2_ = "$v".StartsWith('v2_'); digitsOnly = "$v" -match '^\d+$'; hasQuotesOrSpaces = "$v" -match '["'' ]' }
  })
  $ltuid = ([regex]::Match($cookie, 'ltuid_v2=([^;]+)')).Groups[1].Value
  $tests = [ordered]@{
    roles = 'https://api-account-os.hoyolab.com/account/binding/api/getUserGameRolesByLtoken?game_biz=hkrpg_global'
    recordCard = "https://bbs-api-os.hoyolab.com/game_record/card/wapi/getGameRecordCard?uid=$ltuid"
  }
  if ($uid) { $tests.avatars = "https://bbs-api-os.hoyolab.com/game_record/hkrpg/api/avatar/info?server=$($HoyoServers[$uid.Substring(0,1)])&role_id=$uid&need_wiki=true" }
  foreach ($k in $tests.Keys) {
    try { $j = Invoke-Hoyo $tests[$k] | ConvertFrom-Json; $out[$k] = "code $($j.retcode): $($j.message)" + $(if ($j.retcode -eq 0) { " (games: $(@($j.data.list).Count))" }) }
    catch { $out[$k] = "error: $($_.Exception.Message)" }
  }
  Send-Json $ctx $out
}

$HoyoServers = @{ '6' = 'prod_official_usa'; '7' = 'prod_official_eur'; '8' = 'prod_official_asia'; '9' = 'prod_official_cht' }

function Invoke-HoyoRoles($ctx) {
  Send-Text $ctx (Invoke-Hoyo 'https://api-account-os.hoyolab.com/account/binding/api/getUserGameRolesByLtoken?game_biz=hkrpg_global')
}

function Invoke-HoyoAvatars($ctx, [string]$uid) {
  $server = $HoyoServers[$uid.Substring(0, 1)]
  if (-not $server) { Send-Json $ctx @{ error = "Unknown server for UID $uid" } 400; return }
  $file = Join-Path $HoyoDir "$uid.json"
  try {
    $body = Invoke-Hoyo "https://bbs-api-os.hoyolab.com/game_record/hkrpg/api/avatar/info?server=$server&role_id=$uid&need_wiki=true"
    $j = $body | ConvertFrom-Json
    if ($j.retcode -eq 0) {
      [IO.File]::WriteAllText($file, $body, [Text.UTF8Encoding]::new($false))
      $ctx.Response.Headers['X-Source'] = 'online'
      Send-Text $ctx $body
      return
    }
    $err = "HoYoLAB: $($j.message) (code $($j.retcode))"
  } catch { $err = $_.Exception.Message }
  if (Test-Path $file) {
    $ctx.Response.Headers['X-Source'] = 'cache'
    $ctx.Response.Headers['X-Source-Note'] = ($err -replace '[\r\n]', ' ')
    Send-Bytes $ctx ([IO.File]::ReadAllBytes($file)) 'application/json; charset=utf-8'
  } else { Send-Json $ctx @{ error = $err } 502 }
}

function Get-List([string]$dir) {
  # the leading comma stops PowerShell from unrolling the list when returning it
  return , @(Get-ChildItem $dir -Filter *.json | Sort-Object LastWriteTime -Descending | ForEach-Object {
    @{ name = $_.BaseName; date = $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm') }
  })
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$Port/")
$listener.Start()
Write-Host "Card Maker HSR running at http://localhost:$Port/  (Ctrl+C to stop)"

try {
  while ($listener.IsListening) {
    try { $ctx = $listener.GetContext() }
    catch { if ($listener.IsListening) { continue } else { break } }   # a failed accept must not stop the server
    $path = [Uri]::UnescapeDataString($ctx.Request.Url.AbsolutePath)
    $method = $ctx.Request.HttpMethod
    try {
      if ($path -eq '/api/ping') { Send-Json $ctx @{ ok = $true } }
      elseif ($path -eq '/api/quit' -and $method -eq 'POST') { Send-Json $ctx @{ ok = $true }; $listener.Stop(); break }
      elseif ($path -eq '/api/enka') { Send-Json $ctx (Get-List $EnkaDir) }   # Enka showcases saved earlier
      elseif ($path -eq '/api/hoyolab/status') { Send-Json $ctx @{ login = (Test-Path $SecretFile); saved = (Get-List $HoyoDir) } }
      elseif ($path -eq '/api/hoyolab/roles') { Invoke-HoyoRoles $ctx }
      elseif ($path -match '^/api/hoyolab/diag/?(\d{6,10})?$') { Invoke-HoyoDiag $ctx $Matches[1] }
      elseif ($path -match '^/api/hoyolab/(\d{6,10})$') { Invoke-HoyoAvatars $ctx $Matches[1] }
      elseif ($path -eq '/api/builds' -and $method -eq 'GET') { Send-Json $ctx (Get-List $BuildDir) }
      elseif ($path -match '^/api/builds/([\w\- ]{1,60})$') {
        $file = Join-Path $BuildDir "$($Matches[1]).json"
        if ($method -eq 'POST') {
          $reader = New-Object IO.StreamReader($ctx.Request.InputStream, [Text.Encoding]::UTF8)
          $body = $reader.ReadToEnd()
          $null = $body | ConvertFrom-Json   # refuse anything that is not JSON
          [IO.File]::WriteAllText($file, $body, [Text.UTF8Encoding]::new($false))
          Send-Json $ctx @{ ok = $true }
        } elseif ($method -eq 'DELETE') {
          if (Test-Path $file) { Remove-Item $file }
          Send-Json $ctx @{ ok = $true }
        } else { Send-Json $ctx @{ error = 'method' } 405 }
      }
      else {
        if ($path -eq '/') { $path = '/web/index.html' }
        $allowed = $path -match '^/(web|data|saves)/'
        $file = if ($allowed) { Get-SafePath $Root $path.TrimStart('/') }
        if ($file -and (Test-Path $file -PathType Leaf)) {
          $type = $Mime[[IO.Path]::GetExtension($file).ToLower()]
          if (-not $type) { $type = 'application/octet-stream' }
          Send-Bytes $ctx ([IO.File]::ReadAllBytes($file)) $type
        } else { Send-Text $ctx 'Not found' 'text/plain' 404 }
      }
    } catch {
      $ex = $_.Exception
      while ($ex.InnerException) { $ex = $ex.InnerException }
      if ($ex -is [System.Net.HttpListenerException] -or $ex -is [System.IO.IOException]) {
        # the browser dropped the request (e.g. you switched character before an image loaded): nothing to answer
        try { $ctx.Response.Abort() } catch {}
      } else {
        Write-Warning "$method $path : $($_.Exception.Message)"
        try { Send-Json $ctx @{ error = $_.Exception.Message } 500 } catch { try { $ctx.Response.Abort() } catch {} }
      }
    }
  }
} finally {
  $listener.Stop()
}
