; Compile in an isolated directory containing only this script, the verified
; MotronicStudio.exe and BUILD_INFO.txt (see Build-Installer.ps1).
#if VER < EncodeVer(6,3,0,0)
  #error Inno Setup 6.3 or newer is required for x64os.
#endif

[Setup]
AppId=MotronicStudio-Wpf-win-x64-per-user
AppName=Motronic Studio WPF
AppVersion=2.0
AppPublisherURL=https://github.com/artes2233/-motronic-studio
DefaultDirName={localappdata}\Programs\MotronicStudioWpf
DefaultGroupName=Motronic Studio WPF
DisableDirPage=yes
DisableProgramGroupPage=yes
UsePreviousAppDir=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.19045
UninstallDisplayName=Motronic Studio WPF
UninstallDisplayIcon={app}\MotronicStudio.exe
CloseApplications=no
RestartApplications=no
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputDir=output
OutputBaseFilename=MotronicStudio-2.0-win-x64-setup
VersionInfoVersion=2.0.0.0

[Files]
; Private application files only. No wildcards or files outside this staging directory.
Source: "MotronicStudio.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "BUILD_INFO.txt"; DestDir: "{app}"; Flags: ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Icons]
Name: "{userprograms}\Motronic Studio WPF"; Filename: "{app}\MotronicStudio.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Motronic Studio WPF"; Filename: "{app}\MotronicStudio.exe"; WorkingDir: "{app}"; Tasks: desktopicon

; There are intentionally no Run, Code, Registry, UninstallDelete or service sections.
; Uninstall removes only installed files/shortcuts and leaves user data untouched.
