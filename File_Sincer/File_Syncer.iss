; File_Sincer Inno Setup Script (All Users)
; ビルド前に File_Sincer フォルダ内の File_Sincer.exe / ReadMe.txt / File_Sincer.ico を確認してください

#define MyAppName "File_Sincer"
#define MyAppVersion "1.2.0"
#define MyAppPublisher "Mustang_TIS"
#define MyAppURL "https://mustangtis.wjg.jp/"
#define MyAppExeName "File_Sincer.exe"
#define SourceDir "File_Sincer"

[Setup]
AppId={{8C7E2D41-3B5A-4E91-9A12-6F4B8D2E10A4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={commonappdata}\{#MyAppPublisher}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=
InfoBeforeFile=
InfoAfterFile=
OutputDir={#SourceDir}\Output
OutputBaseFilename=File_Sincer_Setup_v{#MyAppVersion}
SetupIconFile={#SourceDir}\File_Sincer.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
DisableWelcomePage=no

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[Dirs]
; 全ユーザー（標準ユーザー含む）が設定JSONやlogsフォルダを作成・更新できるようにする
Name: "{app}"; Permissions: users-modify

[Tasks]
Name: "desktopicon"; Description: "デスクトップにショートカットを作成する(&D)"; GroupDescription: "追加アイコン:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\ReadMe.txt"; DestDir: "{app}"; Flags: ignoreversion
; 必要に応じて同梱バッチなどもここに追加できます
; Source: "{#SourceDir}\run_music_sync.bat"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\ReadMe"; Filename: "{app}\ReadMe.txt"
Name: "{group}\{#MyAppName} のアンインストール"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} を起動する(&L)"; Flags: nowait postinstall skipifsilent
Filename: "{app}\ReadMe.txt"; Description: "ReadMe を表示する(&R)"; Flags: postinstall shellexec skipifsilent unchecked