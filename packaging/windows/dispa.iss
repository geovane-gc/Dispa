; Builds Dispa-Setup-<version>.exe from the PyInstaller folder dist\Dispa.
; Compile with: ISCC.exe /DAppVersion=1.2.3 packaging\windows\dispa.iss

#ifndef AppVersion
  #error Pass the version with /DAppVersion=x.y.z
#endif

[Setup]
; Never change AppId: Windows uses it to find the previous install when upgrading or uninstalling.
AppId={{3E5D846E-4EB4-4793-8AA0-54AF77D6EF7A}
AppName=Dispa
AppVersion={#AppVersion}
AppPublisher=geovane-gc
AppPublisherURL=https://github.com/geovane-gc/Dispa
DefaultDirName={autopf}\Dispa
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\Dispa.exe
OutputDir=..\..\release
OutputBaseFilename=Dispa-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\Dispa\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Dispa"; Filename: "{app}\Dispa.exe"
Name: "{autodesktop}\Dispa"; Filename: "{app}\Dispa.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Dispa.exe"; Description: "{cm:LaunchProgram,Dispa}"; Flags: nowait postinstall skipifsilent
