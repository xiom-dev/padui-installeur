#!/bin/bash
# Essai (23/11) : fenetre "Editer action" a la hauteur de sa composition,
# sans barre de defilement. Applique a user/ les blocs de paquet/modules.json
# que fera la prochaine version de PadUI : phrase.xml (hauteurs de secours)
# et padui_settings.lua (PadUIPhraseTaille, a chaque image de la fenetre).
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/phrase_hauteur.sh          essai
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/phrase_hauteur.sh annuler  retour
set -eu
U=/home/ludo/.local/share/Ryzom/0/user
I=/home/ludo/jeu/ryzom/padui/installeur
AVANT=$I/correctifs/avant-phrase-hauteur

if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom est ouvert : ferme le jeu puis relance ce script."
    exit 1
fi

if [ "${1:-}" = "annuler" ]; then
    [ -d "$AVANT" ] || { echo "Pas de copie d'avant : rien a annuler."; exit 1; }
    cp "$AVANT/phrase.xml" "$AVANT/padui_settings.lua" "$U/"
    echo "phrase.xml et padui_settings.lua remis comme avant l'essai."
    exit 0
fi

# Copie d'avant : une seule fois (un 2e lancement ne l'ecrase pas).
if [ ! -d "$AVANT" ]; then
    mkdir "$AVANT"
    cp "$U/phrase.xml" "$U/padui_settings.lua" "$AVANT/"
fi

python3 - "$U" "$I/paquet/modules.json" <<'EOF'
import json, sys
user, paquet = sys.argv[1], sys.argv[2]
base = next(m for m in json.load(open(paquet, encoding="utf-8"))["modules"] if m["id"] == "base")["blocs"]
voulus = {
    "phrase.xml": lambda b: 'target="header_opened:h"' in b["nouveau"] or 'target="bricks:max_h"' in b["nouveau"],
    "padui_settings.lua": lambda b: "PadUIPhrase" in b["nouveau"],
}
for nom, garde in voulus.items():
    chemin = f"{user}/{nom}"
    texte = open(chemin, encoding="utf-8", errors="surrogateescape", newline="").read()
    for b in filter(garde, base[nom]):
        if texte.count(b["nouveau"]) == 1:
            continue                      # deja fait
        if texte.count(b["ancien"]) != 1:
            sys.exit(f"{nom} inattendu : rien touche ({b['ancien'][:40]!r})")
        texte = texte.replace(b["ancien"], b["nouveau"])
    open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="").write(texte)
    print(f"{nom} : fait")
EOF
cmp -s "$U/padui_settings.lua" "$AVANT/padui_settings.lua" && { echo "Echec : padui_settings.lua n'a pas change."; exit 1; }
echo "Lance Ryzom et ouvre Editer action. Pour revenir : ajoute annuler."
