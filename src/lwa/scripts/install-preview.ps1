param(
    [string]$SourceRoot = (Join-Path $PSScriptRoot '..\dist\LWA'),
    [string]$TargetRoot = (Join-Path $env:LOCALAPPDATA 'Programs\LWA')
)

$ErrorActionPreference = 'Stop'

function Resolve-Directory([string]$Path) {
    return [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Path).Path)
}

$source = Resolve-Directory $SourceRoot
$targetParent = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'Programs'))
$target = [IO.Path]::GetFullPath($TargetRoot)

if (-not (Test-Path -LiteralPath $source -PathType Container)) {
    throw "Build output is missing: $source"
}
$sourceExe = Join-Path $source 'LWA.exe'
if (-not (Test-Path -LiteralPath $sourceExe -PathType Leaf)) {
    throw "Build executable is missing: $sourceExe"
}
if ((Split-Path -Leaf $target) -ne 'LWA' -or
    (Split-Path -Parent $target) -ne $targetParent) {
    throw "Refusing an unexpected install target: $target"
}
if (Get-Process LWA -ErrorAction SilentlyContinue) {
    throw 'LWA is running; close it before replacing the release.'
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = "$target.previous-integration-$stamp"
$movedPrevious = $false

if (Test-Path -LiteralPath $target) {
    Move-Item -LiteralPath $target -Destination $backup
    $movedPrevious = $true
}

try {
    Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
    $exe = Join-Path $target 'LWA.exe'
    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    $smoke = Start-Process -FilePath $exe -ArgumentList @('help') -Wait -PassThru -WindowStyle Hidden
    $helpExit = $smoke.ExitCode
    $lingering = @(Get-Process LWA -ErrorAction SilentlyContinue)
    $modelFiles = @(Get-ChildItem -LiteralPath $target -Recurse -File |
        Where-Object {
            $_.Extension -in @('.gguf', '.bin', '.onnx', '.pt', '.safetensors') -and
            $_.FullName -notlike "$target\_internal\*"
        })
    if ($helpExit -ne 0) { throw "Installed LWA help smoke failed with exit $helpExit" }
    if ($lingering.Count -ne 0) { throw 'Installed help smoke left a LWA process running.' }
    if ($modelFiles.Count -ne 0) { throw 'The release unexpectedly contains model files.' }

    Write-Output "INSTALL_TARGET=$target"
    Write-Output "INSTALLED_HASH=$hash"
    Write-Output "HELP_EXIT=$helpExit"
    Write-Output "LINGERING_COUNT=$($lingering.Count)"
    Write-Output "MODEL_FILES_OUTSIDE_INTERNAL=$($modelFiles.Count)"

    if ($movedPrevious -and (Test-Path -LiteralPath $backup)) {
        if ((Split-Path -Parent $backup) -ne $targetParent -or
            (Split-Path -Leaf $backup) -notlike 'LWA.previous-integration-*') {
            throw "Refusing to remove an unexpected backup path: $backup"
        }
        Remove-Item -LiteralPath $backup -Recurse -Force
    }
}
catch {
    $failure = $_
    if (Test-Path -LiteralPath $target) {
        Remove-Item -LiteralPath $target -Recurse -Force
    }
    if ($movedPrevious -and (Test-Path -LiteralPath $backup)) {
        Move-Item -LiteralPath $backup -Destination $target
    }
    throw $failure
}
