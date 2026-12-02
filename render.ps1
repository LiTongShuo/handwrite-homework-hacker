param(
    [string]$InputFile = (Join-Path $PSScriptRoot 'examples\basic.md'),
    [string]$OutputDir = (Join-Path $PSScriptRoot 'output'),
    [ValidateRange(0, 5)][double]$LineTiltDeg = 0.55,
    [ValidateRange(0, 0.2)][double]$CharDriftEm = 0.035,
    [ValidateRange(0, 0.2)][double]$MathDriftEm = 0.022,
    [ValidateRange(96, 1200)][int]$Dpi = 720,
    [ValidateRange(4, 18)][double]$FontSize = 6.6,
    [ValidateSet(1, 2)][int]$Columns = 2,
    [int]$Seed = 20261030
)
$ErrorActionPreference = 'Stop'
$skillRoot = $PSScriptRoot
$pythonPath = Join-Path $PSScriptRoot '.work\.notability-venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Python environment missing. See README.md for setup.'
}
if (-not (Test-Path -LiteralPath $InputFile -PathType Leaf)) {
    throw "Markdown file does not exist: $InputFile"
}
$culture = [System.Globalization.CultureInfo]::InvariantCulture
& $pythonPath (Join-Path $PSScriptRoot 'scripts\render_project.py') `
    --skill-root $skillRoot --input $InputFile --output-dir $OutputDir `
    --line-tilt-deg $LineTiltDeg.ToString($culture) `
    --char-drift-em $CharDriftEm.ToString($culture) `
    --math-drift-em $MathDriftEm.ToString($culture) `
    --dpi $Dpi --font-size $FontSize.ToString($culture) --columns $Columns --seed $Seed
if ($LASTEXITCODE -ne 0) { throw "Rendering failed (exit $LASTEXITCODE)." }
Write-Output "Output: $OutputDir"
