; FLUXUS installer (Inno Setup 6). Built by `python packaging\build.py --installer`,
; which passes AppVersion and SourceDir. Per-user install: no admin rights needed, and
; FLUXUS can write commands.json next to its exe.
;
; Updating = running a newer installer: same AppId, so it replaces the previous
; version in place. User files (.env, commands.json next to the exe; preferences in
; %LOCALAPPDATA%\FLUXUS) are never installed by setup, so they are kept.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\FLUXUS"
#endif

[Setup]
AppId={{7C1B8E2A-4F3D-4A6B-9E21-F1A8C0D5B3E7}
AppName=FLUXUS
AppVersion={#AppVersion}
AppVerName=FLUXUS {#AppVersion}
AppPublisher=David Martinez Martin
AppPublisherURL=https://github.com/davidmartimar/fluxus
AppSupportURL=https://github.com/davidmartimar/fluxus/issues
AppUpdatesURL=https://github.com/davidmartimar/fluxus/releases
DefaultDirName={localappdata}\Programs\FLUXUS
DefaultGroupName=FLUXUS
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=FLUXUS-Setup-{#AppVersion}
SetupIconFile=..\src\ui\fluxus_icon.ico
UninstallDisplayIcon={app}\FLUXUS.exe
UninstallDisplayName=FLUXUS
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; FLUXUS holds this mutex while running (src/runtime.py): setup asks to close it.
AppMutex=Local\FLUXUS.single-instance
CloseApplications=yes
VersionInfoVersion={#AppVersion}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Iniciar FLUXUS con Windows"; GroupDescription: "Opciones:"; Flags: unchecked

[Files]
; The PyInstaller one-folder build (FLUXUS.exe + _internal + *.example files).
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove the previous version's bundled libraries before copying the new ones, so
; files dropped between versions don't linger. User files live elsewhere.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\FLUXUS"; Filename: "{app}\FLUXUS.exe"
Name: "{group}\Desinstalar FLUXUS"; Filename: "{uninstallexe}"
Name: "{autodesktop}\FLUXUS"; Filename: "{app}\FLUXUS.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "FLUXUS"; ValueData: """{app}\FLUXUS.exe"""; Flags: uninsdeletevalue; Tasks: autostart
; FLUXUS's own ☰ → "Iniciar con Windows" writes the same value; remove it on
; uninstall even if it wasn't set by setup (ValueType none = create nothing).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "FLUXUS"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\FLUXUS.exe"; Description: "{cm:LaunchProgram,FLUXUS}"; Flags: nowait postinstall skipifsilent
