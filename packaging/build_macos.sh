#!/usr/bin/env bash
# Unsigned macOS build. Output: dist/Palimpsest-macos.zip and dist/neural-pack-macos.zip (+ sha256).
# NEURAL_PACK=<dir> reuses an existing pack folder instead of downloading torch again.
# PACK_ONLY=1 builds just dist/neural-pack-macos.zip (the app downloads it on demand);
# SKIP_PACK_ZIP=1 builds just the app (the pack folder is still needed to list the hidden imports).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build dist

PACK="${NEURAL_PACK:-build/neural_pack}"
if [ ! -d "$PACK" ]; then
  uv pip install --python .venv/bin/python --target "$PACK" \
    torch torchvision einops "vit_pytorch==0.24.3" "numpy<2"
fi
pack_zip() {
  rm -f dist/neural-pack-macos.zip
  ( cd "$(dirname "$PACK")" && ditto -c -k --keepParent "$(basename "$PACK")" "$OLDPWD/dist/neural-pack-macos.zip" )
}
if [ -n "${PACK_ONLY:-}" ]; then
  pack_zip
  shasum -a 256 dist/neural-pack-macos.zip
  exit 0
fi
.venv/bin/python packaging/gen_third_party.py   # refresh the licence texts of what gets bundled
.venv/bin/python packaging/gen_hidden_imports.py --pack "$PACK" --out build/hidden_imports.txt
PALIMPSEST_HIDDEN_IMPORTS=build/hidden_imports.txt \
  .venv/bin/python -m PyInstaller packaging/palimpsest.spec --noconfirm --distpath dist --workpath build/pyi

rm -f dist/Palimpsest-macos.zip
ditto -c -k --keepParent dist/Palimpsest.app dist/Palimpsest-macos.zip
[ -n "${SKIP_PACK_ZIP:-}" ] || pack_zip
shasum -a 256 dist/*.zip | tee dist/SHA256SUMS.txt
echo "Unsigned build: macOS will ask the user to allow it (see README)."
