; Installer for Rally Splitter. Built by build.ps1.
#define Version "1.1.1"
; Setup fetches FFmpeg from its publisher, so this installer does not contain or distribute it.
#define FFmpeg "ffmpeg-7.1-essentials_build"
#define FFmpegHash "4d903da24c1c07ee72e08a38689327ab0593da9d8802beae2fc50868c0c04cfe"
#define FFmpegExeHash "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3"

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
ArchiveExtraction=full
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut (videos can be dropped onto it)"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\RallySplitter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "https://github.com/GyanD/codexffmpeg/releases/download/7.1/{#FFmpeg}.7z"; DestName: "{#FFmpeg}.7z"; DestDir: "{app}\ffmpeg"; Hash: "{#FFmpegHash}"; ExternalSize: 87800000; Excludes: "ffplay.exe,ffprobe.exe,\{#FFmpeg}\doc,\{#FFmpeg}\presets"; Flags: external download extractarchive recursesubdirs ignoreversion; Check: FFmpegNeeded
Source: "THIRD_PARTY.txt"; DestDir: "{app}"
Source: "licenses\*"; DestDir: "{app}\licenses"
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{autoprograms}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"
Name: "{autodesktop}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RallySplitter.exe"; Description: "Start Rally Splitter"; Flags: nowait postinstall skipifsilent

[Code]
function FFmpegNeeded: Boolean;
var
  Exe: String;
begin
  Exe := ExpandConstant('{app}\ffmpeg\{#FFmpeg}\bin\ffmpeg.exe');
  Result := True;
  if FileExists(Exe) then
    Result := CompareText(GetSHA256OfFile(Exe), '{#FFmpegExeHash}') <> 0;
end;
