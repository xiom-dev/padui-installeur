#!/bin/bash
# Essai (23/11, demande de Naoloute) : la boussole s'etire a la souris, le
# radar grandit avec elle. Applique a user/ les blocs de paquet/modules.json
# de la prochaine version de PadUI : compass.xml (fenetre ouverte, en-tete
# header_opened, resizer, bornes, disque a l'echelle), padui_style.lua (les
# fonds suivent l'en-tete) et padui_settings.lua (PadUIBoussoleTaille).
# 2e version (23/11) : la 1re laissait la boussole fermee, et le jeu n'etire
# pas une fenetre fermee. Ce script retire d'abord la 1re version.
# A relancer APRES invitation_equipe.sh : celui-ci remet padui_settings.lua
# tel qu'avant ses essais (sans la boussole).
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/boussole_etirable.sh          essai
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/boussole_etirable.sh annuler  retour
set -eu
U=/home/ludo/.local/share/Ryzom/0/user
I=/home/ludo/jeu/ryzom/padui/installeur
AVANT=$I/correctifs/avant-boussole-etirable

if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom est ouvert : ferme le jeu puis relance ce script."
    exit 1
fi

# Copie d'avant : une seule fois par fichier (un 2e lancement ne l'ecrase pas).
mkdir -p "$AVANT"
for f in compass.xml padui_style.lua padui_settings.lua; do
    [ -f "$AVANT/$f" ] || cp "$U/$f" "$AVANT/$f"
done

# compass.xml et padui_style.lua : on repart toujours de la copie d'avant.
cp "$AVANT/compass.xml" "$AVANT/padui_style.lua" "$U/"

# padui_settings.lua : on retire le code de la boussole s'il y est (1re
# version ou essai precedent), sans toucher aux autres essais.
python3 - "$U/padui_settings.lua" <<'EOF'
import re, sys
chemin = sys.argv[1]
texte = open(chemin, encoding="utf-8", errors="surrogateescape", newline="").read()
debut = texte.find("-- Ajout (23/11) : la boussole s'etire")
if debut >= 0:
    fin = texte.index("function PadUIBoussoleAccrocher()", debut)
    fin = texte.index("\nend\n", fin) + len("\nend\n")
    texte = texte[:debut] + texte[fin:]
texte = texte.replace(" PadUIBoussoleAccrocher()\n", "")
open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="").write(texte)
EOF

if [ "${1:-}" = "annuler" ]; then
    echo "Boussole remise comme avant l'essai."
    exit 0
fi

python3 - "$U" "$I/paquet/modules.json" <<'EOF'
import json, sys
user, paquet = sys.argv[1], sys.argv[2]
base = next(m for m in json.load(open(paquet, encoding="utf-8"))["modules"] if m["id"] == "base")["blocs"]
voulus = {
    "compass.xml": lambda b: any(m in b["nouveau"] for m in (
        'pop_min_h="158"', 'w_radar.tga" scale="true"', 'opened="true" options="compass"',
        'id="header_opened" x="0" y="0" w="166" h="156"')),
    "padui_style.lua": lambda b: "compass:header_opened:" in b["nouveau"],
    "padui_settings.lua": lambda b: "PadUIBoussole" in b["nouveau"],
}
for nom, garde in voulus.items():
    chemin = f"{user}/{nom}"
    texte = open(chemin, encoding="utf-8", errors="surrogateescape", newline="").read()
    for b in filter(garde, base[nom]):
        ancien = b["ancien"]
        # padui_style.lua chez Ludo : la ligne du fond a deja sa forme "jauge"
        # (bloc plus ancien), seul le chemin change.
        if nom == "padui_style.lua" and texte.count(ancien) != 1:
            ancien = b["nouveau"].replace("compass:header_opened:", "compass:header_closed:")
        if texte.count(b["nouveau"]) == 1:
            continue                      # deja fait
        if texte.count(ancien) != 1:
            sys.exit(f"{nom} inattendu : rien touche ({ancien[:50]!r})")
        texte = texte.replace(ancien, b["nouveau"], 1)
    open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="").write(texte)
    print(f"{nom} : fait")
EOF
echo "Lance Ryzom et tire un coin ou un bord de la boussole. Pour revenir : ajoute annuler."
