param([switch]$SkipInstaller)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$versionReader = Join-Path $projectRoot 'src\lwa\scripts\read-version.ps1'
$appVersion = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $versionReader).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($appVersion)) {
    throw 'Could not resolve the LWA release version.'
}
$script = Join-Path (Split-Path -Parent $PSScriptRoot) 'src\lwa\scripts\build_windows.ps1'
if (-not (Test-Path -LiteralPath $script -PathType Leaf)) { throw "Build script is missing: $script" }
$arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $script)
if ($SkipInstaller) { $arguments += '-SkipInstaller' }
& powershell.exe @arguments
if ($LASTEXITCODE -ne 0) { throw "LWA build failed with exit $LASTEXITCODE." }

$source = Join-Path $projectRoot 'src\lwa\dist\LWA'
$artifactParent = Join-Path $projectRoot 'artifacts\current'
$artifact = Join-Path $artifactParent "LWA-$appVersion-win-x64"
if (-not (Test-Path -LiteralPath (Join-Path $source 'LWA.exe') -PathType Leaf)) {
    throw "Built LWA.exe is missing: $source"
}
if (Test-Path -LiteralPath $artifactParent) {
    $resolved = [IO.Path]::GetFullPath($artifactParent)
    $expected = [IO.Path]::GetFullPath((Join-Path $projectRoot 'artifacts\current'))
    if ($resolved -ne $expected) { throw "Refusing unexpected artifact path: $resolved" }
    Remove-Item -LiteralPath $artifactParent -Recurse -Force
}
New-Item -ItemType Directory -Path $artifactParent -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $artifact -Recurse
if (-not $SkipInstaller) {
    $installer = Join-Path $projectRoot "src\lwa\dist\installer\LWA-Windows-$appVersion-Setup.exe"
    if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
        throw "Built LWA installer is missing: $installer"
    }
    Copy-Item -LiteralPath $installer -Destination $artifactParent
}
Write-Output "CURRENT_ARTIFACT=$artifact"
