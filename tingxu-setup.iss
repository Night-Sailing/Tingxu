#define PlayerExe SourcePath + "dist\音乐播放器.exe"
#define AppVersion GetStringFileInfo(PlayerExe, "ProductVersion")

#ifndef WebView2Bootstrapper
  #define WebView2Bootstrapper SourcePath + "dist\MicrosoftEdgeWebview2Setup.exe"
#endif
#ifndef ChineseMessages
  #define ChineseMessages SourcePath + "dist\ChineseSimplified.isl"
#endif

[Setup]
AppId={{38DAF14D-B288-4301-A298-287DE37CFB04}
AppName=听序
AppVersion={#AppVersion}
AppVerName=听序 {#AppVersion}
DefaultDirName={localappdata}\Programs\听序
DefaultGroupName=听序
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=dist
OutputBaseFilename=听序-{#AppVersion}-安装包-x64
SetupIconFile=icon-custom.ico
UninstallDisplayIcon={app}\听序.exe
VersionInfoVersion={#GetVersionNumbersString(PlayerExe)}
VersionInfoDescription=听序安装程序
VersionInfoProductName=听序
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
RestartApplications=no

[Languages]
Name: "chinesesimp"; MessagesFile: "{#ChineseMessages}"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
chinesesimp.WebView2Required=未能安装 Microsoft Edge WebView2。请联网并重试安装。
english.WebView2Required=Microsoft Edge WebView2 could not be installed. Connect to the internet and run Setup again.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "{#PlayerExe}"; DestDir: "{app}"; DestName: "听序.exe"; Flags: ignoreversion
Source: "{#WebView2Bootstrapper}"; Flags: dontcopy

[Icons]
Name: "{group}\听序"; Filename: "{app}\听序.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\听序"; Filename: "{app}\听序.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\听序.exe"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,听序}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2Key = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  BootstrapperName = 'MicrosoftEdgeWebview2Setup.exe';

function HasWebView2At(RootKey: Integer): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(RootKey, WebView2Key, 'pv', Version) and
    (Version <> '') and (Version <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result := HasWebView2At(HKLM32) or HasWebView2At(HKCU);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  Result := '';
  if HasWebView2 then
    Exit;

  ExtractTemporaryFile(BootstrapperName);
  if Exec(ExpandConstant('{tmp}\') + BootstrapperName, '/silent /install', '', SW_HIDE,
          ewWaitUntilTerminated, ExitCode) then begin
    if HasWebView2 then
      Exit;
    NeedsRestart := (ExitCode = 3010) or (ExitCode = 1641);
  end;
  Result := CustomMessage('WebView2Required');
end;
