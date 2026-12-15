param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9-]+$')][string]$Name
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$projectRoot = Split-Path -Parent $PSScriptRoot
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$artPath = Join-Path $projectRoot "art-sources\characters\$Name-walk-v1.png"
$runtimePath = Join-Path $projectRoot "public\assets\characters\campus-v1\$Name-walk-v1.png"

$input = [System.Drawing.Bitmap]::FromFile($sourcePath)
try {
    if ($input.Width % 3 -ne 0 -or $input.Height % 4 -ne 0) {
        throw "Character sheet must be a 3-column by 4-row grid: $($input.Width)x$($input.Height)"
    }

    $cellWidth = [int]($input.Width / 3)
    $cellHeight = [int]($input.Height / 4)
    $bounds = [System.Drawing.Rectangle[]]::new(12)
    $maxWidth = 0
    $maxHeight = 0

    for ($row = 0; $row -lt 4; $row++) {
        for ($column = 0; $column -lt 3; $column++) {
            $left = $column * $cellWidth
            $top = $row * $cellHeight
            $minX = $cellWidth
            $minY = $cellHeight
            $maxX = -1
            $maxY = -1
            for ($y = 0; $y -lt $cellHeight; $y++) {
                for ($x = 0; $x -lt $cellWidth; $x++) {
                    if ($input.GetPixel($left + $x, $top + $y).A -le 8) { continue }
                    $minX = [Math]::Min($minX, $x)
                    $minY = [Math]::Min($minY, $y)
                    $maxX = [Math]::Max($maxX, $x)
                    $maxY = [Math]::Max($maxY, $y)
                }
            }
            if ($maxX -lt $minX -or $maxY -lt $minY) {
                throw "Frame $row,$column has no visible pixels"
            }
            $index = $row * 3 + $column
            $bounds[$index] = [System.Drawing.Rectangle]::new($left + $minX, $top + $minY, $maxX - $minX + 1, $maxY - $minY + 1)
            $maxWidth = [Math]::Max($maxWidth, $maxX - $minX + 1)
            $maxHeight = [Math]::Max($maxHeight, $maxY - $minY + 1)
        }
    }

    # One scale for every frame keeps walk motion consistent; all feet share a 31 px baseline.
    $scale = [Math]::Min(30.0 / $maxWidth, 30.0 / $maxHeight)
    $output = [System.Drawing.Bitmap]::new(96, 128, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    try {
        $graphics = [System.Drawing.Graphics]::FromImage($output)
        try {
            $graphics.Clear([System.Drawing.Color]::Transparent)
            $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
            $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
            $graphics.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy

            for ($row = 0; $row -lt 4; $row++) {
                for ($column = 0; $column -lt 3; $column++) {
                    $index = $row * 3 + $column
                    $frame = $bounds[$index]
                    $width = [Math]::Max(1, [int][Math]::Round($frame.Width * $scale))
                    $height = [Math]::Max(1, [int][Math]::Round($frame.Height * $scale))
                    $x = $column * 32 + [int][Math]::Floor((32 - $width) / 2)
                    $y = $row * 32 + 31 - $height
                    $destination = [System.Drawing.Rectangle]::new($x, $y, $width, $height)
                    $graphics.DrawImage($input, $destination, $frame, [System.Drawing.GraphicsUnit]::Pixel)
                }
            }
        } finally {
            $graphics.Dispose()
        }

        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $artPath), (Split-Path -Parent $runtimePath) | Out-Null
        $output.Save($artPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $output.Save($runtimePath, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $output.Dispose()
    }
} finally {
    $input.Dispose()
}

Write-Output $artPath
Write-Output $runtimePath
