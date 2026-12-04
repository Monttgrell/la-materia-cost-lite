# Build portable Windows x86-64 distribution for La Materia Cost Lite
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot
$PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"
$Spec = Join-Path $Root "packaging\LaMateriaCostLite.spec"
$DistDir = Join-Path $Root "dist\LaMateriaCostLite"
$Version = "0.1.0"
$ZipPath = Join-Path $Root "dist\LaMateriaCostLite-$Version-windows-x86_64-portable.zip"

if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller no encontrado en $PyInstaller. Instala requirements-dev.txt primero."
}

Push-Location $Root
try {
    & $PyInstaller --noconfirm --clean $Spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller fallo con codigo $LASTEXITCODE"
    }

    # Enable portable mode out of the box inside the portable ZIP package
    $PortableMarker = Join-Path $DistDir "portable.mode"
    Set-Content -Path $PortableMarker -Value "Elimina este archivo para usar almacenamiento local en %LOCALAPPDATA%." -Encoding UTF8

    $DataDir = Join-Path $DistDir "data"
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

    Copy-Item (Join-Path $Root "THIRD_PARTY_LICENSES.md") -Destination $DistDir -Force
    Copy-Item (Join-Path $Root "docs\USER_MANUAL.md") -Destination $DistDir -Force

    if (Test-Path $ZipPath) {
        Remove-Item $ZipPath -Force
    }
    Compress-Archive -Path $DistDir -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "Compilacion Windows completada:"
    Write-Host "  Ejecutable: $DistDir\LaMateriaCostLite.exe"
    Write-Host "  ZIP portable: $ZipPath"
}
finally {
    Pop-Location
}
