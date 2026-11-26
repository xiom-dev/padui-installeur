#!/usr/bin/env bash
# Construit le paquet Linux de l'installateur PadUI (PyInstaller du venv de
# ZyRoom-Qt, qui a deja PySide6), le controle sans fenetre et l'archive.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
racine=$(cd "$(dirname "$0")/.." && pwd)
cd "$racine"
venv=${VENV:-$HOME/jeu/ryzom/zyroom/xiom-dev/zyroom-qt/.venv}
version=$(python3 -c "import json; print(json.load(open('paquet/modules.json'))['version'])")
rm -rf build.linux dist.linux
"$venv/bin/pyinstaller" --noconfirm --clean --distpath dist.linux --workpath build.linux \
    packaging/padui-installeur.spec 2>&1 | tail -1
QT_QPA_PLATFORM=offscreen dist.linux/PadUI-Installateur/PadUI-Installateur --verifie
mkdir -p dist
# xz plutot que gzip : 36 Mo au lieu de 50, surtout grace aux donnees ICU
# de Qt (31 Mo a plat), tres compressibles.
rm -f "dist/PadUI-Installateur-${version}-linux.tar.gz" "dist/PadUI-Installateur-${version}-linux.tar.xz"
tar -C dist.linux -cJf "dist/PadUI-Installateur-${version}-linux.tar.xz" PadUI-Installateur
echo "Archive : dist/PadUI-Installateur-${version}-linux.tar.xz"
