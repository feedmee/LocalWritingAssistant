$ErrorActionPreference = 'Stop'

$scriptUnderTest = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\migrate-to-lwa.ps1'))
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ("lwa-migration-test-" + [guid]::NewGuid().ToString('N'))
$localRoot = Join-Path $testRoot 'Local'
$roamingRoot = Join-Path $testRoot 'Roaming'
$legacyData = Join-Path $localRoot 'dikte'
$legacyConfig = Join-Path $roamingRoot 'dikte'

try {
    New-Item -ItemType Directory -Path (Join-Path $legacyData 'models\llm') -Force | Out-Null
    New-Item -ItemType Directory -Path $legacyConfig -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $legacyData 'models\llm\model.gguf') -Value 'model' -NoNewline
    Set-Content -LiteralPath (Join-Path $legacyData 'history.jsonl') -Value 'private history' -NoNewline
    Set-Content -LiteralPath (Join-Path $legacyData 'server.log') -Value 'transient' -NoNewline
    Set-Content -LiteralPath (Join-Path $legacyData 'server.pid') -Value '123' -NoNewline
    Set-Content -LiteralPath (Join-Path $legacyConfig 'config.json') -Value '{}' -NoNewline

    & $scriptUnderTest -LocalAppData $localRoot -RoamingAppData $roamingRoot | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Dry-run exited with $LASTEXITCODE" }
    if (-not (Test-Path -LiteralPath $legacyData)) { throw 'Dry-run moved legacy data.' }
    if (Test-Path -LiteralPath (Join-Path $localRoot 'LWA')) { throw 'Dry-run created the LWA data directory.' }

    & $scriptUnderTest -LocalAppData $localRoot -RoamingAppData $roamingRoot -Execute | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Execute exited with $LASTEXITCODE" }
    $newData = Join-Path $localRoot 'LWA'
    $newConfig = Join-Path $roamingRoot 'LWA'
    if (-not (Test-Path -LiteralPath (Join-Path $newData 'models\llm\model.gguf'))) { throw 'Model was not preserved.' }
    if ((Get-Content -LiteralPath (Join-Path $newData 'history.jsonl') -Raw) -ne 'private history') { throw 'History was not preserved.' }
    if (Test-Path -LiteralPath (Join-Path $newData 'server.log')) { throw 'Transient log was not removed.' }
    if (Test-Path -LiteralPath (Join-Path $newData 'server.pid')) { throw 'Transient pid was not removed.' }
    if (-not (Test-Path -LiteralPath (Join-Path $newConfig 'config.json'))) { throw 'Config was not preserved.' }
    Write-Output 'MIGRATION_SCRIPT_TESTS_OK'
}
finally {
    $resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $resolvedTarget = [IO.Path]::GetFullPath($testRoot)
    if ($resolvedTarget.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $resolvedTarget).StartsWith('lwa-migration-test-')) {
        Remove-Item -LiteralPath $resolvedTarget -Recurse -Force -ErrorAction SilentlyContinue
    }
}
