<#
.SYNOPSIS
    Builds the Personal Cognitive Agent (PCA) Windows executable distribution.
.DESCRIPTION
    Runs PyInstaller using the pca.spec definition file, verifies output,
    and reports distribution sizes.
.PARAMETER Clean
    If specified, removes prior build and dist directories before compiling.
#>

[CmdletBinding()]
param(
    [switch]$Clean = $false
)

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Personal Cognitive Agent (PCA) - Windows Packaging Build" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Environment Verification
$ProjectRoot = Resolve-Path "$PSScriptRoot\.."
Set-Location $ProjectRoot
Write-Host "[1/5] Working directory: $ProjectRoot"

# Check Python
$PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonExe) {
    Write-Error "Python was not found in PATH. Please install Python 3.10+."
    exit 1
}
$PyVersion = python --version 2>&1
Write-Host "      Python found: $PyVersion ($PythonExe)"

# Check PyInstaller
$PyInstallerVersion = python -c "import PyInstaller; print(PyInstaller.__version__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller is not installed in the active Python environment. Run: pip install pyinstaller"
    exit 1
}
Write-Host "      PyInstaller version: $PyInstallerVersion"

# 2. Clean previous build if requested
if ($Clean) {
    Write-Host "[2/5] Cleaning prior build and dist artifacts..."
    if (Test-Path "$ProjectRoot\build") {
        Remove-Item -Recurse -Force "$ProjectRoot\build"
    }
    if (Test-Path "$ProjectRoot\dist\PCA") {
        Remove-Item -Recurse -Force "$ProjectRoot\dist\PCA"
    }
} else {
    Write-Host "[2/5] Incremental build mode (use -Clean for fresh rebuild)"
}

# 3. Execute PyInstaller
Write-Host "[3/5] Compiling PCA.exe with PyInstaller..."
$SpecFile = "$ProjectRoot\pca.spec"
if (-not (Test-Path $SpecFile)) {
    Write-Error "Specification file not found at: $SpecFile"
    exit 1
}

if (Test-Path "$ProjectRoot\dist\PCA") {
    Remove-Item -Recurse -Force "$ProjectRoot\dist\PCA"
}

python -m PyInstaller --noconfirm "$SpecFile"
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed with exit code $LASTEXITCODE."
    exit $LASTEXITCODE
}

# 4. Verify Output Artifacts
Write-Host "[4/5] Verifying generated package..."
$ExePath = "$ProjectRoot\dist\PCA\PCA.exe"
$DistDir = "$ProjectRoot\dist\PCA"

if (-not (Test-Path $ExePath)) {
    Write-Error "Build finished but PCA.exe was not found at: $ExePath"
    exit 1
}

# Ensure user-editable config template exists in dist/PCA/config
$DistConfigDir = "$DistDir\config"
if (-not (Test-Path $DistConfigDir)) {
    New-Item -ItemType Directory -Path $DistConfigDir -Force | Out-Null
}
if (-not (Test-Path "$DistConfigDir\default_config.json")) {
    Copy-Item "$ProjectRoot\config\default_config.json" "$DistConfigDir\default_config.json" -Force
}

# 5. Measure and Report Sizes
$ExeItem = Get-Item $ExePath
$ExeSizeMB = [math]::Round($ExeItem.Length / 1MB, 2)

$DistFiles = Get-ChildItem -Path $DistDir -Recurse -File
$DistTotalBytes = ($DistFiles | Measure-Object -Property Length -Sum).Sum
$DistSizeMB = [math]::Round($DistTotalBytes / 1MB, 2)

Write-Host "==========================================================" -ForegroundColor Green
Write-Host " BUILD SUCCESSFUL!" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  Executable:           $ExePath"
Write-Host "  Executable Size:      $ExeSizeMB MB ($($ExeItem.Length) bytes)"
Write-Host "  Distribution Size:    $DistSizeMB MB ($DistTotalBytes bytes, $($DistFiles.Count) files)"
Write-Host "  Launch Command:       .\dist\PCA\PCA.exe"
Write-Host "==========================================================" -ForegroundColor Green
