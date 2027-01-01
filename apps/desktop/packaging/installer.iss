; The setup program for Windows, compiled by Inno Setup 6. build.py --package calls it with:
;   /DVersion=1.0.0   the version of the app
;   /DNumbers=1.0.0   its three numbers alone, for the properties of the file
;   /DProgram=...     the folder PyInstaller made
;
; It installs for the person who runs it alone, so Windows asks for no administrator. It writes to
; its own folder, one entry of the Start menu, a shortcut on the desktop if that was ticked, and its
; line in the list of installed apps. The uninstaller takes all of that away.
;
; The conversations, the settings and the keys a person saved are not among those files: they are in
; %LOCALAPPDATA%\PolAnon and in Windows Credential Manager. The uninstaller asks whether to delete
; them. Without anybody to ask, as in a silent run, it keeps them.

[Setup]
AppId={{E1B6C7F4-3D0A-4C52-9B7E-5A2F80D6A914}
AppName=PolAnon
AppVersion={#Version}
AppVerName=PolAnon {#Version}
AppPublisher=BoroMat
AppPublisherURL=https://github.com/boromat/polanon
AppSupportURL=https://github.com/boromat/polanon/issues
VersionInfoVersion={#Numbers}
PrivilegesRequired=lowest
DefaultDirName={autopf}\PolAnon
DisableProgramGroupPage=yes
DisableDirPage=auto
; 64-bit Windows on Intel and AMD, and on ARM where it runs such programs.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\PolAnon.exe
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
polish.StillRunning=PolAnon jest uruchomiony. Zamknij jego okno i spróbuj ponownie.
english.StillRunning=PolAnon is running. Close its window and try again.
polish.DeleteData=Czy usunąć też zapisane czaty, ustawienia i klucze API?%n%nTak: znikną z tego komputera i nie da się ich odzyskać.%nNie: zostaną w folderze %1 i w Menedżerze poświadczeń, na wypadek gdyby PolAnon został zainstalowany ponownie.
english.DeleteData=Delete the saved chats, the settings and the API keys too?%n%nYes: they will be gone from this computer for good.%nNo: they stay in the folder %1 and in Credential Manager, in case PolAnon is installed again.
polish.NotDeleted=Nie udało się usunąć wszystkich danych. Zostały w folderze %1.
english.NotDeleted=Not all of the data could be deleted. It is still in the folder %1.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; The files of the version before: some of them may have no successor in this one.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Program}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\PolAnon"; Filename: "{app}\PolAnon.exe"
Name: "{autodesktop}\PolAnon"; Filename: "{app}\PolAnon.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PolAnon.exe"; Description: "{cm:LaunchProgram,PolAnon}"; Flags: nowait postinstall skipifsilent

[Code]
{ Windows lets nobody write to the file of a program that is running. }
function Running: Boolean;
var
  Name: String;
  Stream: TFileStream;
begin
  Result := False;
  Name := ExpandConstant('{app}\PolAnon.exe');
  if FileExists(Name) then
    try
      Stream := TFileStream.Create(Name, fmOpenReadWrite);
      Stream.Free;
    except
      Result := True;
    end;
end;

{ Without this the uninstaller would leave half of a running program behind. }
function InitializeUninstall: Boolean;
begin
  while Running do
    if SuppressibleMsgBox(CustomMessage('StillRunning'), mbError, MB_RETRYCANCEL, IDCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
  Result := True;
end;

{ The program deletes its data itself, for it alone knows the names of its keys. So it is asked before
  its files go. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
  Code: Integer;
begin
  Data := ExpandConstant('{localappdata}\PolAnon');
  if (CurUninstallStep <> usUninstall) or not DirExists(Data) then
    Exit;
  if SuppressibleMsgBox(FmtMessage(CustomMessage('DeleteData'), [Data]), mbConfirmation,
      MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then
    Exit;
  if not Exec(ExpandConstant('{app}\PolAnon.exe'), '--delete-data', '', SW_HIDE, ewWaitUntilTerminated, Code)
      or (Code <> 0) then
    SuppressibleMsgBox(FmtMessage(CustomMessage('NotDeleted'), [Data]), mbError, MB_OK, IDOK);
end;
