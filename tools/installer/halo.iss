; HALO-Setup-<version>.exe, made by build.ps1 from the program folder of tools/package.ps1.
; The help file of Inno Setup 6.7.1 (ISetup.chm) explains every directive and function used here.

#if Ver < EncodeVer(6, 7, 1)
  #error Install Inno Setup 6.7.1 or newer
#endif
#ifndef Version
  #error Pass the version, for example /DVersion=0.3.0
#endif
#ifndef Program
  #error Pass the full path of the program folder, for example /DProgram=C:\halo\release\HALO
#endif
#if FileExists(Program + "\_internal\halo-frameview.exe")
  #error This folder contains the FrameView helper. Package it again without -FrameView.
#endif
#ifndef Root
  #define Root "..\.."
#endif
#define Title "H.A.L.O."
; Install.cmd of earlier versions used the same name, so its shortcuts are taken over.
#define Link "H.A.L.O. by MT Studio"
#define Home "https://github.com/MT-Studio-dev/H.A.L.O."
; A file version has only numbers: 0.3.0-dev.6 becomes 0.3.0.
#define Numbers Pos("-", Version) ? Copy(Version, 1, Pos("-", Version) - 1) : Version

[Setup]
; Never change this ID. Updates and Windows find the installed copy by it.
AppId={{42856B80-FBD3-494E-B601-C56D7346737C}
AppName={#Title}
AppVersion={#Version}
AppVerName={#Title} {#Version}
AppPublisher=MT Studio
AppPublisherURL={#Home}
AppSupportURL={#Home}/issues
AppUpdatesURL={#Home}/releases
AppCopyright=Copyright (C) 2026 MT Studio
UninstallDisplayName={#Title}
UninstallDisplayIcon={app}\HALO.exe
VersionInfoVersion={#Numbers}
OutputBaseFilename=HALO-Setup-{#Version}

; For one Windows account, without administrator rights. Firewall rules name this folder, so keep it.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\MT Studio\HALO
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763

; One page with choices, then the end page. The MIT license asks for a copy, not for a click.
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
WizardStyle=modern dynamic
SetupIconFile={#Root}\public\halo.ico
WizardImageFile=side-*.png
WizardImageFileDynamicDark=side-*.png
WizardSmallImageFile=corner-*.png
WizardSmallImageFileDynamicDark=corner-*.png

; HaloClosed below ends the program. Windows cannot: closing the window only hides it.
CloseApplications=no
; This protection guards setups with administrator rights. H.A.L.O. would inherit it when Setup
; opens it, and then find no app or folder that was moved to another drive with a junction.
RedirectionGuard=no
; Cancelling halfway would leave neither the old nor the new version.
AllowCancelDuringInstall=no
SetupMutex=MTStudio-HALO-Setup
; The shortcuts themselves remember the choices, see Wanted below.
UsePreviousTasks=no

Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

[Messages]
; Setup shows this for an older Windows and for a 32-bit one.
WindowsVersionNotSupported={#Title} needs a 64-bit Windows 11, or Windows 10 version 1809 or newer.
WizardSelectTasks=Install {#Title}
SelectTasksDesc=Your phone becomes a display and remote control for this PC.
SelectTasksLabel2=Setup installs version {#Version} for your Windows account, without administrator rights. Your phone can only connect while {#Title} runs on this PC.
FinishedHeadingLabel={#Title} is installed
FinishedLabel=Open it to connect your phone. You find it in the Start menu and, while it runs, next to the clock.
ConfirmUninstall=Remove %1 from this PC?%n%nYou are asked afterwards whether your settings and paired phones should go too.
StatusUninstalling=Removing %1
UninstalledAll=%1 was removed from this PC.%n%nIf you installed its certificate on a phone or added a firewall rule, you can remove those now.

[Tasks]
; Two entries with the same name: Setup shows the one whose check is true, so the box starts right.
Name: startup; Description: "Start {#Title} when I &sign in to Windows"; Check: Wanted('{autostartup}', True)
Name: startup; Description: "Start {#Title} when I &sign in to Windows"; Check: not Wanted('{autostartup}', True); Flags: unchecked
Name: desktopicon; Description: "Add an icon to the &desktop"; Check: Wanted('{autodesktop}', False)
Name: desktopicon; Description: "Add an icon to the &desktop"; Check: not Wanted('{autodesktop}', False); Flags: unchecked

[InstallDelete]
; Python would still load files that only the old version had.
Type: filesandordirs; Name: "{app}\_internal"
; An interrupted Install.cmd can leave this copy behind.
Type: files; Name: "{app}\HALO.exe.new"
; Clearing a box on an update also removes the shortcut.
Type: files; Name: "{autostartup}\{#Link}.lnk"; Tasks: not startup
Type: files; Name: "{autodesktop}\{#Link}.lnk"; Tasks: not desktopicon

[Files]
Source: "{#Program}\HALO.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Program}\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Program}\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Program}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\{#Link}"; Filename: "{app}\HALO.exe"
Name: "{autostartup}\{#Link}"; Filename: "{app}\HALO.exe"; Parameters: "--tray"; Tasks: startup
Name: "{autodesktop}\{#Link}"; Filename: "{app}\HALO.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HALO.exe"; Description: "Open {#Title} now"; Flags: postinstall nowait skipifsilent
; A silent update brings back what it closed, so the phone reconnects.
Filename: "{app}\HALO.exe"; Parameters: "--tray"; Flags: nowait skipifnotsilent; Check: RanBefore

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; Uninstall only removes folders that Setup made. Install.cmd can have made these.
Type: dirifempty; Name: "{app}"
Type: dirifempty; Name: "{localappdata}\Programs\MT Studio"

[Code]
const
  { Everything that H.A.L.O. writes to its data folder, apart from the folders tls, Inbox and Outbox. }
  OwnFiles = 'config.json,config.settings.tmp,connection.json,connection.tmp,halo.db*,agent.log*,phone-name.txt,HALO-Root.cer';

var
  DidRun: Boolean;

function GetCurrentProcessId: DWORD;
external 'GetCurrentProcessId@kernel32.dll stdcall';
function ProcessIdToSessionId(Process: DWORD; var Session: DWORD): BOOL;
external 'ProcessIdToSessionId@kernel32.dll stdcall';

{ An existing shortcut is the user's earlier choice, also one made with Install.cmd. One that was
  deleted by hand stays away. AtFirst only counts when H.A.L.O. is not installed yet. }
function Wanted(const Folder: String; const AtFirst: Boolean): Boolean;
begin
  Result := FileExists(ExpandConstant(Folder) + '\{#Link}.lnk') or
    (AtFirst and not FileExists(WizardDirValue + '\HALO.exe'));
end;

function RanBefore: Boolean;
begin
  Result := DidRun;
end;

{ The running copies, one path per line. Other Windows accounts do not count. }
function OpenCopies: String;
var
  Locator, Found, Path: Variant;
  Session: DWORD;
  Exe: String;
  I: Integer;
begin
  Result := '';
  try
    ProcessIdToSessionId(GetCurrentProcessId, Session);
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Found := Locator.ConnectServer('.', 'root\CIMV2').ExecQuery(
      'SELECT ExecutablePath FROM Win32_Process WHERE Name = ''HALO.exe'' AND SessionId = ' + IntToStr(Session));
    for I := 0 to Found.Count - 1 do begin
      Path := Found.ItemIndex(I).ExecutablePath;
      { Windows hides the path of a copy that runs as administrator. }
      if VarIsNull(Path) then
        Exe := 'HALO.exe (as administrator)'
      else
        Exe := Path;
      if Pos(Exe, Result) = 0 then
        Result := Result + #13#10 + Exe;
    end;
  except
    Log('Could not list the running programs: ' + GetExceptionMessage);
  end;
  { Works without that list: nobody can open a running program for writing. }
  Exe := ExpandConstant('{app}\HALO.exe');
  if (Result = '') and FileExists(Exe) and not SaveStringToFile(Exe, '', True) then
    Result := #13#10 + Exe;
end;

{ Tells H.A.L.O. to end. This can take a few more seconds. }
function StillOpen: String;
var
  Exe: String;
  Code, I: Integer;
begin
  Exe := ExpandConstant('{app}\HALO.exe');
  Code := 0;
  for I := 1 to 10 do begin
    Result := OpenCopies;
    if Result = '' then
      Exit;
    { Code 0 means that every copy which heard it has ended. One that is just starting hears nothing
      yet, so ask again. Versions before 0.3.0 do not know this option. They end with code 2 and
      change nothing. }
    if (Code = 0) and FileExists(Exe) and
       Exec(Exe, '--quit', '', SW_SHOWNORMAL, ewWaitUntilTerminated, Code) then
      LogFmt('HALO.exe --quit ended with code %d.', [Code]);
    Sleep(500);
  end;
end;

{ Ends H.A.L.O. before its files change. False if a copy still runs and the user gave up. }
function HaloClosed: Boolean;
var
  Copies: String;
begin
  Copies := OpenCopies;
  DidRun := DidRun or (Copies <> '');
  if Copies <> '' then
    Copies := StillOpen;
  while (Copies <> '') and (SuppressibleTaskDialogMsgBox('{#Title} is still running',
    'Click ^ next to the clock, right-click the {#Title} icon and choose Stop & quit. Then try again.' + #13#10 + Copies,
    mbError, MB_RETRYCANCEL, ['&Try again'], 0, IDCANCEL) = IDRETRY) do
    Copies := StillOpen;
  Result := Copies = '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if HaloClosed then
    Result := ''
  else
    Result := '{#Title} is still running, so nothing was changed. Choose Stop & quit there, then go back and install again.';
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;

{ Settings, certificates and paired phones only go when the user says so. Files that phones sent
  to this PC, and files that wait for a phone, always stay. }
procedure OfferToDeleteData;
var
  Data, Answer: String;
  Files: TArrayOfString;
  I: Integer;
begin
  Data := ExpandConstant('{localappdata}\MT Studio\HALO');
  Answer := ExpandConstant('{param:deletedata|ask}');
  if not DirExists(Data) or (UninstallSilent and (Answer <> 'yes')) then
    Exit;
  if Answer <> 'yes' then
    if SuppressibleMsgBox('Delete your settings and paired phones too?' + #13#10#13#10 +
      'If you install {#Title} again, every phone then needs a new setup. Files in your Inbox and Outbox stay in any case.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then
      Exit;
  Files := StringSplit(OwnFiles, [','], stAll);
  for I := 0 to GetArrayLength(Files) - 1 do
    DelTree(Data + '\' + Files[I], False, True, False);
  DelTree(Data + '\tls', True, True, True);
  { These only work on empty folders. }
  RemoveDir(Data + '\Inbox');
  RemoveDir(Data + '\Outbox');
  if RemoveDir(Data) then
    RemoveDir(ExtractFileDir(Data));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usUninstall) and not HaloClosed then
    Abort;
  if CurUninstallStep = usPostUninstall then
    OfferToDeleteData;
end;
