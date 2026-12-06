# Print the Calm Beast key labels on a DYMO LabelWriter 450 (Windows).
# usage: print-labels-dymo.ps1 [-Print] [-Png preview.png] [-Logo logo.png] [-Calm] [-Sets n]
# One 54 x 101 mm label (99014). With -Logo, one set of key labels plus the logo
# in several sizes; without it, -Sets sets (default 3). -Calm adds the word "Calm" in three
# sizes (7, 8.5, 10 mm tall) to stick above the panel's "East Beast" (about 10 mm).
param([switch]$Print, [string]$Png, [string]$Logo, [switch]$Calm, [int]$Sets = 0)
Add-Type -AssemblyName System.Drawing
$R = [string][char]0x25B6; $L = [string][char]0x25C0; $MI = [string][char]0x2212
$labels = @("GREEN + BLUE", "UNDO", "LENGTH", "REDO", "GROOVE", ($L + " DICE"), ("DICE " + $R),
            "BAKE", ("SPICE " + $MI), "SPICE ON/OFF", "SPICE +", "REPEAT")
$W = 100.8; $H = 54.1; $LH = 4.0; $GAP = 1.5; $M = 2.5; $ML = 6.5   # mm; the printer skips ~5 mm at the left
$LOGO_H = $(if ($Calm) { @(3, 4, 5, 6, 8) } else { @(3, 4, 5, 6, 8, 10, 13) })  # logo heights, mm
$CALM_H = @(7, 8.5, 10)                                                 # "Calm" ink heights, mm
$CALM_FONT = "Berlin Sans FB Demi"                                     # close to the panel lettering
if ($Sets -le 0) { $Sets = $(if ($Logo) { 1 } else { 3 }) }
$img = $null
if ($Logo) { $img = [System.Drawing.Image]::FromFile((Resolve-Path $Logo).Path) }

function Draw($g) {
    $g.PageUnit = [System.Drawing.GraphicsUnit]::Millimeter
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $fam = "Arial Narrow"
    if (-not ([System.Drawing.Text.InstalledFontCollection]::new().Families.Name -contains $fam)) { $fam = "Arial" }
    $font = New-Object System.Drawing.Font($fam, 3.1, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Millimeter)
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::Black, 0.1)
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = "Center"; $sf.LineAlignment = "Center"
    $all = @()
    for ($i = 0; $i -lt $Sets; $i++) { if ($i) { $all += "" }; $all += $labels }
    $x = $ML; $y = $M
    foreach ($t in $all) {
        if ($t -eq "") { $x = $ML; $y += $LH + $GAP + 4; continue }
        $bw = [Math]::Ceiling(($g.MeasureString($t, $font).Width + 1.0) * 2) / 2
        if ($x + $bw -gt $W - $M) { $x = $ML; $y += $LH + $GAP }
        $g.DrawRectangle($pen, [single]$x, [single]$y, [single]$bw, [single]$LH)
        $r = New-Object System.Drawing.RectangleF([single]$x, [single]($y + 0.2), [single]$bw, [single]$LH)
        $g.DrawString($t, $font, [System.Drawing.Brushes]::Black, $r, $sf)
        $x += $bw + $GAP
    }
    if ($img) {
        $aspect = $img.Width / $img.Height
        $x = $ML; $y += $LH + 3; $row = 0
        foreach ($h in $LOGO_H) {
            $lw = $h * $aspect
            if ($x + $lw + 1 -gt $W - $M) { $x = $ML; $y += $row + 2; $row = 0 }
            $g.DrawRectangle($pen, [single]$x, [single]$y, [single]($lw + 1), [single]($h + 1))
            $g.DrawImage($img, [single]($x + 0.5), [single]($y + 0.5), [single]$lw, [single]$h)
            $x += $lw + 1 + 2; $row = [Math]::Max($row, $h + 1)
        }
        $y += $row
    } else { $y += $LH }
    if ($Calm) {
        $fam = $CALM_FONT
        if (-not ([System.Drawing.Text.InstalledFontCollection]::new().Families.Name -contains $fam)) { $fam = "Arial Black" }
        $x = $ML; $y += 3
        foreach ($h in $CALM_H) {
            $path = New-Object System.Drawing.Drawing2D.GraphicsPath
            $path.AddString("Calm", (New-Object System.Drawing.FontFamily($fam)), 0, [single]10, (New-Object System.Drawing.PointF(0, 0)), [System.Drawing.StringFormat]::GenericTypographic)
            $b = $path.GetBounds(); $k = $h / $b.Height; $cw = $b.Width * $k
            $mx = New-Object System.Drawing.Drawing2D.Matrix
            $mx.Translate([single]($x + 1 - $b.X * $k), [single]($y + 1 - $b.Y * $k)); $mx.Scale([single]$k, [single]$k)
            $path.Transform($mx)
            $g.FillPath([System.Drawing.Brushes]::Black, $path)
            $g.DrawRectangle($pen, [single]$x, [single]$y, [single]($cw + 2), [single]($h + 2))
            $x += $cw + 2 + 2.5
        }
    }
}

if ($Png) {
    $dpi = 300
    $bmp = New-Object System.Drawing.Bitmap([int]($W / 25.4 * $dpi), [int]($H / 25.4 * $dpi))
    $bmp.SetResolution($dpi, $dpi)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::White)
    Draw $g
    $bmp.Save($Png)
}
if ($Print) {
    $doc = New-Object System.Drawing.Printing.PrintDocument
    $doc.PrinterSettings.PrinterName = "DYMO LabelWriter 450"
    $doc.DocumentName = "Calm Beast labels"
    $size = $doc.PrinterSettings.PaperSizes | Where-Object { $_.PaperName -eq "99014 Shipping" } | Select-Object -First 1
    $doc.DefaultPageSettings.PaperSize = $size
    $doc.DefaultPageSettings.Landscape = $true
    $doc.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins(0, 0, 0, 0)
    $doc.OriginAtMargins = $false
    $doc.add_PrintPage({ param($s, $e)
        $e.Graphics.PageUnit = [System.Drawing.GraphicsUnit]::Millimeter
        $e.Graphics.TranslateTransform(-$e.PageSettings.HardMarginX * 0.254, -$e.PageSettings.HardMarginY * 0.254)
        Draw $e.Graphics
        $e.HasMorePages = $false })
    $doc.Print()
    "sent to printer"
}
