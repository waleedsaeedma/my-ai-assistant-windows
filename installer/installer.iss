; My AI Assistant: Windows installer (Inno Setup 6). Built by scripts\build_installer.py, which passes
;   /DAppVersion=1.0.0  /DStage=<build\stage>  /DOutDir=<dist>
;
; - Installs for the current user only (no admin rights): %LOCALAPPDATA%\Programs\My AI Assistant
; - The app makes its own Start-menu shortcut, desktop shortcut and right-click menu on its first start
;   (so Windows notifications work with its icon), and removes them when uninstalled.
; - Your data (%LOCALAPPDATA%\MyAgent) survives updates. Uninstalling asks whether to delete it too.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Stage
  #error Run scripts\build_installer.py (it passes /DStage=...)
#endif
#ifndef OutDir
  #define OutDir "..\dist"
#endif

[Setup]
AppId={{3AE6CD4C-DB77-4C9C-9817-D9AB43EC337A}
AppName=My AI Assistant
AppVersion={#AppVersion}
AppVerName=My AI Assistant {#AppVersion}
AppPublisher=waleedsaeedma
AppPublisherURL=https://github.com/waleedsaeedma
DefaultDirName={localappdata}\Programs\My AI Assistant
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; The running assistant holds this lock: Setup asks to close it first.
AppMutex=MyAIAssistant.SingleInstance
CloseApplications=no
OutputDir={#OutDir}
OutputBaseFilename=MyAIAssistant-Setup-{#AppVersion}
SetupIconFile={#Stage}\app\ui\icon.ico
UninstallDisplayIcon={app}\app\ui\icon.ico
UninstallDisplayName=My AI Assistant
LicenseFile={#Stage}\app\LICENSE
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=2
WizardStyle=modern

[Messages]
SetupAppRunningError=My AI Assistant is running.%n%nClose it first: right-click its icon in the tray (next to the clock) and choose Quit. Then click OK.

[InstallDelete]
; An update replaces the whole program (never your data, which is elsewhere).
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; \
  Description: "Start My AI Assistant now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; Closes the running assistant, then removes start-with-Windows, the shortcuts and the right-click menu
; (and, if you said yes, your data and the saved Gemini key).
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"" --uninstall{code:RemoveDataArg}"; \
  Flags: runhidden waituntilterminated; RunOnceId: "RemoveFromWindows"

[UninstallDelete]
; Files Python made while running (caches).
Type: filesandordirs; Name: "{app}"

[Code]
var
  RemoveData: Boolean;

function InitializeUninstall(): Boolean;
begin
  RemoveData := False;
  if not UninstallSilent() then
    RemoveData := MsgBox('Also delete your chats, tasks, settings, activity history and the saved Gemini key?' + #13#10#13#10 +
                         'Click No to keep them (for example if you will install the assistant again).',
                         mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
  Result := True;
end;

function RemoveDataArg(Param: String): String;
begin
  if RemoveData then
    Result := ' --remove-data'
  else
    Result := '';
end;
