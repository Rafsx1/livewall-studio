; LiveWall Studio — script do instalador (Inno Setup, gratuito)
; Gere tudo com CRIAR_INSTALADOR.bat (ele compila o .exe e depois este instalador).

#define AppNome "LiveWall Studio"
#define AppVersao "0.10.0"
#define AppExe "LiveWallStudio.exe"

[Setup]
AppId={{B7E3C9A2-4D5F-4E6A-8B1C-2F3D4E5A6B7C}
AppName={#AppNome}
AppVersion={#AppVersao}
AppPublisher=LiveWall Studio
DefaultDirName={autopf}\LiveWall Studio
DefaultGroupName={#AppNome}
OutputDir=dist
OutputBaseFilename=LiveWallStudio-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icone.ico
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\icone.ico

[Languages]
Name: "portuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na area de trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked
Name: "startup"; Description: "Iniciar o LiveWall Studio com o Windows"; GroupDescription: "Atalhos:"; Flags: unchecked

[Files]
Source: "dist\LiveWallStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icone.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppNome}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\icone.ico"
Name: "{group}\Desinstalar {#AppNome}"; Filename: "{uninstallexe}"; IconFilename: "{app}\icone.ico"
Name: "{autodesktop}\{#AppNome}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\icone.ico"; Tasks: desktopicon
Name: "{userstartup}\{#AppNome}"; Filename: "{app}\{#AppExe}"; Parameters: "--minimizado"; IconFilename: "{app}\icone.ico"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir o {#AppNome} agora"; Flags: nowait postinstall skipifsilent
