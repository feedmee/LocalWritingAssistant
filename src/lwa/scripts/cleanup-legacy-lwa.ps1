param(
    [string]$AiRoot = 'C:\AI',
    [string]$LocalAppData = $env:LOCALAPPDATA,
    [string]$RoamingAppData = $env:APPDATA,
    [string]$StartMenuPrograms = (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
    [switch]$SkipRegistry,
    [switch]$Execute,
    [string]$ConfirmationToken = ''
)

$ErrorActionPreference = 'Stop'

function Resolve-ExistingRoot([string]$Path, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Path) -or -not [IO.Path]::IsPathRooted($Path)) {
        throw "$Label must be an absolute path."
    }
    $resolved = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
        throw "$Label does not exist: $resolved"
    }
    return $resolved.TrimEnd('\')
}

function Assert-ChildPath([string]$Path, [string]$Parent, [string[]]$AllowedLeaves) {
    $resolved = [IO.Path]::GetFullPath($Path)
    $resolvedParent = [IO.Path]::GetFullPath($Parent).TrimEnd('\')
    if ((Split-Path -Parent $resolved).TrimEnd('\') -ne $resolvedParent) {
        throw "Cleanup target escaped its allowed parent: $resolved"
    }
    $leaf = Split-Path -Leaf $resolved
    $allowed = $false
    foreach ($pattern in $AllowedLeaves) { if ($leaf -like $pattern) { $allowed = $true } }
    if (-not $allowed) { throw "Cleanup target has an unexpected name: $resolved" }
    $reparse = @((Get-Item -LiteralPath $resolved -Force)) + @(
        Get-ChildItem -LiteralPath $resolved -Force -Recurse -ErrorAction SilentlyContinue
    ) | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }
    $targetPrefix = $resolved.TrimEnd('\') + '\'
    foreach ($link in $reparse) {
        foreach ($linkTarget in @($link.Target)) {
            $candidate = if ([IO.Path]::IsPathRooted($linkTarget)) {
                [IO.Path]::GetFullPath($linkTarget)
            }
            else {
                [IO.Path]::GetFullPath((Join-Path $link.Parent.FullName $linkTarget))
            }
            if (-not $candidate.StartsWith($targetPrefix, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Cleanup target contains an external reparse point: $($link.FullName) -> $candidate"
            }
        }
    }
    return $resolved
}

function Get-Token([string[]]$Items) {
    $payload = [Text.Encoding]::UTF8.GetBytes(($Items -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($payload))).Replace('-', '') }
    finally { $sha.Dispose() }
}

$ai = Resolve-ExistingRoot $AiRoot 'AiRoot'
$local = Resolve-ExistingRoot $LocalAppData 'LocalAppData'
$roaming = Resolve-ExistingRoot $RoamingAppData 'RoamingAppData'
$startMenu = Resolve-ExistingRoot $StartMenuPrograms 'StartMenuPrograms'
$programs = Join-Path $local 'Programs'
if (-not (Test-Path -LiteralPath $programs -PathType Container)) { throw "Programs root is missing: $programs" }

$required = @(
    (Join-Path $ai 'LocalWritingAssistant\AGENTS.md'),
    (Join-Path $programs 'LWA\LWA.exe'),
    (Join-Path $local 'LWA'),
    (Join-Path $roaming 'LWA')
)
foreach ($path in $required) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Canonical LWA prerequisite is missing: $path" }
}

$targets = New-Object System.Collections.Generic.List[string]
$fixed = @(
    @{ Path = (Join-Path $ai 'DikteWindows'); Parent = $ai; Leaves = @('DikteWindows') },
    @{ Path = (Join-Path $ai 'DikteWindows-upstream'); Parent = $ai; Leaves = @('DikteWindows-upstream') },
    @{ Path = (Join-Path $programs 'Dikte'); Parent = $programs; Leaves = @('Dikte') },
    @{ Path = (Join-Path $local 'LocalWritingAssistant'); Parent = $local; Leaves = @('LocalWritingAssistant') },
    @{ Path = (Join-Path $startMenu 'Dikte'); Parent = $startMenu; Leaves = @('Dikte') }
)
foreach ($item in $fixed) {
    if (Test-Path -LiteralPath $item.Path -PathType Container) {
        $targets.Add((Assert-ChildPath $item.Path $item.Parent $item.Leaves))
    }
}
foreach ($item in @(Get-ChildItem -LiteralPath $programs -Directory -Force -Filter 'Dikte.previous-integration-*' -ErrorAction SilentlyContinue)) {
    $targets.Add((Assert-ChildPath $item.FullName $programs @('Dikte.previous-integration-*')))
}
foreach ($item in @(Get-ChildItem -LiteralPath $local -Directory -Force -Filter 'LocalWritingAssistant.previous-*' -ErrorAction SilentlyContinue)) {
    $targets.Add((Assert-ChildPath $item.FullName $local @('LocalWritingAssistant.previous-*')))
}
$targets = @($targets | Sort-Object -Unique)

$registryItems = New-Object System.Collections.Generic.List[string]
if (-not $SkipRegistry) {
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $runValue = (Get-ItemProperty -LiteralPath $runKey -Name 'Dikte' -ErrorAction SilentlyContinue).Dikte
    if ($runValue) {
        $expectedPrefix = [IO.Path]::GetFullPath((Join-Path $programs 'Dikte'))
        if (-not $runValue.StartsWith($expectedPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing unexpected Dikte startup value: $runValue"
        }
        $registryItems.Add('registry:run:Dikte')
    }
    $uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{82A6B2F1-19C7-4BA0-88CC-F770E87CC866}_is1'
    if (Test-Path -LiteralPath $uninstallKey) {
        $entry = Get-ItemProperty -LiteralPath $uninstallKey
        if ($entry.DisplayName -notlike 'Dikte*' -or
            -not ([string]$entry.InstallLocation).StartsWith((Join-Path $programs 'Dikte'), [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Refusing an unexpected legacy uninstall entry.'
        }
        $registryItems.Add('registry:uninstall:Dikte-0.1.0')
    }
}

$processRoots = @($targets + (Join-Path $local 'dikte'))
$blocking = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $exe = [string]$_.ExecutablePath
    $exe -and @($processRoots | Where-Object { $exe.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }).Count -gt 0
})
if ($blocking.Count -gt 0) {
    throw "Legacy process is still running: $($blocking.Name -join ', ')"
}

$manifestItems = @($targets + $registryItems | Sort-Object)
$token = Get-Token $manifestItems
foreach ($target in $targets) { Write-Output "TARGET=$target" }
foreach ($item in $registryItems) { Write-Output "TARGET=$item" }
Write-Output "CONFIRMATION_TOKEN=$token"

if (-not $Execute) { return }
if ([string]::IsNullOrWhiteSpace($ConfirmationToken) -or $ConfirmationToken -ne $token) {
    throw 'Confirmation token does not match the current cleanup manifest.'
}

foreach ($target in $targets) {
    Remove-Item -LiteralPath $target -Recurse -Force
    Write-Output "REMOVED=$target"
}
if (-not $SkipRegistry) {
    if ($registryItems -contains 'registry:run:Dikte') {
        Remove-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'Dikte'
        Write-Output 'REMOVED=registry:run:Dikte'
    }
    if ($registryItems -contains 'registry:uninstall:Dikte-0.1.0') {
        Remove-Item -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{82A6B2F1-19C7-4BA0-88CC-F770E87CC866}_is1' -Recurse -Force
        Write-Output 'REMOVED=registry:uninstall:Dikte-0.1.0'
    }
}
