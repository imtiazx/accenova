# Makes the storefront's category tile images from images/categories/C01..C10 (the originals stay untouched).
# Each image is padded with its own background colour to the tile's 16:10 shape (nothing is cropped or
# stretched), then scaled down evenly to 960 x 600 and saved as images/categories/web/Cxx.jpg (a few
# hundred KB instead of up to 2.7 MB, so the store loads quickly).
# Usage (Windows PowerShell, no installs): powershell -ExecutionPolicy Bypass -File scripts\make_category_images.ps1
param([string]$Dir = (Join-Path $PSScriptRoot '..\images\categories'))
Add-Type -AssemblyName System.Drawing
$out = Join-Path $Dir 'web'; New-Item -ItemType Directory -Force $out | Out-Null
$jpeg = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$params = New-Object System.Drawing.Imaging.EncoderParameters 1
$params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]88)
foreach ($file in Get-ChildItem $Dir -File | Where-Object { $_.Name -match '^C\d{2}\.(png|jpe?g)$' }) {
  $src = New-Object System.Drawing.Bitmap $file.FullName
  # Background: the most common colour along the border.
  $counts = @{}
  for ($t = 0; $t -lt $src.Width; $t += 3) { foreach ($y in 0, ($src.Height - 1)) { $c = $src.GetPixel($t, $y); $k = '{0},{1},{2}' -f $c.R, $c.G, $c.B; $counts[$k] = 1 + $counts[$k] } }
  for ($t = 0; $t -lt $src.Height; $t += 3) { foreach ($x in 0, ($src.Width - 1)) { $c = $src.GetPixel($x, $t); $k = '{0},{1},{2}' -f $c.R, $c.G, $c.B; $counts[$k] = 1 + $counts[$k] } }
  $rgb = ($counts.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 1).Key -split ',' | ForEach-Object { [int]$_ }
  $bg = [System.Drawing.Color]::FromArgb($rgb[0], $rgb[1], $rgb[2])
  # Pad to 16:10 with 6% breathing room, then scale the whole canvas to 960 x 600.
  $w = [math]::Max($src.Width * 1.06, $src.Height * 1.06 * 1.6); $h = $w / 1.6
  $scale = 960 / $w
  $canvas = New-Object System.Drawing.Bitmap 960, 600
  $g = [System.Drawing.Graphics]::FromImage($canvas); $g.Clear($bg)
  $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $dw = $src.Width * $scale; $dh = $src.Height * $scale
  $g.DrawImage($src, [single]((960 - $dw) / 2), [single]((600 - $dh) / 2), [single]$dw, [single]$dh)
  $target = Join-Path $out ($file.BaseName + '.jpg')
  $canvas.Save($target, $jpeg, $params)
  '{0} {1}x{2} -> 960x600 bg {3}' -f $file.Name, $src.Width, $src.Height, ($rgb -join ',')
  $g.Dispose(); $canvas.Dispose(); $src.Dispose()
}
