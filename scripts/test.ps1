param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$appRoot = Join-Path $projectRoot 'src\lwa'
if (-not (Test-Path -LiteralPath (Join-Path $appRoot 'requirements-windows.lock') -PathType Leaf)) {
    throw "LWA source tree is missing: $appRoot"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required to test LWA.'
}

foreach ($testScript in @(
    'MigrateToLwa.Tests.ps1',
    'InstallPreview.Tests.ps1',
    'CleanupLegacy.Tests.ps1',
    'CleanupBuildCache.Tests.ps1'
)) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $appRoot "scripts\tests\$testScript")
    if ($LASTEXITCODE -ne 0) { throw "$testScript failed with exit $LASTEXITCODE." }
}

Push-Location $appRoot
try {
    & uv run --python 3.13 --with-requirements requirements-windows.lock python -m unittest discover -q
    if ($LASTEXITCODE -ne 0) { throw "Python tests failed with exit $LASTEXITCODE." }
    & uv run --python 3.13 --with-requirements requirements-windows.lock python -m compileall -q .
    if ($LASTEXITCODE -ne 0) { throw "Python compilation failed with exit $LASTEXITCODE." }
}
finally {
    Pop-Location
}
Write-Output 'TESTS_OK scope=All'
