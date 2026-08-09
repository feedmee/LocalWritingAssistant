#define AppName "LWA"
#ifndef AppVersion
  #error AppVersion must be supplied by scripts/build_windows.ps1
#endif
#define AppPublisher "Mustafa Yılmaz"
#define AppExeName "LWA.exe"

[Setup]
AppId={{A617F8DB-CB70-4C52-A475-6458B750D9B4}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\LWA
DefaultGroupName=LWA
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=LWA-Windows-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\..\..\LICENSE
UninstallDisplayIcon={app}\{#AppExeName}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "startup"; Description: "Start LWA when I sign in"; Flags: checkedonce
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\LWA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LWA"; Filename: "{app}\{#AppExeName}"; Parameters: "--gui"
Name: "{userdesktop}\LWA"; Filename: "{app}\{#AppExeName}"; Parameters: "--gui"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LWA"; ValueData: """{app}\{#AppExeName}"" --gui"; Tasks: startup; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExeName}"; Parameters: "--gui"; Description: "Start LWA"; Flags: nowait postinstall skipifsilent
