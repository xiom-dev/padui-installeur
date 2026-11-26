#!/usr/bin/env python3
"""Cible : les noms en plusieurs langues traduits (17/11/2026).

Avant : des ossements cibles s'appelaient « [wk]Bones[de]Knochen[fr]Ossements
[es]Huesos[ru]кости » dans la fenetre Cible et sous le radar : getTargetName
rend le nom brut, que le client ne traduit qu'a l'affichage de ses propres
fenetres (CStringManagerClient::getLocalizedName).
Apres : meme regle que le client, la langue du jeu (LanguageCode), sinon
[wk] : « Ossements ».

Modifie user/target_distance.lua (le PadUI teste en jeu). Les memes blocs
vont dans le paquet par cible_noms_traduits_paquet.py.
Lance par cible_noms_traduits.sh, jamais jeu ouvert.
"""
import sys

FICHIER = "/home/ludo/.local/share/Ryzom/0/user/target_distance.lua"

BLOCS = [
    # 1) La regle du client, avant le radar.
    {"ancien": "local DIST = 'ui:interface:compass:dist'\n",
     "nouveau": ("-- Ajout : un nom en plusieurs langues (\"[wk]Bones[de]Knochen[fr]Ossements...\")\n"
                 "-- garde celle du jeu, sinon [wk], comme getLocalizedName du client.\n"
                 "function D.traduit(nom)\n"
                 "    nom = tostring(nom or '')\n"
                 "    if string.sub(nom, 1, 1) ~= '[' then return nom end\n"
                 "    local ok, langue = pcall(getClientCfgVar, 'LanguageCode')\n"
                 "    langue = ok and string.sub(string.lower(tostring(langue)), 1, 2) or 'en'\n"
                 "    local defaut\n"
                 "    for code, texte in string.gmatch(nom, '%[(%a%a)%]([^%[]*)') do\n"
                 "        if code == langue then return texte end\n"
                 "        if code == 'wk' then defaut = texte end\n"
                 "    end\n"
                 "    return defaut or nom\n"
                 "end\n"
                 "local DIST = 'ui:interface:compass:dist'\n")},
    # 2) Le radar : le texte du jeu ("3 m - [wk]Bones...") et le nom compare.
    {"ancien": ("    local dist = getUI(DIST)\n    if not dist then return end\n    local boss = false\n"
                "    local name = tostring(getTargetName() or ''):gsub('@%b{}', ''):gsub('%s*%(.*$', '')\n"),
     "nouveau": ("    local dist = getUI(DIST)\n    if not dist then return end\n"
                 "    -- Ajout : le nom brut du radar traduit (voir D.traduit).\n"
                 "    local brut = tostring(dist.hardtext or '')\n"
                 "    local debut = string.find(brut, '%[%a%a%]')\n"
                 "    if debut then\n"
                 "        local propre = string.sub(brut, 1, debut - 1) .. D.traduit(string.sub(brut, debut))\n"
                 "        if propre ~= brut then dist.hardtext = propre end\n"
                 "    end\n"
                 "    local boss = false\n"
                 "    local name = tostring(getTargetName() or ''):gsub('@%b{}', ''):gsub('%s*%(.*$', '')\n"
                 "    name = D.traduit(name)\n")},
    # 3) La fenetre Cible.
    {"ancien": '        text = text:gsub("^%$(.-)%$$", "%1"):match("^%s*(.-)%s*$")\n',
     "nouveau": ('        text = text:gsub("^%$(.-)%$$", "%1"):match("^%s*(.-)%s*$")\n'
                 "        text = D.traduit(text) -- Ajout : nom en plusieurs langues traduit\n")},
]


def appliquer(texte):
    """Le texte modifie, ou None (avec le message) si un endroit a change."""
    if "function D.traduit(nom)" in texte:
        return texte
    for i, b in enumerate(BLOCS, 1):
        if texte.count(b["ancien"]) != 1:
            print("ECHEC : l'endroit %d de target_distance.lua a change (%d occurrence(s))."
                  % (i, texte.count(b["ancien"])))
            return None
        texte = texte.replace(b["ancien"], b["nouveau"])
    return texte


def main():
    with open(FICHIER, encoding="utf-8") as f:
        avant = f.read()
    apres = appliquer(avant)
    if apres is None:
        return 1
    if apres == avant:
        print("Deja applique : rien a faire.")
        return 0
    with open(FICHIER, "w", encoding="utf-8") as f:
        f.write(apres)
    print("Applique : noms en plusieurs langues traduits (Cible et radar).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
