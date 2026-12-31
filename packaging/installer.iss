; Installer for Rally Splitter. Built by build.ps1.
#ifndef Version
  #error Build with build.ps1, which passes the version of version.py
#endif
#define Id "6C0B3E0B-5B0D-4B52-9E4E-2F6B7C1D8A29"
; Setup fetches FFmpeg and mpv from their publishers, so this installer does not contain or distribute them.
#define FFmpeg "ffmpeg-7.1-essentials_build"
#define FFmpegHash "4d903da24c1c07ee72e08a38689327ab0593da9d8802beae2fc50868c0c04cfe"
#define FFmpegExeHash "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3"
#define Mpv "mpv-dev-x86_64-20261108-git-55d3feb45c"
#define MpvHash "7c147cb7ceaba717414e782ef4398de728f679db6e86daaa8aeb175670cb7994"
#define MpvDllHash "cd99c0f06abd0090a4d216f24755aefa2d7cc594b623959dce961dc52333cd46"

[Setup]
AppId={{{#Id}}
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
; The old version is removed first, so a cancelled installation would leave none.
AllowCancelDuringInstall=no

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut (videos can be dropped onto it)"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\RallySplitter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "https://github.com/GyanD/codexffmpeg/releases/download/7.1/{#FFmpeg}.7z"; DestName: "{#FFmpeg}.7z"; DestDir: "{app}\ffmpeg"; Hash: "{#FFmpegHash}"; ExternalSize: 87800000; Excludes: "ffplay.exe,ffprobe.exe,\{#FFmpeg}\doc,\{#FFmpeg}\presets"; Flags: external download extractarchive recursesubdirs ignoreversion; Check: FFmpegNeeded
Source: "https://downloads.sourceforge.net/project/mpv-player-windows/libmpv/{#Mpv}.7z"; DestName: "{#Mpv}.7z"; DestDir: "{app}\mpv"; Hash: "{#MpvHash}"; ExternalSize: 121700000; Excludes: "*.a,\include"; Flags: external download extractarchive recursesubdirs ignoreversion; Check: MpvNeeded
Source: "THIRD_PARTY.txt"; DestDir: "{app}"
Source: "licenses\*"; DestDir: "{app}\licenses"
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{autoprograms}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"
Name: "{autodesktop}\Rally Splitter"; Filename: "{app}\RallySplitter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RallySplitter.exe"; Description: "Start Rally Splitter"; Flags: nowait postinstall skipifsilent
Filename: "{app}\RallySplitter.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[UninstallDelete]
Type: filesandordirs; Name: "{app}\ffmpeg"
Type: filesandordirs; Name: "{app}\mpv"

[Code]
// The app starts setup with /RELAUNCH=1 when it updates itself.
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

// Virus scanners can hold new files for a moment.
function Move(Source, Target: String): Boolean;
var
  Tries: Integer;
begin
  Result := not DirExists(Source);
  for Tries := 1 to 20 do
    if not Result then
    begin
      Result := RenameFile(Source, Target);
      if not Result then
        Sleep(250);
    end;
end;

// True if the program file can be written, so the app is not running.
function Closed(Exe: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := True;
  if FileExists(Exe) then
    try
      Stream := TFileStream.Create(Exe, fmOpenReadWrite);
      Stream.Free;
    except
      Result := False;
    end;
end;

// Uninstalls an older version, but keeps its FFmpeg and mpv so that they are not downloaded again.
procedure RemoveOld(Root: Integer);
var
  Command, Uninstaller, Old, App: String;
  Code, Tries: Integer;
begin
  if not RegQueryStringValue(Root, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#Id}' + '}_is1',
    'UninstallString', Command) then
    exit;
  Uninstaller := RemoveQuotes(Command);
  if not FileExists(Uninstaller) then
    exit;
  Old := ExtractFileDir(Uninstaller);
  App := ExpandConstant('{app}');
  if not Closed(Old + '\RallySplitter.exe') then
  begin
    Log('The old version is running and is overwritten instead.');
    exit;
  end;
  if Move(Old + '\ffmpeg', Old + ' ffmpeg') and Move(Old + '\mpv', Old + ' mpv') then
  begin
    Log('Removing the old version: ' + Uninstaller);
    if Exec(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code) then
      for Tries := 1 to 60 do
        if FileExists(Uninstaller) then
          Sleep(250);
  end
  else
    Log('The old version is in use and is overwritten instead.');
  ForceDirectories(App);
  if not Move(Old + ' ffmpeg', App + '\ffmpeg') or not Move(Old + ' mpv', App + '\mpv') then
    Log('FFmpeg or mpv could not be moved back.');
end;

// Runs after all downloads succeeded, so a failed download leaves the old version in place. An error while
// files are copied afterwards (disk full) does not: setup must then be started again.
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssInstall then
    exit;
  RemoveOld(HKEY_CURRENT_USER);
  if IsAdminInstallMode then
    RemoveOld(HKEY_LOCAL_MACHINE_64);
end;

function FFmpegNeeded: Boolean;
var
  Exe: String;
begin
  Exe := ExpandConstant('{app}\ffmpeg\{#FFmpeg}\bin\ffmpeg.exe');
  Result := True;
  if FileExists(Exe) then
    Result := CompareText(GetSHA256OfFile(Exe), '{#FFmpegExeHash}') <> 0;
end;

function MpvNeeded: Boolean;
var
  Dll: String;
begin
  Dll := ExpandConstant('{app}\mpv\libmpv-2.dll');
  Result := True;
  if FileExists(Dll) then
    Result := CompareText(GetSHA256OfFile(Dll), '{#MpvDllHash}') <> 0;
end;
