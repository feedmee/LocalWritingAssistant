$ErrorActionPreference = 'Stop'
$scriptUnderTest = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\cleanup-build-cache.ps1'))
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ("lwa-cache-test-" + [guid]::NewGuid().ToString('N'))
$project = Join-Path $testRoot 'LocalWritingAssistant'
$worktree = Join-Path $project '.worktrees\integration'

try {
    $keep = @(
        (Join-Path $project 'artifacts\current\release'),
        (Join-Path $worktree 'src\lwa\installer')
    )
    $remove = @(
        (Join-Path $project '.tools'),
        (Join-Path $project '.local'),
        (Join-Path $project 'artifacts\publish'),
        (Join-Path $worktree 'artifacts'),
        (Join-Path $worktree 'src\lwa\.venv-build'),
        (Join-Path $worktree 'src\lwa\build'),
        (Join-Path $worktree 'src\lwa\dist'),
        (Join-Path $worktree 'src\lwa\tests\__pycache__')
    )
    New-Item -ItemType Directory -Path ($keep + $remove) -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $project 'AGENTS.md') -Value 'project' -NoNewline
    New-Item -ItemType Directory -Path (Join-Path $worktree 'src\lwa') -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $worktree 'src\lwa\lwa.py') -Value '# app' -NoNewline
    Set-Content -LiteralPath (Join-Path $project 'artifacts\current\release\LWA.exe') -Value 'release' -NoNewline

    $dry = & $scriptUnderTest -ProjectRoot $project -WorktreeRoot $worktree
    foreach ($path in $remove) { if (-not (Test-Path -LiteralPath $path)) { throw "Dry-run removed $path" } }
    $tokenLine = @($dry | Where-Object { $_ -like 'CONFIRMATION_TOKEN=*' })
    if ($tokenLine.Count -ne 1) { throw 'Dry-run did not emit one token.' }
    $token = $tokenLine[0].Substring('CONFIRMATION_TOKEN='.Length)

    & $scriptUnderTest -ProjectRoot $project -WorktreeRoot $worktree -Execute -ConfirmationToken $token | Out-Null
    foreach ($path in $remove) { if (Test-Path -LiteralPath $path) { throw "Cache survived: $path" } }
    foreach ($path in $keep) { if (-not (Test-Path -LiteralPath $path)) { throw "Protected path was removed: $path" } }
    Write-Output 'BUILD_CACHE_CLEANUP_TESTS_OK'
}
finally {
    $resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $resolvedTarget = [IO.Path]::GetFullPath($testRoot)
    if ($resolvedTarget.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path -Leaf $resolvedTarget).StartsWith('lwa-cache-test-')) {
        Remove-Item -LiteralPath $resolvedTarget -Recurse -Force -ErrorAction SilentlyContinue
    }
}
