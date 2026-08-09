param(
    [Parameter(Mandatory=$true)][string]$ProjectRoot,
    [Parameter(Mandatory=$true)][string]$WorktreeRoot,
    [switch]$Execute,
    [string]$ConfirmationToken = ''
)

$ErrorActionPreference = 'Stop'

function Resolve-Root([string]$Path, [string]$Label) {
    if (-not [IO.Path]::IsPathRooted($Path)) { throw "$Label must be absolute." }
    $resolved = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) { throw "$Label is missing: $resolved" }
    return $resolved
}

function Get-Token([string[]]$Items) {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($Items -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') }
    finally { $sha.Dispose() }
}

$project = Resolve-Root $ProjectRoot 'ProjectRoot'
$worktree = Resolve-Root $WorktreeRoot 'WorktreeRoot'
$expectedWorktreeParent = [IO.Path]::GetFullPath((Join-Path $project '.worktrees')).TrimEnd('\') + '\'
if (-not $worktree.StartsWith($expectedWorktreeParent, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Worktree is outside the project worktree root: $worktree"
}
if (-not (Test-Path -LiteralPath (Join-Path $project 'AGENTS.md') -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $worktree 'src\lwa\lwa.py') -PathType Leaf)) {
    throw 'LWA source prerequisites are missing.'
}
$releaseExe = @(Get-ChildItem -LiteralPath (Join-Path $project 'artifacts\current') -Filter 'LWA.exe' -File -Recurse -ErrorAction SilentlyContinue)
if ($releaseExe.Count -ne 1) { throw 'Exactly one current LWA.exe artifact is required.' }

$targets = New-Object System.Collections.Generic.List[string]
foreach ($path in @(
    (Join-Path $project '.tools'),
    (Join-Path $project '.local'),
    (Join-Path $project 'artifacts\publish'),
    (Join-Path $worktree 'artifacts'),
    (Join-Path $worktree 'src\lwa\.venv-build'),
    (Join-Path $worktree 'src\lwa\build'),
    (Join-Path $worktree 'src\lwa\dist')
)) {
    if (Test-Path -LiteralPath $path -PathType Container) { $targets.Add([IO.Path]::GetFullPath($path)) }
}
foreach ($path in @(Get-ChildItem -LiteralPath (Join-Path $worktree 'src\lwa') -Directory -Force -Recurse -Filter '__pycache__' -ErrorAction SilentlyContinue)) {
    $targets.Add([IO.Path]::GetFullPath($path.FullName))
}
$targets = @($targets | Sort-Object -Unique)
foreach ($target in $targets) {
    if (-not ($target.StartsWith($project + '\', [StringComparison]::OrdinalIgnoreCase))) {
        throw "Cache target escaped the project: $target"
    }
}
$token = Get-Token $targets
foreach ($target in $targets) { Write-Output "TARGET=$target" }
Write-Output "CONFIRMATION_TOKEN=$token"
if (-not $Execute) { return }
if ($ConfirmationToken -ne $token) { throw 'Confirmation token does not match the cache manifest.' }
foreach ($target in ($targets | Sort-Object Length -Descending)) {
    if (Test-Path -LiteralPath $target) {
        Remove-Item -LiteralPath $target -Recurse -Force
        Write-Output "REMOVED=$target"
    }
}
