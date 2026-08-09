$ErrorActionPreference = 'Stop'

$scriptUnderTest = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\cleanup-legacy-lwa.ps1'))
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ("lwa-cleanup-test-" + [guid]::NewGuid().ToString('N'))
$aiRoot = Join-Path $testRoot 'AI'
$localRoot = Join-Path $testRoot 'Local'
$roamingRoot = Join-Path $testRoot 'Roaming'
$startMenu = Join-Path $roamingRoot 'Microsoft\Windows\Start Menu\Programs'

try {
    $keep = @(
        (Join-Path $aiRoot 'LocalWritingAssistant'),
        (Join-Path $aiRoot 'DikteNotes'),
        (Join-Path $localRoot 'Programs\LWA'),
        (Join-Path $localRoot 'LWA'),
        (Join-Path $roamingRoot 'LWA')
    )
    $remove = @(
        (Join-Path $aiRoot 'DikteWindows'),
        (Join-Path $aiRoot 'DikteWindows-upstream'),
        (Join-Path $localRoot 'Programs\Dikte'),
        (Join-Path $localRoot 'Programs\Dikte.previous-integration-20260804-220923'),
        (Join-Path $localRoot 'LocalWritingAssistant'),
        (Join-Path $localRoot 'LocalWritingAssistant.previous-20260804-152538'),
        (Join-Path $startMenu 'Dikte')
    )
    New-Item -ItemType Directory -Path ($keep + $remove) -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $localRoot 'Programs\LWA\LWA.exe') -Value 'installed' -NoNewline
    Set-Content -LiteralPath (Join-Path $aiRoot 'LocalWritingAssistant\AGENTS.md') -Value 'project' -NoNewline
    Set-Content -LiteralPath (Join-Path $localRoot 'LWA\history.jsonl') -Value 'private' -NoNewline
    Set-Content -LiteralPath (Join-Path $roamingRoot 'LWA\config.json') -Value '{}' -NoNewline

    $dryRun = & $scriptUnderTest -AiRoot $aiRoot -LocalAppData $localRoot -RoamingAppData $roamingRoot -StartMenuPrograms $startMenu -SkipRegistry
    foreach ($path in $remove) { if (-not (Test-Path -LiteralPath $path)) { throw "Dry-run removed $path" } }
    $tokenLine = @($dryRun | Where-Object { $_ -like 'CONFIRMATION_TOKEN=*' })
    if ($tokenLine.Count -ne 1) { throw 'Dry-run did not emit one confirmation token.' }
    $token = $tokenLine[0].Substring('CONFIRMATION_TOKEN='.Length)

    & $scriptUnderTest -AiRoot $aiRoot -LocalAppData $localRoot -RoamingAppData $roamingRoot -StartMenuPrograms $startMenu -SkipRegistry -Execute -ConfirmationToken $token | Out-Null
    foreach ($path in $remove) { if (Test-Path -LiteralPath $path) { throw "Allowlisted path survived: $path" } }
    foreach ($path in $keep) { if (-not (Test-Path -LiteralPath $path)) { throw "Protected path was removed: $path" } }
    Write-Output 'CLEANUP_SCRIPT_TESTS_OK'
}
finally {
    $resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $resolvedTarget = [IO.Path]::GetFullPath($testRoot)
    if ($resolvedTarget.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $resolvedTarget).StartsWith('lwa-cleanup-test-')) {
        Remove-Item -LiteralPath $resolvedTarget -Recurse -Force -ErrorAction SilentlyContinue
    }
}
