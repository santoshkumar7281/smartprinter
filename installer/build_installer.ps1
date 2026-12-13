# ==============================================================================
# Build SmartPrinter Windows Desktop Executable & Distributable Installer
# Usage: .\installer\build_installer.ps1
# ==============================================================================
$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DesktopDir = Join-Path $RootDir "desktop"
$InstallerDir = Join-Path $RootDir "installer"
$OutInstallerDir = Join-Path $RootDir "dist\installer"
$PyInstaller = Join-Path $DesktopDir ".venv\Scripts\pyinstaller.exe"
$PythonExe = Join-Path $DesktopDir ".venv\Scripts\python.exe"

if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller not found at $PyInstaller. Install desktop\requirements.txt first."
}

Write-Host "[1/4] Building SmartPrinter.exe bundle with PyInstaller..." -ForegroundColor Cyan
Push-Location $DesktopDir
& $PyInstaller --noconfirm --clean SmartPrinter.spec
Pop-Location

$AppDistDir = Join-Path $DesktopDir "dist\SmartPrinter"
if (-not (Test-Path (Join-Path $AppDistDir "SmartPrinter.exe"))) {
    throw "PyInstaller build failed: SmartPrinter.exe not created."
}

New-Item -ItemType Directory -Force -Path $OutInstallerDir | Out-Null

# Check if Inno Setup Compiler (ISCC.exe) is installed
$Iscc = Get-Command iscc -ErrorAction SilentlyContinue
if (-not $Iscc) {
    $DefaultIscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if (Test-Path $DefaultIscc) { $Iscc = $DefaultIscc }
}

if ($Iscc) {
    Write-Host "[2/4] Compiling Inno Setup installer (SmartPrinter.iss)..." -ForegroundColor Cyan
    & $Iscc (Join-Path $InstallerDir "SmartPrinter.iss")
} else {
    Write-Host "[2/4] Inno Setup (ISCC.exe) not installed; skipping .iss compile (script ready for CI/CD)." -ForegroundColor Yellow
}

Write-Host "[3/4] Packaging compressed payload.zip for standalone SmartPrinter-Setup.exe..." -ForegroundColor Cyan
$PayloadZip = Join-Path $InstallerDir "payload.zip"
if (Test-Path $PayloadZip) { Remove-Item $PayloadZip -Force }
& $PythonExe -c "import shutil; shutil.make_archive(r'$InstallerDir\payload', 'zip', r'$AppDistDir')"

Write-Host "[4/4] Building standalone Windows GUI Installer (SmartPrinter-Setup-1.0.0-Win64.exe)..." -ForegroundColor Cyan
Push-Location $InstallerDir
& $PyInstaller --noconfirm --clean --onefile --windowed `
    --name "SmartPrinter-Setup-1.0.0-Win64" `
    --distpath $OutInstallerDir `
    --add-data "$PayloadZip;." `
    --hidden-import win32com.client `
    --hidden-import pythoncom `
    --exclude-module PySide6.QtWebEngine `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.Qt3DCore `
    setup_wizard.py
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "PyInstaller failed building setup_wizard.py" }
Pop-Location

if (Test-Path $PayloadZip) { Remove-Item $PayloadZip -Force }

Write-Host "`nBuild artifacts ready in: $OutInstallerDir" -ForegroundColor Green
Get-ChildItem $OutInstallerDir | Format-Table Name, Length, LastWriteTime
