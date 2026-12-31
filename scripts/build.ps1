param(
    [string]$Version = "",
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    Write-Host "No .venv found; using current Python environment."
}

if (-not $SkipTests) {
    python -m pytest -q
}

python -m PyInstaller --noconfirm --clean multi_audio.spec

if (-not $Version) {
    $Version = (python -c "import multi_audio; print(multi_audio.__version__)").Trim()
}
$Version = $Version.TrimStart("v", "V")

$exe = Join-Path $root "dist\MultiAudio.exe"
if (-not (Test-Path $exe)) {
    throw "PyInstaller did not produce dist\MultiAudio.exe"
}

$base = Join-Path $root "dist\MultiAudio-v$Version-win64"
$namedExe = "$base.exe"
$zipPath = "$base.zip"

Copy-Item $exe $namedExe -Force
if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
}
Compress-Archive -Path $exe -DestinationPath $zipPath -Force

Write-Host "Built: $namedExe"
Write-Host "Built: $zipPath"
