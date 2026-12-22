; Curzor installer (Inno Setup 7.1.x). See docs/INSTALLER.md.
;
; Build with packaging\build.ps1, which passes the version numbers below, e.g.:
;   ISCC.exe /DAppVersion=3.0.0 /DVCMajor=14 /DVCMinor=44 /DVCBld=35211 packaging\installer.iss
; Inputs: dist\Curzor\ (PyInstaller one-folder build) and packaging\redist\vc_redist.x64.exe.

#ifndef AppVersion
  #define AppVersion "3.0.0"
#endif
#ifndef VCMajor
  #error Pass /DVCMajor, /DVCMinor and /DVCBld (the bundled vc_redist.x64.exe version); build.ps1 does this.
#endif

[Setup]
AppId={{6F1E2B6C-4C1D-4E7A-9B57-2D7C1A0C3E11}
AppName=Curzor
AppVersion={#AppVersion}
AppVerName=Curzor {#AppVersion}
AppPublisher=Curzor
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Curzor
DefaultGroupName=Curzor
DisableProgramGroupPage=yes
OutputDir=..\Output
OutputBaseFilename=CurzorSetup-{#AppVersion}
SetupIconFile=curzor.ico
UninstallDisplayIcon={app}\Curzor.exe
UninstallDisplayName=Curzor
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Inno Setup 7 builds 32-bit installers by default. x64 also makes ArchitecturesAllowed and
; ArchitecturesInstallIn64BitMode default to x64compatible (Inno Setup 7.0.0 release notes).
SetupArchitecture=x64
; Admin rights: Program Files and (if missing) the Visual C++ runtime need them.
PrivilegesRequired=admin
MinVersion=10.0
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start Curzor automatically when Windows starts"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\Curzor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "redist\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: VCRedistNeeded

[Icons]
Name: "{group}\Curzor"; Filename: "{app}\Curzor.exe"
Name: "{group}\Uninstall Curzor"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Curzor"; Filename: "{app}\Curzor.exe"; Tasks: desktopicon

[Registry]
; HKA = HKLM for an administrative install: starts Curzor for every user who signs in.
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Curzor"; \
  ValueData: """{app}\Curzor.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; \
  StatusMsg: "Installing the Microsoft Visual C++ runtime..."; Flags: waituntilterminated; Check: VCRedistNeeded
Filename: "{app}\Curzor.exe"; Description: "Start Curzor now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Curzor.exe"; Flags: runhidden; RunOnceId: "StopCurzor"

[Code]
const
  RuntimeKey = 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64';

{ Reads the installed VC++ v14 x64 runtime version from one registry view. }
function ReadRuntime(RootKey: Integer; var Major, Minor, Bld: Cardinal): Boolean;
var
  Installed: Cardinal;
begin
  Result := False;
  if not RegQueryDWordValue(RootKey, RuntimeKey, 'Installed', Installed) then Exit;
  if Installed <> 1 then Exit;
  if not RegQueryDWordValue(RootKey, RuntimeKey, 'Major', Major) then Exit;
  if not RegQueryDWordValue(RootKey, RuntimeKey, 'Minor', Minor) then Exit;
  if not RegQueryDWordValue(RootKey, RuntimeKey, 'Bld', Bld) then Exit;
  Result := True;
end;

{ True if installed (Major, Minor, Bld) >= the bundled version. }
function AtLeastBundled(Major, Minor, Bld: Cardinal): Boolean;
begin
  if Major <> {#VCMajor} then
    Result := Major > {#VCMajor}
  else if Minor <> {#VCMinor} then
    Result := Minor > {#VCMinor}
  else
    Result := Bld >= {#VCBld};
end;

var
  VCChecked, VCNeeded: Boolean;

{ Microsoft: skip the redistributable if the installed version is the same or newer.
  The x64 package's key is checked in both registry views (64-bit and WOW6432Node). }
function VCRedistNeeded: Boolean;
var
  Major, Minor, Bld: Cardinal;
begin
  if not VCChecked then
  begin
    VCNeeded := True;
    if ReadRuntime(HKLM64, Major, Minor, Bld) and AtLeastBundled(Major, Minor, Bld) then
      VCNeeded := False
    else if ReadRuntime(HKLM32, Major, Minor, Bld) and AtLeastBundled(Major, Minor, Bld) then
      VCNeeded := False;
    Log(Format('VC++ runtime needed: %d (bundled %d.%d.%d)', [Ord(VCNeeded), {#VCMajor}, {#VCMinor}, {#VCBld}]));
    VCChecked := True;
  end;
  Result := VCNeeded;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  SettingsDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    SettingsDir := ExpandConstant('{userappdata}\Curzor');
    if DirExists(SettingsDir) and not UninstallSilent then
      if MsgBox('Also delete your Curzor settings (' + SettingsDir + ')?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(SettingsDir, True, True, True);
  end;
end;
