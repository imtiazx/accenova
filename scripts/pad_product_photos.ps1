param([string]$Dir, [string]$Map, [switch]$KeepOriginals)
# Usage (Windows PowerShell, no installs): powershell -ExecutionPolicy Bypass -File scripts\pad_product_photos.ps1 -Dir images -Map map.tsv
# map.tsv has one line per photo: <screenshot path><TAB><product id>. Check the pairing by eye before running.
# Pads each product screenshot onto a square canvas of its own background colour, at 1:1 pixels
# (never scaled or stretched), and saves it under the catalog name images/<product id>.jpg.
#  - Background = the most common colour along the border (a stray line cannot skew it).
#  - Thin screenshot lines at the very edge (up to 6 px, spanning at least 85% of that edge and clearly
#    not background) are trimmed first, so they do not show up as a box around the product.
#  - The original is moved into images/originals untouched (unless -KeepOriginals, used when re-running from there).
Add-Type -AssemblyName System.Drawing
$rows = Get-Content -LiteralPath $Map -Encoding UTF8 | ForEach-Object { ,($_ -split "`t") }
$backup = Join-Path $Dir 'originals'; New-Item -ItemType Directory -Force $backup | Out-Null
$jpeg = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$params = New-Object System.Drawing.Imaging.EncoderParameters 1
$params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]95)

function Get-Line($b, $side, $k) {
  $pts = @()
  $len = if ($side -in 'top', 'bottom') { $b.Width } else { $b.Height }
  for ($t = 0; $t -lt $len; $t += 2) {
    switch ($side) {
      'top' { $pts += $b.GetPixel($t, $k) } 'bottom' { $pts += $b.GetPixel($t, $b.Height - 1 - $k) }
      'left' { $pts += $b.GetPixel($k, $t) } 'right' { $pts += $b.GetPixel($b.Width - 1 - $k, $t) }
    }
  }
  return $pts
}

foreach ($row in $rows) {
  $file, $id = $row[0], $row[1]
  $src = New-Object System.Drawing.Bitmap $file
  # Most common border colour, in steps of 2 so tiny JPEG noise does not split the count.
  $counts = @{}
  foreach ($side in 'top', 'bottom', 'left', 'right') { foreach ($c in (Get-Line $src $side 0) + (Get-Line $src $side 1)) {
    $key = '{0},{1},{2}' -f ([int]($c.R / 2) * 2), ([int]($c.G / 2) * 2), ([int]($c.B / 2) * 2); $counts[$key] = 1 + $counts[$key] } }
  $mode = ($counts.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 1).Key -split ',' | ForEach-Object { [int]$_ }
  $bg = [System.Drawing.Color]::FromArgb([math]::Min(255, $mode[0] + 1), [math]::Min(255, $mode[1] + 1), [math]::Min(255, $mode[2] + 1))
  # Trim thin edge lines that are not background.
  $trim = @{top = 0; bottom = 0; left = 0; right = 0}
  foreach ($side in 'top', 'bottom', 'left', 'right') {
    for ($k = 0; $k -lt 6; $k++) {
      $line = Get-Line $src $side $k
      $off = ($line | Where-Object { [math]::Abs($_.R - $bg.R) + [math]::Abs($_.G - $bg.G) + [math]::Abs($_.B - $bg.B) -gt 24 }).Count
      if ($off -ge 0.85 * $line.Count) { $trim[$side] = $k + 1 } else { break }
    }
  }
  $cw = $src.Width - $trim.left - $trim.right; $ch = $src.Height - $trim.top - $trim.bottom
  $side = [int]([math]::Ceiling([math]::Max($cw, $ch) * 1.08 / 2) * 2)
  $canvas = New-Object System.Drawing.Bitmap $side, $side
  $gr = [System.Drawing.Graphics]::FromImage($canvas); $gr.Clear($bg)
  $gr.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
  $gr.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
  $left = [int](($side - $cw) / 2); $top = [int](($side - $ch) / 2)
  $gr.DrawImage($src, (New-Object System.Drawing.Rectangle $left, $top, $cw, $ch), $trim.left, $trim.top, $cw, $ch, [System.Drawing.GraphicsUnit]::Pixel)
  $canvas.Save((Join-Path $Dir ($id + '.jpg')), $jpeg, $params)
  "{0} {1}x{2} -> {3}x{3} bg {4},{5},{6} trim t{7} b{8} l{9} r{10}" -f $id, $src.Width, $src.Height, $side, $bg.R, $bg.G, $bg.B, $trim.top, $trim.bottom, $trim.left, $trim.right
  $gr.Dispose(); $canvas.Dispose(); $src.Dispose()
  if (-not $KeepOriginals) { Move-Item -LiteralPath $file -Destination (Join-Path $backup (Split-Path $file -Leaf)) }
}
