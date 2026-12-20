<#
.SYNOPSIS
Builds a standalone Windows distribution folder for VORTEX 1.0 using PyInstaller.
.NOTES
Never bundles user secrets/, data/, logs/, or OAuth tokens into the installer artifact.
#>

param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment python not found at $PythonExe. Setup .venv first."
}

& $PythonExe -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller into .venv..."
    uv pip install --python $PythonExe pyinstaller
}

if ($Clean) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue "build", "dist"
}

Write-Host "Running VORTEX PyInstaller build..."
& $PythonExe -m PyInstaller `
    --noconfirm `
    --windowed `
    --onedir `
    --name "VORTEX" `
    --add-data "ui/assets;ui/assets" `
    --add-data "database/migrations;database/migrations" `
    --add-data "alembic.ini;." `
    --add-data ".env.example;." `
    app/main.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE."
}

Write-Host "Standalone bundle ready at: $ProjectRoot\dist\VORTEX\VORTEX.exe"
