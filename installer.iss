[Setup]
AppName=DatlyLoyer
AppVersion=1.0.0
AppPublisher=DatlyLoyer
DefaultDirName={localappdata}\DatlyLoyer
DefaultGroupName=DatlyLoyer
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=dist_installer
OutputBaseFilename=DatlyLoyer_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "dist\DatlyLoyer.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\DatlyLoyer"; Filename: "{app}\DatlyLoyer.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\DatlyLoyer"; Filename: "{app}\DatlyLoyer.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\DatlyLoyer.exe"; Description: "Lancer DatlyLoyer"; Flags: nowait postinstall skipifsilent
