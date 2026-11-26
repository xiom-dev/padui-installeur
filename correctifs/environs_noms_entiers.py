#!/usr/bin/env python3
"""Environs : noms des creatures toujours en entier (17/11/2026).

Avant : chaque nom etait coupe a 90 pixels (line_maxw="90" dans
interaction.xml), quelle que soit la largeur de la fenetre.
Apres : le nom n'est plus coupe (setLineMaxW(2000) sur chaque ligne) et la
fenetre ne peut plus etre plus etroite que le nom le plus long affiche
(pop_min_w) ; elle s'elargit seule si un nom plus long apparait.

Modifie user/padui_mobs.lua (le PadUI teste en jeu, source de construire.py).
Lance par environs_noms_entiers.sh, jamais jeu ouvert.
"""
import sys

FICHIER = "/home/ludo/.local/share/Ryzom/0/user/padui_mobs.lua"

# 1) fit() : plus de coupe sur les noms des lignes.
A1 = ("  put(p..':count','x',226+extra);put(p..':arrow','x',154+extra);put(p..':dist','x',170+extra);"
      "put(p..':level','x',274+extra);put(p..':force','x',334+extra)\n end\n SIZE=size;M.fitHeight=fitKey\n")
N1 = ("  put(p..':count','x',226+extra);put(p..':arrow','x',154+extra);put(p..':dist','x',170+extra);"
      "put(p..':level','x',274+extra);put(p..':force','x',334+extra)\n"
      "  -- Ajout : le nom n'est jamais coupe ; c'est la fenetre qui s'elargit\n"
      "  -- (M:largeurNoms). line_maxw ne se change que par setLineMaxW.\n"
      "  local nm=getUI(ROOT..':'..p..':name');if nm and not M.nomsEntiers then nm:setLineMaxW(2000) end\n"
      " end\n M.nomsEntiers=true\n SIZE=size;M.fitHeight=fitKey\n")

# 2) render() : la largeur minimale suit le nom le plus long affiche.
A2 = " M:layout()\nend\nfunction M:layout()\n"
N2 = (" M:layout()\n M:largeurNoms()\nend\n"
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
      "function M:layout()\n")


def main():
    with open(FICHIER, encoding="utf-8") as f:
        texte = f.read()
    if "function M:largeurNoms()" in texte:
        print("Deja applique : rien a faire.")
        return 0
    for ancien, nom in ((A1, "fit"), (A2, "render")):
        if texte.count(ancien) != 1:
            print("ECHEC : l'endroit '%s' de padui_mobs.lua a change (%d occurrence(s))." % (nom, texte.count(ancien)))
            return 1
    texte = texte.replace(A1, N1).replace(A2, N2)
    with open(FICHIER, "w", encoding="utf-8") as f:
        f.write(texte)
    print("Applique : noms entiers dans Environs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
