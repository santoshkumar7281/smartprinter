; ==============================================================================
; SmartPrinter Windows 10 / Windows 11 Installer (Inno Setup 6 Script)
; Targets Windows 10 (build 10.0) and Windows 11 64-bit ONLY.
; Windows 7/8 are intentionally excluded without dedicated certification.
; ==============================================================================

#define MyAppName "SmartPrinter Desktop"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "SmartPrinter Technologies"
#define MyAppURL "https://smartprinter.in"
#define MyAppExeName "SmartPrinter.exe"

[Setup]
AppId={{8D6E4A29-9C41-4F6D-B1A8-773F2D49E1C2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/contact
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\SmartPrinter
DefaultGroupName=SmartPrinter
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist\installer
OutputBaseFilename=SmartPrinter-Setup-{#MyAppVersion}-Win64
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=yes
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start SmartPrinter automatically when Windows signs in"; GroupDescription: "Startup options:"; Flags: unchecked

[Files]
Source: "..\desktop\dist\SmartPrinter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startupicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
var
  ServerPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  ServerPage := CreateInputQueryPage(wpSelectTasks,
    'SmartPrinter Server Configuration',
    'Configure the SmartPrinter backend URL for your shop counter.',
    'Leave default for a local development server, or enter your production HTTPS API URL.');
  ServerPage.Add('API Server URL:', False);
  ServerPage.Values[0] := 'http://127.0.0.1:8000';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DataDir, ConfigPath, JsonContent: String;
begin
  if CurStep = ssPostInstall then
  begin
    DataDir := ExpandConstant('{localappdata}\SmartPrinter');
    ForceDirectories(DataDir);
    ConfigPath := DataDir + '\config.json';
    if not FileExists(ConfigPath) then
    begin
      JsonContent := '{"api_base_url": "' + ServerPage.Values[0] + '", "theme": "light", "sound_enabled": true, "local_bridge_enabled": true}';
      SaveStringToFile(ConfigPath, JsonContent, False);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\SmartPrinter');
    if DirExists(DataDir) then
    begin
      if MsgBox('Do you want to permanently remove your local SmartPrinter settings, logs, and offline queue cache?' #13#10 +
                'Click No to preserve your shop configuration for future reinstalls.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
