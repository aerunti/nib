# nib installer for Windows x86-64.
#
#   irm https://raw.githubusercontent.com/aerunti/nib/main/tools/install.ps1 | iex
#
# Or download and pass options:
#   .\install.ps1 -InstallDir C:\Tools\nib -LinkDir C:\Tools\bin
#   .\install.ps1 -NoModifyPath
#   .\install.ps1 -Force -LinkDir C:\Tools\bin
#
# Options:
#   -InstallDir DIR    install directory (default: %LOCALAPPDATA%\nib\bin)
#   -LinkDir DIR       create DIR\nib.exe symlink instead of editing user PATH
#   -NoModifyPath      do not edit user PATH; print the manual command
#   -Force             replace an existing file/symlink in -LinkDir
#
# Environment: NIB_INSTALL_DIR, NIB_LINK_DIR, NIB_VERSION, NIB_BASE_URL.
# Downloads one binary plus SHA256SUMS, verifies the checksum, and atomically
# replaces the installed file. Nothing requires administrator rights unless
# -LinkDir points somewhere protected.
param(
    [string]$InstallDir = $env:NIB_INSTALL_DIR,
    [string]$LinkDir = $env:NIB_LINK_DIR,
    [switch]$NoModifyPath,
    [switch]$Force
)
$ErrorActionPreference = "Stop"

$repo = "aerunti/nib"
$latestBase = "https://github.com/$repo/releases/latest/download"

if (-not $InstallDir) {
    if ($env:LOCALAPPDATA) {
        $InstallDir = Join-Path $env:LOCALAPPDATA "nib\bin"
    } elseif ($env:USERPROFILE) {
        $InstallDir = Join-Path $env:USERPROFILE ".nib\bin"
    } else {
        throw "nib: cannot determine an install directory; pass -InstallDir"
    }
}

if ($env:NIB_BASE_URL) {
    $base = $env:NIB_BASE_URL
} elseif ($env:NIB_VERSION) {
    $version = $env:NIB_VERSION
    if (-not $version.StartsWith("v")) { $version = "v$version" }
    $base = "https://github.com/$repo/releases/download/$version"
} else {
    $base = $latestBase
}

$arch = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
if ($arch -ne "AMD64") {
    throw "nib: no prebuilt Windows binary for architecture '$arch'; see https://github.com/$repo/releases"
}
if (-not [Environment]::Is64BitOperatingSystem) {
    throw "nib: Windows x86-64 is required; see https://github.com/$repo/releases"
}
$asset = "nib-windows-x86_64.exe"

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("nib-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
$stage = $null
try {
    Write-Host "nib: downloading $asset"
    $download = Join-Path $tmp $asset
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$asset" -OutFile $download
    $sumsPath = Join-Path $tmp "SHA256SUMS"
    Invoke-WebRequest -UseBasicParsing -Uri "$base/SHA256SUMS" -OutFile $sumsPath

    $line = Get-Content -LiteralPath $sumsPath |
        Where-Object { ($_ -split "\s+")[1] -eq $asset } |
        Select-Object -First 1
    if (-not $line) { throw "nib: $asset is not listed in SHA256SUMS" }
    $want = (($line -split "\s+")[0]).ToLowerInvariant()
    $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $download).Hash.ToLowerInvariant()
    if ($want -ne $got) { throw "nib: checksum mismatch for $asset" }

    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    $dest = Join-Path $InstallDir "nib.exe"
    if (Test-Path -LiteralPath $dest -PathType Container) {
        throw "nib: $dest is a directory"
    }
    $stage = Join-Path $InstallDir (".nib.tmp." + [guid]::NewGuid().ToString("N"))
    Copy-Item -LiteralPath $download -Destination $stage
    if (Test-Path -LiteralPath $dest) {
        [System.IO.File]::Replace($stage, $dest, $null)
    } else {
        [System.IO.File]::Move($stage, $dest)
    }
    $stage = $null
    Write-Host "nib: installed $dest"

    if ($LinkDir) {
        if (-not (Test-Path -LiteralPath $LinkDir -PathType Container)) {
            throw "nib: -LinkDir '$LinkDir' does not exist"
        }
        $link = Join-Path $LinkDir "nib.exe"
        $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if ($existing) {
            $ours = $false
            if ($existing.LinkType -eq "SymbolicLink") {
                $target = @($existing.Target)[0]
                if ($target) {
                    try {
                        $ours = ([System.IO.Path]::GetFullPath([string]$target)) -eq
                                ([System.IO.Path]::GetFullPath($dest))
                    } catch { $ours = $false }
                }
            }
            if (-not $ours) {
                if (-not $Force) {
                    throw "nib: $link already exists; use -Force to replace it"
                }
                Remove-Item -LiteralPath $link -Force
            }
        }
        if (-not (Test-Path -LiteralPath $link)) {
            try {
                New-Item -ItemType SymbolicLink -Path $link -Target $dest | Out-Null
            } catch {
                throw "nib: cannot create symlink $link ($($_.Exception.Message)). Enable Developer Mode or run elevated, or install without -LinkDir to use user PATH instead."
            }
        }
        Write-Host "nib: linked $link -> $dest"
        $pathNow = $env:PATH -split ';'
        if ($pathNow -notcontains $LinkDir) {
            Write-Host "nib: warning: $LinkDir is not in PATH"
        }
    } elseif (-not $NoModifyPath) {
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $parts = @()
        if ($userPath) { $parts = @($userPath -split ';' | Where-Object { $_ -ne "" }) }
        $entry = $InstallDir.TrimEnd('\')
        if ($parts -notcontains $entry) {
            $newPath = if ($parts.Count -gt 0) { ($parts -join ';') + ';' + $entry } else { $entry }
            [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
            if ($env:PATH) { $env:PATH = "$env:PATH;$entry" } else { $env:PATH = $entry }
            Write-Host "nib: added $entry to your user PATH; open a new terminal to use nib"
        }
    } else {
        $parts = @()
        if ($env:PATH) { $parts = @($env:PATH -split ';' | Where-Object { $_ -ne "" }) }
        if ($parts -notcontains $InstallDir.TrimEnd('\')) {
            Write-Host "nib: $InstallDir is not in PATH; add it with:"
            Write-Host "  [Environment]::SetEnvironmentVariable('Path', `"$InstallDir;`" + [Environment]::GetEnvironmentVariable('Path', 'User'), 'User')"
        }
    }

    if (Test-Path -LiteralPath $dest) {
        try { & $dest --version } catch { }
    }
} finally {
    if ($stage -and (Test-Path -LiteralPath $stage)) {
        Remove-Item -LiteralPath $stage -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
