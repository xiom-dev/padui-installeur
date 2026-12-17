#!/usr/bin/env bash
#
# Construit le paquet Windows de l'installateur PadUI depuis Linux, via Wine.
#
#   packaging/build-windows-wine.sh
#
# Partage le prefixe Wine de ZyRoom-Qt (Python 3.12 Windows, PySide6,
# PyInstaller et ICU) : voir zyroom/xiom-dev/zyroom-qt/packaging/
# build-windows-wine.sh, qui explique le piege d'ICU. S'il a disparu, il est
# recree ici avec les memes etapes (sans construire ZyRoom-Qt). Ce qui sort d'ici n'a pas tourne sur un vrai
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
py_version=3.12.8
icu_version=74
icu_url="https://github.com/unicode-org/icu/releases/download/release-74-2/icu4c-74_2-Win64-MSVC2019.zip"
python_url="https://www.python.org/ftp/python/$py_version/python-$py_version-amd64.exe"
command -v wine >/dev/null || { echo "Wine n'est pas installe." >&2; exit 1; }
mkdir -p "$base"

if [ ! -f "$python_exe" ]; then
    echo "== Prefixe Wine absent : recree dans $base (une seule fois, ~100 Mo) =="
    wineboot -i >/dev/null 2>&1 || true
    sleep 3
    echo "== Python $py_version (Windows) =="
    installeur="$base/python-$py_version-amd64.exe"
    [ -f "$installeur" ] || curl -fsSL -o "$installeur" "$python_url"
    wine "$installeur" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 \
         Include_launcher=0 Shortcuts=0 AssociateFiles=0 >/dev/null 2>&1 || true
    sleep 5
    [ -f "$python_exe" ] || { echo "Python introuvable apres installation." >&2; exit 1; }
    echo "== PySide6 et PyInstaller =="
    wine "$python_exe" -m pip install --quiet --upgrade pip
    wine "$python_exe" -m pip install --quiet PySide6-Essentials pyinstaller
fi

systeme="$WINEPREFIX/drive_c/windows/system32"
if [ ! -f "$systeme/icuuc.dll" ]; then
    echo "== ICU (absent de Wine, indispensable a Qt6) =="
    [ -f "$base/icu4c.zip" ] || curl -fsSL -o "$base/icu4c.zip" "$icu_url"
    rm -rf -- "${base:?}/icu4c" && unzip -qo "$base/icu4c.zip" -d "$base/icu4c"
    # Qt demande icuuc.dll, qui reclame a son tour icudt74.dll : les deux noms
    cp "$base/icu4c/bin64/"*.dll "$systeme/"
    for n in icuuc icuin icudt; do
        cp "$base/icu4c/bin64/${n}${icu_version}.dll" "$systeme/${n}.dll"
    done
fi

wine "$python_exe" -c "from PySide6 import QtCore" 2>/dev/null || {
    echo "Qt ne se charge pas dans le prefixe Wine (ICU ?) : arret." >&2; exit 1; }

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
