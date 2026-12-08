; Script de Inno Setup 6 para generar el instalador clásico Windows:
;   Setup_AutoFarm_Patapon3_v5.3.exe
; Requisitos: Haber compilado AutoFarm_Patapon.exe (con Instalador_Patapon.pyw o crear_exe.bat)
; y tener instalado Inno Setup 6 (https://jrsoftware.org/isdl.php).

#define MyAppName "Auto-farm Patapon 3 DXD"
#ifndef MyAppVersion
  #define MyAppVersion "5.3"
#endif
#define MyAppExeName "AutoFarm_Patapon.exe"

[Setup]
AppId={{8D4F62C1-4B8E-4A9E-9F5A-7A1E6B2C3D52}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Patapon 3 DXD Auto-Farm
DefaultDirName={localappdata}\AutoFarmPatapon3
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=Setup_AutoFarm_Patapon3_v{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=patapon_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
