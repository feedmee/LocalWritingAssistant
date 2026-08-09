param(
    [Parameter(Mandatory = $true)]
    [string]$Artifact,
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$artifactPath = [IO.Path]::GetFullPath((Join-Path $repoRoot $Artifact))
if (-not (Test-Path -LiteralPath $artifactPath -PathType Leaf)) {
    throw "Release artifact does not exist: $artifactPath"
}
$artifactRoot = [IO.Path]::GetFullPath((Join-Path $repoRoot 'artifacts'))
if (-not $artifactPath.StartsWith($artifactRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing artifact outside artifacts/: $artifactPath"
}
$outputPath = if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    Split-Path -Parent $artifactPath
} else {
    [IO.Path]::GetFullPath((Join-Path $repoRoot $OutputDirectory))
}
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null

$versionFile = Join-Path $repoRoot 'src\lwa\app_version.py'
$versionMatch = Select-String -LiteralPath $versionFile -Pattern 'APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
if (-not $versionMatch) { throw "Could not read APP_VERSION from $versionFile" }
$version = $versionMatch.Matches[0].Groups[1].Value
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $artifactPath).Hash.ToLowerInvariant()
$artifactName = Split-Path -Leaf $artifactPath
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText((Join-Path $outputPath "$artifactName.sha256"), "$hash  $artifactName`n", $utf8NoBom)

$dependencies = @(
    Get-Content -LiteralPath (Join-Path $repoRoot 'src\lwa\requirements-windows.txt') |
        Where-Object { $_ -and $_ -notmatch '^\s*#' }
)
$manifest = [ordered]@{
    format = 'lwa-release-manifest-v1'
    version = $version
    repository = 'https://github.com/feedmee/LocalWritingAssistant'
    artifact = $artifactName
    sha256 = $hash
    dependencies = $dependencies
    installer_signed = $false
}
$json = $manifest | ConvertTo-Json -Depth 5
[IO.File]::WriteAllText((Join-Path $outputPath "LWA-$version-release-manifest.json"), $json + "`n", $utf8NoBom)
Write-Output "RELEASE_MANIFEST=$outputPath\LWA-$version-release-manifest.json"
