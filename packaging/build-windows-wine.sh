#!/usr/bin/env bash
#
# Construit le paquet Windows de l'installateur PadUI depuis Linux, via Wine.
#
#   packaging/build-windows-wine.sh
#
# Reprend le prefixe Wine de ZyRoom-Qt (Python 3.12 Windows, PySide6,
# PyInstaller et ICU deja installes) : voir
# zyroom/xiom-dev/zyroom-qt/packaging/build-windows-wine.sh, qui le cree et
# explique le piege d'ICU. Ce qui sort d'ici n'a pas tourne sur un vrai
# Windows : Wine n'est qu'une reimplementation.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

racine=$(cd "$(dirname "$0")/.." && pwd)
cd "$racine"

base=${WINE_BASE:-$HOME/jeu/ryzom/zyroom/xiom-dev/.wine-zyroom-qt}
export WINEPREFIX="$base/prefixe"
export WINEDEBUG=-all
export WINEARCH=win64
python_exe="$WINEPREFIX/drive_c/users/$USER/AppData/Local/Programs/Python/Python312/python.exe"
[ -f "$python_exe" ] || {
    echo "Prefixe Wine absent : lancer d'abord le build Windows de ZyRoom-Qt." >&2; exit 1; }

version=$(python3 -c "import json; print(json.load(open('paquet/modules.json'))['version'])")

rm -rf build.windows dist.windows
wine "$python_exe" -m PyInstaller --noconfirm --clean \
     --distpath dist.windows --workpath build.windows \
     packaging/padui-installeur.spec 2>&1 | tail -2
exe=dist.windows/PadUI-Installateur/PadUI-Installateur.exe
[ -f "$exe" ] || { echo "Echec : aucun executable produit." >&2; exit 1; }

# Controle sans fenetre : fabrique, installe et restaure dans un dossier
# jetable (option --verifie).
QT_QPA_PLATFORM=offscreen wine "$exe" --verifie

mkdir -p dist
rm -f "dist/PadUI-Installateur-${version}-windows.zip"
( cd dist.windows && zip -qry "../dist/PadUI-Installateur-${version}-windows.zip" PadUI-Installateur )
echo "Archive : dist/PadUI-Installateur-${version}-windows.zip"
