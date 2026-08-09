param(
    [string]$SourceRoot = '',
    [string]$TargetRoot = (Join-Path $env:LOCALAPPDATA 'Programs\LWA')
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$versionReader = Join-Path $projectRoot 'src\lwa\scripts\read-version.ps1'
$appVersion = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $versionReader).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($appVersion)) {
    throw 'Could not resolve the LWA release version.'
}
$script = Join-Path $projectRoot 'src\lwa\scripts\install-preview.ps1'
if ([string]::IsNullOrWhiteSpace($SourceRoot)) {
    $SourceRoot = Join-Path $projectRoot "artifacts\current\LWA-$appVersion-win-x64"
}
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -SourceRoot $SourceRoot -TargetRoot $TargetRoot
if ($LASTEXITCODE -ne 0) { throw "LWA install failed with exit $LASTEXITCODE." }
