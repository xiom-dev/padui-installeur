#!/usr/bin/env bash
# Environs : noms des creatures toujours en entier, fenetre jamais plus
# etroite que le nom le plus long (17/11/2026).
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/environs_noms_entiers.sh          applique
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/environs_noms_entiers.sh annuler  remet l'ancien
# Refuse tant que Ryzom tourne.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
FICHIER="$HOME/.local/share/Ryzom/0/user/padui_mobs.lua"
COPIE="$ICI/padui_mobs.lua.avant-noms-entiers"
if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom tourne : ferme-le d'abord, rien n'est modifie."
    exit 1
fi
if [ "${1:-}" = "annuler" ]; then
    [ -f "$COPIE" ] || { echo "Pas de copie a remettre : $COPIE"; exit 1; }
    cp "$COPIE" "$FICHIER"
    cmp -s "$COPIE" "$FICHIER" && echo "Annule : padui_mobs.lua d'avant remis."
    exit 0
fi
[ -f "$COPIE" ] || cp "$FICHIER" "$COPIE"
python3 "$ICI/environs_noms_entiers.py"
