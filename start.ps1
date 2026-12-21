$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$runtime = Join-Path $root ".runtime"
$python = Join-Path $runtime "python\python.exe"
$tesseract = Join-Path $runtime "tesseract\tesseract.exe"
$bundles = Join-Path $root "bundles"

function Assert-BundleIntegrity {
    param (
        [string] $ArchivePath,
        [string] $ExpectedSha256
    )

    if (-not (Test-Path -LiteralPath $ArchivePath -PathType Leaf)) {
        throw "Required bundled archive was not found: $ArchivePath"
    }

    $actualSha256 = (Get-FileHash -LiteralPath $ArchivePath -Algorithm SHA256).Hash
    if ($actualSha256 -ne $ExpectedSha256) {
        throw "SHA-256 verification failed for bundled archive: $ArchivePath"
    }
}

if (-not (Test-Path $python)) {
    Write-Host "Preparing the included offline Python runtime..."
    $pythonArchive = Join-Path $bundles "python-windows-x64.zip"
    Assert-BundleIntegrity `
        -ArchivePath $pythonArchive `
        -ExpectedSha256 "1FEB8C67AD5BF18E18635CCC99BCFF8DA9D1205E04FF46DDFBC8369E13FFCF94"
    Expand-Archive -LiteralPath $pythonArchive -DestinationPath $runtime
}

if (-not (Test-Path $tesseract)) {
    Write-Host "Preparing the included offline OCR engine..."
    $tesseractArchive = Join-Path $bundles "tesseract-windows-x64.zip"
    Assert-BundleIntegrity `
        -ArchivePath $tesseractArchive `
        -ExpectedSha256 "2E4F8C8E11C4F48BC90528DCBE2F2813CB3ED67406EFB8639CE3C3FBB9C0BC48"
    $tesseractDirectory = Join-Path $runtime "tesseract"
    New-Item -ItemType Directory -Force -Path $tesseractDirectory | Out-Null
    Expand-Archive -LiteralPath $tesseractArchive -DestinationPath $tesseractDirectory
}

& $python (Join-Path $root "app.py")
exit $LASTEXITCODE
