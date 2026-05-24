; Inno Setup Script for LocalTorrent
; =============================================================================
; Run ISCC packaging/localtorrent.iss to compile the installer.
; =============================================================================

#define MyAppName "LocalTorrent"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "LocalTorrent"
#define MyAppURL "https://github.com/Dom-torrento/localtorrent"
#define MyAppExeName "LocalTorrent.exe"

[Setup]
; Unique ID for this application
AppId={{9F7BCE90-14CA-4752-B4D3-782F72CA24A3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=LocalTorrent-Windows-Setup
SetupIconFile=localtorrent.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\LocalTorrent-Windows.exe"; DestDir: "{app}"; DestName: "LocalTorrent.exe"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\LocalTorrent.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\LocalTorrent.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LocalTorrent.exe"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Registry]
; Register .ltorrent file association
Root: HKA; Subkey: "Software\Classes\.ltorrent"; ValueType: string; ValueName: ""; ValueData: "LocalTorrentFile"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.ltorrent\OpenWithProgids"; ValueType: string; ValueName: "LocalTorrentFile"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\LocalTorrentFile"; ValueType: string; ValueName: ""; ValueData: "LocalTorrent Torrent File"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\LocalTorrentFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\LocalTorrent.exe,0"
Root: HKA; Subkey: "Software\Classes\LocalTorrentFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\LocalTorrent.exe"" ""%1"""

; Register .torrent file association (open-with)
Root: HKA; Subkey: "Software\Classes\.torrent\OpenWithProgids"; ValueType: string; ValueName: "LocalTorrentFile"; ValueData: ""; Flags: uninsdeletevalue
