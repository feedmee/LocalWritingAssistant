param(
    [string]$VersionFile = '',
    [Parameter(Mandatory = $true)]
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($VersionFile)) {
    $VersionFile = Join-Path $appRoot 'app_version.py'
}
$reader = Join-Path $PSScriptRoot 'read-version.ps1'
$version = ([string](& $reader -VersionFile $VersionFile)).Trim()
if ([string]::IsNullOrWhiteSpace($version)) {
    throw 'Could not resolve the LWA release version.'
}

$core = ($version -split '-', 2)[0]
$parts = @($core -split '\.' | ForEach-Object { [int]$_ })
if ($parts.Count -ne 3) {
    throw "APP_VERSION does not contain three numeric components: $version"
}
$numericVersion = "$($parts[0]), $($parts[1]), $($parts[2]), 0"
$metadata = @"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($numericVersion),
    prodvers=($numericVersion),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        u'040904B0',
        [StringStruct(u'CompanyName', u'LWA contributors'),
         StringStruct(u'FileDescription', u'Local Writing Assistant'),
         StringStruct(u'FileVersion', u'$version'),
         StringStruct(u'InternalName', u'LWA'),
         StringStruct(u'OriginalFilename', u'LWA.exe'),
         StringStruct(u'ProductName', u'LWA'),
         StringStruct(u'ProductVersion', u'$version')]
      )
    ]),
    VarFileInfo([VarStruct(u'Translation', [1033, 1200])])
  ]
)
"@

$resolvedOutput = [IO.Path]::GetFullPath($OutputFile)
$parent = Split-Path -Parent $resolvedOutput
if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
}
[IO.File]::WriteAllText(
    $resolvedOutput, $metadata, [Text.UTF8Encoding]::new($false)
)
Write-Output "VERSION_INFO=$resolvedOutput"
