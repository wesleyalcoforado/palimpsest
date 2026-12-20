# UNVERIFIED: never run on a real Windows machine yet. Builds the Microsoft Store package (MSIX).
# Needs dist\Palimpsest (run build_windows.ps1 first) and the neural pack folder (build\neural_pack).
# The Store signs the package itself, so this one is unsigned and only meant to be uploaded to Partner Center
# (to try it locally, sign it with a self-signed certificate first).
# Environment (Partner Center > Product management > Product identity):
#   MSIX_IDENTITY, MSIX_PUBLISHER ("CN=..."), MSIX_PUBLISHER_DISPLAY
# Output: dist\Palimpsest.msix
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
foreach ($v in "MSIX_IDENTITY", "MSIX_PUBLISHER", "MSIX_PUBLISHER_DISPLAY") {
  if (-not (Get-Item "env:$v" -ErrorAction SilentlyContinue)) { throw "Set $v (copy it from Partner Center > Product identity)" }
}
$Pack = if ($env:NEURAL_PACK) { $env:NEURAL_PACK } else { "build\neural_pack" }
$Version = (Select-String -Path pyproject.toml -Pattern '^version\s*=\s*"(.*)"').Matches[0].Groups[1].Value

.venv\Scripts\python.exe packaging\msix_stage.py --app dist\Palimpsest --pack $Pack --out build\msix `
  --identity $env:MSIX_IDENTITY --publisher $env:MSIX_PUBLISHER --publisher-display $env:MSIX_PUBLISHER_DISPLAY --version $Version

# The packaged app must start and find the bundled pack before we hand it to the Store.
& build\msix\Palimpsest.exe --selftest
if ($LASTEXITCODE -ne 0) { throw "selftest failed: the bundled neural pack did not work" }

$makeappx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" |
  Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeappx) { throw "makeappx.exe not found (install the Windows 10/11 SDK)" }
Remove-Item dist\Palimpsest.msix -ErrorAction SilentlyContinue
& $makeappx.FullName pack /d build\msix /p dist\Palimpsest.msix /o
if ($LASTEXITCODE -ne 0) { throw "makeappx failed" }
Get-FileHash dist\Palimpsest.msix -Algorithm SHA256
