#!/usr/bin/env bash
# Carte (padui_mobmap.lua) : l'examen des ossements d'un roi recopie dans le
# journal du jeu quand /chatLog est actif (17/11/2026). Essai dans le jeu de
# Xiom avant le paquet.
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/carte_examen_ossements.sh          applique
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/carte_examen_ossements.sh annuler  remet l'ancien
# Refuse tant que Ryzom tourne.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
FICHIER="$HOME/.local/share/Ryzom/0/user/padui_mobmap.lua"
COPIE="$ICI/padui_mobmap.lua.avant-examen-ossements"
BLOC="$ICI/carte_examen_ossements.lua"
if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom tourne : ferme-le d'abord, rien n'est modifie."
    exit 1
fi
if [ "${1:-}" = "annuler" ]; then
    [ -f "$COPIE" ] || { echo "Pas de copie a remettre : $COPIE"; exit 1; }
    cp "$COPIE" "$FICHIER"
    cmp -s "$COPIE" "$FICHIER" && echo "Annule : padui_mobmap.lua d'avant remis."
    exit 0
fi
if grep -q 'PadUIOssements' "$FICHIER"; then
    echo "Deja applique : rien a faire."
    exit 0
fi
[ -f "$COPIE" ] || cp "$FICHIER" "$COPIE"
cat "$BLOC" >> "$FICHIER"
grep -q 'PadUIOssements' "$FICHIER" && echo "Applique : l'examen des ossements ira dans le journal (/chatLog actif)."
