param(
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$RoamingAppData = $env:APPDATA,
    [switch]$Execute,
    [string]$PythonPath = ''
)

$ErrorActionPreference = 'Stop'

function Resolve-SafeRoot([string]$Path, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Path)) { throw "$Label is empty." }
    if (-not [IO.Path]::IsPathRooted($Path)) { throw "$Label must be absolute: $Path" }
    $resolved = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
        throw "$Label does not exist: $resolved"
    }
    return $resolved
}

$localRoot = Resolve-SafeRoot $LocalAppData 'LocalAppData'
$roamingRoot = Resolve-SafeRoot $RoamingAppData 'RoamingAppData'
$migration = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\migration.py'))
if (-not (Test-Path -LiteralPath $migration -PathType Leaf)) {
    throw "Migration module is missing: $migration"
}

if ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $python = Get-Command python -ErrorAction Stop
    $PythonPath = $python.Source
}
elseif (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "Python executable is missing: $PythonPath"
}

$arguments = @(
    $migration,
    '--local-app-data', $localRoot,
    '--roaming-app-data', $roamingRoot
)
if ($Execute) { $arguments += '--execute' }

& $PythonPath @arguments
if ($LASTEXITCODE -ne 0) {
    throw "LWA migration exited with code $LASTEXITCODE."
}
