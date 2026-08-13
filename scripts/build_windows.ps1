[CmdletBinding()]
param(
    [switch]$SkipTests,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$version = (& $python -c "from app.version import __version__; print(__version__)").Trim()
$distDirectory = Join-Path $projectRoot "dist"
$buildDirectory = Join-Path $projectRoot "build"
$releaseDirectory = Join-Path $projectRoot "release"
$portableName = "FocusFlow-v$version-windows-x64-portable"
$portableDirectory = Join-Path $releaseDirectory $portableName

if (-not (Test-Path -LiteralPath $python)) {
    throw "Missing .venv\\Scripts\\python.exe. Create the virtual environment and install dependencies first."
}

Push-Location $projectRoot
try {
    if (-not $SkipTests) {
        & $python -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw "Tests failed; build stopped." }
    }

    foreach ($directory in @($distDirectory, $buildDirectory, $releaseDirectory)) {
        if (Test-Path -LiteralPath $directory) { Remove-Item -LiteralPath $directory -Recurse -Force }
    }
    New-Item -ItemType Directory -Force -Path $releaseDirectory | Out-Null

    $iconPath = Join-Path $projectRoot "assets\icon\focusflow.ico"
    & $python -m PyInstaller --noconfirm --clean --windowed --onedir --name FocusFlow `
        --icon $iconPath --add-data "$iconPath;assets\icon" --hidden-import plyer.platforms.win.notification `
        --distpath $distDirectory --workpath (Join-Path $buildDirectory "pyinstaller") `
        --specpath (Join-Path $buildDirectory "spec") main.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

    Copy-Item -LiteralPath (Join-Path $distDirectory "FocusFlow") -Destination $portableDirectory -Recurse
    New-Item -ItemType File -Force -Path (Join-Path $portableDirectory "FocusFlow.portable") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $portableDirectory "data") | Out-Null
    Compress-Archive -Path $portableDirectory -DestinationPath (Join-Path $releaseDirectory "$portableName.zip") -Force

    if (-not $SkipInstaller) {
        $isccCandidates = @(@(
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 7\ISCC.exe"),
            (Join-Path $env:ProgramFiles "Inno Setup 7\ISCC.exe")
        ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) })
        if ($isccCandidates.Count -eq 0) {
            Write-Warning "Inno Setup 6 was not found. The portable package was generated; install Inno Setup and rerun this script to create the installer."
        } else {
            & $isccCandidates[0] "/DAppVersion=$version" "installer\FocusFlow.iss"
            if ($LASTEXITCODE -ne 0) { throw "Inno Setup installer build failed." }
        }
    }

    $artifacts = @(
        Get-ChildItem -LiteralPath $releaseDirectory -File -Filter "*.exe"
        Get-Item -LiteralPath (Join-Path $releaseDirectory "$portableName.zip")
    )
    $artifacts | Sort-Object Name | ForEach-Object {
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $($_.Name)"
    } | Set-Content -LiteralPath (Join-Path $releaseDirectory "SHA256SUMS.txt") -Encoding utf8

    Write-Host "Build complete: $releaseDirectory"
} finally {
    Pop-Location
}
