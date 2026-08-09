param(
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$RoamingAppData = $env:APPDATA,
    [switch]$Execute
)

$ErrorActionPreference = 'Stop'
$script = Join-Path (Split-Path -Parent $PSScriptRoot) 'src\lwa\scripts\migrate-to-lwa.ps1'
$arguments = @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $script,
    '-LocalAppData', $LocalAppData, '-RoamingAppData', $RoamingAppData
)
if ($Execute) { $arguments += '-Execute' }
& powershell.exe @arguments
if ($LASTEXITCODE -ne 0) { throw "LWA data migration failed with exit $LASTEXITCODE." }
