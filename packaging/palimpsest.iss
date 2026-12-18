; UNVERIFIED Inno Setup script (not compiled on Windows yet). Unsigned installer.
[Setup]
SetupIconFile=palimpsest.ico
AppName=Palimpsest
AppVersion=0.1.0
DefaultDirName={autopf}\Palimpsest
DefaultGroupName=Palimpsest
OutputDir=..\dist
OutputBaseFilename=Palimpsest-setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "..\dist\Palimpsest\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Palimpsest"; Filename: "{app}\Palimpsest.exe"
