# UNVERIFIED: never run on a real Windows machine yet. Unsigned build.
# Output: dist\Palimpsest\ (folder), dist\Palimpsest-windows.zip, dist\neural-pack-windows.zip
# $env:PACK_ONLY=1 builds just dist\neural-pack-windows.zip (the app downloads it on demand);
# $env:SKIP_PACK_ZIP=1 builds just the app (the pack folder is still needed to list the hidden imports).
# Optional installer: iscc packaging\palimpsest.iss (Inno Setup 6).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
New-Item -ItemType Directory -Force build, dist | Out-Null

$Pack = if ($env:NEURAL_PACK) { $env:NEURAL_PACK } else { "build\neural_pack" }
if (-not (Test-Path $Pack)) {
  uv pip install --python .venv\Scripts\python.exe --target $Pack torch torchvision einops "vit_pytorch==0.24.3" "numpy<2"
}
if ($env:PACK_ONLY) {
  Compress-Archive -Force -Path $Pack -DestinationPath dist\neural-pack-windows.zip
  Get-FileHash dist\neural-pack-windows.zip -Algorithm SHA256
  exit 0
}
.venv\Scripts\python.exe packaging\gen_third_party.py
.venv\Scripts\python.exe packaging\gen_hidden_imports.py --pack $Pack --out build\hidden_imports.txt
$env:PALIMPSEST_HIDDEN_IMPORTS = "build\hidden_imports.txt"
.venv\Scripts\python.exe -m PyInstaller packaging\palimpsest.spec --noconfirm --distpath dist --workpath build\pyi

Compress-Archive -Force -Path dist\Palimpsest -DestinationPath dist\Palimpsest-windows.zip
if (-not $env:SKIP_PACK_ZIP) { Compress-Archive -Force -Path $Pack -DestinationPath dist\neural-pack-windows.zip }
Get-FileHash dist\*.zip -Algorithm SHA256 | ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)" } | Tee-Object dist\SHA256SUMS.txt
Write-Host "Unsigned build: SmartScreen will warn the user (see README)."
