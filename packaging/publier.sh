#!/usr/bin/env bash
# Publie une nouvelle version de l'installateur PadUI :
#   1. un numero de version (versionCode : la date et l'heure, AAAAMMJJHHMM,
#      un entier qui ne fait que croitre) dans paquet/construction.json ;
#   2. les deux paquets, Linux puis Windows (sous Wine, hors de l'ecran) ;
#   3. le manifeste version.json (numero, noms, tailles, empreintes) et les
#      archives, copies dans site-domaine/padui/ pour etre deposes sur xiom.be.
# Les installateurs deja chez les joueurs lisent ce manifeste par maj.php et
# proposent la mise a jour.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
racine=$(cd "$(dirname "$0")/.." && pwd)
cd "$racine"
site="$HOME/jeu/ryzom/xiom-dev/site-domaine/padui"
# Le numero affiche dans le titre de l'installateur (packaging/version.txt)
# monte de 1 a chaque publication : 0.8.10-lune, puis 0.8.11-lune...
# Un numero impose (saut de version) : VERSION=1.0.0-lune packaging/publier.sh
# Ou prevu d'avance : packaging/version-suivante.txt (1.3.0-lune), lu une fois.
# Publication interrompue (numero deja pose dans construction.json mais
# jamais arrive dans le version.json du site, par exemple un echec de la
# partie Windows) : on la reprend avec le meme numero, sans renumeroter ni
# toucher aux Nouveautes. Relancer publier.sh suffit donc toujours.
reprise=$(python3 - "$site" <<'EOF'
import json, os, sys
try:
    with open("paquet/construction.json", encoding="utf-8") as f:
        c = json.load(f)
    with open(os.path.join(sys.argv[1], "version.json"), encoding="utf-8") as f:
        s = json.load(f)
except (OSError, ValueError, KeyError):
    sys.exit(0)
if int(c["versionCode"]) > int(s["versionCode"]):
    print(c["versionCode"])
EOF
)

if [ -n "$reprise" ]; then
version=$(cat packaging/version.txt)
code=$reprise
nom=$(python3 -c "import json; print(json.load(open('paquet/construction.json'))['versionName'])")
echo "== Reprise de la publication interrompue : $nom (pas de nouveau numero) =="
else
version=$(VERSION="${VERSION:-}" python3 - <<'EOF'
import json, os, re
with open("packaging/version.txt", encoding="utf-8") as f:
    ancienne = f.read().strip()
m = re.fullmatch(r"(\d+\.\d+\.)(\d+)(.*)", ancienne)
nouvelle = os.environ["VERSION"] or f"{m.group(1)}{int(m.group(2)) + 1}{m.group(3)}"
# A planned jump (packaging/version-suivante.txt, e.g. 1.3.0-lune): used by
# the next publication only, then removed
suivante = "packaging/version-suivante.txt"
if not os.environ["VERSION"] and os.path.isfile(suivante):
    with open(suivante, encoding="utf-8") as f:
        nouvelle = f.read().strip() or nouvelle
    os.remove(suivante)
with open("packaging/version.txt", "w", encoding="utf-8") as f:
    f.write(nouvelle + "\n")
with open("paquet/modules.json", encoding="utf-8") as f:
    paquet = json.load(f)
paquet["version"] = nouvelle
# Nouveautes : l'entree de la version qui sort s'ecrit avec la version
# "prochaine" ; elle prend ici le vrai numero (sans -lune) et la date du
# jour. Avant, on devinait le numero et il etait decale d'un cran (1.2.15
# affichee sous 1.2.14).
import sys, time
numero = re.sub(r"-.*$", "", nouvelle)
entrees = paquet.get("nouveautes") or []
if entrees and entrees[0].get("version") == "prochaine":
    entrees[0]["version"] = numero
    entrees[0]["date"] = time.strftime("%d/%m/%Y")
elif not entrees or entrees[0].get("version") != numero:
    print(f"Attention : aucune entree « prochaine » dans les Nouveautes, la {numero} "
          f"sort sans nouveautes.", file=sys.stderr)
with open("paquet/modules.json", "w", encoding="utf-8") as f:
    json.dump(paquet, f, ensure_ascii=False, indent=1)
print(nouvelle)
EOF
)
code=$(date +%Y%m%d%H%M)
nom="$version du $(date '+%d/%m/%Y %H:%M')"

python3 - "$code" "$nom" <<'EOF'
import json, sys
with open("paquet/construction.json", "w", encoding="utf-8") as f:
    json.dump({"versionCode": int(sys.argv[1]), "versionName": sys.argv[2]}, f, ensure_ascii=False)
EOF
fi

bash packaging/build-linux.sh
env -u WAYLAND_DISPLAY xvfb-run -a bash packaging/build-windows-wine.sh

linux="PadUI-Installateur-${version}-linux.tar.xz"
windows="PadUI-Installateur-${version}-windows.zip"
cp "dist/$linux" "dist/$windows" "$site/"
python3 - "$code" "$nom" "$site" "$linux" "$windows" <<'EOF'
import hashlib, json, os, sys
code, nom, site, linux, windows = sys.argv[1:]
def decrire(n):
    with open(os.path.join(site, n), "rb") as f:
        donnees = f.read()
    return {"nom": n, "taille": len(donnees), "sha256": hashlib.sha256(donnees).hexdigest()}
with open(os.path.join(site, "version.json"), "w", encoding="utf-8") as f:
    json.dump({"versionCode": int(code), "versionName": nom,
               "archives": {"linux": decrire(linux), "windows": decrire(windows)}},
              f, ensure_ascii=False, indent=1)
EOF
# Only the latest release is kept: once the new archives are copied and
# identical to dist/, the older PadUI-Installateur-* go from dist/ and site.
cmp -s "dist/$linux" "$site/$linux"
cmp -s "dist/$windows" "$site/$windows"
for dossier in "$racine/dist" "$site"; do
    for f in "$dossier"/PadUI-Installateur-*; do
        [ -e "$f" ] || continue
        case "$(basename "$f")" in
            "$linux"|"$windows") ;;
            *) rm -f -- "$f"; echo "Ancienne version effacee : $f" ;;
        esac
    done
done
echo "Version $nom (code $code) prete dans $site :"
echo "  $site/$windows"
echo "  $site/$linux"
echo "  $site/version.json"
