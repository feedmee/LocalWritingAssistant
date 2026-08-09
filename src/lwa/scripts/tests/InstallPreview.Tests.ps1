$ErrorActionPreference = 'Stop'

$scriptUnderTest = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\install-preview.ps1'))
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ("lwa-install-test-" + [guid]::NewGuid().ToString('N'))
$oldLocalAppData = $env:LOCALAPPDATA

function New-TestExecutable([string]$Path, [int]$ExitCode, [string]$TypeName) {
    $source = @"
public static class $TypeName {
    public static int Main(string[] args) { return $ExitCode; }
}
"@
    Add-Type -TypeDefinition $source -Language CSharp -OutputAssembly $Path -OutputType ConsoleApplication
}

try {
    $env:LOCALAPPDATA = Join-Path $testRoot 'Local'
    $programs = Join-Path $env:LOCALAPPDATA 'Programs'
    $target = Join-Path $programs 'LWA'
    $goodSource = Join-Path $testRoot 'good'
    $badSource = Join-Path $testRoot 'bad'
    New-Item -ItemType Directory -Path $target,$goodSource,$badSource -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $target 'old.marker') -Value 'old' -NoNewline
    New-TestExecutable (Join-Path $goodSource 'LWA.exe') 0 'GoodLwaProgram'
    New-TestExecutable (Join-Path $badSource 'LWA.exe') 7 'BadLwaProgram'

    & $scriptUnderTest -SourceRoot $goodSource -TargetRoot $target | Out-Null
    if (-not (Test-Path -LiteralPath (Join-Path $target 'LWA.exe'))) { throw 'Successful install did not place LWA.exe.' }
    if (Test-Path -LiteralPath (Join-Path $target 'old.marker')) { throw 'Successful install retained the old payload.' }
    if (@(Get-ChildItem -LiteralPath $programs -Directory -Filter 'LWA.previous-*').Count -ne 0) {
        throw 'Successful install retained a permanent backup.'
    }

    Set-Content -LiteralPath (Join-Path $target 'known-good.marker') -Value 'known-good' -NoNewline
    $failed = $false
    try {
        & $scriptUnderTest -SourceRoot $badSource -TargetRoot $target | Out-Null
    }
    catch {
        $failed = $true
    }
    if (-not $failed) { throw 'A failing smoke executable was accepted.' }
    if (-not (Test-Path -LiteralPath (Join-Path $target 'known-good.marker'))) { throw 'Smoke failure did not restore the previous install.' }
    if (@(Get-ChildItem -LiteralPath $programs -Directory -Filter 'LWA.previous-*').Count -ne 0) {
        throw 'Smoke rollback retained a permanent backup.'
    }
    Write-Output 'INSTALL_PREVIEW_TESTS_OK'
}
finally {
    $env:LOCALAPPDATA = $oldLocalAppData
    $resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $resolvedTarget = [IO.Path]::GetFullPath($testRoot)
    if ($resolvedTarget.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $resolvedTarget).StartsWith('lwa-install-test-')) {
        Remove-Item -LiteralPath $resolvedTarget -Recurse -Force -ErrorAction SilentlyContinue
    }
}
