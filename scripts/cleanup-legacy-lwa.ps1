param(
    [string]$AiRoot = 'C:\AI',
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$RoamingAppData = $env:APPDATA,
    [string]$StartMenuPrograms = (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
    [switch]$Execute,
    [string]$ConfirmationToken = ''
)

$ErrorActionPreference = 'Stop'
$script = Join-Path (Split-Path -Parent $PSScriptRoot) 'src\lwa\scripts\cleanup-legacy-lwa.ps1'
$arguments = @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $script,
    '-AiRoot', $AiRoot,
    '-LocalAppData', $LocalAppData,
    '-RoamingAppData', $RoamingAppData,
    '-StartMenuPrograms', $StartMenuPrograms
)
if ($Execute) { $arguments += '-Execute' }
if (-not [string]::IsNullOrWhiteSpace($ConfirmationToken)) {
    $arguments += @('-ConfirmationToken', $ConfirmationToken)
}
& powershell.exe @arguments
if ($LASTEXITCODE -ne 0) { throw "LWA legacy cleanup failed with exit $LASTEXITCODE." }
