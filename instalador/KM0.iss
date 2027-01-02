#ifndef AppVersion
  #error Debe indicarse AppVersion desde construir_instalador.ps1
#endif

[Setup]
AppId={{A39DE8B5-92E9-4C20-9A73-42A6C7840D90}
AppName=KM0 - Taller Bicicletas
AppVersion={#AppVersion}
AppPublisher=KM0
DefaultDirName={code:GetLocalAppData}\Programs\KM0
DefaultGroupName=KM0 - Taller Bicicletas
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=KM0-Instalador-{#AppVersion}
SetupIconFile=..\taller_bicicletas\resources\km0.ico
UninstallDisplayIcon={app}\KM0.exe
WizardStyle=modern
DisableProgramGroupPage=yes
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
LanguageDetectionMethod=locale

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "..\dist\KM0\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\KM0 - Taller Bicicletas"; Filename: "{app}\KM0.exe"; IconFilename: "{app}\KM0.exe"
Name: "{autodesktop}\KM0 - Taller Bicicletas"; Filename: "{app}\KM0.exe"; IconFilename: "{app}\KM0.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\KM0.exe"; Description: "Abrir KM0 - Taller Bicicletas"; Flags: postinstall nowait skipifsilent

[Code]
function GetLocalAppData(Param: String): String;
begin
  Result := GetEnv('LOCALAPPDATA');
  if Result = '' then
    Result := ExpandConstant('{userappdata}') + '\..\Local';
end;
