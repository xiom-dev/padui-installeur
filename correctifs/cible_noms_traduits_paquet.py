#!/usr/bin/env python3
"""Ajoute au module Cible de paquet/modules.json les blocs de
cible_noms_traduits.py (noms en plusieurs langues traduits, 17/11/2026),
apres l'essai en jeu, et l'entree « prochaine » des Nouveautes.

    python3 correctifs/cible_noms_traduits_paquet.py [dossier de l'installateur]
"""
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
from cible_noms_traduits import BLOCS  # noqa: E402

RACINE = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(ICI)
MODULES = os.path.join(RACINE, "paquet", "modules.json")
NOUVEAUTE = ("Cible : les noms en plusieurs langues sont traduits dans la fenêtre Cible et sous le radar "
             "(des ossements s'appelaient « [wk]Bones[de]Knochen[fr]Ossements… »).")


def main():
    with open(MODULES, encoding="utf-8") as f:
        paquet = json.load(f)
    cible = next(m for m in paquet["modules"] if m["id"] == "cible")
    liste = cible["blocs"]["target_distance.lua"]
    if any("function D.traduit(nom)" in b["nouveau"] for b in liste):
        print("Deja dans le paquet : rien a faire.")
        return 0
    liste.extend(dict(b) for b in BLOCS)
    entrees = paquet.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(paquet, f, ensure_ascii=False, indent=1)
    print("Ajoute : 3 blocs Cible et la nouveaute « prochaine ».")
    return 0


if __name__ == "__main__":
    sys.exit(main())
