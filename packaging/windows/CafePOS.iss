#define AppVersion "1.1.3"
#ifndef TargetMinWindows
  #define TargetMinWindows "10.0"
#endif
#ifndef SetupName
  #define SetupName "CafePOS-1.1.3-Setup"
#endif

[Setup]
AppId={{6B26F8AD-B5FB-4652-BB80-C2F7F37F9E65}
AppName=CafePOS
AppVersion={#AppVersion}
AppPublisher=CafePOS
DefaultDirName={localappdata}\Programs\CafePOS
DefaultGroupName=CafePOS
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion={#TargetMinWindows}
SetupIconFile=..\..\CafePOS.ico
UninstallDisplayIcon={app}\CafePOS.exe
OutputDir=..\..\dist\installer
OutputBaseFilename={#SetupName}
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "..\..\dist\CafePOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\CafePOSRestore.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\VERSION.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; DestName: "Windows-guide.md"; Flags: ignoreversion

[Icons]
Name: "{group}\CafePOS"; Filename: "{app}\CafePOS.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\CafePOS"; Filename: "{app}\CafePOS.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CafePOS.exe"; Description: "Launch CafePOS"; Flags: nowait postinstall skipifsilent
