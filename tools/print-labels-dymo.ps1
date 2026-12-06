param([switch]$Print, [string]$Png)
Add-Type -AssemblyName System.Drawing
$R = [string][char]0x25B6; $L = [string][char]0x25C0; $MI = [string][char]0x2212
$labels = @("GREEN + BLUE", "UNDO", "REDO", "LENGTH", "GROOVE", ("DICE " + $R), ($L + " DICE"),
            ("SPICE " + $MI), "SPICE +", "SPICE ON/OFF", "BAKE", "REPEAT")
$W = 100.8; $H = 54.1; $LH = 4.0; $GAP = 1.5; $M = 2.5; $ML = 6.5

function Draw($g) {
    $g.PageUnit = [System.Drawing.GraphicsUnit]::Millimeter
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $fam = "Arial Narrow"
    if (-not ([System.Drawing.Text.InstalledFontCollection]::new().Families.Name -contains $fam)) { $fam = "Arial" }
    $font = New-Object System.Drawing.Font($fam, 3.1, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Millimeter)
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::Black, 0.1)
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = "Center"; $sf.LineAlignment = "Center"
    $x = $ML; $y = $M
    foreach ($t in ($labels + @("") + $labels + @("") + $labels)) {
        if ($t -eq "") { $x = $ML; $y += $LH + $GAP + 4; continue }
        $bw = [Math]::Ceiling(($g.MeasureString($t, $font).Width + 1.0) * 2) / 2
        if ($x + $bw -gt $W - $M) { $x = $ML; $y += $LH + $GAP }
        $g.DrawRectangle($pen, [single]$x, [single]$y, [single]$bw, [single]$LH)
        $r = New-Object System.Drawing.RectangleF([single]$x, [single]($y + 0.2), [single]$bw, [single]$LH)
        $g.DrawString($t, $font, [System.Drawing.Brushes]::Black, $r, $sf)
        $x += $bw + $GAP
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






