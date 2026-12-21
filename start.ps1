$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$runtime = Join-Path $root ".runtime"
$python = Join-Path $runtime "python\python.exe"
$tesseract = Join-Path $runtime "tesseract\tesseract.exe"
$bundles = Join-Path $root "bundles"
$startupPage = Join-Path $root "startup.html"
$startupError = Join-Path $runtime "startup-error.txt"
$stdoutLog = Join-Path $runtime "briefly.stdout.log"
$stderrLog = Join-Path $runtime "briefly.stderr.log"
$appProcess = $null

function Get-BrieflyWindow {
    Get-Process -Name "msedge" -ErrorAction SilentlyContinue |
        Where-Object {
            $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -like "Briefly*"
        } |
        Select-Object -First 1
}

function Stop-AppProcess {
    param ($Process)

    if ($Process -and -not $Process.HasExited) {
        $Process.Kill()
        $Process.WaitForExit(3000) | Out-Null
    }
}

try {
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null
    foreach ($path in @($startupError, $stdoutLog, $stderrLog)) {
        if (Test-Path -LiteralPath $path) {
            Remove-Item -LiteralPath $path -Force
        }
    }

    $edgeCandidates = @()
    foreach ($installRoot in @(
        ${env:ProgramFiles(x86)},
        $env:ProgramFiles,
        $env:LOCALAPPDATA
    )) {
        if ($installRoot) {
            $edgeCandidates += Join-Path $installRoot "Microsoft\Edge\Application\msedge.exe"
        }
    }
    $edgeExecutable = $edgeCandidates |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    if (-not $edgeExecutable) {
        throw "Microsoft Edge is required to open Briefly in a single app window."
    }

    $startupUrl = [System.Uri]::new($startupPage).AbsoluteUri
    Start-Process `
        -FilePath $edgeExecutable `
        -ArgumentList @("--app=$startupUrl", "--no-first-run") `
        -WindowStyle Normal | Out-Null

    $brieflyWindow = $null
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        $brieflyWindow = Get-BrieflyWindow
        if ($brieflyWindow) {
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if (-not $brieflyWindow) {
        throw "The Briefly loading window did not open in Microsoft Edge."
    }

    if (-not (Test-Path -LiteralPath $python)) {
        $pythonArchive = Join-Path $bundles "python-windows-x64.zip"
        if (-not (Test-Path -LiteralPath $pythonArchive -PathType Leaf)) {
            throw "Required bundled archive was not found: $pythonArchive"
        }
        $pythonHash = (Get-FileHash -LiteralPath $pythonArchive -Algorithm SHA256).Hash
        if ($pythonHash -ne "1FEB8C67AD5BF18E18635CCC99BCFF8DA9D1205E04FF46DDFBC8369E13FFCF94") {
            throw "SHA-256 verification failed for bundled archive: $pythonArchive"
        }
        Expand-Archive -LiteralPath $pythonArchive -DestinationPath $runtime
    }

    if (-not (Get-BrieflyWindow)) {
        exit 0
    }

    if (-not (Test-Path -LiteralPath $tesseract)) {
        $tesseractArchive = Join-Path $bundles "tesseract-windows-x64.zip"
        if (-not (Test-Path -LiteralPath $tesseractArchive -PathType Leaf)) {
            throw "Required bundled archive was not found: $tesseractArchive"
        }
        $tesseractHash = (Get-FileHash -LiteralPath $tesseractArchive -Algorithm SHA256).Hash
        if ($tesseractHash -ne "2E4F8C8E11C4F48BC90528DCBE2F2813CB3ED67406EFB8639CE3C3FBB9C0BC48") {
            throw "SHA-256 verification failed for bundled archive: $tesseractArchive"
        }
        $tesseractDirectory = Join-Path $runtime "tesseract"
        New-Item -ItemType Directory -Force -Path $tesseractDirectory | Out-Null
        Expand-Archive -LiteralPath $tesseractArchive -DestinationPath $tesseractDirectory
    }

    if (-not (Get-BrieflyWindow)) {
        exit 0
    }

    $previousStartupFlag = [Environment]::GetEnvironmentVariable(
        "BRIEFLY_STARTUP_WINDOW",
        "Process"
    )
    [Environment]::SetEnvironmentVariable("BRIEFLY_STARTUP_WINDOW", "1", "Process")
    try {
        $appProcess = Start-Process `
            -FilePath $python `
            -ArgumentList ('"{0}"' -f (Join-Path $root "app.py")) `
            -WorkingDirectory $root `
            -WindowStyle Hidden `
            -PassThru `
            -RedirectStandardOutput $stdoutLog `
            -RedirectStandardError $stderrLog
    }
    finally {
        [Environment]::SetEnvironmentVariable(
            "BRIEFLY_STARTUP_WINDOW",
            $previousStartupFlag,
            "Process"
        )
    }

    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        if ($appProcess.HasExited) {
            $details = "The local app exited before it became ready."
            if (Test-Path -LiteralPath $stderrLog) {
                $logLines = Get-Content -LiteralPath $stderrLog -Tail 12
                if ($logLines) {
                    $details += "`r`n`r`n" + ($logLines -join "`r`n")
                }
            }
            throw $details
        }
        if (-not (Get-BrieflyWindow)) {
            Stop-AppProcess $appProcess
            exit 0
        }

        try {
            $healthRequest = [System.Net.WebRequest]::Create("http://127.0.0.1:5000/health")
            $healthRequest.Proxy = $null
            $healthRequest.Timeout = 500
            $healthResponse = $healthRequest.GetResponse()
            try {
                $reader = New-Object System.IO.StreamReader($healthResponse.GetResponseStream())
                $healthText = $reader.ReadToEnd()
                $reader.Close()
                if ($healthText -eq "Briefly ready") {
                    $ready = $true
                    break
                }
            }
            finally {
                $healthResponse.Close()
            }
        }
        catch [System.Net.WebException] {
        }

        Start-Sleep -Milliseconds 300
    }

    if (-not $ready) {
        throw "Briefly did not become ready within 30 seconds."
    }

    while (-not $appProcess.HasExited) {
        if (-not (Get-BrieflyWindow)) {
            Stop-AppProcess $appProcess
            break
        }
        Start-Sleep -Milliseconds 500
    }
}
catch {
    Stop-AppProcess $appProcess
    [System.IO.File]::WriteAllText(
        $startupError,
        $_.Exception.ToString(),
        [System.Text.Encoding]::UTF8
    )
    exit 1
}
