; FocusFlow per-user Windows installer. Compile through scripts/build_windows.ps1.
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

#define AppName "FocusFlow"
#define AppPublisher "ChenYebin-new"
#define AppURL "https://github.com/ChenYebin-new/focus-flow"
#define BuildDirectory "..\\dist\\FocusFlow"

[Setup]
AppId={{B9EEB119-33F2-4E9D-8DA5-4B2C3B5CF120}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=FocusFlow-Setup-v{#AppVersion}-windows-x64
SetupIconFile=..\assets\icon\focusflow.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\FocusFlow.exe

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加快捷方式："; Flags: unchecked

[Files]
Source: "{#BuildDirectory}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\FocusFlow"; Filename: "{app}\FocusFlow.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\FocusFlow"; Filename: "{app}\FocusFlow.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\FocusFlow.exe"; Description: "启动 FocusFlow"; Flags: nowait postinstall skipifsilent
