#!/usr/bin/env python3
"""Ajoute au fichier padui_mobmap.lua du paquet (module Carte) la recopie de
l'examen des ossements dans le journal du jeu (17/11/2026), apres l'essai en
jeu, et l'entree « prochaine » des Nouveautes.

    python3 correctifs/carte_examen_ossements_paquet.py [dossier de l'installateur]
"""
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(ICI)
MOBMAP = os.path.join(RACINE, "paquet", "fichiers", "padui_mobmap.lua")
MODULES = os.path.join(RACINE, "paquet", "modules.json")
BLOC = os.path.join(ICI, "carte_examen_ossements.lua")
NOUVEAUTE = ("Carte : quand le journal du jeu est actif (/chatLog), l'examen des ossements d'un roi "
             "(« ces restes sont ceux d'un … mort voici environ … heure(s) ») y est recopié : "
             "déposé sur xiom.be/padui/deposer.php, il donne l'heure de la mort du roi.")


def main():
    with open(MOBMAP, encoding="utf-8") as f:
        texte = f.read()
    if "PadUIOssements" in texte:
        print("Deja dans le paquet : rien a faire.")
        return 0
    with open(BLOC, encoding="utf-8") as f:
        bloc = f.read()
    with open(MOBMAP, "a", encoding="utf-8") as f:
        f.write(bloc)
    with open(MODULES, encoding="utf-8") as f:
        paquet = json.load(f)
    entrees = paquet.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(paquet, f, ensure_ascii=False, indent=1)
    print("Ajoute : examen des ossements dans padui_mobmap.lua du paquet, et la nouveaute « prochaine ».")
    return 0


if __name__ == "__main__":
    sys.exit(main())
