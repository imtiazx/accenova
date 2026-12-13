param([string]$Dir)
# Usage (Windows PowerShell, no extra installs): powershell -ExecutionPolicy Bypass -File scripts\pad_product_photos.ps1 -Dir images
# Expects the 40 screenshots in images/ named "Screenshot*.png", in the same order as the catalog IDs below.
# Pads each screenshot onto a square canvas of its own background colour, at 1:1 pixels (no scaling),
# saves it under the catalog name, and moves the original into images/originals untouched.
Add-Type -AssemblyName System.Drawing
$ids = @('GHI-01-001','GHI-01-002','GHI-01-003','GHI-01-004','GHI-01-005','GHI-01-006','GHI-01-007','GHI-01-008','GHI-01-009','GHI-01-010',
         'GHI-01-011','GHI-01-012','GHI-01-013','GHI-01-014','GHI-01-015','GHI-01-016','GHI-01-017','GHI-01-018','GHI-01-019','GHI-01-020',
         'GHI-01-021','GHI-01-022','GHI-01-023','GHI-01-024','GHI-01-025','GHI-02-001','GHI-02-002','GHI-02-003','GHI-02-004','GHI-02-005',
         'GHI-02-006','GHI-02-007','GHI-02-008','GHI-02-009','GHI-02-010','GHI-02-011','GHI-02-012','GHI-02-013','GHI-02-014','GHI-02-015')
$files = @(Get-ChildItem -LiteralPath $Dir -Filter 'Screenshot*.png' | Sort-Object Name)
if ($files.Count -ne $ids.Count) { throw "Expected $($ids.Count) screenshots, found $($files.Count)" }
$backup = Join-Path $Dir 'originals'; New-Item -ItemType Directory -Force $backup | Out-Null
$jpeg = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$params = New-Object System.Drawing.Imaging.EncoderParameters 1
$params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]95)
for ($i = 0; $i -lt $files.Count; $i++) {
  $src = New-Object System.Drawing.Bitmap $files[$i].FullName
  # Background = average of the border pixels (about 254 grey here), so the padding has no visible seam.
  $r = 0; $g = 0; $bl = 0; $n = 0
  for ($x = 0; $x -lt $src.Width; $x += 2) { foreach ($y in 0, ($src.Height - 1)) { $c = $src.GetPixel($x, $y); $r += $c.R; $g += $c.G; $bl += $c.B; $n++ } }
  for ($y = 0; $y -lt $src.Height; $y += 2) { foreach ($x in 0, ($src.Width - 1)) { $c = $src.GetPixel($x, $y); $r += $c.R; $g += $c.G; $bl += $c.B; $n++ } }
  $bg = [System.Drawing.Color]::FromArgb([int]($r / $n), [int]($g / $n), [int]($bl / $n))
  # Square canvas with about 8% breathing room around the longer side.
  $side = [int]([math]::Ceiling([math]::Max($src.Width, $src.Height) * 1.08 / 2) * 2)
  $canvas = New-Object System.Drawing.Bitmap $side, $side
  $canvas.SetResolution($src.HorizontalResolution, $src.VerticalResolution)
  $gr = [System.Drawing.Graphics]::FromImage($canvas)
  $gr.Clear($bg)
  $gr.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
  $gr.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
  $left = [int](($side - $src.Width) / 2); $top = [int](($side - $src.Height) / 2)
  $gr.DrawImage($src, (New-Object System.Drawing.Rectangle $left, $top, $src.Width, $src.Height), 0, 0, $src.Width, $src.Height, [System.Drawing.GraphicsUnit]::Pixel)
  $out = Join-Path $Dir ($ids[$i] + '.jpg')
  $canvas.Save($out, $jpeg, $params)
  "{0} <- {1}  {2}x{3} -> {4}x{4}  bg {5},{6},{7}" -f $ids[$i], $files[$i].Name, $src.Width, $src.Height, $side, $bg.R, $bg.G, $bg.B
  $gr.Dispose(); $canvas.Dispose(); $src.Dispose()
  Move-Item -LiteralPath $files[$i].FullName -Destination (Join-Path $backup $files[$i].Name)
}
