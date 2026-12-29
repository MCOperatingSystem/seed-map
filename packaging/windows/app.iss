; Inno Setup: the Windows installer of Seed Map (built by build.ps1 in CI).
; Installs for the person who runs it, so Windows doesn't ask for an administrator.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#ifdef Arm64
  #define Arch "arm64"
  #define Suffix "-windows-arm64-setup"
#else
  #define Arch "x64compatible"
  #define Suffix "-windows-setup"
#endif

[Setup]
AppId={{20686E68-C2EE-58EE-AACD-AF76340EBB5E}
AppName=Seed Map
AppVersion={#AppVersion}
AppPublisher=MC OS
AppPublisherURL=https://github.com/MCOperatingSystem/seed-map
DefaultDirName={autopf}\Seed Map
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=..\..\out
OutputBaseFilename=mcos-seed-map-{#AppVersion}{#Suffix}
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed={#Arch}
ArchitecturesInstallIn64BitMode={#Arch}
PrivilegesRequired=lowest
WizardStyle=modern
UninstallDisplayName=Seed Map
CloseApplications=force
RestartApplications=no
#ifdef Sign
SignTool=mcos
#endif

[Tasks]
Name: "desktopicon"; Description: "Put Seed Map on the desktop"; Flags: unchecked

[InstallDelete]
; an update must not leave the older version's files behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\Seed Map\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Seed Map"; Filename: "{app}\Seed Map.exe"
Name: "{autodesktop}\Seed Map"; Filename: "{app}\Seed Map.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Seed Map.exe"; Description: "Open Seed Map"; Flags: nowait postinstall skipifsilent
