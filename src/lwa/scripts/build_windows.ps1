param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$versionReader = Join-Path $PSScriptRoot 'read-version.ps1'
$appVersion = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $versionReader).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($appVersion)) {
    throw 'Could not resolve the LWA release version.'
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is required to build LWA. Install it from https://docs.astral.sh/uv/"
}

uv venv .venv-build --python 3.13 --clear
if ($LASTEXITCODE -ne 0) { throw "Could not create the build environment." }
uv pip install --python .venv-build\Scripts\python.exe --require-hashes -r requirements-build.lock
if ($LASTEXITCODE -ne 0) { throw "Could not install the build dependencies." }
$versionInfo = Join-Path $ProjectRoot '.venv-build\lwa-version-info.txt'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
    (Join-Path $PSScriptRoot 'write-version-info.ps1') -OutputFile $versionInfo
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $versionInfo)) {
    throw 'Could not generate Windows executable version metadata.'
}
$env:LWA_VERSION_FILE = $versionInfo
try {
    & .venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean lwa.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
    $legal = Join-Path $ProjectRoot 'dist\LWA\legal'
    New-Item -ItemType Directory -Path $legal -Force | Out-Null
    $repoRoot = Split-Path -Parent (Split-Path -Parent $ProjectRoot)
    foreach ($legalFile in @('LICENSE', 'NOTICE.md', 'PRIVACY.md', 'THIRD_PARTY_NOTICES.md')) {
        $source = Join-Path $repoRoot $legalFile
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
            throw "Required legal file is missing: $source"
        }
        Copy-Item -LiteralPath $source -Destination (Join-Path $legal $legalFile)
    }
    & .venv-build\Scripts\python.exe (Join-Path $PSScriptRoot 'collect_licenses.py') --output (Join-Path $legal 'third-party')
    if ($LASTEXITCODE -ne 0) { throw "Third-party license collection failed." }
}
finally {
    Remove-Item Env:LWA_VERSION_FILE -ErrorAction SilentlyContinue
}

if (-not $SkipInstaller) {
    $Compiler = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $Compiler) {
        throw "Inno Setup 6 was not found. Install it or run with -SkipInstaller."
    }
    & $Compiler "/DAppVersion=$appVersion" installer\LWA.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }
}
