#!/usr/bin/env bash
# Cible : noms en plusieurs langues traduits dans la fenetre Cible et sous le
# radar (17/11/2026).
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/cible_noms_traduits.sh          applique
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/cible_noms_traduits.sh annuler  remet l'ancien
# Refuse tant que Ryzom tourne.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
FICHIER="$HOME/.local/share/Ryzom/0/user/target_distance.lua"
COPIE="$ICI/target_distance.lua.avant-noms-traduits"
if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom tourne : ferme-le d'abord, rien n'est modifie."
    exit 1
fi
if [ "${1:-}" = "annuler" ]; then
    [ -f "$COPIE" ] || { echo "Pas de copie a remettre : $COPIE"; exit 1; }
    cp "$COPIE" "$FICHIER"
    cmp -s "$COPIE" "$FICHIER" && echo "Annule : target_distance.lua d'avant remis."
    exit 0
fi
[ -f "$COPIE" ] || cp "$FICHIER" "$COPIE"
python3 "$ICI/cible_noms_traduits.py"
