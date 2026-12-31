; Installer for Rally Splitter. Built by build.ps1.
#define Version "1.1.0"

[Setup]
AppId={{6C0B3E0B-5B0D-4B52-9E4E-2F6B7C1D8A29}
AppName=Rally Splitter
AppVersion={#Version}
AppVerName=Rally Splitter {#Version}
DefaultDirName={autopf}\Rally Splitter
DefaultGroupName=Rally Splitter
DisableProgramGroupPage=yes
; Installs for the current user without administrator rights. The user may choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..
OutputBaseFilename=RallySplitter-Setup
SetupIconFile=RallySplitter.ico
UninstallDisplayIcon={app}\RallySplitter.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut (videos can be dropped onto it)"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\RallySplitter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "THIRD_PARTY.txt"; DestDir: "{app}"
Source: "licenses\*"; DestDir: "{app}\licenses"
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{autoprograms}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"
Name: "{autodesktop}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RallySplitter.exe"; Description: "Start Rally Splitter"; Flags: nowait postinstall skipifsilent
