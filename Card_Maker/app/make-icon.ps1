# Builds app/card-maker.ico from an image, with every size Windows uses (sharp at any display scaling),
# plus the page icons web/icon-*.png. Usage: make-icon.ps1 -Source C:\path\image.png
param([Parameter(Mandatory)][string]$Source)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
$Web = Join-Path (Split-Path -Parent $App) 'web'

function Resize-Image([System.Drawing.Image]$img, [int]$size) {
  # Halve in steps first: one big jump from 351 px to 24 px loses detail and looks soft.
  $cur = $img
  while ($cur.Width / 2 -ge $size * 1.5) {
    $cur = Resize-Once $cur ([int]($cur.Width / 2))
  }
  return Resize-Once $cur $size
}
function Resize-Once([System.Drawing.Image]$img, [int]$size) {
  $bmp = New-Object System.Drawing.Bitmap $size, $size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.InterpolationMode = 'HighQualityBicubic'; $g.SmoothingMode = 'HighQuality'
  $g.PixelOffsetMode = 'HighQuality'; $g.CompositingQuality = 'HighQuality'
  $attr = New-Object System.Drawing.Imaging.ImageAttributes
  $attr.SetWrapMode([System.Drawing.Drawing2D.WrapMode]::TileFlipXY)   # no grey fringe at the edges
  $g.DrawImage($img, (New-Object System.Drawing.Rectangle 0, 0, $size, $size), 0, 0, $img.Width, $img.Height, 'Pixel', $attr)
  $g.Dispose()
  return $bmp
}
function Get-PngBytes($bmp) {
  $ms = New-Object IO.MemoryStream
  $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
  return , $ms.ToArray()
}
# Classic 32-bit DIB entry (what the Windows shell reads best for small sizes)
function Get-DibBytes($bmp) {
  $s = $bmp.Width
  $data = $bmp.LockBits((New-Object System.Drawing.Rectangle 0, 0, $s, $s), 'ReadOnly', 'Format32bppArgb')
  $row = $s * 4
  $pixels = New-Object byte[] ($row * $s)
  [Runtime.InteropServices.Marshal]::Copy($data.Scan0, $pixels, 0, $pixels.Length)
  $bmp.UnlockBits($data)
  $maskRow = [int]([math]::Ceiling($s / 32.0) * 4)
  $ms = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $ms
  $w.Write([uint32]40); $w.Write([int32]$s); $w.Write([int32]($s * 2)); $w.Write([uint16]1); $w.Write([uint16]32)
  $w.Write([uint32]0); $w.Write([uint32]($pixels.Length + $maskRow * $s)); $w.Write([int32]0); $w.Write([int32]0)
  $w.Write([uint32]0); $w.Write([uint32]0)
  for ($y = $s - 1; $y -ge 0; $y--) { $w.Write($pixels, $y * $row, $row) }   # bottom-up
  $w.Write((New-Object byte[] ($maskRow * $s)))                               # AND mask: all opaque
  $w.Flush()
  return , $ms.ToArray()
}

$img = [System.Drawing.Image]::FromFile((Resolve-Path $Source))
$sizes = 256, 128, 96, 80, 72, 64, 60, 48, 40, 36, 32, 30, 24, 20, 16
$entries = foreach ($s in $sizes) {
  $bmp = Resize-Image $img $s
  $bytes = if ($s -ge 256) { Get-PngBytes $bmp } else { Get-DibBytes $bmp }
  if ($s -in 256, 192, 128, 32) { [IO.File]::WriteAllBytes((Join-Path $Web "icon-$s.png"), (Get-PngBytes $bmp)) }
  $bmp.Dispose()
  , @($s, $bytes)
}
# page / installed-app icons (web manifest) at 192 and 512 px too
foreach ($s in 192, 512) {
  $b = if ($img.Width -ge $s) { Resize-Image $img $s } else { Resize-Once $img $s }
  [IO.File]::WriteAllBytes((Join-Path $Web "icon-$s.png"), (Get-PngBytes $b)); $b.Dispose()
}
$img.Dispose()

$out = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $out
$w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]$entries.Count)
$offset = 6 + 16 * $entries.Count
foreach ($e in $entries) {
  $s = $e[0]; $d = $e[1]
  $w.Write([byte]($s % 256)); $w.Write([byte]($s % 256)); $w.Write([byte]0); $w.Write([byte]0)
  $w.Write([uint16]1); $w.Write([uint16]32); $w.Write([uint32]$d.Length); $w.Write([uint32]$offset)
  $offset += $d.Length
}
foreach ($e in $entries) { $w.Write($e[1]) }
$w.Flush()
$ico = Join-Path $App 'card-maker.ico'
[IO.File]::WriteAllBytes($ico, $out.ToArray())
Write-Host "Icon written: $ico ($($entries.Count) sizes)"
