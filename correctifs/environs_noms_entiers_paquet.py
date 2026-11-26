#!/usr/bin/env python3
"""Ajoute au module Environs de paquet/modules.json la correction des noms
entiers (17/11/2026, validee en jeu), et l'entree « prochaine » des
Nouveautes. Deux blocs a la fin des blocs Environs de padui_mobs.lua, sans
aucune marque d'injecter.py (il ne les recalcule donc pas).

    python3 correctifs/environs_noms_entiers_paquet.py [dossier de l'installateur]
"""
import json
import os
import sys

RACINE = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULES = os.path.join(RACINE, "paquet", "modules.json")

FIN_FIT = "put(p..':level','x',274+extra);put(p..':force','x',334+extra)\n end\n SIZE=size;M.fitHeight=fitKey\n"
BLOCS = [
    {"ancien": FIN_FIT,
     "nouveau": ("put(p..':level','x',274+extra);put(p..':force','x',334+extra)\n"
                 "  -- Ajout : le nom n'est jamais coupe ; c'est la fenetre qui s'elargit\n"
                 "  -- (M:largeurNoms). line_maxw ne se change que par setLineMaxW.\n"
                 "  local nm=getUI(ROOT..':'..p..':name');if nm and not M.nomsEntiers then nm:setLineMaxW(2000) end\n"
                 " end\n M.nomsEntiers=true\n SIZE=size;M.fitHeight=fitKey\n")},
    {"ancien": " M:layout()\nend\nfunction M:layout()\n",
     "nouveau": (" M:layout()\n M:largeurNoms()\nend\n"
                 "-- Ajout : la fenetre ne se reduit jamais en dessous du nom le plus long\n"
                 "-- affiche (le nom commence a 60 px, la fleche de distance a 154 px plus\n"
                 "-- l'elargissement) ; elle s'elargit seule si un nom plus long apparait.\n"
                 "function M:largeurNoms()\n"
                 " if db('UI:SAVE:PADUI:MOBS:COMPACT')==1 then return end\n"
                 " local root=getUI(ROOT);if not root then return end\n"
                 " local plus=0\n"
                 " for i=0,SIZE-1 do\n"
                 "  local row=getUI(ROOT..':content:row'..i)\n"
                 "  if row and row.active then\n"
                 "   local nom=getUI(ROOT..':content:row'..i..':name')\n"
                 "   if nom and nom.w>plus then plus=nom.w end\n"
                 "  end\n"
                 " end\n"
                 " local mini=math.max(400,math.min(900,400+plus+4-90))\n"
                 " if root.pop_min_w~=mini then root.pop_min_w=mini end\n"
                 " if root.w<mini then root.w=mini;M.fitHeight=nil;M:fit(true) end\n"
                 "end\n"
                 "function M:layout()\n")},
]
NOUVEAUTE = ("Environs : les noms des créatures s'affichent toujours en entier ; "
             "la fenêtre ne peut plus être réduite en dessous du nom le plus long "
             "et s'élargit seule si un nom plus long apparaît.")


def main():
    with open(MODULES, encoding="utf-8") as f:
        paquet = json.load(f)
    env = next(m for m in paquet["modules"] if m["id"] == "environs")
    liste = env["blocs"]["padui_mobs.lua"]
    if any("function M:largeurNoms()" in b["nouveau"] for b in liste):
        print("Deja dans le paquet : rien a faire.")
        return 0
    liste.extend(BLOCS)
    entrees = paquet.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(paquet, f, ensure_ascii=False, indent=1)
    print("Ajoute : 2 blocs Environs et la nouveaute « prochaine ».")
    return 0


if __name__ == "__main__":
    sys.exit(main())
