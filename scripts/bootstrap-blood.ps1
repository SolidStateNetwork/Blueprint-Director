# SPDX-License-Identifier: MIT
# Copyright (c) 2026 SolidStateNetwork
# SHA-256-verified Blood toolchain bootstrap and native binary builder for Windows.
param(
    [switch]$ToolchainOnly
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PinFile = Join-Path $RepoRoot ".blood-version"

if (-not (Test-Path $PinFile)) {
    throw "Missing $PinFile"
}

$Pins = @{}
foreach ($Line in Get-Content $PinFile) {
    if ($Line -match '^([A-Z0-9_]+)=(.+)$') {
        $Pins[$Matches[1]] = $Matches[2].Trim()
    }
}

$Version = $Pins["BLOOD_VERSION"]
$ExpectedSha = $Pins["SHA256_WINDOWS_X86_64"].ToLowerInvariant()
if (-not $Version -or -not $ExpectedSha) {
    throw "Missing BLOOD_VERSION or SHA256_WINDOWS_X86_64 in .blood-version"
}

if (-not (Get-Command clang -ErrorAction SilentlyContinue)) {
    throw "clang (>= 16) is required to build Blood projects."
}

$InstallRoot = if ($env:BLOOD_INSTALL_ROOT) { $env:BLOOD_INSTALL_ROOT } else { Join-Path $env:LOCALAPPDATA "Programs\Blood\$Version" }
$BloodExe = Join-Path $InstallRoot "blood.exe"
$Sysroot = Join-Path $InstallRoot "std-store\sysroot.k2"

if (-not (Test-Path $BloodExe) -or -not (Test-Path $Sysroot)) {
    Write-Host "[bootstrap-blood] Installing Blood v$Version (windows-x86_64) into $InstallRoot..."
    $Tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("blood-" + [System.Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Tmp | Out-Null
    try {
        $Archive = "blood-$Version-windows-x86_64.zip"
        $ArchivePath = Join-Path $Tmp $Archive
        $Url = "https://github.com/anomalyco/blood/releases/download/v$Version/$Archive"
        Invoke-WebRequest -Uri $Url -OutFile $ArchivePath
        $ActualSha = (Get-FileHash -Path $ArchivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($ActualSha -ne $ExpectedSha) {
            throw "SHA-256 mismatch for $Archive (expected $ExpectedSha, got $ActualSha)"
        }
        $ExtractDir = Join-Path $Tmp "install"
        Expand-Archive -Path $ArchivePath -DestinationPath $ExtractDir -Force
        if (-not (Test-Path (Join-Path $ExtractDir "blood.exe")) -or -not (Test-Path (Join-Path $ExtractDir "std-store\sysroot.k2"))) {
            throw "Extracted archive missing blood.exe or std-store\sysroot.k2"
        }
        $Parent = Split-Path -Parent $InstallRoot
        New-Item -ItemType Directory -Path $Parent -Force | Out-Null
        if (Test-Path $InstallRoot) { Remove-Item -Recurse -Force $InstallRoot }
        Move-Item -Path $ExtractDir -Destination $InstallRoot
    } finally {
        if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
    }
}

$env:PATH = "$InstallRoot;$env:PATH"
if (-not $env:BLOOD_CPU) { $env:BLOOD_CPU = "generic" }
Write-Host "[bootstrap-blood] Using $(& $BloodExe --version) (BLOOD_CPU=$env:BLOOD_CPU)"

if ($ToolchainOnly) { exit 0 }
$WorkspaceFile = Join-Path $RepoRoot "workspace.blood"
if (-not (Test-Path $WorkspaceFile)) {
    Write-Host "[bootstrap-blood] workspace.blood not found yet; skipping binary build."
    exit 0
}

$BinDir = Join-Path $RepoRoot ".blood-bin"
New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
Push-Location $RepoRoot
try {
    $LockFile = Join-Path $RepoRoot "package.lock"
    if (Test-Path $LockFile) {
        Write-Host "[bootstrap-blood] Fetching locked Blood dependencies..."
        & $BloodExe pkg fetch --frozen
        if ($LASTEXITCODE -ne 0) { throw "blood pkg fetch --frozen failed" }
    }
    $Targets = @(
        @{ Entry = "ssn_director.main"; Out = "ssn-director.exe" },
        @{ Entry = "ssn_blueprint.main"; Out = "ssn-blueprint.exe" },
        @{ Entry = "ssn_hooks.main"; Out = "ssn-hooks.exe" },
        @{ Entry = "ssn_memory_mcp.main"; Out = "ssn-memory-mcp.exe" },
        @{ Entry = "ssn_canvas.main"; Out = "ssn-canvas.exe" }
    )
    foreach ($T in $Targets) {
        Write-Host "[bootstrap-blood] Building $($T.Entry) -> .blood-bin\$($T.Out)"
        & $BloodExe build $T.Entry -o (Join-Path $BinDir $T.Out)
        if ($LASTEXITCODE -ne 0) { throw "blood build failed for $($T.Entry)" }
    }
} finally {
    Pop-Location
}
Write-Host "[bootstrap-blood] All 5 native binaries ready in .blood-bin\"
