param(
    [string]$VersionFile = (Join-Path (Split-Path -Parent $PSScriptRoot) 'app_version.py')
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $VersionFile -PathType Leaf)) {
    throw "LWA version file is missing: $VersionFile"
}

$content = Get-Content -LiteralPath $VersionFile -Raw
$match = [regex]::Match(
    $content,
    '(?m)^APP_VERSION\s*=\s*"(?<version>[^"]+)"\s*$'
)
if (-not $match.Success) {
    throw "APP_VERSION is missing from: $VersionFile"
}

$version = $match.Groups['version'].Value
if ($version -notmatch '^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$') {
    throw "APP_VERSION is not a supported semantic version: $version"
}

Write-Output $version
