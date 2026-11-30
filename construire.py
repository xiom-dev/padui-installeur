#!/usr/bin/env python3
"""Fabrique le paquet de l'installateur PadUI (outil de développement).

Part de deux dossiers :
- l'original : le dossier `user/` du zip officiel de PadUI 0.8.10 ;
- le modifié : le dossier `user/` de Ryzom où PadUI a été modifié et testé.

Il compare les fichiers ligne à ligne et range chaque bloc de modification
dans un module (table MODULES plus bas). Chaque bloc est écrit avec un peu de
contexte, pris uniquement dans des lignes que **personne** ne modifie : les
blocs d'un module s'appliquent donc sans dépendre de ceux des autres.

Écrit dans `paquet/` :
- `origine/` : les fichiers de PadUI d'origine ;
- `fichiers/` : les fichiers entiers ajoutés par un module ;
- `modules.json` : la description des modules et leurs blocs ;
- `curseurs/` : les variantes du curseur de la carte (couleur × taille) ;
- `donnees/` : relevé de xiom.be/forage, gisements des Primes et catalogue
  des rois et nommés, pour fabriquer chez le joueur les données de la carte.

    python3 construire.py
"""

import difflib
import json
import os
import re
import shutil
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
ORIGINE = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/backup-archive/extraits/PadUI-Public-main/user")
MODIFIE = os.path.expanduser("~/.local/share/Ryzom/0/user")
XIOM = os.path.expanduser("~/jeu/ryzom/zyroom/xiom-dev")
# Cartes scientifiques d'Elke (CC-BY-SA 4.0) : sa licence et son mode d'emploi
# voyagent avec les images, comme la licence le demande.
ELKE = os.path.expanduser("~/jeu/ryzom/map ryzom (elke)/scientific")
CARTES = ["almati_map.dds", "fyros_map.dds", "kitiniere_map.dds", "matis_map.dds",
          "newbieland_map.dds", "pr_bagne_map.dds", "pr_route_gouffre_map.dds",
          "pr_source_map.dds", "pr_terre_map.dds", "silan_map.dds", "tryker_map.dds",
          "zorai_map.dds"]
# Les PNG livres jusqu'a la 1.3.x : retires de user/ quand les DDS arrivent
# (avec les deux, le jeu pourrait encore prendre le PNG).
CARTES_PNG = [nom[:-4] + ".png" for nom in CARTES]
LICENCE_ELKE = {"elke_cartes_LICENSE.txt": "LICENSE.txt", "elke_cartes_README.txt": "README.txt"}
# Les cartes ne voyagent pas dans l'installateur : il les telecharge depuis
# xiom.be si la case est cochee, dans un dossier public : leur licence
# CC-BY-SA le permet. Depuis le 18/11 en DDS DXT1 (cartes_dds.py) : en PNG, le
# jeu agrandissait chaque carte en 8192 x 8192 RGBA (256 Mo) et calculait ses
# mipmaps a chaque ouverture. Depuis le 19/11 en puissance de 2 avec mipmaps,
# dans cartes/mipmaps/ : sans eux, les bords de region (1 pixel) devenaient
# des pointilles une fois la carte reduite. Les DDS du 18/11 restent dans
# cartes/ pour les installateurs 1.3.17 (ils en verifient l'empreinte).
SITE_CARTES = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/cartes/mipmaps")
URL_CARTES = "https://xiom.be/padui/cartes/mipmaps/"
# Le profil du jeu de Xiom : ses drapeaux sont partages (donnees/drapeaux.json).
PROFIL_XIOM = os.path.expanduser("~/.local/share/Ryzom/0")
PAQUET = os.path.join(ICI, "paquet")
# Les fichiers d'interface d'origine du jeu, sur lesquels l'installateur greffe
# les fenetres de PadUI quand la refonte est decochee : tires de gamedev.bnp.
GAMEDEV = os.path.expanduser("~/.local/share/Ryzom/ryzom_live/data/gamedev.bnp")
JEU = ["interaction.xml", "taskbar.xml", "map.xml", "inventory.xml"]

# Description des modules, dans l'ordre d'affichage. refonte : le module
# modifie la refonte PadUI des fenetres du jeu ; fenetres : les fenetres de
# PadUI qu'il modifie (padui_installeur/composants.py).
# "ajoute" (AAAAMMJJHHMM) : quand un module arrive dans l'installateur. A la
# reouverture, il est montre comme NOUVEAU a ceux qui ont installe avant.
MODULES = [
    {"id": "base", "nom": "PadUI 0.8.10 et correctifs", "obligatoire": True,
     "texte": "Le PadUI d'origine, avec ses bugs corrigés."},
    {"id": "environs", "nom": "Environs : rois et nommés", "fenetres": ["fen_environs"],
     "texte": "Catalogue des 425 rois et nommés, ciblage au clic et automatique, "
              "fenêtre redimensionnable."},
    {"id": "personnage", "nom": "Zoom de la fenêtre Personnage", "refonte": True,
     "texte": "Zoom sur les fenêtres : nom, tag PvP, jauges, compétences."},
    {"id": "cible", "nom": "Fenêtre Cible et radar", "refonte": True,
     "texte": "Zoom de la fenêtre Cible, niveau toujours affiché (270 pour un roi), "
              "nom en vert entre deux flèches sous le radar pour un roi ou un nommé "
              "(reconnu aussi grâce au catalogue d'Environs)."},
    {"id": "barre", "nom": "Barres d'objets et des poches épurées",
     "texte": "Barres d'objets et des poches plus propres : moins de texte, moins de décor."},
    {"id": "curseur", "nom": "Curseur du joueur sur la carte",
     "texte": "Flèche plus visible, couleur et taille au choix."},
    {"id": "carte", "nom": "Carte : pop de sources et pop rois/nommés",
     "texte": "La carte affiche en temps réel les sources qui pop, les nommés jusqu'à leur mort et les rois tout le temps."},
    {"id": "forage", "nom": "Forage de la Lune (fenêtre en jeu)",
     "texte": "Affichage en temps réel, dans une fenêtre, des MP XL et sup qui pop par région."},
    {"id": "deplacer", "nom": "Déplacement multiple d'objets",
     "texte": "Choisis plusieurs objets et déplace-les d'un coup : sac, appartement, hall de guilde, animaux. Commande /move."},
    {"id": "menu_lune", "nom": "Menu de la Lune",
     "texte": "La liste des mods, avec leur icône et leur nom : un clic ouvre le mod. Commande /menulune."},
    {"id": "actions", "nom": "Barre d'actions : vider, copier, coller",
     "texte": "Clic droit sur une case de la barre d'actions : vider, copier ou coller toute la barre."},
    {"id": "mappins", "nom": "Repères sur la carte (Map Pins)",
     "texte": "Gisements de la saison, téléporteurs, avant-postes, boss et nommés sur la carte. /pins off pour les cacher."},
    {"id": "mapview", "nom": "Zoom de la carte gardé (Map View)",
     "texte": "La carte garde son zoom quand tu te téléportes."},
    {"id": "winmemory", "nom": "Fenêtre Missions (Window Memory)",
     "texte": "Se souvient si la fenêtre Missions était ouverte."},
    {"id": "xpbar", "nom": "Barre d'expérience (XP Bar)", "ajoute": 202610222320,
     "texte": "Une petite fenêtre avec le niveau d'une compétence et sa progression : la dernière qui a "
              "gagné de l'expérience, ou celle que tu épingles. Commande /xpbar."},
    {"id": "craft", "nom": "Artisanat de la Lune",
     "texte": "Les meilleures recettes pour les caractéristiques voulues, mélanges de matériaux compris, "
              "affinées par une recherche approfondie. Commande /craft."},
    {"id": "reglages", "nom": "Système : fenêtres Forage de la Lune, Artisanat et Déplacement",
     "texte": "Dans les options, ajout de l'affichage des fenêtres Forage de la Lune, Artisanat et Déplacement multiple."},
    {"id": "cartes", "nom": "Cartes détaillées",
     "texte": "Des cartes plus précises de tous les continents."},
]

# Bloc de modification -> module : (fichier, numéro du bloc, module, texte
# attendu dans le bloc). Le texte attendu vérifie que la numérotation n'a pas
# bougé depuis la dernière mise à jour de cette table.
BLOCS = [

    ("interaction.xml", 1, "carte", "padui_sources.lua"),
    ("interaction.xml", 2, "cible", "TARGET:ZOOM"),
    ("interaction.xml", 3, "cible", "jauge_graph"),
    ("interaction.xml", 4, "cible", "TARGET:W_FULL"),
    ("interaction.xml", 5, "cible", "RyzomTargetDistance:resize"),
    ("interaction.xml", 6, "cible", "slot_force"),
    ("interaction.xml", 7, "cible", "impossible"),
    ("interaction.xml", 8, "cible", "target_tinfos"),
    ("interaction.xml", 9, "cible", "tag_1"),
    ("interaction.xml", 10, "environs", "PadUIMobs:target(29)"),
    ("inventory.xml", 1, "barre", "inv_hotbar"),
    ("map.xml", 1, "carte", "padui_leg_sup"),
    ("map.xml", 2, "curseur", "padui_player_pos.tga"),
    ("map.xml", 3, "curseur", "padui_player_pos.tga"),
    ("padui_items.lua", 1, "base", "NAMEID change"),
    ("padui_items.lua", 2, "base", "return index"),
    ("padui_items.lua", 3, "base", "return nil"),
    ("padui_items.lua", 4, "barre", "ROW_H=44"),
    ("padui_items.lua", 5, "barre", "ROW_H"),
    ("padui_items.lua", 6, "barre", "ROW_H"),
    ("padui_items.lua", 7, "barre", "ROW_H"),
    ("padui_items.lua", 8, "barre", "label.active=false"),
    ("padui_items.lua", 9, "base", "Recale le raccourci"),
    ("padui_items.lua", 10, "base", "ucstring"),
    ("padui_mob_catalog.lua", 1, "environs", "Aranakan"),
    ("padui_mobs.lua", 1, "environs", "MAX_ROWS"),
    ("padui_mobs.lua", 2, "environs", "M:fit(true)"),
    ("padui_mobs.lua", 3, "environs", "fullHeight"),
    ("padui_mobs.lua", 4, "environs", "MAX_ROWS"),
    ("padui_mobs.lua", 5, "environs", "i<SIZE"),
    ("padui_mobs.lua", 6, "environs", "function M:fit"),
    ("padui_mobs.lua", 7, "environs", "fenetre d'alerte"),
    ("padui_mobs.lua", 8, "environs", "autoTarget"),
    ("padui_mobs.lua", 9, "environs", "function M:aim"),
    ("padui_settings.lua", 1, "personnage", "updatePlayerBars"),
    ("padui_skill.lua", 1, "personnage", "back.w"),
] + [("player.lua", i, "personnage", "") for i in range(1, 8)] \
  + [("player.xml", i, "personnage", "") for i in range(1, 14)] \
  + [("target_distance.lua", i, "cible", "") for i in range(1, 4)]

# Fichiers entiers ajoutés par un module (padui_sources_data.lua n'en fait pas
# partie : il est fabriqué chez le joueur, d'après ses propres drapeaux).
FICHIERS = {
    "base": ["team_compact.lua", "macros.xml", "game_config.xml"],
    "carte": ["padui_sources.lua", "padui_mobmap.lua", "padui_source_supp.tga",
              "padui_source_xl.tga", "padui_nomme.tga", "padui_roi.tga",
              "padui_case_on.tga", "padui_case_off.tga"],
}

# Le mod Forage de la Lune (pour le Mod Loader d'Atys Workshop) : sa source
# est dans mods/lune_forage/ ; son releve (lune_forage_data.lua) est fabrique
# a l'installation.
for module, mod in (("forage", "lune_forage"), ("deplacer", "lune_deplacer"), ("menu_lune", "lune_menu"),
                    ("craft", "lune_craft"), ("beacon", "lune_balise"), ("usure", "lune_usure")):
    FICHIERS[module] = [f"mods/{mod}/" + n for n in sorted(os.listdir(os.path.join(ICI, "mods", mod)))
                        if n.endswith((".lua", ".tga"))]

CONTEXTE = 4  # lignes de contexte au plus, de chaque côté


def lignes(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        texte = f.read()
    # Les fichiers en jeu contiennent les blocs ecrits a la main (module
    # reglages) : ils sont defaits ici, la difference ne voit que le reste.
    if os.path.dirname(chemin) == MODIFIE:
        for bloc in [b for blocs in blocs_a_la_main(ORIGINE).values()
                     for b in blocs.get(os.path.basename(chemin), [])]:
            texte = texte.replace(bloc["nouveau"], bloc["ancien"])
    return texte.split("\n")


def blocs_du_fichier(nom):
    """Les blocs de modification d'un fichier, avec leur contexte sûr.

    Rend [(numéros des blocs bruts, {"ancien", "nouveau"})] : les blocs bruts
    proches qui vont au même module sont fusionnés en un seul.
    """
    a, b = lignes(os.path.join(ORIGINE, nom)), lignes(os.path.join(MODIFIE, nom))
    bruts = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
             if o[0] != "equal"]
    def module(k):
        regle = next((r for r in BLOCS if r[0] == nom and r[1] == k), None)
        if not regle:
            sys.exit(f"{nom} bloc {k} : aucun module dans la table BLOCS")
        return regle[2]
    ops = []  # [numéros, i1, i2, j1, j2]
    for k, (_tag, i1, i2, j1, j2) in enumerate(bruts, 1):
        if ops and module(ops[-1][0][-1]) == module(k) and i1 - ops[-1][2] <= 2 * CONTEXTE:
            ops[-1][0].append(k); ops[-1][2] = i2; ops[-1][4] = j2
        else:
            ops.append([[k], i1, i2, j1, j2])
    touchees = set()
    for _k, i1, i2, _j1, _j2 in ops:
        touchees.update(range(i1, i2))
    texte_a = "\n".join(a)
    resultat = []
    for numeros, i1, i2, j1, j2 in ops:
        # Contexte : seulement des lignes que personne ne modifie, et assez
        # pour que l'ancien texte soit unique dans le fichier d'origine.
        for n in range(0, CONTEXTE + 1):
            debut = i1
            while debut > 0 and i1 - debut < n and (debut - 1) not in touchees:
                debut -= 1
            fin = i2
            while fin < len(a) and fin - i2 < n and fin not in touchees:
                fin += 1
            ancien = "\n".join(a[debut:fin])
            if ancien and texte_a.count(ancien) == 1:
                break
        else:
            sys.exit(f"{nom} : bloc ligne {i1 + 1} impossible à rendre unique")
        nouveau = "\n".join(a[debut:i1] + b[j1:j2] + a[i2:fin])
        resultat.append((numeros, {"ancien": ancien, "nouveau": nouveau}))
    return resultat


def curseurs(dossier):
    """Variantes du curseur de la carte : flèche à contour noir, image 32×32."""
    from PIL import Image, ImageDraw
    couleurs = {"rouge": (255, 40, 30), "jaune": (255, 215, 20), "cyan": (40, 210, 240),
                "vert": (60, 225, 70), "blanc": (245, 245, 245)}
    # (demi-largeur, hauteur) de la flèche, en pixels ; l'originale fait 10×13.
    tailles = {"petit": (7.0, 18.0), "moyen": (7.5, 19.0), "grand": (12.0, 27.0)}
    os.makedirs(dossier, exist_ok=True)
    for c, rgb in couleurs.items():
        for t, (demi, haut) in tailles.items():
            f = 16
            im = Image.new("RGBA", (32 * f, 32 * f), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            haut_y, bas_y = 16 - haut / 2, 16 + haut / 2
            ep = max(1.2, haut / 9)

            def p(x, y):
                return (x * f, y * f)

            d.polygon([p(16, haut_y), p(16 + demi, bas_y), p(16, bas_y - haut * .24),
                       p(16 - demi, bas_y)], fill=(0, 0, 0, 255))
            d.polygon([p(16, haut_y + ep * 1.7), p(16 + demi - ep * 1.2, bas_y - ep * .7),
                       p(16, bas_y - haut * .24 - ep * .8), p(16 - demi + ep * 1.2, bas_y - ep * .7)],
                      fill=rgb + (255,))
            petit = im.resize((32, 32), Image.LANCZOS)
            petit.save(os.path.join(dossier, f"{c}_{t}.tga"))
            petit.resize((64, 64), Image.NEAREST).save(os.path.join(dossier, f"{c}_{t}.png"))
    return sorted(couleurs), list(tailles)


def cartes_du_site():
    """Prépare site-domaine/padui/cartes/ : licence et README d'Elke, et
    cartes.json (taille et empreinte de chaque fichier). Les cartes DDS sont
    faites à part par cartes_dds.py (le Pillow du système n'écrit pas le DXT) :
    ici on vérifie seulement qu'elles sont là."""
    import hashlib
    os.makedirs(SITE_CARTES, exist_ok=True)
    liste = []
    for nom in CARTES + list(LICENCE_ELKE):
        cible = os.path.join(SITE_CARTES, nom)
        if nom in LICENCE_ELKE:
            shutil.copy(os.path.join(ELKE, LICENCE_ELKE[nom]), cible)
        elif not os.path.isfile(cible):
            sys.exit(f"{nom} manque dans {SITE_CARTES} : lancer d'abord\n"
                     "~/jeu/ryzom/ryzom-textures-hd/.venv/bin/python ~/jeu/ryzom/padui/installeur/cartes_dds.py")
        with open(cible, "rb") as f:
            contenu = f.read()
        liste.append({"nom": nom, "taille": len(contenu), "sha256": hashlib.sha256(contenu).hexdigest()})
    with open(os.path.join(SITE_CARTES, "cartes.json"), "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=1)
    return liste


def donnees(dossier):
    """Relevé, gisements des Primes et catalogue, pour la carte."""
    sys.path.insert(0, os.path.join(XIOM, "zyroom-gtk"))
    from zyroom.gisements import GISEMENTS, LIBELLES
    os.makedirs(dossier, exist_ok=True)
    shutil.copy(os.path.join(XIOM, "donnees", "forage-releve-guilde.json"),
                os.path.join(dossier, "releve.json"))
    # Matière du relevé -> positions des gisements (rangées sous « supreme »,
    # voir meteo.positions_des_primes de ZyRoom).
    gis = {}
    for (famille_fr, matiere), couple in LIBELLES.items():
        pos = GISEMENTS.get(("supreme",) + couple, ((), ()))[1]
        gis.setdefault(matiere, {"famille": famille_fr, "positions": []})["positions"] += [
            list(p) for p in pos]
    with open(os.path.join(dossier, "gisements.json"), "w", encoding="utf-8") as f:
        json.dump(gis, f, ensure_ascii=False, indent=0)
    # Catalogue : nom -> roi ?
    texte = open(os.path.join(MODIFIE, "padui_mob_catalog.lua"), encoding="utf-8").read()
    cat = {m.group(1).replace("\\'", "'"): m.group(2) == "boss" for m in
           re.finditer(r"\[(?:'((?:[^'\\]|\\.)*)')\]=\{[^}]*kind='(\w+)'", texte)}
    with open(os.path.join(dossier, "catalogue.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=0)
    # Les drapeaux de Xiom partages aux Luneux, comme sur xiom.be/padui/drapeaux.json
    # (outils/padui-releve.py) : forage et rois/nommes seulement.
    sys.path.insert(0, ICI)
    from padui_installeur import moteur
    partages = moteur.drapeaux_a_partager(dossier, os.path.join(PROFIL_XIOM, "save", "landmarks_xiom.xml"))
    with open(os.path.join(dossier, "drapeaux.json"), "w", encoding="utf-8") as f:
        json.dump({"de": "Xiom", "drapeaux": partages}, f, ensure_ascii=False, separators=(",", ":"))
    return len(gis), len(cat)


def blocs_opacite():
    """Correctif du module base : la transparence de PadUI n'est appliquee aux
    fenetres du jeu que quand le joueur bouge son curseur. A chaque connexion,
    elle ecrasait l'opacite reglee fenetre par fenetre (clic droit), que le jeu
    garde pourtant dans save/interface_<perso>.icfg."""
    return {"padui_settings.lua": [
        {"ancien": " if not custom then return end\n"
                   " if tonumber(getDbProp('UI:SAVE:CONTAINER_ALPHA'))~=alpha then",
         "nouveau": " if not custom then return end\n"
                    " -- Modifie : seulement quand le joueur bouge le curseur Transparence,\n"
                    " -- jamais a la connexion : sinon l'opacite reglee fenetre par fenetre\n"
                    " -- (clic droit), gardee par le jeu, etait ecrasee a chaque fois.\n"
                    " if not S.transparencyChanged then return end\n"
                    " S.transparencyChanged=false\n"
                    " if tonumber(getDbProp('UI:SAVE:CONTAINER_ALPHA'))~=alpha then"},
        {"ancien": " if key=='TRANSPARENCY' then S.nativeWindowAlpha={} end",
         "nouveau": " if key=='TRANSPARENCY' then S.nativeWindowAlpha={};S.transparencyChanged=true end"},
    ]}


# Correctif du module base : les fonds des fenetres de tchat (tchat principal,
# infos systeme, messages prives, canaux...) suivent la transparence reglee
# dans PadUI. Ils sont poses dans des modeles, sans chemin fixe : le reglage,
# qui passe par les chemins de padui_style.lua, ne les atteignait pas et ils
# restaient sombres meme a 100 %. inherit_gc_alpha leur fait prendre l'opacite
# de leur fenetre, celle que le reglage change. Les espaces laisses sans fond
# (sous le titre, a cote de la barre de defilement, autour de la saisie) ont
# un fond qui la suit aussi.
MODELES_TCHAT = ("padui_chat_box", "padui_chat_box_mainchat", "chat_id", "clearable_chat_id",
                 "chat_no_eb_id", "filtered_chat_id", "main_chat_group", "system_info_id",
                 "contact_chat_friend", "around_me_id", "dynamic_chat_id", "padui_chat_edit")
GROUPE_SAISIE = ('<group id="#id" active="#active" posref="#posref" x="#x" y="#y" posparent="#posparent" '
                 'child_resize_h="#child_resize_h" child_resize_hmargin="#child_resize_hmargin" '
                 'sizeref="#sizeref" w="#w" h="#h" render_layer="#render_layer">')
FOND_PADUI = ('<view type="bitmap" id="padui_fond" posref="{}" sizeref="hw" w="{}" h="0" texture="blank.tga" '
              'scale="true" global_color="false" inherit_gc_alpha="true" color="12 18 24 235" render_layer="-2" />')


def blocs_tchat(origine, modules):
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    blocs = []
    for nom in MODELES_TCHAT:
        debut = ix.index(f'<template name="{nom}"')
        modele = ix[debut:ix.index("</template>", debut)]
        neuf = modele.replace('<view type="bitmap" id="padui_back" ', '<view type="bitmap" id="padui_back" inherit_gc_alpha="true" ')
        if nom.startswith("padui_chat_box"):
            noir = re.search(r'<group id="black" [^>]*>', neuf).group(0)
            neuf = neuf.replace(noir, FOND_PADUI.format("TL TL", "0") + noir, 1)
        if nom == "padui_chat_edit":
            # A droite comme la zone de saisie, et 10 px plus large : le vide a sa gauche.
            neuf = neuf.replace(GROUPE_SAISIE, GROUPE_SAISIE + FOND_PADUI.format("TR TR", "10"), 1)
        if neuf != modele:
            blocs.append(_bloc(ix, modele, neuf))
    # La carte : 6 px sans fond sous son bandeau, au-dessus de map_content.
    carte = _texte_courant(origine, modules, "map.xml", ["base"])
    contenu = '<group id="content" x="0" y="0" h="0" posref="TL TL">'
    style = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    ligne = ' {"ui:interface:map:content:map_content:padui_back","background","12 18 24",235},\n'
    return {"interaction.xml": blocs,
            "map.xml": [_bloc(carte, contenu, contenu + '\n      <view type="bitmap" id="padui_fond" posref="TL TL" '
                              'texture="blank.tga" scale="true" global_color="false" sizeref="wh" w="0" h="0" '
                              'color="12 18 24 235" render_layer="-2" />')],
            "padui_style.lua": [_bloc(style, ligne, ligne + ' {"ui:interface:map:content:padui_fond","background","12 18 24",235},\n')]}


def blocs_inventaire():
    """Correctif du module base : l'inventaire compact perd le bouton invisible
    pose sur la barre de volume, qui ouvrait l'inventaire sans pouvoir le
    refermer. Restent la barre, Esquive/Parade et l'humidite."""
    bouton = ('<ctrl type="button" id="open_inventory" button_type="push_button" posref="TL TL" '
              'w="198" h="20" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" '
              'color="0 0 0 0" col_pushed="0 0 0 0" col_over="255 255 255 18" onclick_l="lua" '
              'params_l="RyzomInventoryCompact:open()" />')
    return {"interaction.xml": [
        {"ancien": bouton,
         "nouveau": "<!-- Retire : le bouton invisible qui ouvrait l'inventaire sans pouvoir le refermer. -->"},
    ]}


def blocs_a_la_main(origine):
    """Les blocs ecrits a la main, par module : ils s'ajoutent a ceux que la
    difference avec les fichiers en jeu donne."""
    base = blocs_opacite()
    for nom, liste in blocs_inventaire().items():
        base.setdefault(nom, []).extend(liste)
    return {"base": base, "reglages": blocs_reglages(origine)}


# Les bulles des cases de la page Fenetres des reglages, dans l'ordre de
# S.windows (padui_settings.lua).
BULLES_FENETRES = (
    "Affiche la fenêtre compacte de l’équipe.",
    "Affiche l’encombrement du sac.",
    "Affiche la barre d’objets de PadUI.",
    "Allume PadAuras : les effets en cours sur toi et leur durée.",
    "Affiche la fenêtre de ton personnage : vie, sève, endurance, concentration.",
    "Affiche la fenêtre de la cible.",
    "Affiche les minuteurs de PadUI.",
    "Affiche la fenêtre Forage de la Lune (/lune).",
    "Affiche la fenêtre Artisanat de la Lune (/craft).",
    "Affiche la fenêtre Déplacement multiple (/move).",
    "Affiche la barre d’expérience (/xpbar).",
    "Allume Résistances : la fenêtre s’ouvre seule quand ta cible résiste à quelque chose.",
    "Affiche le bandeau radar en haut de l’écran.",
    "Affiche la fenêtre Suivi des récoltes (Harvest Tracker).",
    "Affiche le Menu de la Lune.",
    "Affiche la fenêtre Balises.",
    "Zig Rappel : range tout seul tes Zigs dans le sac quand tu quittes, te téléportes, "
    "changes de région ou entres dans ton appartement ou le hall de guilde.",
    "Zig Rappel : range un Zig dans le sac dès qu’il s’éloigne à plus de 70 m de toi.",
)


def blocs_reglages(origine):
    """Les blocs du module reglages, ecrits a la main sur les fichiers de PadUI
    d'origine : trois cases de plus dans la page Fenetres des reglages
    (window8 a cote de window7, window9 et window10 dessous), la partie Equipe
    de la page descendue d'une ligne (36 px) pour leur faire place."""
    with open(os.path.join(origine, "interaction.xml"), encoding="utf-8") as f:
        interaction = f.read()
    # La partie Equipe : du texte "self_text" au dernier bouton de tri.
    debut = interaction.index('<view type="text" id="self_text"')
    fin = interaction.index('params_l="PadUISettings:sort(\'missing\')" />') + len('params_l="PadUISettings:sort(\'missing\')" />')
    equipe = interaction[debut:fin]
    descendue = re.sub(r'( y=")(-\d+)(")', lambda m: f'{m.group(1)}{int(m.group(2)) - 36}{m.group(3)}', equipe)

    def case(n, x, y):
        return (f'<view type="bitmap" id="window{n}_back" posref="TL TL" x="{x}" y="{y}" w="164" h="30" '
                'texture="blank.tga" scale="true" color="35 45 53 220" global_color="false" render_layer="-1" />'
                f'<view type="text" id="window{n}_text" posref="TL TL" x="{x + 5}" y="{y - 5}" hardtext="" '
                'fontsize="10" line_maxw="154" multi_line="false" color="245 235 210 255" shadow="true" '
                'global_color="false" />'
                f'<ctrl type="button" id="window{n}" posref="TL TL" x="{x}" y="{y}" w="164" h="30" '
                'button_type="push_button" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" '
                'tx_over="blank.tga" color="0 0 0 0" col_pushed="0 0 0 0" col_over="110 235 225 40" '
                f'onclick_l="lua" params_l="PadUISettings:toggleWindow({n})" />')
    septieme = 'params_l="PadUISettings:toggleWindow(7)" />'
    return {
        "interaction.xml": [
            {"ancien": equipe, "nouveau": descendue},
            {"ancien": septieme, "nouveau": septieme + case(8, 171, -132) + case(9, 0, -168)
             + case(10, 171, -168)},
        ],
        "padui_settings.lua": [
            {"ancien": " {'padui_timers','PADUI_TIMERS','timers'}\n}",
             "nouveau": " {'padui_timers','PADUI_TIMERS','timers'},\n"
                        " -- Ajout : les fenetres des mods (Mod Loader), libelle en 4e place.\n"
                        " {'lune_forage_main','LUNE_FORAGE','lune','Forage de la Lune'},\n"
                        " {'craft_main','CRAFT','craft','Artisanat'},\n"
                        " {'lune_deplacer_main','LUNE_DEPLACER','deplacer','Déplacement'}\n}"},
            {"ancien": "..t[spec[3]])", "nouveau": "..(t[spec[3]] or spec[4]))"},
        ],
    }


# Les lieux du jeu : contours des continents, regions et lieux-dits
# (lmconts.packed, a cote des archives du client) et leurs noms francais
# (place_words_fr.txt de gamedev.bnp). La fenetre Environs s'en sert pour dire
# ou est un roi quand on l'annonce.
LMCONTS = os.path.expanduser("~/.local/share/Ryzom/ryzom_live/data/lmconts.packed")
# Types de repere de lmconts : 0 capitale, 1 village, 2 avant-poste, 4 region,
# 5 lieu-dit (3 ecurie et 6 rue ne servent pas ici).
LIEUX_TYPES = (0, 1, 2, 5)


def lire_bnp(chemin, nom):
    """Un fichier d'une archive .bnp (meme format que fichiers_du_jeu)."""
    import struct
    with open(chemin, "rb") as f:
        f.seek(-4, 2)
        f.seek(struct.unpack("<I", f.read(4))[0])
        for _ in range(struct.unpack("<I", f.read(4))[0]):
            n = f.read(f.read(1)[0]).decode("latin-1")
            taille, debut = struct.unpack("<II", f.read(8))
            if n == nom:
                f.seek(debut)
                return f.read(taille)
    raise KeyError(nom)


def lire_lmconts(chemin):
    """[(continent, contour, [(type, identifiant, x, y, contour)])]. Format NeL :
    un octet de version, le nombre de continents ; par continent son nom, son
    contour, sa position, puis ses reperes (version, type, position, contour,
    nom). Un contour : 12 octets d'en-tete, le nombre de points, puis par point
    x, y, z en flottants et un octet."""
    import struct
    with open(chemin, "rb") as f:
        d = f.read()
    p = [0]

    def lit(fmt):
        v = struct.unpack_from(fmt, d, p[0])
        p[0] += struct.calcsize(fmt)
        return v

    def nom():
        n = lit("<I")[0]
        p[0] += n
        return d[p[0] - n:p[0]].decode("latin-1")

    def contour():
        p[0] += 12
        points = []
        for _ in range(lit("<I")[0]):
            points.append(lit("<ff"))
            p[0] += 5
        return points
    lit("<B")
    continents = []
    for _ in range(lit("<I")[0]):
        cont = nom()
        zone = contour()
        lit("<ff")
        reperes = []
        for _ in range(lit("<I")[0]):
            lit("<B")
            t = lit("<I")[0]
            x, y = lit("<ff")
            z = contour()
            reperes.append((t, nom(), x, y, z))
        continents.append((cont, zone, reperes))
    return continents


def simplifier(points, tolerance):
    """Un contour ferme avec moins de points (Douglas-Peucker) : aucun point
    retire n'est a plus de tolerance metres du trace garde."""
    if len(points) <= 4:
        return points

    def ecart(p, a, b):
        (x, y), (x1, y1), (x2, y2) = p, a, b
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** .5
        return abs(dy * x - dx * y + x2 * y1 - y2 * x1) / n if n else ((x - x1) ** 2 + (y - y1) ** 2) ** .5

    def dp(pts):
        if len(pts) < 3:
            return pts
        i, d = max(((i, ecart(pts[i], pts[0], pts[-1])) for i in range(1, len(pts) - 1)), key=lambda c: c[1])
        if d <= tolerance:
            return [pts[0], pts[-1]]
        return dp(pts[:i + 1])[:-1] + dp(pts[i:])
    # Coupe en deux au point le plus loin du premier, pour un contour ferme.
    loin = max(range(len(points)), key=lambda i: (points[i][0] - points[0][0]) ** 2 + (points[i][1] - points[0][1]) ** 2)
    garde = dp(points[:loin + 1])[:-1] + dp(points[loin:] + [points[0]])[:-1]
    return garde if len(garde) >= 3 else points


def lieux_lua():
    """padui_lieux : la table Lua PadUILieux, a la fin de padui_mobs.lua."""
    fr = {}
    for ligne in lire_bnp(GAMEDEV, "place_words_fr.txt").decode("utf-8-sig").splitlines():
        c = ligne.split("\t")
        if len(c) > 2:
            fr[c[1]] = c[2]

    def lua(t):
        return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def pts(z):
        return "{" + ",".join(f"{round(x)},{round(y)}" for x, y in simplifier(z, 10)) + "}"
    conts, regions, lieux = [], [], []
    for cont, zone, reperes in lire_lmconts(LMCONTS):
        nom = fr.get("continent_" + cont)
        if not nom or cont.startswith(("r2_", "indoors", "testroom")) or len(zone) < 3:
            continue
        conts.append(f" {{n={lua(nom)},z={pts(zone)}}},")
        for t, ident, x, y, z in reperes:
            if ident not in fr:
                continue
            if t == 4 and len(z) >= 3:
                regions.append(f" {{n={lua(fr[ident])},z={pts(z)}}},")
            elif t in LIEUX_TYPES:
                contour = pts(z) if len(z) >= 3 else "{}"
                lieux.append(f" {{n={lua(fr[ident])},x={round(x)},y={round(y)},z={contour}}},")
    return ("\n-- Ajout : les lieux du jeu (lmconts.packed et place_words_fr.txt du client),\n"
            "-- pour dire ou est un roi. Fabrique par construire.py, ne pas modifier.\n"
            "PadUILieux={\ncontinents={\n" + "\n".join(conts) + "\n},\nregions={\n" + "\n".join(regions)
            + "\n},\nlieux={\n" + "\n".join(lieux) + "\n}}\n")


# ------------------------------------------------------------ ajouts de la Lune
# Ecrits a la main sur le texte que donnent les blocs deja en place (le
# socle, puis ceux du module) : flèche de la cible, annonce des rois dans
# Environs, barre d'objets de 16 cases.

def fleches(dossier):
    """16 fleches blanches a contour sombre, 14 x 14 : padui_fleche_00 pointe
    vers le haut, chacune tourne de 22,5 degres de plus vers la gauche (sens
    trigonometrique, comme l'angle que calcule target_distance.lua)."""
    import math
    from PIL import Image, ImageDraw
    os.makedirs(dossier, exist_ok=True)
    noms = []
    f, taille = 16, 14
    for k in range(16):
        im = Image.new("RGBA", (taille * f, taille * f), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        a = math.radians(22.5 * k)
        c = taille * f / 2

        def p(x, y):
            # (x, y) dans un repere ou y monte ; tourne de a, puis en pixels
            xr, yr = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
            return (c + xr * f, c - yr * f)
        exterieur = [p(0, 6.6), p(5, 0.6), p(1.8, 0.6), p(1.8, -6.4), p(-1.8, -6.4), p(-1.8, 0.6), p(-5, 0.6)]
        interieur = [p(0, 5), p(3.3, 1.5), p(0.9, 1.5), p(0.9, -5.5), p(-0.9, -5.5), p(-0.9, 1.5), p(-3.3, 1.5)]
        d.polygon(exterieur, fill=(10, 14, 18, 255))
        d.polygon(interieur, fill=(255, 255, 255, 255))
        nom = f"padui_fleche_{k:02d}.tga"
        im.resize((taille, taille), Image.LANCZOS).save(os.path.join(dossier, nom))
        noms.append(nom)
    return noms


def punaise(dossier, taille=32):
    """L'icone de Map Pins dans le menu des mods : une punaise verte
    (lune_punaise.tga), dessinee 4 fois plus grande puis reduite."""
    from PIL import Image, ImageDraw
    f = 4
    im = Image.new("RGBA", (taille * f, taille * f), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = taille * f / 32
    contour, vert, clair = (10, 30, 12, 255), (40, 180, 60, 255), (150, 240, 150, 255)
    # La pointe, puis le corps (un disque sur un col), puis un reflet.
    d.polygon([(15 * s, 18 * s), (17 * s, 18 * s), (16.4 * s, 31 * s), (15.6 * s, 31 * s)], fill=(200, 205, 210, 255))
    d.rounded_rectangle([11 * s, 13 * s, 21 * s, 19 * s], radius=2 * s, fill=vert, outline=contour, width=int(s))
    d.ellipse([6 * s, 1 * s, 26 * s, 15 * s], fill=vert, outline=contour, width=int(1.2 * s))
    d.ellipse([10 * s, 3.5 * s, 16 * s, 7.5 * s], fill=clair)
    im.resize((taille, taille), Image.LANCZOS).save(os.path.join(dossier, "lune_punaise.tga"))
    return "lune_punaise.tga"


def oeil(dossier, taille=32):
    """L'oeil de la case de la cible (padui_oeil.tga) : l'emoji oeil dans une
    bulle, rendu par la police Noto Color Emoji, centre sur fond transparent."""
    from PIL import Image, ImageDraw, ImageFont
    police = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((8, 8), "\U0001F441️‍\U0001F5E8️", font=police, embedded_color=True)
    im = im.crop(im.getbbox())
    cote = max(im.size)
    carre = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    carre.paste(im, ((cote - im.width) // 2, (cote - im.height) // 2))
    carre.resize((taille, taille), Image.LANCZOS).save(os.path.join(dossier, "padui_oeil.tga"))
    return "padui_oeil.tga"


def _texte_courant(origine, modules, nom, ids):
    """Le texte de nom une fois appliques les blocs de ces modules, dans
    l'ordre (comme moteur.fabriquer)."""
    with open(os.path.join(origine, nom), encoding="utf-8", errors="surrogateescape", newline="") as f:
        texte = f.read()
    for i in ids:
        for b in modules[i]["blocs"].get(nom, []):
            if texte.count(b["ancien"]) != 1:
                sys.exit(f"{nom} : un bloc de {i} ne s'applique pas")
            texte = texte.replace(b["ancien"], b["nouveau"])
    return texte


def _bloc(texte, ancien, nouveau):
    if texte.count(ancien) != 1:
        sys.exit(f"ajout de la Lune : {ancien[:70]!r} trouve {texte.count(ancien)} fois")
    return {"ancien": ancien, "nouveau": nouveau}


# Le code d'Environs pour annoncer une creature (place avant M:start).
ANNONCE_LUA = """-- Ajout : annoncer un roi ou un nomme dans le canal de guilde (mode 3) ou
-- d'equipe (mode 2), avec son niveau et le lieu ou l'on est (PadUILieux, en
-- fin de fichier).
local function dedans(z,x,y)
 local n=#z;if n<6 then return false end
 local oui,j=false,n-1
 for i=1,n,2 do
  local xi,yi,xj,yj=z[i],z[i+1],z[j],z[j+1]
  if (yi>y)~=(yj>y) and x<(xj-xi)*(y-yi)/(yj-yi)+xi then oui=not oui end
  j=i
 end
 return oui
end
function M:where()
 local ok,x,y=pcall(getPlayerPos)
 if not ok or type(x)~='number' or type(y)~='number' or not PadUILieux then return {} end
 local L,out=PadUILieux,{}
 for _,c in ipairs(L.continents) do if dedans(c.z,x,y) then out[#out+1]=c.n break end end
 for _,r in ipairs(L.regions) do if dedans(r.z,x,y) then if r.n~=out[1] then out[#out+1]=r.n end break end end
 local proche,ecart
 for _,l in ipairs(L.lieux) do
  if dedans(l.z,x,y) then out[#out+1]=l.n return out end
  local d=(l.x-x)^2+(l.y-y)^2
  if not ecart or d<ecart then proche,ecart=l,d end
 end
 -- Hors de tout lieu-dit : le plus proche, a moins de 600 m.
 if proche and ecart<360000 then out[#out+1]='près de '..proche.n end
 return out
end
function M:inTeam()
 for i=0,7 do if db('SERVER:GROUP:'..i..':PRESENT')~=0 then return true end end
 return false
end
function M:announce(index,mode)
 local entry=(M.rows or {})[(M.page or 0)*SIZE+index+1]
 if not entry or not entry.name then return end
 local quoi=entry.kind=='boss' and 'roi ' or (entry.kind=='named' and 'nommé ' or '')
 local parts={quoi..entry.name,'niv '..(entry.level and tostring(entry.level) or '?')}
 for _,lieu in ipairs(M:where()) do parts[#parts+1]=lieu end
 local message=table.concat(parts,', '):gsub('|','/')
 pcall(runAH,nil,'talk','mode='..mode..'|text='..message)
end
"""


def blocs_case_reperes(origine, modules):
    """Map Pins : la case Reperes du haut de la carte (module mappins)."""
    # Ils couvrent les drapeaux de forage : un clic les cache tous.
    # Map Pins 0.13.0 n'a plus d'interrupteur general (toggleEnabled) : la case
    # fait comme son bouton Tout selectionner / Tout deselectionner (06/11).
    carte = _texte_courant(origine, modules, "map.xml", ["base", "mappins"])
    evenements = re.search(r'<view type="text" id="events" [^>]*/>', carte).group(0)
    return {"map.xml": [_bloc(carte, evenements, evenements + (
        '\n        <ctrl type="button" id="lune_pins" button_type="toggle_button" posref="TR TR" x="-62" y="-2" '
        'pushed="true" tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga" '
        'color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0" global_color="false" '
        'tooltip="Afficher ou cacher les repères de Map Pins" '
        'onclick_l="lua" params_l="if MapPins and MapPins.selectAll then MapPins:selectAll(not MapPins:allOn()) end" />'
        '\n        <view type="text" id="lune_pins_text" posparent="lune_pins" posref="MR ML" x="4" y="-1" '
        'color="245 235 210 255" fontsize="11" shadow="true" hardtext="Repères" global_color="false" />'))]}


# Relais des munitions (les grenades en sont, demande de Yamaa) : une case
# dont la qualite manque passe a la meme munition de la qualite la plus proche.
RELAIS_LUA = """-- Ajout : une munition (les grenades en sont) dont la qualite manque passe a
-- la meme munition de la qualite la plus proche. Le raccourci garde la
-- sienne et y revient des qu'elle est de nouveau dans le sac.
function Q:relay(ref,cache)
 Q.families=Q.families or {}
 if Q.families[ref.SHEET]==nil then Q.families[ref.SHEET]=Q:family(ref.SHEET) end
 if Q.families[ref.SHEET]~="AMMO" then return nil end
 local best,bestQ,gap=nil,nil,nil
 for index=0,Q:bagSize()-1 do
  local path=BAG..index..":"
  if db(path.."SHEET",cache)==ref.SHEET and db(path.."QUANTITY",cache)>0 then
   local q=db(path.."QUALITY",cache)
   local d=math.abs(q-ref.QUALITY)
   -- A ecart egal, la plus haute qualite.
   if not gap or d<gap or (d==gap and q>bestQ) then best,bestQ,gap=index,q,d end
  end
 end
 return best
end"""


# Le clic droit sur un membre de l'equipe : Nommer chef d'equipe, comme le menu
# d'equipe du jeu (team_member_menu : commande "a setTeamLeader <n>", n la place
# du membre, celle de SERVER:GROUP:<n>), visible seulement pour le chef.
MENU_CHEF = ('    <action id="leader" name="uimSetTeamLeader" handler="lua" '
             'params="RyzomTeamUI:menuAction(\'leader\')" icon="r2_toolbar_group_small.tga" />\n')
LIEN_CHEF = ('<link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" '
             'target="ui:interface:team_compact_menu:leader:active" />')
ACTION_CHEF = ("-- Ajout : nommer chef d'equipe, comme le menu d'equipe du jeu.\n"
               "function T:makeLeader(m)\n"
               " if not m.self and m.index then pcall(runCommand,'a','setTeamLeader',tostring(m.index)) end\n"
               "end\n")


def menu_chef_equipe(chemin):
    """team_compact.lua (copie du paquet) : l'action leader du menu."""
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        texte = f.read()
    if "function T:makeLeader(m)" in texte:
        return
    ancien = " elseif action=='trade' and not m.self and T:selectMember(m) then runAH(nil,'context_exchange','') end\nend\n"
    if texte.count(ancien) != 1:
        sys.exit("team_compact.lua : menuAction introuvable")
    texte = texte.replace(ancien, " elseif action=='trade' and not m.self and T:selectMember(m) then runAH(nil,'context_exchange','')\n"
                          " elseif action=='leader' then T:makeLeader(m) end\nend\n" + ACTION_CHEF)
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def blocs_chef(origine, modules):
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    echange = re.search(r'<action id="trade" name="uimGcmExchange" handler="lua" params="RyzomTeamUI:menuAction\(\'trade\'\)" icon="ico_exchange.tga" />\n', ix).group(0)
    fin_menu = echange + "  </group>"
    return {"interaction.xml": [_bloc(ix, fin_menu, echange + MENU_CHEF + "  </group>\n  " + LIEN_CHEF)]}


def blocs_correctifs(origine, modules):
    """Correctifs demandes par Deborat (22/10) : {module: {fichier: [blocs]}}."""
    out = {"base": {}, "environs": {}}
    # 1. Barre d'objets : la charge de seve d'une arme (champ ENCHANT) change
    # en jeu ; l'arme rechargee n'etait plus reconnue (le 0 rouge).
    it = _texte_courant(origine, modules, "padui_items.lua", ["base"])
    out["base"]["padui_items.lua"] = [
        _bloc(it, "function Q:matches(ref, index, ignoreNameId, cache)\n",
              "function Q:matches(ref, index, ignoreNameId, cache, ignoreEnchant)\n"),
        _bloc(it, '  if not (ignoreNameId and field=="NAMEID") and db(path..field,cache) ~= ref[field] then return false end',
              '  if not (ignoreNameId and field=="NAMEID") and not (ignoreEnchant and field=="ENCHANT")\n'
              '   and db(path..field,cache) ~= ref[field] then return false end'),
        _bloc(it, "  if Q:matches(ref,index,true,cache) then return index end\n end\n return nil\nend",
              "  if Q:matches(ref,index,true,cache) then return index end\n end\n"
              " -- Ajout : la meme arme, sa charge de seve (ENCHANT) ayant change.\n"
              " for index=0,Q:bagSize()-1 do\n"
              "  if Q:matches(ref,index,true,cache,true) then return index end\n end\n"
              " return Q:relay(ref,cache)\nend\n" + RELAIS_LUA),
        _bloc(it, " control.sheet=BAG..index\n return control,index",
              " -- Ajout : la charge de seve retrouvee devient celle du raccourci.\n"
              " if db(SAVE..slot..\":ENCHANT\")~=db(BAG..index..\":ENCHANT\") then\n"
              "  setDbProp(SAVE..slot..\":ENCHANT\",db(BAG..index..\":ENCHANT\"))\n end\n"
              " control.sheet=BAG..index\n return control,index"),
    ]
    # 3. Environs : le ciblage automatique devient une case, decochee par defaut.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    variable = '<variable entry="UI:SAVE:PADUI:MOBS:COMPACT" type="sint32" value="0" />'
    titre = re.search(r'<view type="text" id="title" posref="TL TL" x="8" y="-3" fontsize="11" line_maxw="330" '
                      r'multi_line="false" hardtext="[^"]*" [^>]*/>', ix[ix.index('id="padui_mobs"'):]).group(0)
    out["environs"]["interaction.xml"] = [
        _bloc(ix, variable, variable + '\n  <variable entry="UI:SAVE:PADUI:MOBS:AUTO" type="sint32" value="0" />'),
        _bloc(ix, titre, titre.replace('line_maxw="330"', 'line_maxw="210"')
              + '<ctrl type="button" id="auto" button_type="toggle_button" posref="TL TL" x="226" y="-3" w="14" h="14" '
                'scale="true" tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga" '
                'color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0" global_color="false" '
                'tooltip="Cibler tout seul chaque nouveau roi ou nommé" tooltip_parent="win" '
                'onclick_l="lua" params_l="PadUIMobs:toggleAuto()" />'
                '<view type="text" id="auto_text" posparent="auto" posref="MR ML" x="4" y="0" fontsize="10" '
                'hardtext="" color="245 235 210 255" shadow="true" global_color="false" />'),
    ]
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    out["environs"]["padui_mobs.lua"] = [
        _bloc(mobs, " M.present=present\n if not new or not new.name or new.name=='' then return end",
              " M.present=present\n"
              " -- Ajout : seulement si la case Ciblage auto est cochee.\n"
              " if db('UI:SAVE:PADUI:MOBS:AUTO')~=1 then return end\n"
              " if not new or not new.name or new.name=='' then return end"),
        _bloc(mobs, " local title=getUI(ROOT..':header_opened:title');if title then title.hardtext=w.title;"
                    "title.color=PadUI:accent() end\n",
              " local title=getUI(ROOT..':header_opened:title');if title then title.hardtext=w.title;"
              "title.color=PadUI:accent() end\n"
              " -- Ajout : la case Ciblage auto.\n"
              " local auto=getUI(ROOT..':header_opened:auto');if auto then auto.pushed=db('UI:SAVE:PADUI:MOBS:AUTO')==1 end\n"
              " local text_auto=({fr='Ciblage auto',de='Auto-Ziel',en='Auto target'})[PadUI:language()] or 'Auto target'\n"
              " local label=getUI(ROOT..':header_opened:auto_text');if label and label.hardtext~=text_auto then label.hardtext=text_auto end\n"),
        _bloc(mobs, "function M:start()\n",
              "function M:toggleAuto()\n setDbProp('UI:SAVE:PADUI:MOBS:AUTO',db('UI:SAVE:PADUI:MOBS:AUTO')==1 and 0 or 1)\n"
              " M:render()\nend\nfunction M:start()\n"),
    ]
    return out


# 4. Equipe : la poignee qui deplace une fenetre de membre passe de 8 a 14 px
# (Deborat ne la trouvait pas). team_compact.lua est copie tel quel du jeu de
# Ludo ; la retouche se fait sur la copie du paquet.
POIGNEE = ("-- Leave exactly one 8..12 px square uncovered by deeper target buttons.",
           " local size=math.max(8,round(8*T.scale))",
           "-- Modifie : poignee de 14 px (8 avant), trop petite pour etre trouvee.",
           " local size=math.max(14,round(14*T.scale))")


def poignee_equipe(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        texte = f.read()
    if POIGNEE[3] in texte:
        return
    for ancien in POIGNEE[:2]:
        if texte.count(ancien) != 1:
            sys.exit(f"team_compact.lua : {ancien!r} introuvable")
    texte = texte.replace(POIGNEE[0], POIGNEE[2]).replace(POIGNEE[1], POIGNEE[3])
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def blocs_barre(origine, modules):
    """Barre d'objets : 32 cases en quatre barres de 8 ; une seule se voit, la
    molette passe de l'une a l'autre, comme les barres d'actions du jeu."""
    out = {}
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "barre"])
    variables = "".join(f'\n  <variable entry="UI:{z}:PADUI:ITEMS:{k}:{c}" type="sint32" value="{1 if c == "PREREQUISIT_VALID" else 0}" />'
                        for k in range(9, CASES + 1)
                        for z, champs in (("SAVE", ("SHEET", "QUALITY", "USER_COLOR", "CHARAC_BUFFS", "NAMEID", "ENCHANT", "INDEX")),
                                          ("TEMP", ("SHEET", "QUALITY", "USER_COLOR", "CHARAC_BUFFS", "NAMEID", "ENCHANT", "QUANTITY", "PREREQUISIT_VALID", "WORNED")))
                        for c in champs)
    variables += '\n  <variable entry="UI:SAVE:PADUI:ITEMS_PAGE" type="sint32" value="0" />'
    derniere = '<variable entry="UI:TEMP:PADUI:ITEMS:8:WORNED" type="sint32" value="0" />'
    case8 = re.search(r'<ctrl type="sheet" nature="item" id="item8" [^>]*/>\s*<view type="text" id="empty8" [^>]*/>\s*<view type="text" id="missing8" [^>]*/>', ix).group(0)
    label8 = re.search(r'<view type="text" id="label8" [^>]*/>', ix).group(0)

    def numero(texte, k):
        texte = re.sub(r'(id="(?:item|empty|missing|label))8"', rf'\g<1>{k}"', texte)
        texte = texte.replace("PADUI:ITEMS:8", f"PADUI:ITEMS:{k}").replace("(8", f"({k}")
        # La place de depart ; layout() la recalcule de toute facon.
        return re.sub(r' x="(\d+)"', lambda m: f' x="{int(m.group(1)) + 46 * (k - 8)}"', texte)
    out["interaction.xml"] = [
        _bloc(ix, derniere, derniere + variables),
        _bloc(ix, case8, case8 + "".join("\n      " + numero(case8, k) for k in range(9, CASES + 1))
              + '\n      <view type="text" id="page" posref="TR TR" x="-2" y="0" fontsize="9" shadow="true" '
                'color="150 165 175 255" global_color="false" hardtext="1" render_layer="3" />'
              # La molette : seul un groupe group_wheel la recoit (on_wheel_up sur un
              # groupe ordinaire est ignore). Il couvre la barre ; les cases, traitees
              # avant les sous-groupes, gardent leurs clics.
              + '\n      <group id="molette" type="group_wheel" posref="TL TL" sizeref="wh" w="0" h="0" '
                'on_wheel_up="lua" on_wheel_up_params="PadUIQuickbar:turn(-1)" '
                'on_wheel_down="lua" on_wheel_down_params="PadUIQuickbar:turn(1)" />'),
        _bloc(ix, label8, label8 + "".join(numero(label8, k) for k in range(9, CASES + 1))),
    ]
    it = _texte_courant(origine, modules, "padui_items.lua", ["base", "barre"])
    out["padui_items.lua"] = [
        _bloc(it, "Q.count = 8\n",
              "-- Modifie : 32 cases en quatre barres de 8 ; une seule se voit (Q.page),\n"
              f"-- la molette passe de l'une a l'autre.\nQ.count = {CASES}\nQ.perPage = 8\n"),
        # La mise en page ne connait que les 8 cases visibles.
        _bloc(it, "  columns=math.max(1,math.min(Q.count,math.floor((width-10)/46)))\n  rows=math.ceil(Q.count/columns)",
              "  columns=math.max(1,math.min(Q.perPage,math.floor((width-10)/46)))\n  rows=math.ceil(Q.perPage/columns)"),
        _bloc(it, "  rows=math.max(1,math.min(Q.count,math.floor((height-16)/ROW_H)))\n  columns=math.ceil(Q.count/rows)\n"
                  " else rows=math.ceil(Q.count/columns) end",
              "  rows=math.max(1,math.min(Q.perPage,math.floor((height-16)/ROW_H)))\n  columns=math.ceil(Q.perPage/rows)\n"
              " else rows=math.ceil(Q.perPage/columns) end"),
        _bloc(it, " if Q.appliedLayout==mode and Q.appliedColumns==columns and Q.appliedRows==rows",
              " if Q.appliedPage==Q:page() and Q.appliedLayout==mode and Q.appliedColumns==columns and Q.appliedRows==rows"),
        _bloc(it, " Q.appliedLayout=mode;Q.appliedColumns=columns;Q.appliedRows=rows\n",
              " Q.appliedLayout=mode;Q.appliedColumns=columns;Q.appliedRows=rows;Q.appliedPage=Q:page()\n"
              " local numero=getUI(ROOT..\":content:page\");if numero then numero.hardtext=tostring(Q:page()) end\n"),
        _bloc(it, " for slot=1,Q.count do\n  local column=mode==2 and math.floor((slot-1)/rows) or ((slot-1)%columns)\n"
                  "  local row=mode==2 and ((slot-1)%rows) or math.floor((slot-1)/columns)\n",
              " for slot=1,Q.count do\n  -- Ajout : place dans la barre affichee ; les autres cases sont cachees.\n"
              "  local visible=Q:onPage(slot)\n  local k=(slot-1)%Q.perPage+1\n"
              "  for _,id in ipairs({\"item\",\"empty\",\"missing\"}) do\n"
              "   local node=getUI(ROOT..\":content:\"..id..slot)\n"
              "   if node and not visible and node.active then node.active=false end\n  end\n"
              "  local control=getUI(ROOT..\":content:item\"..slot);if control and visible then control.active=true end\n"
              "  local column=mode==2 and math.floor((k-1)/rows) or ((k-1)%columns)\n"
              "  local row=mode==2 and ((k-1)%rows) or math.floor((k-1)/columns)\n"),
        _bloc(it, "  if empty then empty.active=ref.SHEET==0 end\n",
              "  if empty then empty.active=ref.SHEET==0 and Q:onPage(slot) end\n"),
        _bloc(it, "  if missing then missing.active=ref.SHEET~=0 and index==nil end\n",
              "  if missing then missing.active=ref.SHEET~=0 and index==nil and Q:onPage(slot) end\n"),
        _bloc(it, "function Q:layoutMode()\n",
              "-- Ajout : la barre affichee, de 1 (cases 1 a 8) a 4 (cases 25 a 32).\n"
              "function Q:pages() return math.ceil(Q.count/Q.perPage) end\n"
              "function Q:page()\n local p=db(\"UI:SAVE:PADUI:ITEMS_PAGE\")\n"
              " if p<0 or p>=Q:pages() then p=0 end\n return p+1\nend\n"
              "function Q:onPage(slot)\n return math.floor((slot-1)/Q.perPage)+1==Q:page()\nend\n"
              "-- La molette : vers le bas la barre suivante, vers le haut la precedente.\n"
              "function Q:turn(delta)\n setDbProp(\"UI:SAVE:PADUI:ITEMS_PAGE\",(Q:page()-1+delta)%Q:pages())\n"
              " Q.lastRefresh=nil;Q:update()\nend\nfunction Q:layoutMode()\n"),
    ]
    st = _texte_courant(origine, modules, "padui_style.lua", ["base", "barre"])
    style8 = ' {"ui:interface:padui_items:content:label8","font",9},\n'
    out["padui_style.lua"] = [_bloc(st, style8, style8 + "".join(
        style8.replace("label8", f"label{k}") for k in range(9, CASES + 1)))]
    return out


# Les cases de la barre d'objets : quatre barres de 8.
CASES = 32


# Esquive et Parade passent de la fenetre du sac (inventaire compact) a la
# fenetre joueur, sous Choisir une competence (demande de Deborat). La fenetre
# joueur les recoit avec le module personnage (son zoom les met en page) ; la
# fenetre du sac les cache alors et se raccourcit. Elle se renomme Encombrement du sac.
DEFENSE_XML = """
      <group id="padui_defense" posref="TL TL" x="5" y="-112" w="188" h="16">""" + "".join(
    f"""
        <view type="bitmap" id="{d}_back" posref="TL TL" x="{x}" y="0" w="92" h="16" texture="blank.tga" scale="true" color="18 28 35 235" global_color="false" />
        <view type="text" id="{d}_text" posparent="{d}_back" posref="ML ML" x="4" y="0" fontsize="10" shadow="true" shadow_color="0 0 0 255" color="245 235 210 255" hardtext="--" global_color="false" />
        <ctrl type="button" id="{d}_button" posref="TL TL" x="{x}" y="0" w="92" h="16" button_type="push_button" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" col_pushed="0 0 0 0" col_over="255 255 255 24" onclick_l="{d}" params_l="" tooltip="" />"""
    for d, x in (("dodge", 0), ("parry", 96))) + """
      </group>"""

DEFENSE_MISE_EN_PAGE = """    -- Ajout : Esquive et Parade sous la competence (venues de la fenetre du sac).
    local defense = getUI('ui:interface:player:content:padui_defense')
    if defense then
        defense.x = x0
        defense.y = -(ui.h + zround(2 * k)); ui.h = ui.h + zround(20 * k)
        defense.w = full; defense.h = zround(16 * k)
        for i, id in ipairs({'dodge', 'parry'}) do
            for _, part in ipairs({'_back', '_button'}) do
                local n = getUI('ui:interface:player:content:padui_defense:' .. id .. part)
                if n then n.x = (i - 1) * (half + zround(4 * k)); n.w = half; n.h = zround(16 * k) end
            end
        end
    end
"""

DEFENSE_SAC = """-- Ajout : quand la fenetre joueur a Esquive et Parade (module personnage), la
-- fenetre du sac cache les siens et ne garde que le volume et l'humidite.
local PLAYER_DEFENSE = "ui:interface:player:content:padui_defense:"
function T:placeDefense()
    local moved = getUI("ui:interface:player:content:padui_defense") ~= nil
    if T.defenseMoved == moved then return end
    T.defenseMoved = moved
    for _, id in ipairs({"dodge_back", "dodge_text", "dodge_button", "parry_back", "parry_text", "parry_button"}) do
        local n = getUI(ROOT .. ":content:" .. id)
        if n then n.active = not moved end
    end
    for _, id in ipairs({"humidity_back", "humidity_tip"}) do
        local n = getUI(ROOT .. ":content:" .. id)
        if n then n.y = moved and -20 or -38 end
    end
    local content = getUI(ROOT .. ":content")
    if content then content.h = moved and 36 or 54 end
    local window = getUI(ROOT)
    if window then window.h = moved and 42 or 60; window:invalidateCoords() end
end
"""


def blocs_defense(origine, modules):
    """Esquive / Parade dans la fenetre joueur, et Encombrement du sac."""
    out = {"personnage": {}, "base": {}}
    px = _texte_courant(origine, modules, "player.xml", ["base", "personnage"])
    competence = re.search(r'<group id="padui_skill" .*?</group>', px, re.S).group(0)
    out["personnage"]["player.xml"] = [_bloc(px, competence, competence + DEFENSE_XML)]
    pl = _texte_courant(origine, modules, "player.lua", ["base", "personnage"])
    hauteur = "    if getUI('ui:interface:player:content:padui_skill') then h = h + 28 end\n"
    fin = ("        if PadUISkill and PadUISkill.refresh then pcall(function() PadUISkill:refresh() end) end\n"
           "    end\n    window.w = zround(200 * k)\n")
    polices = "    {'content:padui_skill:name', 10}, {'content:padui_skill:level', 10},\n"
    out["personnage"]["player.lua"] = [
        _bloc(pl, hauteur, hauteur + "    -- Ajout : la ligne Esquive / Parade.\n"
                                     "    if getUI('ui:interface:player:content:padui_defense') then h = h + 20 end\n"),
        _bloc(pl, fin, fin.replace("    window.w = zround(200 * k)\n", DEFENSE_MISE_EN_PAGE + "    window.w = zround(200 * k)\n")),
        _bloc(pl, polices, polices + "    {'content:padui_defense:dodge_text', 10}, {'content:padui_defense:parry_text', 10},\n"),
    ]
    ic = _texte_courant(origine, modules, "inventory_compact.lua", ["base"])
    boucle = re.search(r'        local label = getUI\(ROOT \.\. ":content:" \.\. spec\[1\] \.\. "_text"\)\n.*?'
                       r'PadUI:tr\(active and "active" or "activate"\) end\n', ic, re.S).group(0)
    deplacee = ("        -- Modifie : dans la fenetre du sac et, si elle les a, dans la fenetre joueur.\n"
                "        for _, place in ipairs({ROOT .. \":content:\", PLAYER_DEFENSE}) do\n"
                + "\n".join(("    " + l if l else l) for l in boucle.rstrip("\n").split("\n"))
                  .replace('getUI(ROOT .. ":content:" .. spec[1]', 'getUI(place .. spec[1]')
                + "\n        end\n")
    out["base"]["inventory_compact.lua"] = [
        _bloc(ic, "function T:update()\n", DEFENSE_SAC + "function T:update()\n"),
        _bloc(ic, "    T:updateExtra()\n", "    T:updateExtra()\n    T:placeDefense()\n"),
        _bloc(ic, boucle, deplacee),
    ]
    core = _texte_courant(origine, modules, "padui_core.lua", ["base"])
    reglages = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    out["base"]["padui_core.lua"] = [_bloc(core, 'inventory="PadUI Sac"', 'inventory="PadUI Encombrement du sac"')]
    out["base"]["padui_settings.lua"] = [_bloc(reglages, "inventory='Infos du sac'", "inventory='Encombrement du sac'")]
    return out


# Retours du 23/10. La liste de choix de la barre : une grille que Lua remplit,
# triee (amplis, armes, munitions, cristaux de seve, potions, puis le reste ;
# les pieces d'un ensemble et d'une parure cote a cote), au lieu de la liste
# du jeu qui suit l'ordre du sac.
CHOIX_COLONNES, CHOIX_LIGNES = 7, 6
CHOIX_VIDE = "UI:TEMP:PADUI:CHOOSE_EMPTY"

CHOIX_LUA = """-- Ajout : la liste de choix triee. Les groupes dans l'ordre : amplis, armes,
-- munitions, cristaux de seve, potions et oeufs, armures, boucliers, bijoux,
-- puis le reste. Dans un groupe, les pieces d'un meme
-- ensemble (ou d'une meme parure) se suivent : meme peuple, meme type, meme
-- qualite, dans l'ordre du corps.
local CHOIX="ui:interface:padui_item_choose"
local CHOIX_VIDE="{vide}"
local CHOIX_PAR_PAGE={par_page}
local CHOIX_GROUPES={{AMMO=3,ITEM_SAP_RECHARGE=4,CRYSTALLIZED_SPELL=4,CONSUMABLE=5,FOOD=5,
 ARMOR=6,SHIELD=7,JEWELRY=8}}
local PIECES_ARMURE={{h=1,v=2,s=3,g=4,p=5,b=6}}
local PIECES_BIJOU={{d=1,e=2,p=3,b=4,r=5,a=6}}
function Q:chooseKey(index,cache)
 local sheet=db(BAG..index..":SHEET",cache)
 Q.families=Q.families or {{}}
 if Q.families[sheet]==nil then Q.families[sheet]=Q:family(sheet) end
 local family=Q.families[sheet]
 local ok,name=pcall(getSheetName,sheet)
 name=ok and type(name)=="string" and name:gsub("%.sitem$","") or tostring(sheet)
 local group=CHOIX_GROUPES[family] or 20
 -- Les amplis sont des armes de melee a deux mains de type ms.
 if family=="MELEE_WEAPON" or family=="RANGE_WEAPON" then group=name:match("^ic%a+m2ms") and 1 or 2 end
 local quality=string.format("%04d",9999-db(BAG..index..":QUALITY",cache))
 local race,weight,piece,variant=name:match("^ic(%a)a([lmh])(%a)(.*)$")
 if family=="ARMOR" and race and PIECES_ARMURE[piece] then
  return string.format("%02d|%s|%s|%d",group,race..weight..variant,quality,PIECES_ARMURE[piece])
 end
 local jrace,jpiece,jvariant=name:match("^ic(%a)j(%a)(.*)$")
 if family=="JEWELRY" and jrace and PIECES_BIJOU[jpiece] then
  return string.format("%02d|%s|%s|%d",group,jrace..jvariant,quality,PIECES_BIJOU[jpiece])
 end
 return string.format("%02d|%s|%s",group,name,quality)
end
function Q:fillChooser(page)
 local cache={{}}
 local list={{}}
 for index=0,Q:bagSize()-1 do
  if db(BAG..index..":SHEET",cache)~=0 then
   list[#list+1]={{index=index,key=Q:chooseKey(index,cache)..string.format("|%04d",index)}}
  end
 end
 table.sort(list,function(a,b) return a.key<b.key end)
 local pages=math.max(1,math.ceil(#list/CHOIX_PAR_PAGE))
 page=math.max(1,math.min(pages,page or 1))
 Q.chooseList,Q.choosePageNo=list,page
 for n=1,CHOIX_PAR_PAGE do
  local entry=list[(page-1)*CHOIX_PAR_PAGE+n]
  local ctrl=getUI(CHOIX..":c"..n)
  if ctrl then ctrl.active=entry~=nil;ctrl.sheet=entry and BAG..entry.index or CHOIX_VIDE end
  local back=getUI(CHOIX..":bg"..n)
  if back then back.active=entry~=nil end
 end
 local label=getUI(CHOIX..":page")
 if label then label.hardtext=page.." / "..pages end
 for _,id in ipairs({{"prev","next","page"}}) do
  local el=getUI(CHOIX..":"..id)
  if el then el.active=pages>1 end
 end
end
function Q:choosePage(delta)
 Q:fillChooser((Q.choosePageNo or 1)+delta)
end
function Q:chooseIndex(n)
 local entry=Q.chooseList and Q.chooseList[((Q.choosePageNo or 1)-1)*CHOIX_PAR_PAGE+n]
 local ctrl=getUI(CHOIX..":c"..n)
 if not entry or not ctrl then return end
 if Q:assign(Q.chooseSlot,ctrl,true) then
  Q.chooseSlot=nil
  runAH(ctrl,"leave_modal","")
  local chooser=getUI(CHOIX)
  if chooser then chooser.active=false end
  local window=getUI(ROOT)
  if window then window:invalidateCoords() end
 end
end
-- Ajout : un ticket d'animal (zig, mektoub...) ouvre la fenetre des animaux.
function Q:openAnimals()
 local window=getUI("ui:interface:animal_global")
 if not window then return end
 window.active=true
 pcall(setTopWindow,window)
end
"""


# Bouton natif du jeu (celui de TOUT / AUCUN) : bord gauche, milieu etire,
# bord droit, dans un groupe qu'on deplace et redimensionne d'un bloc.
def _natif(ident, attributs):
    return (f'<group id="{ident}" posref="TL TL" {attributs}>'
            '<view type="bitmap" id="l" posref="TL TL" x="0" y="0" w="4" h="0" sizeref="h" '
            'texture="w_text_button_normal_l.tga" scale="true" />'
            '<view type="bitmap" id="m" posref="TL TL" x="4" y="0" w="-8" h="0" sizeref="wh" '
            'texture="w_text_button_normal_m.tga" scale="true" />'
            '<view type="bitmap" id="r" posref="TR TR" x="0" y="0" w="4" h="0" sizeref="h" '
            'texture="w_text_button_normal_r.tga" scale="true" /></group>')


# Croix de fermeture du jeu (celle des fenetres natives et des deux fenetres
# de choix de PadUI) a la place de la croix maison (fond gris-bleu, "x" en
# texte) : 16 px, calee en haut a droite. Elle s'appelle "croix" et plus
# "close" : padui_timers.lua replace "close" en x depuis la gauche, ce qui la
# jetterait hors de la fenetre maintenant qu'elle se cale a droite.
def _croix_du_jeu(fenetre, x=-4):
    return (f'<ctrl type="button" id="croix" button_type="push_button" posref="TR TR" x="{x}" y="-2" '
            'tx_normal="W_close_0.tga" tx_pushed="W_close_0.tga" tx_over="W_button_16_over.tga" '
            f'tooltip="uittClose" onclick_l="set" params_l="target_property=ui:interface:{fenetre}:active|value=0" />')


# La croix maison d'une fenetre (fond, texte, bouton, cote a cote) : le
# morceau de texte qui va de l'une a l'autre.
def _croix_maison(texte, fenetre):
    debut = texte.index(f'id="{fenetre}"')
    m = re.search(r'<view type="bitmap" id="close_back" [^>]*/>\s*<view type="text" id="close_text" [^>]*/>'
                  r'\s*<ctrl type="button" id="close" [^>]*/>', texte[debut:])
    if m is None or f"ui:interface:{fenetre}:active" not in m.group(0):
        sys.exit(f"{fenetre} : croix inattendue")
    return m.group(0)


# Environs : la distance et la fleche d'une ligne (M:distance), appelees a
# chaque affichage de la liste (une fois par seconde).
DISTANCE_LUA = """-- Ajout : distance et fleche de la plus proche des creatures d'une ligne.
local atan2=math.atan2 or math.atan
function M:distance(index,entry)
 local p=ROOT..':content:row'..index..':'
 local label=getUI(p..'dist');local arrow=getUI(p..'arrow')
 local ok,px,py=pcall(getPlayerPos)
 local best,bx,by
 if ok and type(px)=='number' and type(py)=='number' then
  for _,slot in ipairs(entry.slots or {}) do
   local base='SERVER:Entities:E'..slot..':'
   local x=(tonumber(getDbProp(base..'P0')) or 0)/1000
   local y=(tonumber(getDbProp(base..'P1')) or 0)/1000
   if x~=0 or y~=0 then
    local d=math.sqrt((x-px)*(x-px)+(y-py)*(y-py))
    if not best or d<best then best,bx,by=d,x,y end
   end
  end
 end
 if label then
  local v=best and (tostring(math.floor(best+0.5))..' m') or '--'
  if label.hardtext~=v then label.hardtext=v end
 end
 if not arrow then return end
 local heading
 local ok2,a,b=pcall(getPlayerFront)
 if ok2 and type(a)=='number' and type(b)=='number' then heading=atan2(b,a)
 elseif ok2 and type(a)=='number' then heading=a end
 local show=best~=nil and best>=0.5 and heading~=nil
  and RyzomTargetDistance~=nil and RyzomTargetDistance.arrow~=nil
 if show then
  local step=math.floor((atan2(by-py,bx-px)-heading)/(math.pi/8)+0.5)%16
  M.arrowSteps=M.arrowSteps or {}
  if M.arrowSteps[index]~=step then
   M.arrowSteps[index]=step
   arrow.texture=string.format('padui_fleche_%02d.tga',step)
  end
 end
 if arrow.active~=show then arrow.active=show end
end
"""


# Environs : recolorer a l'arrivee les annonces de rois et de nommes (voir
# blocs_retours).
# Le nombre de fenetres de mods de FENETRES_MODS (MEMOIRE_OPACITE_LUA).
NB_MODS_OPACITE = 48

MEMOIRE_OPACITE_LUA = """-- Ajout : la memoire d'opacite des fenetres (reglee au clic droit). Une
-- valeur par fenetre, a son rang (fenetres du jeu de PadUINativeWindows, puis
-- FENETRES_MODS) : les quatre opacites (fond, contenu, fond et contenu au
-- survol) sur 8 bits chacune ; 0 = opacite globale du jeu, rien a remettre.
-- Toutes les 2 s : une fenetre vue pour la premiere fois (5 s au moins apres
-- la connexion, le jeu ayant remis les siennes) recoit sa valeur retenue ;
-- une fenetre deja vue a son changement retenu. Une fenetre creee tard (un
-- mod, une fenetre ouverte a la demande) est donc remise elle aussi.
local ALPHA='UI:SAVE:PADUI:ALPHA:'
-- Les fenetres des mods (creees apres que le jeu a remis ses reglages : il
-- ne retient pas leur opacite), la boussole, celles de PadUI et les tchats,
-- apres celles du jeu. Leur rang ne doit pas changer : n'ajouter qu'a la fin
-- (et a NB_MODS_OPACITE).
local FENETRES_MODS={'ui:interface:lune_menu_main','ui:interface:lune_commandes','ui:interface:lune_deplacer_main','ui:interface:lune_forage_main','ui:interface:craft_main','ui:interface:craft_preview','ui:interface:craft_pinned','ui:interface:beacon_main','ui:interface:compass_main','ui:interface:mappins_main','ui:interface:resists_main','ui:interface:tracker_main','ui:interface:xpbar_main','ui:interface:compass','ui:interface:target','ui:interface:player','ui:interface:team_compact','ui:interface:inventory_compact','ui:interface:padui_items','ui:interface:padui_auras','ui:interface:padui_settings','ui:interface:padui_timers','ui:interface:padui_mobs','ui:interface:padui_boss_alert','ui:interface:main_chat','ui:interface:guild_chat','ui:interface:team_chat','ui:interface:region_chat','ui:interface:universe_chat','ui:interface:around_me','ui:interface:dynamic_chat0','ui:interface:dynamic_chat1','ui:interface:dynamic_chat2','ui:interface:dynamic_chat3','ui:interface:dynamic_chat4','ui:interface:dynamic_chat5','ui:interface:dynamic_chat6','ui:interface:dynamic_chat7','ui:interface:phrase_composition','ui:interface:bonus_malus','ui:interface:players_main','ui:interface:tracker_gauges','ui:interface:market_main','ui:interface:prospector_main','ui:interface:prospector_gauges','ui:interface:prospector_forecast','ui:interface:prospector_storms','ui:interface:lune_usure_main'}
local function fenetresRetenues()
 local liste={}
 for _,p in ipairs(PadUINativeWindows or {}) do liste[#liste+1]=p end
 for _,p in ipairs(FENETRES_MODS) do liste[#liste+1]=p end
 return liste
end
-- Et elles s'etirent : beaucoup de mods bloquent la largeur ou la hauteur
-- (pop_min = pop_max) ; toutes les 2 s, les bornes egales s'ouvrent.
function S:etirerMods()
 local now=nltime.getLocalTime()
 if S.etireVu and now>=S.etireVu and now-S.etireVu<2000 then return end
 S.etireVu=now
 for _,path in ipairs(FENETRES_MODS) do
  local w=getUI(path)
  if w then pcall(function()
   if w.pop_max_w<=w.pop_min_w then w.pop_max_w=math.max(2000,w.pop_min_w) end
   if w.pop_max_h<=w.pop_min_h then w.pop_max_h=math.max(1600,w.pop_min_h) end
  end) end
 end
end
function S:memoireOpacite()
 local now=nltime.getLocalTime()
 S.alphaDebut=S.alphaDebut or now
 if now-S.alphaDebut<5000 then return end
 if S.alphaVu and now>=S.alphaVu and now-S.alphaVu<2000 then return end
 S.alphaVu=now
 S.alphaPret=S.alphaPret or {}
 for i,path in ipairs(fenetresRetenues()) do
  local w=getUI(path)
  if w then pcall(function()
   if not S.alphaPret[path] then
    S.alphaPret[path]=true
    local v=tonumber(getDbProp(ALPHA..i)) or 0
    if v~=0 then
     v=math.floor(v)&0xffffffff
     w.use_global_alpha_settings=false
     w.container_alpha=v&255
     w.content_alpha=(v>>8)&255
     w.rollover_container_alpha=(v>>16)&255
     w.rollover_content_alpha=(v>>24)&255
    end
    return
   end
   local v=0
   if not w.use_global_alpha_settings then
    v=(math.floor(w.container_alpha)&255)|((math.floor(w.content_alpha)&255)<<8)
     |((math.floor(w.rollover_container_alpha)&255)<<16)|((math.floor(w.rollover_content_alpha)&255)<<24)
    if v>=2147483648 then v=v-4294967296 end
   end
   if (tonumber(getDbProp(ALPHA..i)) or 0)~=v then setDbProp(ALPHA..i,v) end
  end) end
 end
end
"""

# Les cartes du jeu pour PadUILuneMoi (CARTE_BANDEAU_LUA) : nom, texture,
# bornes en metres, tirees de mapview_data.lua (feuille ryzom.world). Sans le
# monde, sans region_fyros_island1PvP 3 (son nom a une espace : setMap ne le
# recevrait pas, continent_fyros_island la couvre) et sans les quatre
# anciennes iles de depart (*_newbie) : retirees du jeu, elles chevauchent
# Matis et Zorai et y prendraient la place de la vraie carte.
CARTES_LUNE = """ {'continent_fyros','fyros_map.tga',15840,-27040,20320,-23840},
 {'continent_matis','matis_map.tga',320,-7840,6240,-320},
 {'continent_tryker','tryker_map.tga',13760,-34880,20000,-29440},
 {'continent_zorai','zorai_map.tga',6880,-5920,12480,-960},
 {'place_pyr','fy_cit_pyr.tga',18400,-24720,19040,-24240},
 {'continent_bagne','pr_bagne_map.tga',480,-11360,1600,-9760},
 {'continent_route_gouffre','pr_route_gouffre_map.tga',5440,-16960,7360,-9600},
 {'continent_sources','pr_source_map.tga',2560,-11360,3840,-9760},
 {'continent_terre','pr_terre_map.tga',160,-15840,3040,-13120},
 {'continent_nexus','nexus_map.tga',7680,-9440,11040,-5920},
 {'place_marauder_city','marauder_city.tga',10560,-8320,10880,-7840},
 {'cont_undernexus','undernexus.tga',7680,-9600,11040,-8480},
 {'place_yrkanis','ma_cit_yrkanis.tga',4640,-3680,4800,-3200},
 {'place_natae','ma_cit_natae.tga',3600,-3840,3840,-3680},
 {'place_davae','ma_cit_davae.tga',4160,-4240,4320,-4000},
 {'place_avalae','ma_cit_avalae.tga',4800,-4480,4960,-4320},
 {'place_dyron','fy_cit_dyron.tga',16480,-24800,16720,-24480},
 {'place_thesos','fy_cit_thesos.tga',19520,-26400,19760,-26080},
 {'place_avendale','tr_cit_avendale.tga',18000,-31200,18240,-30960},
 {'place_crystabell','tr_cit_crystabell.tga',17760,-32000,18000,-31760},
 {'place_fairhaven','tr_cit_fairhaven.tga',16960,-33280,17440,-32720},
 {'place_windermeer','tr_cit_windermeer.tga',15440,-33120,15760,-32880},
 {'place_zora','zo_cit_zora.tga',8480,-3040,8800,-2720},
 {'place_hoi_cho','zo_cit_hoi_cho.tga',9440,-3680,9680,-3360},
 {'place_jen_lai','zo_cit_jen_lai.tga',8640,-3840,8960,-3520},
 {'place_min_cho','zo_cit_min_cho.tga',9760,-4320,10080,-4000},
 {'place_matis_island_1','matis_island_map.tga',14080,-1600,15360,-320},
 {'place_matis_island_2','matis_island_2_map.tga',15680,-1600,16640,-320},
 {'region_matis_island_3','matis_island_3_map.tga',16960,-1440,18399,-320},
 {'continent_tryker_island','tryker_island_full_map.tga',21120,-30560,27200,-29440},
 {'region_tryker_island1','tryker_island_1_map.tga',21120,-29920,21760,-29440},
 {'region_tryker_island2','tryker_island_2_map.tga',22080,-30240,22720,-29440},
 {'region_tryker_island3','tryker_island_3_map.tga',23040,-30240,24320,-29440},
 {'region_tryker_island4','tryker_island_map.tga',24800,-30560,25760,-29600},
 {'region_tryker_island5','tryker_island_5_map.tga',26240,-30400,27200,-29440},
 {'continent_zorai_island','zorai_island_full_map.tga',13920,-4800,18720,-3520},
 {'continent_fyros_island','fyros_island_full_map.tga',21120,-24960,25920,-23840},
 {'region_fyros_island2','fyros_island_2_map.tga',22720,-24799,24320,-23840},
 {'region_fyros_island3','fyros_island_map.tga',24800,-24480,25920,-23840},
 {'place_starting_zone_starting_city','newbieland_city.tga',10224,-11904,10495,-11648},
 {'cont_corrupted_moor','corrupted_moor_map.tga',12480,-12160,15840,-9440},
 {'cont_kitiniere','kitiniere_map.tga',1760,-17440,3040,-16160},"""

CARTE_BANDEAU_LUA = """-- Ajout : la fleche du bandeau de la carte (map.xml) : replie (v=1), la
-- carte remonte sous l'en-tete ; la fenetre est redessinee.
function PadUILuneCarte(v)
 setDbProp('UI:SAVE:PADUI:MAP_BANDEAU',v)
 local b=getUI('ui:interface:map:content:map_content:back')
 if b then b.y=(v==1) and -2 or -82;b.h=b.y end
 local w=getUI('ui:interface:map');if w then w:invalidateCoords() end
end
-- Ajout (09/11, Nizyros) : bouton du bandeau replie, retour a la carte du
-- monde. map_back du jeu remonte d'un cran (ville, region, continent, monde)
-- et rend la carte entierement dezoomee : 4 crans au plus, rien au-dela du
-- monde. Sur une ile, rien (le jeu y coupe son bouton retour : une ile ne se
-- voit pas sur la carte du monde).
-- Modifie (18/11, Ludo : depuis une ville, le bouton ramenait a la carte
-- d'Atys) : il remonte cran par cran et s'arrete sur la carte du continent
-- (continent_*, cont_* : noms de ryzom.world) ; depuis le continent, un clic
-- remonte au monde. Le nom de la carte affichee est sa propriete map, que
-- map_back change aussitot (CGroupMap::setMap) ; lu seulement quand la carte
-- a une texture (map sans carte chargee ferait planter le client).
function PadUILuneMonde()
 local m='ui:interface:map:content:map_content:actual_map'
 local g=getUI(m)
 if not g or g:isIsland() then return end
 local function nom()
  local ok,t=pcall(function() return g.texture end)
  if not ok or type(t)~='string' or t=='' then return nil end
  local ok2,n=pcall(function() return g.map end)
  if ok2 and type(n)=='string' then return n end
 end
 for i=1,4 do
  local avant=nom()
  if not avant then return end
  runAH(nil,'map_back','map='..m)
  local apres=nom()
  if not apres or apres==avant then return end
  if apres:find('^continent_') or apres:find('^cont_') then return end
 end
end
-- Ajout (09/11) : recentrer sur moi, meme depuis une autre carte. Le bouton
-- centrer du jeu (map_center) ne recentre que la carte affichee : remonte a
-- la carte du monde (PadUILuneMonde ou le bouton retour), il recentrait le
-- monde, sans revenir. Le Lua ne sait que remonter (map_back) ; pour
-- redescendre, la commande du jeu setMap (Change the map). La carte ou l'on
-- etait est suivie (PadUILuneSuivi, au tick de PadUI tant que la carte est
-- ouverte) avec son zoom ; a defaut, la plus petite carte qui contient le
-- joueur. Une carte qui le contient deja est seulement recentree, comme
-- avant. Les cartes : nom (pour setMap), texture (ce que la carte affiche),
-- bornes en metres (le repere de getPlayerPos), tirees de la feuille
-- ryzom.world comme celles du mod Map View. Sans le monde : ses bornes ne
-- sont pas en metres, il ne contient jamais le joueur.
do
local CARTE='ui:interface:map:content:map_content:actual_map'
local CARTES={
""" + CARTES_LUNE + """
}
local parTexture={}
for _,c in ipairs(CARTES) do parTexture[c[2]]=c end
local function dedans(c,x,y) return c~=nil and x>=c[3] and x<=c[5] and y>=c[4] and y<=c[6] end
local function aire(c) return (c[5]-c[3])*(c[6]-c[4]) end
local function joueur()
 local ok,x,y=pcall(getPlayerPos)
 if ok and type(x)=='number' and type(y)=='number' then return x,y end
end
local function texture(g)
 local ok,t=pcall(function() return g.texture end)
 return ok and type(t)=='string' and t or ''
end
local function zoom()
 if type(getActualMapZoom)~='function' then return nil end
 local ok,z=pcall(getActualMapZoom)
 if ok and type(z)=='number' then return z end
end
local function dire(texte)
 local ok=pcall(function() local m=ucstring();m:fromUtf8(texte);displaySystemInfo(m,'SYS') end)
 if not ok then pcall(displaySystemInfo,texte,'SYS') end
end
-- La carte affichee, quand elle contient le joueur : retenue avec son zoom.
function PadUILuneSuivi()
 local w=getUI('ui:interface:map')
 if not w or not w.active then return end
 local g=getUI(CARTE)
 if not g then return end
 local x,y=joueur()
 if not x then return end
 local c=parTexture[texture(g)]
 if dedans(c,x,y) then PadUILuneIci={carte=c,zoom=zoom()} end
end
function PadUILuneMoi()
 local g=getUI(CARTE)
 if not g then return end
 local x,y=joueur()
 local avant=texture(g)
 local ile=false
 pcall(function() ile=g:isIsland() end)
 if x and not ile and not dedans(parTexture[avant],x,y) then
  local ici=PadUILuneIci
  local cible=ici and dedans(ici.carte,x,y) and ici.carte or nil
  if not cible then
   for _,c in ipairs(CARTES) do
    if dedans(c,x,y) and (cible==nil or aire(c)<aire(cible)) then cible=c end
   end
  end
  if cible then
   pcall(runCommand,'setMap',cible[1])
   if texture(g)~=avant then
    -- Le zoom qu'avait cette carte (le jeu la rouvre entierement dezoomee).
    if ici and ici.carte==cible and ici.zoom and type(setActualMapZoom)=='function' then
     pcall(setActualMapZoom,ici.zoom)
    end
   elseif (parTexture[avant] or avant=='world.tga') and not PadUILuneSetMapDit then
    -- Une carte connue, et le jeu n'en a pas change : setMap absente ou
    -- refusee. Dit une fois par connexion.
    PadUILuneSetMapDit=true
    dire("PadUI : le jeu n'a pas changé de carte (commande /setMap), recentrage sur la carte affichée.")
   end
  end
 end
 runAH(nil,'map_center','map='..CARTE)
end
end
"""

PAS_CONFIG_LUA = """-- Ajout : les fleches -/+ de la Configuration du jeu (game_config.xml du
-- paquet) : un pas sur le curseur, puis la Configuration le relit comme
-- apres un glissement a la souris (ddx_scroll_end). Le curseur borne la
-- valeur lui-meme. Un reel y est compte en dix-milliemes (0,05 = 500).
function PadUIPas(chemin,pas)
 local c=getUI(chemin)
 if not c then return end
 c.value=c.value+pas
 runAH(c,'ddx_scroll_end','ui:interface:game_config:content:all')
end
"""

ECRAN_CONFIG_LUA = """-- Ajout : l'ecran de la Configuration du jeu. A son ouverture, le jeu
-- preselectionne la DERNIERE resolution de la liste a la bonne taille, quel
-- que soit l'ecran (getRyzomModes) : avec deux ecrans en 1920 x 1080,
-- Appliquer envoyait le jeu sur l'autre. On reprend l'entree de l'ecran
-- sur lequel le jeu a demarre (MonitorName du client.cfg, lu a la
-- connexion ; Appliquer le reecrit ensuite).
function S:ecranConfig()
 if S.ecranDepart==nil then
  local ok,v=pcall(getClientCfgVar,'MonitorName')
  S.ecranDepart=(ok and type(v)=='string') and v or ''
 end
 local w=getUI('ui:interface:game_config')
 local ouvert=w and w.active or false
 if ouvert and not S.configVue and S.ecranDepart~='' then pcall(function()
  local cb=getUI('ui:interface:game_config:content:general:video_modes')
  local actuel=tostring(cb.selection_text or '')
  local taille=actuel:match('^(%d+ x %d+)')
  if taille and not actuel:find('('..S.ecranDepart..')',1,true) then
   local voulu=taille..' ('..S.ecranDepart..')'
   for i=0,cb:getNumTexts()-1 do
    if tostring(cb:getText(i))==voulu then setDbProp('UI:TEMP:VID_MODE',i) break end
   end
  end
 end) end
 S.configVue=ouvert
end
"""

REPETE_LUA = """-- Ajout : un bouton maintenu se repete (fleches de Balises : moteur.py
-- pose onlongclick_l="lua" params_longclick_l="PadUIRepete()"). L'appui long
-- arrive apres le delai de repetition du jeu ; ensuite, a chaque tic du
-- serveur (10 par seconde), le clic du bouton est rejoue tant que le bouton
-- gauche de la souris est enfonce (getMouseDown).
function PadUIRepete()
 PadUIRep=getUICaller()
 if not PadUIRepAccroche then
  local racine=getUI('ui:interface:padui_settings')
  if racine then
   addOnDbChange(racine,'@UI:VARIABLES:CURRENT_SERVER_TICK','PadUIRepeteTic()')
   PadUIRepAccroche=true
  end
 end
end
function PadUIRepeteTic()
 if not PadUIRep then return end
 local enfonce=getMouseDown()
 if not enfonce then PadUIRep=nil return end
 if not pcall(function() PadUIRep:runLeftClickAction() end) then PadUIRep=nil end
end
"""

MESSAGES_PRIVES_LUA = """-- Ajout : les fenetres de message prive (free_chat_<nom>), connues par
-- l'en-tete du modele contact_chat_friend (PadUIMP:connu). Une seule opacite
-- pour toutes (UI:SAVE:PADUI:ALPHA_MP, comme la memoire d'opacite) : celle
-- qu'on change sur une fenetre passe aux autres, et a chaque nouvelle. Et
-- une fenetre reduite qui recoit un message prend l'en-tete bleu (INV) au
-- lieu du rouge (INFOS) que le jeu lui donne ; il le remet normal (COM) a
-- l'ouverture. Une fenetre vue pour la premiere fois deja reduite et non
-- vide vient d'un message recu (le jeu la recree reduite si elle l'etait a
-- la session d'avant) : bleue elle aussi.
PadUIMP=PadUIMP or {ids={}}
function PadUIMP:connu(id) self.ids[id]=true end
local MP='UI:SAVE:PADUI:ALPHA_MP'
local function alphaLu(w)
 if w.use_global_alpha_settings then return 0 end
 local v=(math.floor(w.container_alpha)&255)|((math.floor(w.content_alpha)&255)<<8)
  |((math.floor(w.rollover_container_alpha)&255)<<16)|((math.floor(w.rollover_content_alpha)&255)<<24)
 if v>=2147483648 then v=v-4294967296 end
 return v
end
local function alphaPose(w,v)
 v=math.floor(v)&0xffffffff
 w.use_global_alpha_settings=false
 w.container_alpha=v&255
 w.content_alpha=(v>>8)&255
 w.rollover_container_alpha=(v>>16)&255
 w.rollover_content_alpha=(v>>24)&255
end
function S:messagesPrives()
 S.mpVu=S.mpVu or {};S.mpLignes=S.mpLignes or {}
 local partage=tonumber(getDbProp(MP)) or 0
 for id in pairs(PadUIMP.ids) do
  local w=getUI('ui:interface:'..id)
  if not w then PadUIMP.ids[id]=nil else pcall(function()
   local v=alphaLu(w)
   local avant=S.mpVu[id]
   -- Changee a la main depuis le dernier passage : elle devient celle de toutes.
   if avant~=nil and v~=avant and v~=0 and v~=partage then partage=v;setDbProp(MP,v) end
   S.mpVu[id]=v
   local liste=getUI('ui:interface:'..id..':content:cb:text_list')
   local n=liste and tonumber(liste.childrenNb) or 0
   if not w.opened and n>(S.mpLignes[id] or 0) then w:setHeaderColor('UI:SAVE:WIN:COLORS:INV') end
   S.mpLignes[id]=n
  end) end
 end
 if partage==0 then return end
 for id in pairs(PadUIMP.ids) do
  if S.mpVu[id]~=partage then
   local w=getUI('ui:interface:'..id)
   if w and pcall(alphaPose,w,partage) then S.mpVu[id]=partage end
  end
 end
end
"""

COULEUR_TCHAT_LUA = """-- Ajout : les annonces de rois (rouge) et de nommes (mauve) en couleur
-- dans les fenetres de tchat, une fois par seconde, sur les dernieres lignes.
local TCHATS = {'ui:interface:main_chat:content:cb:guild:text_list',
 'ui:interface:main_chat:content:cb:team:text_list',
 'ui:interface:main_chat:content:cb:text_list',
 'ui:interface:main_chat:content:cb:user:text_list',
 'ui:interface:guild_chat:content:cb:text_list',
 'ui:interface:team_chat:content:cb:text_list'}
-- L'epee sans son selecteur d'emoji (U+FE0F), que le serveur peut retirer ;
-- l'onglet Utilisateur du tchat (user) recoit aussi la guilde (26/10).
local EPEE='⚔'
function M:colorer()
 M.colores=M.colores or {}
 for _,path in ipairs(TCHATS) do
  local list=getUI(path)
  local n=list and tonumber(list.childrenNb) or 0
  for i=math.max(0,n-12),n-1 do
   pcall(function()
    local vt=list:getChild(i):find('text')
    if not vt then return end
    local t=tostring(vt.text or '')
    if t=='' or M.colores[path..t] or not t:find(EPEE,1,true) then return end
    local c=(t:find(EPEE..'[^ ]* roi ') and '@{F33F}') or (t:find(EPEE..'[^ ]* nommé ') and '@{C8FF}')
    if not c then return end
    vt.text_format=c..t
    M.colores[path..t]=true
   end)
  end
 end
end
function M:colorerTick()
 local now=nltime.getLocalTime()
 if M.colorerLast and now>=M.colorerLast and now-M.colorerLast<1000 then return end
 M.colorerLast=now
 M:colorer()
end
"""


# Niveau de la region de chaque pacte de la fenetre de l'artefact kami /
# karavan, par zone (nom de fiche tp_<camp>_<zone>). Fait par
# packaging/niveaux_pactes.py depuis les fichiers du jeu (11/11/2026) ;
# tests.test_niveaux_pactes verifie qu'il suit le jeu.
NIVEAUX_PACTES = {
    "avalae": 50, "avendale": 50, "bountybeaches": 200, "crystabell": 50, "davae": 50, "dewdrops": 100,
    "dyron": 200, "enchantedisle": 200, "fairhaven": 50, "fleetinggarden": 100, "forbidden_depths": 250,
    "frahartowers": 150, "gate_of_obscurity": 150, "groveofconfusion": 250, "groveofumbra": 200,
    "havenofpurity": 150, "hereticshovel": 200, "hiddensource": 200, "hoi_cho": 50, "jen_lai": 50,
    "knollofdissent": 150, "knotofdementia": 200, "lagoonsofloria": 250, "maidengrove": 100, "min_cho": 50,
    "natae": 50, "nexus_terre": 200, "oflovaksoasis": 100, "outlawcanyon": 200, "pyr": 50,
    "restingwater": 150, "sawdustmines": 150, "the_abyss_of_ichor_matis": 200, "the_elusive_forest": 200,
    "the_land_of_continuity": 250, "the_sunken_city": 250, "the_trench_of_trials_zorai": 200,
    "the_under_spring_fyros": 250, "the_windy_gate": 150, "thefount": 150, "thescorchedcorridor": 250,
    "thesos": 200, "thevoid": 250, "upperbog": 200, "windermeer": 50, "windsofmuse": 100, "yrkanis": 50,
    "zora": 50,
}

# Le bloc PadUITpNiveaux de padui_items.lua (module base). Le script du jeu
# tp_interface.lua ecrit la fenetre des pactes en HTML, une case par pacte
# (modele webig_inv_item_artefact) ; ses trois chiffres de qualite en bas a
# droite (ql0..ql2) restent vides : on y met le niveau, en enveloppant
# artefact.webInv (verifie en jeu chez Ludo le 11/11).
TP_NIVEAUX_LUA = """-- Ajout : le niveau de la region en bas a droite des pactes de teleportation
-- (fenetre de l'artefact kami / karavan, script du jeu tp_interface.lua).
-- Chaque case y est faite du modele webig_inv_item_artefact, dont les trois
-- chiffres de qualite (ql0..ql2) restent vides pour un pacte : on y ecrit le
-- niveau. Cle = zone du nom de fiche (tp_kami_pyr -> pyr). Silan et Almati
-- n'en ont pas.
PadUITpNiveaux={{{table}}}
function PadUITpNiveauxBrancher()
 if type(artefact)~="table" or artefact.paduiNiveaux or type(artefact.webInv)~="function" then return end
 local origine=artefact.webInv
 artefact.paduiNiveaux=true
 artefact.webInv=function(self,item,ecosystem,quantity,id)
  local modele=self.web_item
  local zone=type(item)=="table" and type(item.name)=="string" and string.match(item.name,"^tp_%a+_(.+)$")
  local niveau=zone and PadUITpNiveaux[zone]
  if niveau and type(modele)=="string" then
   -- "#Q" becomes the quantity and label characters; the level digits follow
   local chiffres,n="",0
   for c in string.gmatch(tostring(niveau),"%d") do chiffres=chiffres.."ql"..n..":"..c..";"; n=n+1 end
   self.web_item=string.gsub(modele,"#Q","#Q"..chiffres,1)
  end
  local ok,res=pcall(origine,self,item,ecosystem,quantity,id)
  self.web_item=modele
  if not ok then error(res,0) end
  return res
 end
end
"""


def tp_niveaux_lua():
    """Le code Lua de PadUITpNiveaux, table comprise."""
    table = ",".join(f'["{z}"]={n}' for z, n in NIVEAUX_PACTES.items())
    return TP_NIVEAUX_LUA.format(table=table)


MODS_BARRE_LUA = r"""-- Ajout : une case de la barre peut porter un mod du Menu de la Lune
-- (11/11/2026, demande de Ludo). L'icone du mod sur la case, son nom en
-- bulle ; un clic fait comme dans le menu (LuneMenu:lancer) ; la case reste
-- claire tant que la fenetre du mod est ouverte. Retenu par personnage
-- (UI:SAVE:PADUI:ITEMS:<n>:MOD) : un nombre tire de la cle de la ligne,
-- retrouve parmi les lignes du moment (un mod retire laisse la case vide).
-- Une case a mod n'a plus d'objet (SHEET 0) : le code des objets la voit
-- vide, ce qui suit pose le mod par-dessus.
for lang,t in pairs({
 fr={mods="Mods",objets="Objets",choose_mod="Choisir un mod",mod_open="Ouvrir",
  mod_tip="Clic gauche : comme dans le Menu de la Lune. Clic droit : options."},
 en={mods="Mods",objets="Items",choose_mod="Choose a mod",mod_open="Open",
  mod_tip="Left click: as in the Moon Menu. Right click: options."},
 de={mods="Mods",objets="Items",choose_mod="Mod auswählen",mod_open="Öffnen",
  mod_tip="Linksklick: wie im Menu de la Lune. Rechtsklick: Optionen."}}) do
 if PadUI and PadUI.texts and PadUI.texts[lang] then
  for k,v in pairs(t) do PadUI.texts[lang][k]=v end
 end
end
function Q:modNombre(e)
 local cle=tostring(e.id or "").."|"..tostring(e.command or e.action or e.window or "")
 local h=7
 for i=1,#cle do h=(h*31+cle:byte(i))%2147483629 end
 return h+1
end
function Q:modLignes()
 if not (LuneMenu and type(LuneMenu.lignes)=="function") then return {} end
 local ok,l=pcall(LuneMenu.lignes,LuneMenu)
 return ok and type(l)=="table" and l or {}
end
function Q:modNom(e)
 local ok,n=pcall(LuneMenu.nom,LuneMenu,e)
 return ok and n and tostring(n) or tostring(e.id or "")
end
function Q:modDe(slot,parNombre)
 local n=db(SAVE..slot..":MOD")
 if n==0 then return nil end
 if not parNombre then
  parNombre={}
  for _,e in ipairs(Q:modLignes()) do parNombre[Q:modNombre(e)]=e end
 end
 return parNombre[n]
end
function Q:modOuvert(e)
 if not (LuneMenu and type(LuneMenu.ouverte)=="function") then return false end
 local ok,o=pcall(LuneMenu.ouverte,LuneMenu,e)
 return ok and o==true
end
function Q:lancerMod(e)
 if LuneMenu and type(LuneMenu.lancer)=="function" then pcall(LuneMenu.lancer,LuneMenu,e) end
 Q.lastRefresh=nil
end
-- Apres chaque rafraichissement de la barre : l'icone des cases a mod.
function Q:majMods()
 local parNombre={}
 for _,e in ipairs(Q:modLignes()) do parNombre[Q:modNombre(e)]=e end
 for slot=1,Q.count do
  local e=Q:modDe(slot,parNombre)
  local icone=getUI(ROOT..":content:modicon"..slot)
  local control=getUI(ROOT..":content:item"..slot)
  if icone then
   icone.active=e~=nil and Q:onPage(slot)
   if e then
    icone.texture=e.icon or "blank.tga"
    icone.color=Q:modOuvert(e) and "255 255 255 255" or "165 165 165 255"
    if control and (icone.x~=control.x+4 or icone.y~=control.y-4) then
     icone.x=control.x+4;icone.y=control.y-4;icone:invalidateCoords()
    end
   end
  end
  if e then
   local empty=getUI(ROOT..":content:empty"..slot)
   if empty then empty.active=false end
   if control then control.tooltip=PadUIuc(Q:modNom(e).."\n"..PadUI:tr("mod_tip")) end
  end
 end
end
local majObjets=Q.update
Q.update=function(self)
 local avant=Q.lastRefresh
 majObjets(self)
 if Q.lastRefresh~=avant then Q:majMods() end
end
local activerObjet=Q.activate
Q.activate=function(self,slot,ref)
 local n=slotNumber(slot)
 local e=n and Q:modDe(n)
 if e then Q:lancerMod(e); return end
 return activerObjet(self,slot,ref)
end
local menuObjet=Q.context
Q.context=function(self,slot)
 local n=slotNumber(slot)
 local e=n and Q:modDe(n)
 if not e then return menuObjet(self,slot) end
 Q.menuSlot=n; Q.menuReference=Q:reference(n)
 local lignes={{"mod_open","PadUIQuickbar:menuAction('use')"},
  {"choose_mod","PadUIQuickbar:menuAction('choose')"},
  {"clear","PadUIQuickbar:menuAction('clear')"}}
 local window=getUI(ROOT)
 if Q.toggleLock and window and type(window.locked)=="boolean" then
  lignes[#lignes+1]={window.locked and "bar_unlock" or "bar_lock","PadUIQuickbar:toggleLock()"}
 end
 PadUI:buildMenu("ui:interface:padui_item_menu",lignes)
 runAH(getUICaller(),"active_menu","menu=ui:interface:padui_item_menu")
end
local viderObjet=Q.clear
Q.clear=function(self,slot)
 local n=slotNumber(slot)
 if n then setDbProp(SAVE..n..":MOD",0) end
 return viderObjet(self,slot)
end
local affecterObjet=Q.assign
Q.assign=function(self,slot,source,deferRefresh)
 local ok=affecterObjet(self,slot,source,deferRefresh)
 local n=slotNumber(slot)
 if ok and n and db(SAVE..n..":MOD")~=0 then
  setDbProp(SAVE..n..":MOD",0)
  Q.lastRefresh=nil
  if not deferRefresh then Q:update() end
 end
 return ok
end
-- Ranger a la souris (retouche de l'installateur) : le mod suit sa case.
if Q.canSwap and Q.swap then
 local peutObjet,echangeObjet=Q.canSwap,Q.swap
 Q.canSwap=function(self,a,b)
  if peutObjet(self,a,b) then return true end
  a,b=slotNumber(a),slotNumber(b)
  local window=getUI(ROOT)
  if not a or not b or a==b or (window and window.locked==true) then return false end
  return db(SAVE..a..":MOD")~=0
 end
 Q.swap=function(self,a,b)
  local ma,mb=db(SAVE..a..":MOD"),db(SAVE..b..":MOD")
  setDbProp(SAVE..a..":MOD",mb);setDbProp(SAVE..b..":MOD",ma)
  return echangeObjet(self,a,b)
 end
end
-- La fenetre de choix : le bouton Mods (ou Objets) passe d'une liste a l'autre.
local choisirObjet=Q.choose
Q.choose=function(self,slot)
 local n=slotNumber(slot)
 Q.chooseMods=n~=nil and db(SAVE..n..":MOD")~=0
 return choisirObjet(self,slot)
end
local remplirObjets=Q.fillChooser
Q.fillChooser=function(self,page)
 local lignes=Q:modLignes()
 local mode=getUI(CHOIX..":mode")
 if #lignes==0 then Q.chooseMods=false end
 if mode then
  mode.active=#lignes>0
  mode.hardtext=PadUI:tr(Q.chooseMods and "objets" or "mods")
 end
 if not Q.chooseMods then
  for n=1,CHOIX_PAR_PAGE do
   for _,id in ipairs({"mi","mb"}) do
    local el=getUI(CHOIX..":"..id..n)
    if el then el.active=false end
   end
  end
  PadUI:setText(CHOIX..":choose_title",PadUI:tr("choose"))
  return remplirObjets(self,page)
 end
 PadUI:setText(CHOIX..":choose_title",PadUI:tr("choose_mod"))
 local pages=math.max(1,math.ceil(#lignes/CHOIX_PAR_PAGE))
 page=math.max(1,math.min(pages,page or 1))
 Q.chooseModList,Q.choosePageNo=lignes,page
 for n=1,CHOIX_PAR_PAGE do
  local e=lignes[(page-1)*CHOIX_PAR_PAGE+n]
  local c=getUI(CHOIX..":c"..n)
  if c then c.active=false end
  local bg=getUI(CHOIX..":bg"..n)
  if bg then bg.active=e~=nil end
  local mi=getUI(CHOIX..":mi"..n)
  if mi then
   mi.active=e~=nil
   if e then mi.texture=e.icon or "blank.tga" end
  end
  local mb=getUI(CHOIX..":mb"..n)
  if mb then
   mb.active=e~=nil
   if e then mb.tooltip=PadUIuc(Q:modNom(e)) end
  end
 end
 local label=getUI(CHOIX..":page")
 if label then label.hardtext=page.." / "..pages end
 for _,id in ipairs({"prev","next","page"}) do
  local el=getUI(CHOIX..":"..id)
  if el then el.active=pages>1 end
 end
end
function Q:chooseMode()
 Q.chooseMods=not Q.chooseMods
 Q:fillChooser(1)
end
function Q:chooseModIndex(n)
 local e=Q.chooseModList and Q.chooseModList[((Q.choosePageNo or 1)-1)*CHOIX_PAR_PAGE+n]
 local slot=slotNumber(Q.chooseSlot)
 if not e or not slot then return end
 for _,field in ipairs(FIELDS) do setDbProp(SAVE..slot..":"..field,0) end
 setDbProp(SAVE..slot..":INDEX",0)
 setDbProp(SAVE..slot..":MOD",Q:modNombre(e))
 Q.chooseSlot=nil
 runAH(getUICaller(),"leave_modal","")
 local chooser=getUI(CHOIX)
 if chooser then chooser.active=false end
 Q.lastRefresh=nil
 local window=getUI(ROOT)
 if window then window:invalidateCoords() end
end
"""


# Editer action (23/11, demande de Ludo) : la fenetre s'ouvre a la hauteur de
# sa composition, sans barre de defilement (voir phrase.xml plus bas).
PHRASE_TAILLE_LUA = """-- Ajout (23/11) : Editer action s'ouvre a la hauteur de sa composition, une
-- ligne de 28 px par brique (racine, obligatoires, options, credits), sans
-- barre de defilement. Les liaisons de phrase.xml gardent des hauteurs fixes
-- (en secours) ; ce code les corrige a chaque image ou la fenetre est
-- affichee (setOnDraw, accroche par S:tick). Mesures du jeu : liste a 2 px du
-- haut + 4 de marge, fond = liste + 36, colonnes = liste - 2, fenetre =
-- haut du fond + liste + 74, jamais moins que les 352 px du jeu (la colonne
-- de droite : total, description, balance, boutons).
local PHRASE='ui:interface:phrase_composition'
local function phrasePoser(e,k,v) if e and e[k]~=v then e[k]=v end end
function PadUIPhraseTaille()
 local e=PadUIPhraseElements
 if not e then
  local P=PHRASE..':header_opened'
  -- padui_back : seulement la fenetre de PadUI ; sans le style PadUI, c'est
  -- celle du jeu (lignes de 26 px, autre geometrie) : on n'y touche pas.
  e={pad=getUI(P..':padui_back'),haut=getUI(P),back=getUI(P..':back'),root=getUI(P..':back:back_root'),
     col1=getUI(P..':back:col1'),col2=getUI(P..':back:col2'),briques=getUI(P..':bricks'),
     lignes={}}
  -- phrase_max_brick = 64 lignes (main_back0 a main_back63).
  for i=0,63 do local l=getUI(P..':bricks:main_back'..i);if l then e.lignes[#e.lignes+1]=l end end
  PadUIPhraseElements=e
 end
 if not e.pad or getDbProp('UI:PHRASE:BUILD:MAIN:0:SHEET')==0 then return end
 local n=0
 for _,l in ipairs(e.lignes) do if not l.active then break end;n=n+1 end
 local haut=getDbProp('UI:PHRASE:BUILD:RESTRICT_COMBAT:ENABLED')~=0 and 142 or 74
 local liste=n*28+6
 -- Jamais plus haute que l'ecran : au-dela seulement, la barre du jeu
 -- revient d'elle-meme (elle s'allume quand la liste depasse max_h).
 local _,ecran=getWindowSize()
 local vue=math.min(liste,math.max(202,(tonumber(ecran) or 1080)-60-haut-74))
 phrasePoser(e.briques,'max_h',vue)
 phrasePoser(e.back,'h',vue+36)
 phrasePoser(e.root,'h',vue+36)
 phrasePoser(e.col1,'h',vue-2)
 phrasePoser(e.col2,'h',vue-2)
 phrasePoser(e.haut,'h',math.max(352,haut+vue+74))
end
function PadUIPhraseAccrocher()
 if PadUIPhraseAccroche then return end
 local w=getUI(PHRASE)
 if w and pcall(setOnDraw,w,'pcall(PadUIPhraseTaille)') then PadUIPhraseAccroche=true end
end
"""


# Boussole etirable (23/11, demande de Naoloute, choix de Ludo) : le radar
# s'agrandit avec la fenetre (voir compass.xml plus bas).
BOUSSOLE_TAILLE_LUA = """-- Ajout (23/11) : la boussole s'etire a la souris. Le radar dessine ses
-- points a sa propre taille (view_radar.cpp) : plus grand, les memes points
-- s'ecartent et l'amas devient lisible. Le fond du radar, le radar, la fleche
-- 3D et les boutons de zoom suivent la fenetre, a l'echelle k = plus petit
-- rapport a la taille du jeu (182 x 158 : 156 de fond + 1 px de cadre
-- no_bord en haut et en bas) ; les icones des coins suivent d'elles-memes.
-- Seulement des elements connus par leur id (jamais de parcours de
-- ui:interface). Accroche par S:tick (setOnDraw de la boussole). La
-- boussole est une fenetre ouverte (en-tete header_opened) : le jeu
-- n'etire pas une fenetre fermee ; l'icfg la referme, on la rouvre.
local BOUSSOLE='ui:interface:compass'
local function boussolePoser(e,k,v) if e and e[k]~=v then e[k]=v end end
function PadUIBoussoleTaille()
 local e=PadUIBoussoleElements
 if not e then
  local B=BOUSSOLE
  local w=getUI(B)
  if not w then return end
  e={w=w,fond=getUI(B..':header_opened'),fleche=getUI(B..':arrow3d'),visuel=getUI(B..':visuel'),
     disque=getUI(B..':visuel:back'),radar=getUI(B..':visuel:radar'),portee=getUI(B..':visuel:range'),
     plus=getUI(B..':visuel:zoom_in'),moins=getUI(B..':visuel:zoom_out'),
     bande=getUI(B..':padui_direction_back'),menu=getUI(B..':open_menu')}
  PadUIBoussoleElements=e
 end
 -- Sans le style PadUI, c'est la boussole du jeu (son compass.xml : fermee,
 -- sans header_opened, pas etirable) : on n'y touche pas. Ouverte, elle se
 -- reduit a son cadre et le radar disparait (1.3.23, Yzatis) ; l'icfg garde
 -- cet etat : on la referme.
 if not e.fond then
  if e.w.opened then e.w.opened=false end
  return
 end
 -- Ouverte : le jeu n'etire pas une fenetre fermee, et l'icfg la referme.
 if not e.w.opened then e.w.opened=true end
 local W,H=e.w.w,e.w.h
 local k=math.max(1,math.min(W/182,H/158))
 local function r(v) return math.floor(v*k+0.5) end
 boussolePoser(e.fond,'h',H-2)
 boussolePoser(e.fleche,'w',r(142));boussolePoser(e.fleche,'h',r(142))
 boussolePoser(e.visuel,'w',r(128));boussolePoser(e.visuel,'h',r(128));boussolePoser(e.visuel,'y',-r(8))
 boussolePoser(e.disque,'w',r(128));boussolePoser(e.disque,'h',r(128))
 boussolePoser(e.radar,'w',r(108));boussolePoser(e.radar,'h',r(108));boussolePoser(e.radar,'y',r(8))
 boussolePoser(e.portee,'y',r(20))
 -- Boutons de 18 px : leur centre suit (103,35) et (24,35) du disque de 128.
 boussolePoser(e.plus,'x',r(103)-9);boussolePoser(e.plus,'y',r(35)-9)
 boussolePoser(e.moins,'x',r(24)-9);boussolePoser(e.moins,'y',r(35)-9)
 boussolePoser(e.bande,'w',W-2)
 boussolePoser(e.menu,'w',W-2)
end
function PadUIBoussoleAccrocher()
 if PadUIBoussoleAccroche then return end
 local w=getUI(BOUSSOLE)
 if w and pcall(setOnDraw,w,'pcall(PadUIBoussoleTaille)') then PadUIBoussoleAccroche=true end
end
"""


def blocs_retours(origine, modules):
    """Retours du 23/10 : {module: {fichier: [blocs]}}."""
    out = {"barre": {}, "base": {}}
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "barre"])
    debut = ix.index('<group type="list_sheet" nature="item" id="list" posref="TL TL" value="%bag"')
    fin = ix.index("</group>", debut) + len("</group>")
    cases = []
    for n in range(1, CHOIX_COLONNES * CHOIX_LIGNES + 1):
        x = 10 + ((n - 1) % CHOIX_COLONNES) * 46
        y = -24 - ((n - 1) // CHOIX_COLONNES) * 46
        cases.append(
            f'<view type="bitmap" id="bg{n}" posref="TL TL" x="{x}" y="{y}" w="40" h="40" scale="true" '
            f'texture="w_slot_item.tga" global_color="false" active="false" />'
            f'<ctrl type="sheet" nature="item" id="c{n}" posref="TL TL" x="{x}" y="{y}" value="{CHOIX_VIDE}" '
            f'dragable="false" use_quantity="true" use_quality="true" onclick_l="lua" '
            f'params_l="PadUIQuickbar:chooseIndex({n})" onclick_r="open_help_auto" tooltip_parent="ctrl" '
            f'tooltip_posref="BM TM" tooltip_posref_alt="TM BM" active="false" />'
            # Mods du Menu de la Lune (11/11) : l'icone et un bouton a la meme place.
            f'<view type="bitmap" id="mi{n}" posref="TL TL" x="{x + 4}" y="{y - 4}" w="32" h="32" scale="true" '
            f'texture="blank.tga" global_color="false" active="false" />'
            f'<ctrl type="button" id="mb{n}" button_type="push_button" posref="TL TL" x="{x}" y="{y}" w="40" h="40" '
            f'scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" '
            f'col_over="255 255 255 40" col_pushed="255 255 255 80" global_color_normal="false" '
            f'global_color_over="false" global_color_pushed="false" onclick_l="lua" '
            f'params_l="PadUIQuickbar:chooseModIndex({n})" tooltip="" tooltip_parent="ctrl" '
            f'tooltip_posref="BM TM" tooltip_posref_alt="TM BM" active="false" />')
    bas = -24 - CHOIX_LIGNES * 46 - 4
    grille = ("\n    ".join(cases) +
              f'\n    <ctrl style="new_element_content" id="prev" posref="TL TL" x="10" y="{bas}" hardtext="&lt;" '
              'onclick_l="lua" params_l="PadUIQuickbar:choosePage(-1)" active="false" />'
              f'\n    <view type="text" id="page" posref="TM TM" x="0" y="{bas - 3}" fontsize="10" shadow="true" '
              'color="245 235 210 255" global_color="false" hardtext="" active="false" />'
              f'\n    <ctrl style="new_element_content" id="next" posref="TR TR" x="-10" y="{bas}" hardtext="&gt;" '
              'onclick_l="lua" params_l="PadUIQuickbar:choosePage(1)" active="false" />'
              '\n    <ctrl style="text_button_16" id="mode" posref="TR TR" x="-28" y="-3" hardtext="Mods" '
              'onclick_l="lua" params_l="PadUIQuickbar:chooseMode()" active="false" />')
    variable = '<variable entry="UI:SAVE:PADUI:HIDE_SELF" type="sint32" value="0" />'
    vides = "".join(f'<variable entry="{CHOIX_VIDE}:{f}" type="sint32" value="0" />\n  '
                    for f in ("SHEET", "QUALITY", "QUANTITY"))
    # Le mod d'une case (11/11), cases 1 a 32.
    vides += '<variable entry="UI:SAVE:PADUI:ITEMS:$i:MOD" type="sint32" value="0" size="33" />\n  '
    out["barre"]["interaction.xml"] = [_bloc(ix, ix[debut:fin], grille), _bloc(ix, variable, vides + variable)]

    # Barre rapide : la molette posee sur la fenetre et non dans son contenu
    # (les cases d'objets du contenu passent avant elle et la gardaient) ; a
    # droite, les fleches et le numero de la barre comme pour les mains du
    # jeu (W_slot_number, W_arrow_up_1 / down_1), donc 22 px de plus ; la
    # bulle des cases sous la case.
    debut = ix.index('<group type="container" id="padui_items"')
    fen = ix[debut:ix.index('<tree node="padui_items"', debut)]
    tete = re.match(r'<group type="container" id="padui_items"[^>]*>', fen).group(0)
    molette = re.search(r'\s*<group id="molette" type="group_wheel"[^>]*/>', fen).group(0)
    page = re.search(r'<view type="text" id="page" [^>]*/>', fen).group(0)
    derniere = re.search(r'<view type="text" id="label32" [^>]*/></group>', fen).group(0)
    blocs_fen = [
        # Clic droit hors des cases : le menu du jeu (opacite, couleurs), et
        # les deux fonds prennent l'opacite de la fenetre.
        _bloc(ix, tete, tete.replace('max_w="378"', 'max_w="420"').replace(
            ' right_button="false"', ' right_button="false" group_onclick_r="active_menu" '
            'group_params_r="menu=ui:interface:base_menu_with_color"', 1)),
    ] + [
        _bloc(ix, fond, fond.replace('<view type="bitmap" id="back" ', '<view type="bitmap" id="back" inherit_gc_alpha="true" ', 1))
        for fond in re.findall(r'<view type="bitmap" id="back" posref="TL TL" w="376" [^>]*/>', fen)
    ] + [
        _bloc(ix, molette, ""),
        _bloc(ix, derniere, derniere + '\n    <group id="molette" type="group_wheel" posref="TL TL" sizeref="wh" w="0" h="0" '
                                       'on_wheel_up="lua" on_wheel_up_params="PadUIQuickbar:turn(-1)" on_wheel_down="lua" '
                                       'on_wheel_down_params="PadUIQuickbar:turn(1)" />'),
        _bloc(ix, page,
              '<view type="bitmap" id="page_back" posref="MR MR" x="-4" y="0" texture="W_slot_number.tga" '
              'global_color="false" render_layer="2" />'
              '<view type="text" id="page" posparent="page_back" posref="MM MM" x="0" y="0" fontsize="10" shadow="true" '
              'color="255 255 255 255" global_color="false" hardtext="1" render_layer="3" />'
              '<ctrl type="button" id="page_up" button_type="push_button" posref="TR TR" x="-4" y="-3" '
              'tx_normal="W_arrow_up_1.tga" tx_pushed="W_arrow_up_1.tga" tx_over="W_button_12_over.tga" '
              'global_color_normal="false" global_color_pushed="false" global_color_over="false" '
              'onclick_l="lua" params_l="PadUIQuickbar:turn(-1)" tooltip="Barre précédente" />'
              '<ctrl type="button" id="page_down" button_type="push_button" posref="BR BR" x="-4" y="3" '
              'tx_normal="W_arrow_down_1.tga" tx_pushed="W_arrow_down_1.tga" tx_over="W_button_12_over.tga" '
              'global_color_normal="false" global_color_pushed="false" global_color_over="false" '
              'onclick_l="lua" params_l="PadUIQuickbar:turn(1)" tooltip="Barre suivante" />'),
    ]
    for n in range(1, CASES + 1):
        case = re.search(rf'<ctrl type="sheet" nature="item" id="item{n}" [^>]*/>', fen).group(0)
        blocs_fen.append(_bloc(ix, case, case[:-2] + ' tooltip_parent="ctrl" tooltip_posref="BM TM" '
                                                     'tooltip_posref_alt="TM BM" />'))
    # L'icone d'un mod du Menu de la Lune sur la case (11/11), placee par le Lua.
    for n in range(1, CASES + 1):
        manque = re.search(rf'<view type="text" id="missing{n}" [^>]*/>', fen).group(0)
        case = re.search(rf'<ctrl type="sheet" nature="item" id="item{n}" [^>]*/>', fen).group(0)
        x, y = (int(re.search(rf' {k}="(-?\d+)"', case).group(1)) for k in ("x", "y"))
        blocs_fen.append(_bloc(ix, manque, manque +
                               f'\n      <view type="bitmap" id="modicon{n}" posref="TL TL" x="{x + 4}" y="{y - 4}" '
                               'w="32" h="32" scale="true" texture="blank.tga" global_color="false" '
                               'render_layer="2" active="false" />'))
    out["barre"]["interaction.xml"] += blocs_fen

    it = _texte_courant(origine, modules, "padui_items.lua", ["base", "barre"])
    entree = ' runAH(control,"enter_modal","group=ui:interface:padui_item_choose")\nend\n'
    out["barre"]["padui_items.lua"] = [
        _bloc(it, entree, ' runAH(control,"enter_modal","group=ui:interface:padui_item_choose")\n'
                          " -- Ajout : la grille triee, a la premiere page.\n Q:fillChooser(1)\nend\n"),
        _bloc(it, " local family=Q:family(ref.SHEET)\n if EQUIP[family] then\n",
              " local family=Q:family(ref.SHEET)\n"
              ' if family=="PET_ANIMAL_TICKET" then Q:openAnimals(); return end\n'
              # The kami / karavan teleport artefacts (tp_interface_<camp>,
              # family SCROLL) open like "Open" of the bag menu, not their info
              # window (asked by Ludo, tried in game 03/11). "Open" only runs
              # the sheet's Lua command, artefact:startInterface('<camp>')
              # (gamedev.bnp, tp_interface.lua). Attached (the default), its
              # list shows inside the inventory's bag: closed when clicking
              # from the bar, so the inventory opens first. Calling the
              # item_text_display handler from the bar does nothing (no
              # modal of the bag menu behind it).
              ' if family=="SCROLL" then\n'
              '  local nom=""\n'
              '  pcall(function() nom=string.lower(tostring(getSheetName(ref.SHEET))) end)\n'
              '  local camp=string.match(nom,"^tp_interface_(%a+)%.sitem$")\n'
              '  if camp and artefact and artefact.startInterface then\n'
              '   if getDbProp("UI:SAVE:TELEPORT:ISDETACHED")==0 then\n'
              '    local inv=getUI("ui:interface:inventory")\n'
              '    if inv then inv.active=true; inv.opened=true; pcall(setTopWindow,inv) end\n'
              '   end\n'
              '   if pcall(function() artefact:startInterface(camp) end) then return end\n'
              '  end\n'
              ' end\n'
              " if EQUIP[family] then\n"),
        _bloc(it, "function Q:context(slot)\n",
              CHOIX_LUA.format(vide=CHOIX_VIDE, par_page=CHOIX_COLONNES * CHOIX_LIGNES) + "function Q:context(slot)\n"),
        _bloc(it, " local barWidth=10+46*columns\n",
              " -- Ajout : 22 px a droite pour les fleches et le numero de la barre.\n"
              " local barWidth=10+46*columns+22\n"),
        _bloc(it, "function Q:start()\n", MODS_BARRE_LUA + "function Q:start()\n"),
    ]

    # Reglages : 400 px ne suffisaient pas a l'onglet Disposition (sa note, sur
    # trois lignes en francais, etait coupee par la page de 324 px). Fenetre
    # plus haute, etirable en largeur et en hauteur ; le contenu suit. 540 px
    # depuis les cinq cases des mods de la page Fenetres (window11 a 15).
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    debut = ix.index('<group type="container" id="padui_settings"')
    tete = ix[debut:ix.index('<group id="page0"', debut)]
    neuve = (tete
             .replace('w="360" h="400"', 'w="360" h="540"', 1)
             .replace('resizer="false"', 'resizer="true" pop_min_w="360" pop_max_w="640" pop_min_h="540" pop_max_h="900"', 1)
             .replace('<group id="header_opened" w="358" h="20"', '<group id="header_opened" sizeref="w" w="-2" h="20"', 1)
             .replace('id="back" posref="TL TL" x="0" y="0" w="358" h="20"', 'id="back" posref="TL TL" x="0" y="0" sizeref="w" w="0" h="20"', 1)
             .replace('id="close_back" posref="TL TL" x="330"', 'id="close_back" posref="TR TR" x="0"', 1)
             .replace('id="close_text" posref="TL TL" x="335"', 'id="close_text" posref="TR TR" x="-16"', 1)
             .replace('id="close" posref="TL TL" x="330"', 'id="close" posref="TR TR" x="0"', 1)
             .replace('<group id="content" w="358" h="380"', '<group id="content" sizeref="wh" w="-2" h="-20"', 1)
             .replace('id="back" posref="TL TL" x="0" y="0" w="358" h="380"', 'id="back" posref="TL TL" x="0" y="0" sizeref="wh" w="0" h="0"', 1))
    if neuve.count('sizeref=') != 4 or 'posref="TR TR"' not in neuve:
        sys.exit("reglages : en-tete inattendu")
    # Clic droit sur l'en-tete : le menu du jeu (opacite, couleurs). Les deux
    # fonds de la fenetre prennent alors son opacite (inherit_gc_alpha, comme
    # les fonds des tchats).
    neuve = (neuve
             .replace('<group id="header_opened" sizeref="w" w="-2" h="20"',
                      '<group id="header_opened" sizeref="w" w="-2" h="20" group_onclick_r="active_menu" '
                      'group_params_r="menu=ui:interface:base_menu_with_color"', 1)
             .replace('id="back" posref="TL TL" x="0" y="0" sizeref="w" w="0" h="20"',
                      'id="back" posref="TL TL" x="0" y="0" sizeref="w" w="0" h="20" inherit_gc_alpha="true"', 1)
             .replace('id="back" posref="TL TL" x="0" y="0" sizeref="wh" w="0" h="0"',
                      'id="back" posref="TL TL" x="0" y="0" sizeref="wh" w="0" h="0" inherit_gc_alpha="true"', 1))
    if neuve.count('inherit_gc_alpha="true"') != 2 or "group_onclick_r" not in neuve:
        sys.exit("reglages : fonds ou en-tete inattendus")
    # La croix sort de l'en-tete et se pose sur la fenetre, en haut a droite :
    # le jeu ne donne pas sa largeur a un en-tete en sizeref, et une croix
    # calee a sa droite ne se voyait plus. Posee sur la fenetre, elle suit le
    # bord quand on l'elargit (comme le titre de Deplacement multiple). C'est
    # la croix du jeu, plus la croix maison.
    croix = re.findall(r'\s*<(?:view|ctrl) type="[a-z]+" id="close(?:_back|_text)?" [^>]*/>', neuve)
    if len(croix) != 3:
        sys.exit("reglages : croix inattendue")
    for t in croix:
        neuve = neuve.replace(t, "", 1)
    neuve = neuve.replace('<group id="content"', _croix_du_jeu("padui_settings") + "\n    "
                          + '<group id="content"', 1)
    blocs = [_bloc(ix, tete, neuve)]
    # Timers et Alerte boss : la croix du jeu aussi.
    blocs.append(_bloc(ix, _croix_maison(ix, "padui_timers"), _croix_du_jeu("padui_timers")))
    boss = re.search(r'<ctrl type="button" id="close" [^>]*/>', ix[ix.index('id="padui_boss_alert"'):]).group(0)
    if "padui_boss_alert:active" not in boss:
        sys.exit("padui_boss_alert : croix inattendue")
    blocs.append(_bloc(ix, boss, _croix_du_jeu("padui_boss_alert")))
    # Fenetre « Affichage des fenetres » : PadUI 0.8.10 y met un en-tete de
    # 830 px dans une fenetre de 750 au plus ; le cadre s'arretait a 750 et
    # la bordure du bas manquait. L'en-tete reprend la hauteur de la fenetre
    # moins 20, comme dans l'original du jeu (570 pour 590).
    tb = _texte_courant(origine, modules, "taskbar.xml", ["base"])
    tete_fen = '<group id="header_opened" x="0" y="0" w="620" h="830" posref="TL TL" />'
    out["base"].setdefault("taskbar.xml", []).append(
        _bloc(tb, tete_fen, tete_fen.replace('h="830"', 'h="730"')))
    # La taille du texte en jeu (police_en_jeu) : PadUI 0.8.10 la changeait par
    # l'action "set" de fontsize, que le jeu refuse (fontsize n'est pas une
    # propriete Lua de CViewText) : rien ne changeait, et le journal recevait
    # 21 600 avertissements a chaque connexion. Elle se regle maintenant dans
    # l'installateur ; le code et les trois boutons de la page Apparence partent.
    reglages = ix[ix.index('<group type="container" id="padui_settings"'):]
    for ident in ("font_text", "font-1_back", "font-1_text", "font-1", "font0_back", "font0_text", "font0",
                  "font1_back", "font1_text", "font1"):
        el = re.search(rf'<(?:view|ctrl) type="[a-z]+" id="{re.escape(ident)}" [^>]*/>', reglages).group(0)
        blocs.append(_bloc(ix, el, el.replace(f'id="{ident}" ', f'id="{ident}" active="false" ', 1)))
    # Conversations privees : le clic droit sur l'en-tete ouvre le menu du jeu
    # (opacite, couleurs), comme sur les autres fenetres de discussion.
    menu = ' group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_chat_box_menu"'
    for tete in ("closeTellHeader", "openTellHeader"):
        avant = f'on_active_params="game:{tete}(\'#id\')" sizeref="w"'
        blocs.append(_bloc(ix, avant, avant + menu))
    # Environs : la croix est dans l'en-tete que le module reecrit.
    ev = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    out["environs"] = {"interaction.xml": [_bloc(ev, _croix_maison(ev, "padui_mobs"), _croix_du_jeu("padui_mobs"))]}
    # Environs : la patrouille de Kirosta (la macro "patrouille" de Xiom) dans
    # la liste, donc ciblable au clic et par le ciblage auto. Noms exacts du
    # jeu (string_client.pack), sans force ni niveau connus.
    cat = _texte_courant(origine, modules, "padui_mob_catalog.lua", ["base", "environs"])
    fin_cat = "}\nPadUIMobCatalog"
    # Environs : a droite du nom, 12 px avant la colonne Nb., la distance (place pour "1234 m") de la plus proche de ces
    # creatures et la fleche qui la montre (celles de la Cible, seulement si
    # le module Cible est installe : ses images viennent avec lui). La
    # position d'une creature est dans SERVER:Entities:E<slot>:P0 et P1, en mm.
    debut_mobs = ev.index('<group type="container" id="padui_mobs"')
    for n in range(MAX_LIGNES_ENVIRONS):
        i = ev.index(f'<group id="row{n}" ', debut_mobs)
        fin = f'params_l="PadUIMobs:announce({n},2)" /></group>'
        ligne = ev[i:ev.index(fin, i) + len(fin)]
        neuve = ligne.replace('id="name" posref="TL TL" x="45" y="-3" fontsize="10" line_maxw="176"',
                              'id="name" posref="TL TL" x="45" y="-3" fontsize="10" line_maxw="105"', 1)
        neuve = neuve[:-len("</group>")] + (
            '<view type="bitmap" id="arrow" posref="TL TL" x="154" y="-2" w="14" h="14" texture="padui_fleche_00.tga" '
            'scale="true" color="200 215 225 255" global_color="false" active="false" />'
            '<view type="text" id="dist" posref="TL TL" x="170" y="-3" fontsize="9" line_maxw="44" multi_line="false" '
            'hardtext="" color="200 215 225 255" shadow="true" global_color="false" /></group>')
        if 'line_maxw="105"' not in neuve:
            sys.exit(f"Environs ligne {n} : nom introuvable")
        out["environs"]["interaction.xml"].append(_bloc(ev, ligne, neuve))
    mo = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    force = ("   text('row'..index..':force',entry.force and tostring(entry.force) or '--')\n"
             "   -- Ajout : le bouton d'equipe seulement en equipe.\n")
    out["environs"]["padui_mobs.lua"] = [
        _bloc(mo, "function M:render()\n", DISTANCE_LUA + "function M:render()\n"),
        _bloc(mo, force, force.replace("   -- Ajout : le bouton", "   M:distance(index,entry)\n   -- Ajout : le bouton", 1)),
        _bloc(mo, "put(p..':count','x',226+extra);",
              "put(p..':count','x',226+extra);put(p..':arrow','x',154+extra);put(p..':dist','x',170+extra);"),
    ]
    out["environs"]["padui_mob_catalog.lua"] = [_bloc(cat, fin_cat,
        " -- Ajout : la patrouille de Kirosta.\n"
        " ['Grand Kirosta']={kind='named'},\n"
        " ['Kirosta épouvantable']={kind='named'},\n"
        # Les rois marauds (Dante le Taquin fait avec la guilde le 25/10).
        " -- Ajout : les rois marauds.\n"
        " ['Dante le Taquin']={kind='boss'},\n"
        " ['Lixie la Furieuse']={kind='boss'},\n"
        " ['Pei-Ruz le Pourri']={kind='boss'},\n"
        " ['Pei-Ziao le Pernicieux']={kind='boss'},\n"
        " ['Sirgio le Méchant']={kind='boss'},\n"
        # Pas de noms en plus d'apres le wiki : seulement les niveaux de la
        # liste (demande de Ludo du 11/11 ; 49 noms ajoutes ce jour-la par
        # erreur, retires le 12/11 avant publication).
        + fin_cat)]
    for n in range(4):
        page = re.search(rf'<group id="page{n}" w="342" h="324"', ix[debut:]).group(0)
        blocs.append(_bloc(ix, page, page.replace('h="324"', 'h="384"')))
    sauve = '<view type="text" id="saved" posref="TL TL" x="8" y="-368"'
    blocs.append(_bloc(ix, sauve, '<view type="text" id="saved" posref="BL BL" x="8" y="6"'))
    out["base"]["interaction.xml"] = blocs

    # Carte : les deux cases du bandeau l'une sous l'autre, au meme bord
    # gauche, a droite du bandeau (Tout afficher sur la ligne de l'heure,
    # Reperes sur celle de la meteo) ; legende des drapeaux plus grande.
    mx = _texte_courant(origine, modules, "map.xml", ["base", "carte"])
    tout = 'id="padui_all" button_type="toggle_button" posparent="time" posref="MR ML" x="14" y="0"'
    legende = []
    for ident in ("padui_leg_sup", "padui_leg_xl"):
        image = re.search(rf'<view type="bitmap" id="{ident}" [^>]*/>', mx).group(0)
        texte = re.search(rf'<view type="text" id="{ident}_t" [^>]*/>', mx).group(0)
        legende += [_bloc(mx, image, image.replace('w="16" h="16"', 'w="19" h="19"')),
                    _bloc(mx, texte, texte.replace('fontsize="11"', 'fontsize="13"'))]
    out["carte"] = {"map.xml": [_bloc(mx, tout, 'id="padui_all" button_type="toggle_button" posparent="parent" '
                                                'posref="TR TR" x="-112" y="-4"')] + legende}
    mx = _texte_courant(origine, modules, "map.xml", ["base", "mappins"])
    reperes = 'id="lune_pins" button_type="toggle_button" posref="TR TR" x="-62" y="-2"'
    out["mappins"] = {"map.xml": [_bloc(mx, reperes, 'id="lune_pins" button_type="toggle_button" posref="TR TR" '
                                                     'x="-112" y="-20" w="14" h="14" scale="true"')]}

    # Fenetres Joueur, Cible et Encombrement dans le cadre du jeu : un peu
    # d'air a droite (jauges de 188 a 184 px) et en bas (6 px) ; chez le
    # Joueur, Esquive et Parade plus hautes (16 -> 22) et un fond derriere
    # Choisir une competence.
    pl = _texte_courant(origine, modules, "player.lua", ["base", "personnage"])
    out["personnage"] = {"player.lua": [
        _bloc(pl, "    local full = zround(188 * k)\n", "    local full = zround(184 * k)\n"),
        _bloc(pl, "        defense.y = -(ui.h + zround(2 * k)); ui.h = ui.h + zround(20 * k)\n"
                  "        defense.w = full; defense.h = zround(16 * k)\n",
              "        defense.y = -(ui.h + zround(2 * k)); ui.h = ui.h + zround(26 * k)\n"
              "        defense.w = full; defense.h = zround(22 * k)\n"),
        _bloc(pl, "                if n then n.x = (i - 1) * (half + zround(4 * k)); n.w = half; n.h = zround(16 * k) end\n",
              "                if n then n.x = (i - 1) * (half + zround(4 * k)); n.w = half; n.h = zround(22 * k) end\n"),
        _bloc(pl, "    window.h = zround(24 * k) + ui.h\n", "    window.h = zround(30 * k) + ui.h\n"),
        _bloc(pl, "    if getUI('ui:interface:player:content:padui_defense') then h = h + 20 end\n",
              "    if getUI('ui:interface:player:content:padui_defense') then h = h + 26 end\n"
              "    -- Ajout : la marge du bas.\n    h = h + 6\n"),
        _bloc(pl, "        if back then back.w = full end\n",
              "        if back then back.w = full - zround(8 * k) end\n"
              "        local fond = getUI('ui:interface:player:content:padui_skill:fond')\n"
              "        if fond then fond.w = full; fond.h = zround(26 * k) end\n"),
        _bloc(pl, "    {'content:padui_skill:name', 10}, {'content:padui_skill:level', 10},\n",
              "    {'content:padui_skill:name', 10}, {'content:padui_skill:level', 10},\n"
              "    {'content:padui_skill:choose_text', 10},\n"),
    ]}
    px = _texte_courant(origine, modules, "player.xml", ["base", "personnage"])
    competence = '<group id="padui_skill" posref="TL TL" x="5" y="-84" w="188" h="26">'
    # Choisir une competence, Esquive et Parade : le bouton natif du jeu en
    # fond ; sans competence choisie, le texte centre (choose_text).
    out["personnage"]["player.xml"] = [_bloc(px, competence, competence + "\n        "
        + _natif("fond", 'x="0" y="0" w="188" h="26"') +
        '\n        <view type="text" id="choose_text" posref="MM MM" x="0" y="0" fontsize="10" '
        'color="245 235 210 255" shadow="true" global_color="false" hardtext="" active="false" />')]
    for ident in ("dodge_back", "parry_back"):
        balise = re.search(rf'<view type="bitmap" id="{ident}" [^>]*/>', px).group(0)
        x = re.search(r' x="(\d+)"', balise).group(1)
        # Avec un aplat (sel) de la couleur d'en-tete, montre sur le mode
        # choisi (inventory_compact) : teinter les morceaux ne se voyait pas.
        natif = _natif(ident, f'x="{x}" y="0" w="92" h="22"').replace("</group>",
            '<view type="bitmap" id="sel" posref="TL TL" x="3" y="-3" w="-6" h="-6" sizeref="wh" '
            'texture="blank.tga" scale="true" global_color="false" color="0 0 0 0" /></group>', 1)
        out["personnage"]["player.xml"].append(_bloc(px, balise, natif))
    for ident in ("dodge_button", "parry_button"):
        balise = re.search(rf'<ctrl type="button" id="{ident}" [^>]*/>', px).group(0)
        out["personnage"]["player.xml"].append(_bloc(px, balise, balise.replace(' h="16"', ' h="22"', 1)))
    for ident, x in (("name", 6), ("level", -6)):
        balise = re.search(rf'<view type="text" id="{ident}" posref="T[LR] T[LR]" y="-1"', px).group(0)
        out["personnage"]["player.xml"].append(_bloc(px, balise, balise.replace(' y="-1"', f' x="{x}" y="-1"')))
    for ident in ("back", "fill"):
        balise = re.search(rf'<view type="bitmap" id="{ident}" posref="TL TL" y="-18"', px).group(0)
        out["personnage"]["player.xml"].append(_bloc(px, balise, balise.replace(' y="-18"', ' x="4" y="-18"')))
    # Jauges en toutes lettres (HP, S, A, F -> Vie, Seve, Endu, Concentr) ;
    # Esquive et Parade centres dans leur case.
    for ident, mot in (("jlife", "Vie"), ("jsap", "Sève"), ("jsta", "Endu"), ("jfoc", "Concentr")):
        jauge = re.search(rf'<instance template="compact_score" id="{ident}" text="[^"]*"', px).group(0)
        out["personnage"]["player.xml"].append(_bloc(px, jauge, re.sub(r'text="[^"]*"$', f'text="{mot}"', jauge)))
    for ident in ("dodge_text", "parry_text"):
        texte = re.search(rf'<view type="text" id="{ident}" [^>]*/>', px).group(0)
        out["personnage"]["player.xml"].append(
            _bloc(px, texte, texte.replace('posref="ML ML" x="4"', 'posref="MM MM" x="0"', 1)))
    sk = _texte_courant(origine, modules, "padui_skill.lua", ["base", "personnage"])
    out["personnage"]["padui_skill.lua"] = [
        _bloc(sk, ' local button=getUI(ROOT..":choose")\n',
              ' local button=getUI(ROOT..":choose")\n'
              ' -- Ajout : sans competence, le texte centre (choose_text).\n'
              ' local centre=getUI(ROOT..":choose_text")\n'
              ' if centre then centre.active=not S:valid(id);label.active=S:valid(id) end\n'),
        _bloc(sk, '  label.hardtext=PadUI:tr("skill_choose")\n',
              '  label.hardtext=PadUI:tr("skill_choose")\n'
              '  if centre then centre.hardtext=label.hardtext end\n')]

    # La fenetre Cible n'est plus calculee ici : refaite le 27/10 (1.1.10)
    # directement dans paquet/modules.json, qui fait foi pour elle
    # (injecter.py ne touche pas aux blocs du module cible).

    ic = _texte_courant(origine, modules, "inventory_compact.lua", ["base"])
    out["base"]["inventory_compact.lua"] = [
        _bloc(ic, "    if window then window.h = moved and 42 or 60; window:invalidateCoords() end\n",
              "    -- Modifie : 6 px de marge en bas.\n"
              "    if window then window.h = moved and 48 or 66; window:invalidateCoords() end\n"),
        _bloc(ic, "    fill.w = math.floor(188 * ratio + 0.5)\n", "    fill.w = math.floor(184 * ratio + 0.5)\n")]
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    for ident in ("bulk_back", "humidity_back"):
        balise = re.search(rf'<view type="bitmap" id="{ident}" posref="TL TL" x="5" y="-\d+" w="188"', ix).group(0)
        out["base"]["interaction.xml"].append(_bloc(ix, balise, balise.replace('w="188"', 'w="184"')))

    # Tchat : la barre de saisie 10 px plus haute, le texte remonte de 6. La
    # zone d'aide aux commandes (ebh), sous la saisie, prend la meme marge :
    # sinon son invite > ne tombe plus sous celle de la saisie et on en voit deux.
    debut = ix.index('<template name="padui_chat_edit"')
    tete = ix[debut:ix.index(">", debut) + 1]
    zone = ix[debut:ix.index("</template>", debut)]
    out["base"]["interaction.xml"].append(_bloc(ix, tete, tete.replace('text_y="0"', 'text_y="6"', 1)))
    for ident in ("ebh", "eb"):
        eb = re.search(rf'<group type="edit_box" sizeref="w" w="-8" id="{ident}" posref="TL TL" x="4" y="-4" child_resize_h="true"', zone).group(0)
        out["base"]["interaction.xml"].append(_bloc(ix, eb, eb + ' child_resize_hmargin="10"'))
    # Tchat : le trait sous les onglets part du dernier onglet et prend toute
    # la largeur de la fenetre, il depasse donc a droite : on le cache.
    sep = ('<view type="bitmap" id="sep" posparent="channel_select" posref="BR BL" sizeparent="parent" '
           'sizeref="w" w="0" h="1" scale="true" texture="blank.tga" color="166 166 166 255" />')
    out["base"]["interaction.xml"].append(_bloc(ix, sep, sep[:-3] + ' active="false" />'))

    # Reglages : la couleur d'accent colore les en-tetes, on l'appelle ainsi ;
    # ses six boutons, voiles a 70/255, ne se voyaient plus sur le fond du
    # cadre du jeu : la couleur pleine (190/255).
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    out["base"]["padui_settings.lua"] = [_bloc(reg, "accent='Couleur d’accent'", "accent='Couleur d’en-tête'")]
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    for n in range(6):
        pastille = re.search(rf'<view type="bitmap" id="color{n}_back" [^>]*color="\d+ \d+ \d+ 70"', ix).group(0)
        out["base"]["interaction.xml"].append(_bloc(ix, pastille, pastille[:-len(' 70"')] + ' 190"'))

    # (Les bulles d'aide du jeu en 13 par l'action "set" : retire, le jeu
    # refuse de changer fontsize depuis le Lua, voir police_en_jeu plus bas.)
    core = _texte_courant(origine, modules, "padui_core.lua", ["base"])
    out["base"]["padui_core.lua"] = []

    # Transparence : la cible, le tchat et les infos systeme gardent leur
    # propre opacite ; PadUI ne la regle que pour les fenetres de sa liste.
    st = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    out["base"]["padui_style.lua"] = [_bloc(st, ' "ui:interface:welcome_info"\n}',
        ' "ui:interface:welcome_info",\n'
        ' -- Ajout : la transparence pour la cible, le tchat et les infos systeme.\n'
        ' "ui:interface:target",\n "ui:interface:main_chat",\n "ui:interface:system_info"\n}')]

    # Fenetre de choix de la competence : titre en couleur d'en-tete souligne
    # d'un trait, une ligne sur deux plus foncee, survol plus visible, et en
    # bas des boutons natifs alignes (< << Retirer la selection >).
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    debut = ix.index('<group type="modal" id="padui_skill_choose"')
    zone = ix[debut:ix.index('<tree node=', debut)]
    titre = re.search(r'<view type="text" id="title" [^>]*/>', zone).group(0)
    blocs = [_bloc(ix, titre, titre + '<view type="bitmap" id="title_line" posref="TL TL" x="6" y="-22" w="348" h="1" '
                   'texture="blank.tga" scale="true" color="110 235 225 160" global_color="false" />')]
    for n in range(1, 15):
        bouton = re.search(rf'<ctrl type="button" [^>]*params_l="PadUISkill:selectRow\({n}\)" />', zone).group(0)
        neuf = bouton.replace('col_over="255 255 255 32"', 'col_over="255 255 255 56"')
        if n % 2 == 0:
            neuf = ('<view type="bitmap" id="stripe" posref="TL TL" x="0" y="0" w="0" h="0" sizeref="wh" '
                    'texture="blank.tga" scale="true" color="0 0 0 70" global_color="false" render_layer="0" />' + neuf)
        blocs.append(_bloc(ix, bouton, neuf))
    # x, largeur : 6 px entre les boutons, de 10 a 350.
    for ident, x, w in (("previous", 10, 30), ("back", 46, 30), ("clear", 82, 232), ("next", 320, 30)):
        bouton = re.search(rf'<ctrl type="button" [^>]*id="{ident}" [^>]*/>', zone).group(0)
        neuf = re.sub(r' x="\d+"', f' x="{x}"', re.sub(r' w="\d+"', f' w="{w}"', bouton))
        texte = re.search(rf'<view type="text" id="{ident}_text" [^>]*/>', zone).group(0)
        centre = re.sub(r' posref="TL TL"', f' posparent="{ident}" posref="MM MM"', texte)
        centre = re.sub(r' x="-?\d+"', ' x="0"', re.sub(r' y="-?\d+"', ' y="0"', centre))
        if neuf != bouton:
            blocs.append(_bloc(ix, bouton, neuf))
        blocs += [_bloc(ix, texte, _natif(f"{ident}_nat", f'posparent="{ident}" x="0" y="0" w="{w}" h="24"') + centre)]
    out["base"]["interaction.xml"] += blocs
    sk = _texte_courant(origine, modules, "padui_skill.lua", ["base"])
    out["base"]["padui_skill.lua"] = [
        _bloc(sk, '  getUI(MODAL..":"..id.."_text").y=footer-4\n',
              '  -- Modifie : le texte suit son bouton (posparent), plus de y a poser.\n'),
        _bloc(sk, ' getUI(MODAL..":clear_text").hardtext=PadUI:tr("skill_clear")\nend',
              ' getUI(MODAL..":clear_text").hardtext=PadUI:tr("skill_clear")\n'
              ' -- Ajout : le fond natif suit son bouton (affiche ou cache).\n'
              ' for _,id in ipairs({"previous","next","back","clear"}) do\n'
              '  getUI(MODAL..":"..id.."_nat").active=getUI(MODAL..":"..id).active\n'
              ' end\nend')]
    # Fenetre joueur : Esquive / Parade ont le bouton natif, un groupe sans
    # couleur ; colorer son fond arretait le script (Parade et le volume du
    # sac restaient a --). Le bouton natif teinte ses trois morceaux.
    ic = _texte_courant(origine, modules, "inventory_compact.lua", ["base"])
    out["base"]["inventory_compact.lua"].extend((_bloc(ic,
        '            if back then back.color = active and "16 60 62 235" or "18 28 35 235" end\n',
        '            -- Modifie : le fond natif (un groupe, sans couleur) teinte ses trois morceaux.\n'
        '            -- Le mode choisi prend la couleur d\'en-tete des reglages.\n'
        '            local accent = PadUISettings and PadUISettings.accent and PadUISettings:accent(255) or "110 235 225 255"\n'
        '            if getUI(place .. spec[1] .. "_back:m") then\n'
        '                for _, part in ipairs({"l", "m", "r"}) do\n'
        '                    local n = getUI(place .. spec[1] .. "_back:" .. part)\n'
        '                    if n then n.color = active and accent or "255 255 255 255" end\n'
        '                end\n'
        '                -- Ajout : teinter les morceaux ne se voyait pas ; un aplat de la couleur\n'
        '                -- d\'en-tete pose sur le bouton du mode choisi.\n'
        '                local sel = getUI(place .. spec[1] .. "_back:sel")\n'
        '                if sel then sel.color = active and PadUISettings and PadUISettings.accent\n'
        '                    and PadUISettings:accent(120) or "0 0 0 0" end\n'
        '            elseif back then back.color = active and accent or "18 28 35 235" end\n'),
        # Esquive et Parade de la fenetre joueur ne se mettaient a jour que
        # pendant que le sac etait affiche (son onDraw) : sac ferme, le mode
        # choisi ne changeait jamais de fond. Le mode et les deux valeurs
        # les mettent aussi a jour.
        _bloc(ic, '    setOnDraw(window, "RyzomInventoryCompact:update()")\n',
              '    setOnDraw(window, "RyzomInventoryCompact:update()")\n'
              '    -- Ajout : sac ferme, son onDraw ne tourne pas ; la fenetre joueur suit\n'
              '    -- le mode de defense et les valeurs d\'Esquive et de Parade.\n'
              '    local player = getUI("ui:interface:player")\n'
              '    if player and getUI("ui:interface:player:content:padui_defense") then\n'
              '        for _, path in ipairs({"@SERVER:DEFENSE:DEFENSE_MODE", "@SERVER:CHARACTER_INFO:DODGE:Current",\n'
              '                "@SERVER:CHARACTER_INFO:PARRY:Current"}) do\n'
              '            pcall(removeOnDbChange, player, path)\n'
              '            addOnDbChange(player, path, "RyzomInventoryCompact.lastRefresh=nil;RyzomInventoryCompact:update()")\n'
              '        end\n'
              '    end\n'),
        # Sur ce fond colore, le texte du mode choisi passe en blanc.
        _bloc(ic, '                label.color = active and "110 235 225 255" or "245 235 210 255"\n',
              '                label.color = active and "255 255 255 255" or "245 235 210 255"\n')))

    # Reglages, Disposition : la glissiere (le trait de fond) des tailles de
    # l'equipe et des minuteurs, comme celle de la transparence ; accrochee a
    # son curseur, qui bouge avec la page.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    for ident in ("team_scale", "timer_scale"):
        curseur = re.search(rf'<ctrl type="scroll" id="{ident}_slider" ', ix).group(0)
        out["base"]["interaction.xml"].append(_bloc(ix, curseur,
            f'<view type="bitmap" id="{ident}_track" posparent="{ident}_slider" posref="ML ML" x="0" y="0" '
            'w="256" h="8" texture="blank.tga" scale="true" color="35 45 53 220" global_color="false" '
            'render_layer="0" />' + curseur))


    # Contacts : au clic droit d'un contact, cinq groupes en un clic (Maraud,
    # Kami, Ranger, Karavan, ?) ; les groupes du jeu, propres a chaque joueur.
    # Meme chemin que "Changer de groupe" (people_interraction.cpp) : begin
    # retient le contact du menu, le champ recoit le nom, change_contact_group
    # range le contact et ferme la petite fenetre.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    groupe = ('<action id="group" name="uimChangeGroup" handler="change_contact_group_begin" '
              'params="group=ui:interface:change_contact_group" />\n    <separator />\n  </group>')
    out["base"]["interaction.xml"].append(_bloc(ix, groupe, groupe.replace("<separator />\n  </group>",
        "<separator />\n" + "".join(
            f'    <action id="padui_groupe_{i}" name="{nom}" handler="lua" params="PadUIContactGroup(\'{nom}\')" />\n'
            for i, nom in enumerate(("Maraud", "Kami", "Ranger", "Karavan", "?"))) + "  </group>")))
    core = _texte_courant(origine, modules, "padui_core.lua", ["base"])
    entete = "-- PadUI: shared translations and native UI integration. Lua 5.1 compatible.\n"
    out["base"]["padui_core.lua"].append(_bloc(core, entete, entete +
        "\n-- Ajout : range le contact du menu dans un groupe de la liste de contacts.\n"
        "function PadUIContactGroup(nom)\n"
        " local caller=getUICaller()\n"
        " runAH(caller,'change_contact_group_begin','group=ui:interface:change_contact_group')\n"
        " local champ=getUI('ui:interface:change_contact_group:change_contact_group_eb:eb')\n"
        " if not champ then return end\n"
        " champ.input_string=nom\n"
        " runAH(caller,'change_contact_group','')\n"
        "end\n"))

    # Reglages, page Fenetres : les fenetres des mods ajoutes depuis (barre
    # d'XP, Resists, Compass, Harvest Tracker, Menu de la Lune), window11 a
    # window15 sous window9 et window10 ; la partie Equipe descend de trois
    # lignes (108 px) pour leur faire place. 27/11 (Ludo) : une ligne de plus,
    # window17 et window18, les deux cases de Zig Rappel (rappel automatique,
    # rangement a 85 m) : Equipe descend de quatre lignes (144 px), la page
    # grandit d'autant (moteur.PAGE_FENETRES, 420 -> 456).
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "reglages"])
    debut = ix.index('<view type="text" id="self_text"')
    fin = ix.index('params_l="PadUISettings:sort(\'missing\')" />', debut) + len('params_l="PadUISettings:sort(\'missing\')" />')
    equipe = ix[debut:fin]
    descendue = re.sub(r'( y=")(-\d+)(")', lambda m: f'{m.group(1)}{int(m.group(2)) - 144}{m.group(3)}', equipe)

    def case(n, x, y):
        return (f'<view type="bitmap" id="window{n}_back" posref="TL TL" x="{x}" y="{y}" w="164" h="30" '
                'texture="blank.tga" scale="true" color="35 45 53 220" global_color="false" render_layer="-1" />'
                f'<view type="text" id="window{n}_text" posref="TL TL" x="{x + 5}" y="{y - 5}" hardtext="" '
                'fontsize="10" line_maxw="154" multi_line="false" color="245 235 210 255" shadow="true" '
                'global_color="false" />'
                f'<ctrl type="button" id="window{n}" posref="TL TL" x="{x}" y="{y}" w="164" h="30" '
                'button_type="push_button" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" '
                'tx_over="blank.tga" color="0 0 0 0" col_pushed="0 0 0 0" col_over="110 235 225 40" '
                f'onclick_l="lua" params_l="PadUISettings:toggleWindow({n})" />')
    dixieme = 'params_l="PadUISettings:toggleWindow(10)" />'
    out.setdefault("reglages", {}).setdefault("interaction.xml", []).extend([
        _bloc(ix, equipe, descendue),
        _bloc(ix, dixieme, dixieme + case(11, 0, -204) + case(12, 171, -204) + case(13, 0, -240)
              + case(14, 171, -240) + case(15, 0, -276) + case(16, 171, -276)
              + case(17, 0, -312) + case(18, 171, -312))])
    # Ajout (28/11, Ludo) : une bulle sur chaque case de la page Fenetres,
    # qui dit en une phrase ce qu'elle fait (window1 a window18).
    apres = ix.replace(dixieme, out["reglages"]["interaction.xml"][-1]["nouveau"], 1)
    for k, bulle in enumerate(BULLES_FENETRES, 1):
        fin_case = f'params_l="PadUISettings:toggleWindow({k})" />'
        out["reglages"]["interaction.xml"].append(
            _bloc(apres, fin_case, f'params_l="PadUISettings:toggleWindow({k})" tooltip="{bulle}" />'))
    fenetres = _texte_courant(origine, modules, "padui_settings.lua", ["base", "reglages"])
    out["reglages"]["padui_settings.lua"] = [_bloc(fenetres,
        " {'lune_deplacer_main','LUNE_DEPLACER','deplacer','Déplacement'}\n}",
        " {'lune_deplacer_main','LUNE_DEPLACER','deplacer','Déplacement'},\n"
        " -- Ajout : les fenetres des mods ajoutes depuis.\n"
        " {'xpbar_main','XPBAR','xpbar',\"Barre d'XP\"},\n"
        " {'resists_main','RESISTS','resists','Résistances','resists'},\n"
        " {'compass_main','COMPASS','compass','Bandeau radar'},\n"
        " {'tracker_main','TRACKER','tracker','Suivi des récoltes'},\n"
        " {'lune_menu_main','LUNE_MENU','lunemenu','Menu de la Lune'},\n"
        " {'beacon_main','BEACON','beacon','Balises'},\n"
        " -- Ajout : les deux reglages de Zig Rappel (zigrecall), pas des fenetres.\n"
        " {'','ZIG_AUTO','zigauto','Zigs : rappel auto','zig:auto'},\n"
        " {'','ZIG_AWAY','zigaway','Zigs rangés à 70 m','zig:on_away'}\n}")]
    # Ajout : Resistances (5e place : son mod) s'allume et s'eteint par sa
    # commande /resists, pas par sa fenetre : le mod l'ouvre et la ferme seul,
    # dix fois par seconde, selon la cible, et defaisait le clic. La case est
    # cochee quand le mod est allume.
    bascule = "function S:toggleWindow(index)\n local spec=S.windows[tonumber(index) or 0];if not spec then return end\n"
    coche = "pl(1,'window'..i..'_text',(w and w.active and '[x] ' or '[ ] ')..(t[spec[3]] or spec[4]))"
    out["reglages"]["padui_settings.lua"] += [
        _bloc(fenetres, bascule,
              "-- Ajout : une fenetre menee par son mod (5e place) : allumee ou eteinte\n"
              "-- par la commande du mod, cochee quand le mod est allume.\n"
              "function S:windowOn(spec,w)\n"
              " if spec[5]=='resists' then return Resists~=nil and Resists.enabled~=nil and Resists:enabled() end\n"
              " -- Ajout : un reglage de Zig Rappel (zig:<reglage>), coche s'il est allume.\n"
              " if spec[5] and spec[5]:sub(1,4)=='zig:' then\n"
              "  local m=ModLoader and ModLoader.mods and ModLoader.mods.zigrecall\n"
              "  return m~=nil and m:setting(spec[5]:sub(5))~=0\n"
              " end\n"
              " return w~=nil and w.active==true\n"
              "end\n" + bascule +
              " if spec[5] and spec[5]:sub(1,4)=='zig:' then\n"
              "  local m=ModLoader and ModLoader.mods and ModLoader.mods.zigrecall\n"
              "  if m then local k=spec[5]:sub(5);m:setSetting(k,m:setting(k)~=0 and 0 or 1) end\n"
              "  S:refresh();return\n"
              " end\n"
              " if spec[5] then\n"
              "  if ModLoader and ModLoader.command then pcall(ModLoader.command,ModLoader,spec[5],spec[5],'') end\n"
              "  S:refresh();return\n"
              " end\n"),
        _bloc(fenetres, coche, coche.replace("(w and w.active and '[x] '", "(S:windowOn(spec,w) and '[x] '", 1)),
        # Ajout : pas de getUI pour une ligne sans fenetre (les reglages de Zig Rappel).
        _bloc(fenetres, "  local w=getUI('ui:interface:'..spec[1])\n",
              "  local w=spec[1]~='' and getUI('ui:interface:'..spec[1]) or nil\n"),
    ]

    # Transparence : les jauges (Personnage, Cible et sa cible, cartes
    # d'Equipe) gardent toujours leur opacite ; seuls les fonds des fenetres
    # suivent le reglage. Leur style devient "jauge", que le reglage ne touche
    # pas (padui_settings.lua).
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    fond = "   elseif spec[2]=='background' then"
    out["base"]["padui_settings.lua"].append(_bloc(reg, fond,
        "   -- Ajout : une jauge ne devient jamais transparente.\n"
        "   elseif spec[2]=='jauge' then n.color=spec[3]..' '..spec[4]\n" + fond))
    st = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    motif = re.compile(r"""^.*["']ui:interface:(?:player:content:j(?:life|sap|sta|foc):(?:back|jauge_bar:jauge_graph)|"""
                       r"""target:content:jlife:jauge_bar:jauge_graph|target:header_opened:target_of_target_(?:back|hp)|"""
                       r"""team_compact:content:row\d+:(?:hp|sap|sta)_(?:back|fill))["']\s*,\s*["']background["'].*$""", re.M)
    jauges = motif.findall(st)
    if len(jauges) != 65:
        sys.exit(f"jauges : {len(jauges)} styles trouves, 65 attendus")
    out["base"]["padui_style.lua"] += [
        _bloc(st, l + "\n", re.sub(r"""(,\s*)(["'])background\2""", r"\1\2jauge\2", l, count=1) + "\n")
        for l in jauges]

    # Environs : l'annonce d'un roi ou d'un nomme entre deux epees, pour la
    # reperer vite dans le canal de guilde ou d'equipe. Les codes couleur du
    # tchat (@{F80F} orange, @{C8FF} mauve) ne marchaient pas : retires.
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    envoi = " pcall(runAH,nil,'talk','mode='..mode..'|text='..message)\n"
    out["environs"]["padui_mobs.lua"] += [_bloc(mobs, envoi,
        " -- Ajout : l'epee de chaque cote d'un roi ou d'un nomme.\n"
        " if entry.kind=='boss' or entry.kind=='named' then message='⚔️ '..message..' ⚔️' end\n" + envoi)]
    # Et la couleur, a l'arrivee : le serveur enleve les codes couleur (@{...})
    # et les categories (&DGM&, essaye le 24/10 : arrive en ".DGM&") des
    # messages des joueurs. Le PadUI de chaque membre recolore donc lui-meme
    # ces lignes dans ses fenetres de tchat (guilde, equipe, tchat principal) :
    # un roi en rouge (l'orange etait celui du canal de guilde), un nomme en mauve. Les lignes se lisent comme le fait
    # deja padui_mobmap.lua (list.childrenNb, list:getChild(i)), le texte de la
    # ligne est la vue "text" de son paragraphe ; text_format pose la couleur.
    debut_start = "function M:start()\n"
    out["environs"]["padui_mobs.lua"] += [
        _bloc(mobs, debut_start, COULEUR_TCHAT_LUA + debut_start
              + " -- Ajout : recolorer les annonces, meme fenetre Environs fermee.\n"
              + " local root=getUI(ROOT)\n"
              + " if root then pcall(removeOnDbChange,root,'@UI:VARIABLES:CURRENT_SERVER_TICK')\n"
              + "  addOnDbChange(root,'@UI:VARIABLES:CURRENT_SERVER_TICK','PadUIMobs:colorerTick()') end\n"),
    ]
    out["base"]["padui_style.lua"].append(_bloc(st, ' {"ui:interface:padui_skill_choose:row1:level","accent",255},\n',
        ' {"ui:interface:padui_skill_choose:title","accent",255},\n'
        ' {"ui:interface:padui_skill_choose:title_line","accent",160},\n'
        ' {"ui:interface:padui_skill_choose:row1:level","accent",255},\n'))
    # Le zoom de la fenetre Personnage changeait aussi la taille de ses
    # textes (la Cible : dans modules.json) par l'action "set" de fontsize,
    # refusee par le jeu (voir la taille du texte en jeu plus haut) : la
    # boucle part.
    for module, nom, boucle in (
            ("personnage", "player.lua",
             "        for _, f in ipairs(PLAYER_FONTS) do\n"
             "            if getUI('ui:interface:player:' .. f[1]) then\n"
             "                runAH(nil, 'set', 'target_property=ui:interface:player:' .. f[1] .. ':fontsize|value=' .. zround((f[2] + delta) * k))\n"
             "            end\n"
             "        end\n"),):
        texte = _texte_courant(origine, modules, nom, ["base", module])
        out.setdefault(module, {}).setdefault(nom, []).append(_bloc(texte, boucle,
            "        -- Ajout : la taille du texte se regle dans l'installateur (le jeu refuse fontsize en Lua).\n"))
    # Environs : la note du bas (« Nommes et boss appris localement ») part, a
    # la demande de Ludo ; la vue reste, vide.
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    for note in re.findall(r"note='[^']*'", mobs):
        out["environs"]["padui_mobs.lua"].append(_bloc(mobs, note, "note=''"))
    # Carte : la zone de recherche etait toujours affichee (link expr="1") et
    # son bouton ne savait que l'ouvrir. Elle suit maintenant MAP_SEARCH, le
    # bouton l'ouvre et la ferme, et l'ouverture de la carte ne la rouvre plus.
    mp = _texte_courant(origine, modules, "map.xml", ["base"])
    proc = ("    <action handler=\"set\" params=\"dblink=UI:VARIABLES:ISACTIVE:MAP_SEARCH|value=1\" />\n"
            "  </proc>\n  <proc id=\"map_proc_deactive\">")
    out["base"].setdefault("map.xml", []).extend([
        _bloc(mp, '<link expr="1" target="lm_search:active" />',
              '<link expr="@UI:VARIABLES:ISACTIVE:MAP_SEARCH" target="lm_search:active" />'),
        _bloc(mp, 'onclick_l="proc" params_l="map_search_show" tooltip="uittMapSearch"',
              'onclick_l="proc" params_l="map_search_toggle" tooltip="uittMapSearch"'),
        _bloc(mp, proc, "    <!-- PadUI de la Lune : la recherche reste fermee a l'ouverture de la carte -->\n"
              "  </proc>\n  <proc id=\"map_proc_deactive\">"),
    ])
    # Carte : la case Tout afficher (fleche verte, images PadUI) prend le style
    # de la case Reperes, celui du jeu : case blanche, fleche noire.
    mc = _texte_courant(origine, modules, "map.xml", ["base", "carte"])
    out.setdefault("carte", {}).setdefault("map.xml", []).append(_bloc(mc,
        'tx_normal="padui_case_off.tga" tx_pushed="padui_case_on.tga" tx_over="padui_case_off.tga" '
        'color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 255" global_color_normal="false"',
        'tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" tx_over="w_slot_on.tga" '
        'color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0" global_color_normal="false"'))
    # Carte : une petite fleche replie le bandeau : ses icones, l'heure, la
    # meteo (et, plus bas, les cases Tout afficher et Reperes et la legende
    # des drapeaux). L'etat est garde d'une connexion a l'autre
    # (UI:SAVE:PADUI:MAP_BANDEAU, 1 = replie). La fleche est dans l'en-tete,
    # sur la ligne de la croix, a la place du titre « Carte » (retire).
    mp = _texte_courant(origine, modules, "map.xml", ["base"])
    icones = ["map_back", "zoom_in", "zoom_out", "center", "lm_search_btn", "lm_dynicons_btn", "lm_events_btn"]
    blocs_bandeau = []
    titre = 'savable="true" title="uiMapTitle" header_color="UI:SAVE:WIN:COLORS:LAB"'
    blocs_bandeau.append(_bloc(mp, titre, 'savable="true" title="" header_color="UI:SAVE:WIN:COLORS:LAB"'))
    variable = '<variable entry="UI:VARIABLES:ISACTIVE:MAP_SEARCH" type="sint32" value="0" />'
    blocs_bandeau.append(_bloc(mp, variable, variable + '\n  <variable entry="UI:SAVE:PADUI:MAP_BANDEAU" type="sint32" value="0" />'))
    entete = ('<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL" group_onclick_r="active_menu" '
              'group_params_r="menu=ui:interface:base_menu_with_color" sizeref="w">')
    blocs_bandeau.append(_bloc(mp, entete, entete + (
        '\n      <!-- PadUI de la Lune : la fleche qui replie ou deplie le bandeau -->'
        '\n      <ctrl type="button" id="lune_bandeau_cacher" button_type="push_button" posref="TL TL" '
        'x="4" y="0" w="16" h="16" scale="true" tx_normal="W_arrow_left_0.tga" tx_pushed="W_arrow_left_0.tga" '
        'tx_over="W_button_16_over.tga" global_color="false" onclick_l="lua" '
        'params_l="PadUILuneCarte(1)" tooltip="Replier le bandeau" />'
        '\n      <ctrl type="button" id="lune_bandeau_montrer" button_type="push_button" posref="TL TL" '
        'x="4" y="0" w="16" h="16" scale="true" tx_normal="W_arrow_right_0.tga" tx_pushed="W_arrow_right_0.tga" '
        'tx_over="W_button_16_over.tga" global_color="false" onclick_l="lua" '
        'params_l="PadUILuneCarte(0)" tooltip="Déplier le bandeau" />'
        # 09/11 (Nizyros) : bandeau replie, a cote de la fleche, les deux
        # boutons utiles sans forage : recentrer sur moi (PadUILuneMoi, qui
        # revient aussi sur la carte du joueur) et retour a la carte du monde
        # (PadUILuneMonde).
        '\n      <ctrl type="button" id="lune_carte_moi" button_type="push_button" posref="TL TL" '
        'x="24" y="0" w="16" h="16" scale="true" tx_normal="w_center_map.tga" tx_pushed="w_center_map.tga" '
        'tx_over="W_button_16_over.tga" global_color="false" onclick_l="lua" '
        'params_l="PadUILuneMoi()" tooltip="Recentrer la carte sur moi" />'
        '\n      <ctrl type="button" id="lune_carte_monde" button_type="push_button" posref="TL TL" '
        'x="44" y="0" w="16" h="16" scale="true" tx_normal="w_back_map.tga" tx_pushed="w_back_map.tga" '
        'tx_over="W_button_16_over.tga" global_color="false" onclick_l="lua" '
        'params_l="PadUILuneMonde()" tooltip="Revenir au continent (puis au monde)" />'
        '\n      <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="lune_bandeau_cacher:active" />'
        '\n      <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,1)" '
        'target="lune_bandeau_montrer:active,lune_carte_moi:active,lune_carte_monde:active" />')))
    # Le bouton centrer du bandeau deplie fait comme celui du bandeau replie :
    # PadUILuneMoi revient sur la carte du joueur avant de recentrer.
    blocs_bandeau.append(_bloc(mp,
        'onclick_l="map_center" params_l="map=ui:interface:map:content:map_content:actual_map" tooltip="uittCenter"',
        'onclick_l="lua" params_l="PadUILuneMoi()" tooltip="uittCenter"'))
    events = re.search(r'<view type="text" id="events" [^>]*/>', mp).group(0)
    blocs_bandeau.append(_bloc(mp, events, events + (
        '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="'
        + ",".join(f"{i}:active" for i in icones if i != "map_back") + ',events:active" />'
        # Le bouton retour, le jeu le rallume lui-meme (carte d'une region) :
        # replie, il est rendu transparent. Sur un bouton, la couleur est
        # col_normal (color n'existe pas, le lien etait ignore).
        '\n        <link expr="ifthenelse(eq(@UI:SAVE:PADUI:MAP_BANDEAU,0),\'255 255 255 255\',\'255 255 255 0\')" '
        'target="map_back:col_normal,map_back:col_over,map_back:col_pushed" />')))
    # L'heure et la meteo : leur lien vient APRES elles dans le fichier. Le jeu
    # relie un lien a ses cibles au moment ou il le lit ; place plus haut
    # (avec les icones), il visait des elements pas encore crees et etait
    # ignore sans rien dire.
    # Ancre : le lien des Dynamic Events, plus bas, qu'aucun module ne touche
    # (la ligne de weather_tt est reprise par le module carte).
    lien_events = '<link expr="@UI:VARIABLES:ISACTIVE:MAP_EVENTS" target="lm_events:active" />'
    blocs_bandeau.append(_bloc(mp, lien_events, lien_events +
        '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="time:active,weather:active,weather_tt:active" />'
        # Replie, la carte remonte juste sous l'en-tete (fond a 2 px du haut du
        # contenu au lieu de 82). Le lien pose y et h a la connexion ; au clic,
        # PadUILuneCarte (padui_settings.lua) les pose aussi et fait
        # redessiner la fenetre (un lien ne le demande pas).
        '\n        <link expr="ifthenelse(eq(@UI:SAVE:PADUI:MAP_BANDEAU,0),-82,-2)" target="back:y,back:h" />'))
    out["base"].setdefault("map.xml", []).extend(blocs_bandeau)
    mc = _texte_courant(origine, modules, "map.xml", ["base", "carte"])
    lien_tout = '<link expr="@UI:SAVE:PADUI:MAP_ALL" target="padui_all:pushed" />'
    out.setdefault("carte", {}).setdefault("map.xml", []).append(_bloc(mc, lien_tout, lien_tout +
        '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="padui_all:active,padui_all_t:active,'
        'padui_leg_sup:active,padui_leg_sup_t:active,padui_leg_xl:active,padui_leg_xl_t:active" />'))
    mm = _texte_courant(origine, modules, "map.xml", ["base", "mappins"])
    texte_reperes = re.search(r'<view type="text" id="lune_pins_text" [^>]*/>', mm).group(0)
    out.setdefault("mappins", {}).setdefault("map.xml", []).append(_bloc(mm, texte_reperes, texte_reperes +
        '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="lune_pins:active,lune_pins_text:active" />'))
    # Memoire d'opacite : l'opacite reglee au clic droit sur une fenetre du jeu
    # revenait a la reconnexion (le jeu sauvait « opacite globale » pour
    # Actions, Macros, Systeme, Options...). PadUI la retient lui-meme, une
    # valeur par fenetre de PadUINativeWindows (UI:SAVE:PADUI:ALPHA:<rang>,
    # 0 = rien de retenu), et la remet 5 s apres la connexion.
    st = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    nb = re.search(r"PadUINativeWindows=\{\n(.*?)\n\}", st, re.S).group(1).count('"ui:interface:')
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    var = '<variable entry="UI:SAVE:PADUI:TRANSPARENCY" type="sint32" value="-1" />'
    out["base"].setdefault("interaction.xml", []).append(_bloc(ix, var, var + "\n<!-- PadUI de la Lune : memoire d'opacite -->" + "".join(
        f'\n<variable entry="UI:SAVE:PADUI:ALPHA:{i}" type="sint32" value="0" />' for i in range(1, nb + NB_MODS_OPACITE + 1))))
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    debut_tick = "function S:tick()\n"
    appel = " S:apply(retry)\n"
    out["base"].setdefault("padui_settings.lua", []).extend([
        _bloc(reg, debut_tick, MEMOIRE_OPACITE_LUA + MESSAGES_PRIVES_LUA + CARTE_BANDEAU_LUA + PAS_CONFIG_LUA + ECRAN_CONFIG_LUA + REPETE_LUA + debut_tick),
        _bloc(reg, appel, appel + " S:memoireOpacite()\n S:etirerMods()\n S:messagesPrives()\n S:ecranConfig()\n PadUILuneSuivi()\n"),
    ])
    # Les fenetres de message prive se font connaitre par leur en-tete (voir
    # MESSAGES_PRIVES_LUA) ; leur opacite commune est retenue a part.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    for fonction in ("closeTellHeader", "openTellHeader"):
        appel_jeu = f"on_active_params=\"game:{fonction}('#id')\""
        out["base"]["interaction.xml"].append(_bloc(ix, appel_jeu, appel_jeu[:-1]
                                                    + " if PadUIMP then PadUIMP:connu('#id') end\""))
    out["base"]["interaction.xml"].append(_bloc(ix, '<variable entry="UI:VARIABLES:PADUI:TRANSPARENCY" type="sint32" value="8" />',
        '<variable entry="UI:VARIABLES:PADUI:TRANSPARENCY" type="sint32" value="8" />\n'
        '<variable entry="UI:SAVE:PADUI:ALPHA_MP" type="sint32" value="0" />'))
    # Clic droit sur l'Encombrement (inventory_compact) et sur Environs : le
    # menu du jeu (opacite, couleurs), comme la barre rapide. Leur fond est le
    # cadre du jeu (padui_jeu_interaction), qui suit deja l'opacite.
    clic = ' group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color"'
    ix = _texte_courant(origine, modules, "interaction.xml", ["base"])
    sac = 'right_button="false" header_color="UI:SAVE:WIN:COLORS:PLA"'
    out["base"].setdefault("interaction.xml", []).append(
        _bloc(ix, sac, 'right_button="false"' + clic + ' header_color="UI:SAVE:WIN:COLORS:PLA"'))
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    env = 'header_active="false" right_button="false" on_active="lua" on_active_params="PadUIMobs:onActive()"'
    out.setdefault("environs", {}).setdefault("interaction.xml", []).append(
        _bloc(ix, env, env.replace('right_button="false"', 'right_button="false"' + clic, 1)))
    # Boussole : ses deux fonds (gardes par moteur.FONDS_GARDES) suivent
    # l'opacite reglee au clic droit.
    cp = _texte_courant(origine, modules, "compass.xml", ["base"])
    for i in ("padui_back", "padui_direction_back"):
        vue = re.search(rf'<view type="bitmap" id="{i}" [^>]*render_layer="-1" />', cp).group(0)
        out["base"].setdefault("compass.xml", []).append(
            _bloc(cp, vue, vue[:-3].replace('texture="blank.tga" scale="true" global_color="false"',
                                            'texture="skin_blank.tga" scale="true" tile="true" global_color="true"')
                  .replace('color="12 18 24 235"', 'color="255 255 255 255"') + ' inherit_gc_alpha="true" />'))
    # Le fond est celui des fenetres du jeu (skin_blank, en motif, teinte par
    # la couleur de l'interface) au lieu du noir de PadUI. Et la Transparence
    # des reglages PadUI ne le touche plus (a 100 %, elle le rendait
    # invisible quoi que dise le clic droit) : couleur fixe, comme les
    # jauges ; seule l'opacite de la fenetre compte.
    st = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    # (23/11) header_closed de la boussole devient header_opened (boussole
    # etirable, plus bas) : le chemin suit.
    for chemin in ("compass:padui_direction_back", "compass:header_closed:padui_back"):
        ligne = f' {{"ui:interface:{chemin}","background","12 18 24",235}},\n'
        out["base"].setdefault("padui_style.lua", []).append(
            _bloc(st, ligne, ligne.replace('"background","12 18 24",235', '"jauge","255 255 255",255')
                  .replace("compass:header_closed:", "compass:header_opened:")))
    accent = ' {"ui:interface:compass:header_closed:padui_accent","accent",180},\n'
    out["base"]["padui_style.lua"].append(
        _bloc(st, accent, accent.replace("compass:header_closed:", "compass:header_opened:")))
    # Environs : la case Ciblage auto devient un bouton du jeu, son texte
    # dedans, avec l'aplat de la couleur d'en-tete quand il est actif (comme
    # Esquive et Parade).
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    case = re.search(r'<ctrl type="button" id="auto" button_type="toggle_button"[^>]*/>'
                     r'<view type="text" id="auto_text"[^>]*/>', ix).group(0)
    bouton = (_natif("auto_back", 'x="226" y="-1" w="100" h="18"').replace("</group>",
              '<view type="bitmap" id="sel" posref="TL TL" x="3" y="-3" w="-6" h="-6" sizeref="wh" '
              'texture="blank.tga" scale="true" global_color="false" color="0 0 0 0" /></group>', 1)
              + '<view type="text" id="auto_text" posparent="auto_back" posref="MM MM" x="0" y="0" fontsize="10" '
              'hardtext="" color="245 235 210 255" shadow="true" global_color="false" />'
              '<ctrl type="button" id="auto" button_type="push_button" posparent="auto_back" posref="TL TL" x="0" y="0" '
              'sizeref="wh" w="0" h="0" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" '
              'color="0 0 0 0" col_pushed="0 0 0 0" col_over="255 255 255 40" global_color="false" '
              'tooltip="Cibler tout seul chaque nouveau roi ou nommé" tooltip_parent="win" '
              'onclick_l="lua" params_l="PadUIMobs:toggleAuto()" />')
    out.setdefault("environs", {}).setdefault("interaction.xml", []).append(_bloc(ix, case, bouton))
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    etat = " local auto=getUI(ROOT..':header_opened:auto');if auto then auto.pushed=db('UI:SAVE:PADUI:MOBS:AUTO')==1 end\n"
    out["environs"]["padui_mobs.lua"].append(_bloc(mobs, etat, etat +
        " -- Ajout : le bouton Ciblage auto, l'aplat de la couleur d'en-tete quand il est actif.\n"
        " local sel=getUI(ROOT..':header_opened:auto_back:sel')\n"
        " if sel then sel.color=(db('UI:SAVE:PADUI:MOBS:AUTO')==1 and PadUISettings and PadUISettings.accent)\n"
        "  and PadUISettings:accent(120) or '0 0 0 0' end\n"))
    # Le bouton « Choisir une competence » de la fenetre Personnage s'appelle
    # « Barre d'experience » (demande de Ludo : il fait la meme chose que le
    # mod XP Bar).
    core = _texte_courant(origine, modules, "padui_core.lua", ["base"])
    for avant, apres in (('skill_choose="Skill auswählen"', 'skill_choose="Erfahrungsleiste"'),
                         ('skill_choose="Choose skill"', 'skill_choose="Experience bar"'),
                         ('skill_choose="Choisir une compétence"', 'skill_choose="Barre d\'expérience"')):
        out["base"].setdefault("padui_core.lua", []).append(_bloc(core, avant, apres))
    # Environs : viser un roi ou un nomme par son nom (/tar) prenait parfois un
    # joueur de la guilde (Dante le Taquin, 25/10). Sans guillemets, /tar du
    # jeu cherche aussi par mots-cles (getEntityByKeywords : "Dante", "le",
    # "Taquin") quand le nom exact ne colle pas. Entre guillemets, il ne
    # cherche que le nom complet puis « commence par ». Et une cible qui est
    # un joueur est aussitot retiree : jamais un partenaire a la place du roi.
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    visee = "  ok,err=pcall(runCommand,'tar',entry.name)\n end\n if not ok then text('summary','PadUI: '..tostring(err)) end\nend\n"
    out["environs"]["padui_mobs.lua"].append(_bloc(mobs, visee,
        "  ok,err=pcall(runCommand,'tar',entry.name)\n end\n"
        " -- Ajout : jamais un joueur a la place de la creature voulue. Le nom\n"
        " -- entre guillemets (sans la recherche par mots-cles du jeu), puis plus rien.\n"
        " if ok and call(isTargetPlayer)==true then\n"
        "  pcall(runAH,nil,'no_target','')\n"
        "  pcall(runCommand,'tar','\"'..entry.name..'\"')\n"
        "  if call(isTargetPlayer)==true then pcall(runAH,nil,'no_target','') end\n"
        " end\n"
        " if not ok then text('summary','PadUI: '..tostring(err)) end\nend\n"))
    # Et la taille du texte des reglages (le code ; les boutons sont caches plus haut).
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    branche = ("   elseif spec[2]=='font' then\n"
               "    -- fontsize is a native property, but is not exported as a Lua field.\n"
               "    runAH(nil,'set','target_property='..spec[1]..':fontsize|value='..(spec[3]+delta))\n")
    out["base"]["padui_settings.lua"].append(_bloc(reg, branche,
        "   -- Ajout : la taille du texte se regle dans l'installateur (le jeu refuse fontsize en Lua).\n"))
    # Edition d'une stanza : la liste des briques ne montrait que 7 lignes,
    # il fallait faire defiler (demande de Ludo du 26/10). 5 lignes de 28 px
    # de plus : la liste, son fond, ses colonnes et la fenetre, 140 px.
    ph = _texte_courant(origine, modules, "phrase.xml", ["base"])
    out["base"]["phrase.xml"] = [
        _bloc(ph, 'id="phrase_composition" w="512" h="440"', 'id="phrase_composition" w="512" h="580"'),
        _bloc(ph, '172,240),66)" target="back:h"', '312,380),66)" target="back:h"'),
        _bloc(ph, '172,240),66)" target="back:back_root:h"', '312,380),66)" target="back:back_root:h"'),
        _bloc(ph, 'max_h="204"', 'max_h="344"'),
        _bloc(ph, '134,202)" target="back:col1:h"', '274,342)" target="back:col1:h"'),
        _bloc(ph, '134,202)" target="back:col2:h"', '274,342)" target="back:col2:h"'),
        # 23/11 : la fenetre n'avait pas grandi (sa hauteur est celle de
        # header_opened, le style container_modal est resizer="false" : h="580"
        # ne sert a rien) et la liaison du jeu remettait max_h a 136/204 : la
        # derniere ligne de briques etait coupee. Les 140 px ici aussi.
        _bloc(ph, '136,204)" target="bricks:max_h"', '276,344)" target="bricks:max_h"'),
        _bloc(ph, '190,352)" target="header_opened:h"', '190,492)" target="header_opened:h"'),
    ]
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    out["base"]["padui_settings.lua"].extend([
        _bloc(reg, "function S:tick()\n", PHRASE_TAILLE_LUA + "function S:tick()\n"),
        _bloc(reg, " S:apply(retry)\n", " S:apply(retry)\n PadUIPhraseAccrocher()\n"),
    ])
    # Boussole etirable (23/11, demande de Naoloute) : resizer, bornes (au
    # moins la taille du jeu : 182 x 158), et le disque du radar a l'echelle.
    cp = _texte_courant(origine, modules, "compass.xml", ["base"])
    # Le jeu n'etire pas une fenetre fermee (CCtrlResizer::handleEvent :
    # isOpen) ; la boussole etait fermee (opened="false"), son fond dans
    # header_closed : elle devient ouverte, son en-tete header_opened (il
    # garde ses deux fonds, padui_style.lua suit). L'icfg la referme a la
    # connexion (CInterfaceConfig::SCont::setTo : setOpen) : PadUIBoussoleTaille
    # la rouvre.
    out["base"].setdefault("compass.xml", []).extend([
        _bloc(cp, 'type="compas" movable="true" w="182" h="150" active="false" openable="false" resizer="false"',
              'type="compas" movable="true" w="182" h="158" active="false" openable="false" resizer="true" '
              'pop_min_w="182" pop_min_h="158" pop_max_w="2000" pop_max_h="1600"'),
        _bloc(cp, 'group_onclick_r="active_menu" opened="false" options="compass"',
              'group_onclick_r="active_menu" opened="true" options="compass"'),
        _bloc(cp, '<group id="header_closed" x="0" y="0" w="166" h="156" posref="TL TL">',
              '<group id="header_opened" x="0" y="0" w="166" h="156" posref="TL TL">'),
        _bloc(cp, '<view id="back" type="bitmap" texture="w_radar.tga" />',
              '<view id="back" type="bitmap" texture="w_radar.tga" scale="true" w="128" h="128" />'),
    ])
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    out["base"]["padui_settings.lua"].extend([
        _bloc(reg, "function S:tick()\n", BOUSSOLE_TAILLE_LUA + "function S:tick()\n"),
        _bloc(reg, " S:apply(retry)\n", " S:apply(retry)\n PadUIBoussoleAccrocher()\n"),
    ])
    # Infobulles du jeu : du texte blanc sans fond, illisible sur un decor
    # charge (demande de Ludo du 26/10). Leur fond suit l'option du jeu
    # « Couleurs et transparence » (bulles d'aide : UI:SAVE:CONTEXT_HELP_*,
    # game_config.xml), que le client reapplique lui-meme : colorer la vue
    # midcolor (1.0.20) ne tenait pas. PadUI regle donc ces options : fond
    # sombre PadUI, presque opaque.
    st = _texte_courant(origine, modules, "padui_style.lua", ["base"])
    connus = "\n-- Known native containers: resolved only when settings are applied, never per frame.\n"
    out["base"]["padui_style.lua"].append(_bloc(st, connus,
        "\n-- Ajout : les infobulles du jeu dans une case sombre PadUI.\n"
        "function PadUIInfobulles()\n"
        " setDbProp('UI:SAVE:CONTEXT_HELP_CONTENT_ALPHA',255)\n"
        " setDbProp('UI:SAVE:CONTEXT_HELP_CONTAINER_ALPHA',235)\n"
        " runAH(nil,'set','dblink=UI:SAVE:CONTEXT_HELP_CONTAINER_COLOR|value=makeRGB(12,18,24)')\n"
        "end\n" + connus))
    # Barre d'actions 2 : la bulle d'une case s'ouvrait a droite de la barre,
    # en haut (TR TL), par-dessus la barre voisine (Aura de Vie, 26/10). Comme
    # la barre 1 : sous la barre, au-dessus s'il n'y a pas la place.
    inv = _texte_courant(origine, modules, "inventory.xml", ["base"])
    out["base"]["inventory.xml"] = [
        _bloc(inv, 'is_shortcut="false" drag_copy="true" onclick_r="phrase_memory_before_menu" onclick_l="cast_phrase_or_create_new" tooltip_parent="win" tooltip_posref="TR TL" tooltip_posref_alt="TL TR" />',
              'is_shortcut="false" drag_copy="true" onclick_r="phrase_memory_before_menu" onclick_l="cast_phrase_or_create_new" tooltip_parent="win" tooltip_posref="BL TL" tooltip_posref_alt="TL BL" />'),
        _bloc(inv, 'is_shortcut="true" drag_copy="true" onclick_r="phrase_memory_before_menu" onclick_l="cast_phrase_or_create_new" tooltip_parent="win" tooltip_posref="BL TL" tooltip_posref_alt="TL TR" />',
              'is_shortcut="true" drag_copy="true" onclick_r="phrase_memory_before_menu" onclick_l="cast_phrase_or_create_new" tooltip_parent="win" tooltip_posref="BL TL" tooltip_posref_alt="TL BL" />'),
    ]
    # Et a chaque application des reglages : au chargement de padui_style.lua,
    # la fenetre des infobulles n'existe peut-etre pas encore.
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base"])
    boucle = " S:applyNativeWindows(custom,alpha)\n local delta=db('FONT_DELTA')"
    out["base"]["padui_settings.lua"].append(_bloc(reg, boucle,
        " S:applyNativeWindows(custom,alpha)\n"
        " if PadUIInfobulles then pcall(PadUIInfobulles) end -- Ajout : infobulles sur fond sombre.\n"
        " local delta=db('FONT_DELTA')"))
    # Environs : une fleche dans l'en-tete, comme celle du bandeau de la carte,
    # replie le haut de la fenetre (le resume « 0 entite / 0 variante », le tri
    # et le filtre) ; l'en-tete des colonnes et la liste remontent de 48 px.
    # L'etat est garde d'une connexion a l'autre (UI:SAVE:PADUI:MOBS:ENTETE,
    # 1 = replie). Demande de Ludo du 01/11.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    variable = '<variable entry="UI:SAVE:PADUI:MOBS:AUTO" type="sint32" value="0" />'
    titre = ('<view type="text" id="title" posref="TL TL" x="8" y="-3" fontsize="11" line_maxw="210" '
             'multi_line="false" hardtext="PadUI Umgebung"')
    fleche = ('<ctrl type="button" id="entete_{0}" button_type="push_button" posref="TL TL" x="4" y="-2" w="16" h="16" '
              'scale="true" tx_normal="W_arrow_{1}_0.tga" tx_pushed="W_arrow_{1}_0.tga" tx_over="W_button_16_over.tga" '
              'global_color="false" active="{2}" onclick_l="lua" params_l="PadUIMobs:entete({3})" tooltip="{4}" />')
    out["environs"]["interaction.xml"].extend([
        _bloc(ix, variable, variable + '\n  <variable entry="UI:SAVE:PADUI:MOBS:ENTETE" type="sint32" value="0" />'),
        _bloc(ix, titre, fleche.format("cacher", "left", "true", 1, "Replier le résumé et le tri")
              + fleche.format("montrer", "right", "false", 0, "Déplier le résumé et le tri")
              + titre.replace('x="8"', 'x="24"').replace('line_maxw="210"', 'line_maxw="198"')),
    ])
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    out["environs"]["padui_mobs.lua"].extend([
        _bloc(mobs, " local fitKey=root.h..':'..root.w\n",
              " local fitKey=root.h..':'..root.w..':'..db('UI:SAVE:PADUI:MOBS:ENTETE')\n"),
        _bloc(mobs, " local size=math.max(3,math.min(MAX_ROWS,math.floor((root.h-126)/ROW_H)))\n"
                    " local bottom=70+ROW_H*size\n",
              " -- Ajout : le haut replie (fleche de l'en-tete), la liste remonte de 48 px.\n"
              " local up=db('UI:SAVE:PADUI:MOBS:ENTETE')==1 and 48 or 0\n"
              " local size=math.max(3,math.min(MAX_ROWS,math.floor((root.h-126+up)/ROW_H)))\n"
              " local bottom=70-up+ROW_H*size\n"
              " for _,id in ipairs({'name_heading','count_heading','level_heading','force_heading'}) do\n"
              "  local n=getUI(ROOT..':content:'..id);if n and n.y~=-(52-up) then n.y=-(52-up) end\n"
              " end\n"
              " for i=0,MAX_ROWS-1 do\n"
              "  local n=getUI(ROOT..':content:row'..i);if n and n.y~=-(70-up)-ROW_H*i then n.y=-(70-up)-ROW_H*i end\n"
              " end\n"
              " local vide=getUI(ROOT..':content:empty');if vide and vide.y~=-(76-up) then vide.y=-(76-up) end\n"),
        _bloc(mobs, "  local n=getUI(ROOT..':content:'..id);if n and n.active~=not compact then n.active=not compact end\n",
              "  -- Ajout : le tri et le filtre restent caches quand le haut est replie.\n"
              "  local plie=db('UI:SAVE:PADUI:MOBS:ENTETE')==1\n"
              "   and ({sort=1,sort_back=1,sort_text=1,filter=1,filter_back=1,filter_text=1})[id]\n"
              "  local on=not compact and not plie\n"
              "  local n=getUI(ROOT..':content:'..id);if n and n.active~=on then n.active=on end\n"),
        _bloc(mobs, " local label=getUI(ROOT..':header_opened:compact_text');if label then label.hardtext=compact and '+' or '−' end\n",
              " local label=getUI(ROOT..':header_opened:compact_text');if label then label.hardtext=compact and '+' or '−' end\n"
              " -- Ajout : le resume et la fleche qui convient (replier / deplier).\n"
              " local plie=db('UI:SAVE:PADUI:MOBS:ENTETE')==1\n"
              " local resume=getUI(ROOT..':content:summary');if resume and resume.active==plie then resume.active=not plie end\n"
              " local cacher=getUI(ROOT..':header_opened:entete_cacher');if cacher then cacher.active=not plie end\n"
              " local montrer=getUI(ROOT..':header_opened:entete_montrer');if montrer then montrer.active=plie end\n"),
        _bloc(mobs, "function M:toggleCompact()\n",
              "-- Ajout : la fleche de l'en-tete replie (v=1) ou deplie (v=0) le haut.\n"
              "function M:entete(v)\n"
              " setDbProp('UI:SAVE:PADUI:MOBS:ENTETE',v)\n"
              " M.layoutCompact=nil;M.fitHeight=nil;M:render()\n"
              "end\n"
              "function M:toggleCompact()\n"),
    ])
    # Environs, 04/11 : l'alerte au centre de l'ecran quand la cible est un
    # boss (7 etoiles et plus, nom de boss) se coupe dans les Reglages, page
    # Disposition, sous la note (meme rangee que "Son personnage dans
    # l'equipe" : texte a gauche, bouton Oui/Non a droite). Allumee par
    # defaut : UI:SAVE:PADUI:BOSS_ALERT_OFF vaut 1 quand elle est coupee. La
    # ligne verte des infos systeme reste.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    variable = '<variable entry="UI:SAVE:PADUI:SHOW_NAME" type="sint32" value="0" />'
    note = re.search(r'<view type="text" id="layout_note" [^>]*/>', ix).group(0)
    rangee = (
        '<view type="text" id="boss_alert_text" posref="TL TL" x="0" y="-330" hardtext="" fontsize="12" '
        'line_maxw="256" multi_line="false" color="245 235 210 255" shadow="true" global_color="false" />'
        '<view type="bitmap" id="boss_alert_back" posref="TL TL" x="264" y="-324" w="72" h="26" '
        'texture="blank.tga" scale="true" color="35 45 53 220" global_color="false" render_layer="0" />'
        '<view type="text" id="boss_alert_button_text" posref="TL TL" x="269" y="-329" hardtext="" fontsize="11" '
        'line_maxw="62" multi_line="false" color="245 235 210 255" shadow="true" global_color="false" />'
        '<ctrl type="button" id="boss_alert" posref="TL TL" x="264" y="-324" w="72" h="26" '
        'button_type="push_button" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" '
        'color="0 0 0 0" col_pushed="0 0 0 0" col_over="110 235 225 40" onclick_l="lua" '
        'params_l="PadUISettings:toggleBossAlert()" />')
    out["environs"]["interaction.xml"].extend([
        _bloc(ix, variable, variable + '\n<variable entry="UI:SAVE:PADUI:BOSS_ALERT_OFF" type="sint32" value="0" />'),
        _bloc(ix, note, note + rangee),
    ])
    reg = _texte_courant(origine, modules, "padui_settings.lua", ["base", "environs"])
    bascule = "function S:toggleName() S:set('SHOW_NAME',db('SHOW_NAME')==1 and 0 or 1) end\n"
    disposition = "pl(3,'team_layout_text',t.team_layout);"
    out["environs"]["padui_settings.lua"] = [
        _bloc(reg, bascule, bascule +
              "-- Ajout : l'alerte boss au centre de l'ecran (Environs), allumee ou coupee.\n"
              "function S:toggleBossAlert()\n"
              " setDbProp(SAVE..'BOSS_ALERT_OFF',db('BOSS_ALERT_OFF')==1 and 0 or 1)\n"
              " if db('BOSS_ALERT_OFF')==1 then\n"
              "  local alert=getUI('ui:interface:padui_boss_alert');if alert then alert.active=false end\n"
              " end\n"
              " S:refresh()\n"
              "end\n"),
        _bloc(reg, disposition,
              "-- Ajout : la rangee de l'alerte boss (BOSS_ALERT_OFF).\n"
              " local lang=PadUI:language()\n"
              " pl(3,'boss_alert_text',lang=='de' and 'Boss-Warnung in Bildschirmmitte'\n"
              "  or (lang=='fr' and 'Alerte boss au centre de l’écran' or 'Boss alert in mid-screen'))\n"
              " pl(3,'boss_alert_button_text',db('BOSS_ALERT_OFF')==1 and t.off or t.on)\n"
              " " + disposition),
    ]
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    fenetre = " if popup and window then popup.hardtext=message;window.active=true;M.alertUntil=now+10000 end\n"
    out["environs"]["padui_mobs.lua"].append(_bloc(mobs, fenetre,
        " -- Ajout : pas de fenetre si l'alerte est coupee dans les Reglages (BOSS_ALERT_OFF).\n"
        " if tonumber(getDbProp('UI:SAVE:PADUI:BOSS_ALERT_OFF'))==1 then return end\n" + fenetre))
    # Le niveau de la region sur les pactes de teleportation (11/11, pour tous) :
    # branche au demarrage de PadUI (Q:start, appele par P:start une fois
    # l'interface du jeu chargee, artefact compris).
    it = _texte_courant(origine, modules, "padui_items.lua", ["base"])
    actif = ('function Q:onActive()\n setDbProp("UI:VARIABLES:ISACTIVE:PADUI_ITEMS",1)\n'
             ' Q:start()\nend\n')
    out["base"].setdefault("padui_items.lua", []).extend([
        _bloc(it, "function Q:start()\n local window=getUI(ROOT)\n",
              "function Q:start()\n pcall(PadUITpNiveauxBrancher)\n local window=getUI(ROOT)\n"),
        _bloc(it, actif, actif + tp_niveaux_lua()),
    ])
    # Barre d'objets plus legere (18/11, mesure /perf : 30 ms par seconde,
    # refresh jusqu'a 55 ms deux fois par seconde). Memes resultats, meme ordre :
    # la taille du sac (une constante de l'interface) n'est plus relue a
    # chaque comparaison, et la recherche ne compare que les cases du sac de
    # la meme fiche (un seul passage par refresh) au lieu des 500 cases, trois
    # fois de suite, pour chaque raccourci.
    out["base"]["padui_items.lua"].extend(blocs_sac_rapide(_texte_courant(origine, modules, "padui_items.lua", ["base"])))
    out["barre"].setdefault("padui_items.lua", []).extend(
        blocs_barre_page(_texte_courant(origine, modules, "padui_items.lua", ["base", "barre"])))
    out["base"].setdefault("padui_auras.lua", []).extend(
        blocs_auras_cadence(_texte_courant(origine, modules, "padui_auras.lua", ["base"])))
    # La fenetre Defense du jeu, remise par PadUI le 25/10 (defense/LISEZMOI.txt).
    with open(os.path.join(ICI, "defense", "blocs.json"), encoding="utf-8") as f:
        for nom, bloc in json.load(f).items():
            out["base"].setdefault(nom, []).append(bloc)
    return out


SAC_RAPIDE = "-- Ajout (18/11) : le sac range par fiche"


def blocs_sac_rapide(it):
    """Les blocs de la barre d'objets plus legere (voir blocs_retours)."""
    return [
        _bloc(it, 'function Q:bagSize()\n return math.max(1, math.min(1000, tonumber(getDefine("max_bag_invslot")) or 500))\nend\n',
              SAC_RAPIDE + ' : la taille du sac est une constante de\n'
              '-- l\'interface ; retenue des que le jeu la donne (avant, 5 000 lectures par seconde).\n'
              'function Q:bagSize()\n if Q.tailleSac then return Q.tailleSac end\n'
              ' local n=tonumber(getDefine("max_bag_invslot"))\n'
              ' local taille=math.max(1, math.min(1000, n or 500))\n'
              ' if n then Q.tailleSac=taille end\n return taille\nend\n'
              '-- Les cases du sac de chaque fiche, dans l\'ordre du sac, lues une fois par\n'
              '-- refresh (cache) : une case ne peut convenir que si sa fiche est la bonne.\n'
              '-- Les chemins sont faits une seule fois (500 textes de moins a chaque\n'
              '-- passage pour le ramasse-miettes de Lua) ; lecture comme db(chemin,cache).\n'
              'local CHEMINS_SAC={}\n'
              '-- Le rangement est garde d\'un refresh a l\'autre : refait quand une case\n'
              '-- du sac change de fiche (abonnement aux cases SHEET, par paquets de 50),\n'
              '-- au plus tard toutes les 5 s. Sans abonnement (erreur), a chaque refresh.\n'
              '-- Remis a zero a chaque chargement du fichier (rechargement de l\'interface).\n'
              'Q.parFiche,Q.sacEcoute,Q.sacChange,Q.sacLu=nil,nil,nil,nil\n'
              'function Q:ecouterSac()\n'
              ' if Q.sacEcoute~=nil then return end\n'
              ' local window=getUI(ROOT)\n'
              ' if not window or type(addOnDbChange)~="function" then return end\n'
              ' local taille=Q:bagSize()\n'
              ' Q.sacEcoute=true\n'
              ' for debut=0,taille-1,50 do\n'
              '  local liste={}\n'
              '  for index=debut,math.min(debut+49,taille-1) do liste[#liste+1]="@"..BAG..index..":SHEET" end\n'
              '  if not pcall(addOnDbChange,window,table.concat(liste,","),"PadUIQuickbar.sacChange=true") then\n'
              '   Q.sacEcoute=false\n  end\n end\n'
              'end\n'
              'function Q:bagIndex(cache)\n if cache.parFiche then return cache.parFiche end\n'
              ' local maintenant=nltime.getLocalTime()\n'
              ' if Q.parFiche and Q.sacEcoute==true and not Q.sacChange and Q.sacLu\n'
              '  and maintenant>=Q.sacLu and maintenant-Q.sacLu<5000 then\n'
              '  cache.parFiche=Q.parFiche\n  return Q.parFiche\n end\n'
              ' Q:ecouterSac()\n'
              ' Q.sacChange=false\n'
              ' local parFiche={}\n'
              ' for index=0,Q:bagSize()-1 do\n'
              '  local chemin=CHEMINS_SAC[index]\n'
              '  if not chemin then chemin=BAG..index..":SHEET";CHEMINS_SAC[index]=chemin end\n'
              '  local fiche=cache[chemin]\n'
              '  if fiche==nil then fiche=tonumber(getDbProp(chemin)) or 0;cache[chemin]=fiche end\n'
              '  if fiche~=0 then\n'
              '   local liste=parFiche[fiche]\n'
              '   if not liste then liste={};parFiche[fiche]=liste end\n'
              '   liste[#liste+1]=index\n  end\n end\n'
              ' Q.parFiche,Q.sacLu=parFiche,maintenant\n'
              ' cache.parFiche=parFiche\n return parFiche\nend\n'),
        _bloc(it, 'function Q:find(ref,cache)\n if ref.SHEET == 0 then return nil end\n'
                  ' if Q:matches(ref, ref.index,nil,cache) then return ref.index end\n'
                  ' for index = 0, Q:bagSize()-1 do if Q:matches(ref,index,nil,cache) then return index end end\n',
              'function Q:find(ref,cache)\n if ref.SHEET == 0 then return nil end\n'
              ' cache=cache or {}\n'
              ' if Q:matches(ref, ref.index,nil,cache) then return ref.index end\n'
              ' ' + SAC_RAPIDE + ' : seulement les cases de la meme fiche.\n'
              ' local cases=Q:bagIndex(cache)[ref.SHEET] or {}\n'
              ' for _,index in ipairs(cases) do if Q:matches(ref,index,nil,cache) then return index end end\n'),
        _bloc(it, ' for index=0,Q:bagSize()-1 do\n  if Q:matches(ref,index,true,cache) then return index end\n end\n'
                  ' -- Ajout : la meme arme, sa charge de seve (ENCHANT) ayant change.\n'
                  ' for index=0,Q:bagSize()-1 do\n  if Q:matches(ref,index,true,cache,true) then return index end\n end\n',
              ' ' + SAC_RAPIDE + ' : NAMEID, puis ENCHANT ignores, memes cases.\n'
              ' for _,index in ipairs(cases) do\n  if Q:matches(ref,index,true,cache) then return index end\n end\n'
              ' -- Ajout : la meme arme, sa charge de seve (ENCHANT) ayant change.\n'
              ' for _,index in ipairs(cases) do\n  if Q:matches(ref,index,true,cache,true) then return index end\n end\n'),
        _bloc(it, ' local best,bestQ,gap=nil,nil,nil\n for index=0,Q:bagSize()-1 do\n',
              ' local best,bestQ,gap=nil,nil,nil\n'
              ' ' + SAC_RAPIDE + ' : seulement les cases de la meme fiche.\n'
              ' cache=cache or {}\n'
              ' for _,index in ipairs(Q:bagIndex(cache)[ref.SHEET] or {}) do\n'),
    ]


BARRE_PAGE = "-- Ajout (18/11) : seules les 8 cases de la barre affichee"
AURAS_CADENCE = "-- Ajout (18/11) : 20 fois par seconde au plus"


def blocs_barre_page(it):
    """La barre d'objets ne refait que les cases de la barre affichee (/perf du
    18/11) : les autres sont cachees par Q:layout au debut du meme refresh,
    refaites quand on tourne la page (Q:turn force un refresh), et un clic
    retrouve son objet lui-meme (Q:liveControl)."""
    return [
        _bloc(it, " for slot=1,Q.count do\n  local ref=Q:reference(slot)\n  local index=Q:find(ref,bagReadCache)\n",
              " for slot=1,Q.count do\n  " + BARRE_PAGE + " sont refaites ; les\n"
              "  -- autres, cachees par Q:layout, le sont quand on tourne la page.\n"
              "  if Q:onPage(slot) then\n"
              "  local ref=Q:reference(slot)\n  local index=Q:find(ref,bagReadCache)\n"),
        _bloc(it, "  if missing then missing.active=ref.SHEET~=0 and index==nil and Q:onPage(slot) end\n end\nend\n",
              "  if missing then missing.active=ref.SHEET~=0 and index==nil and Q:onPage(slot) end\n"
              "  end " + BARRE_PAGE + "\n end\nend\n"),
    ]


def blocs_auras_cadence(it):
    """Les effets actifs 20 fois par seconde au plus au lieu de chaque image
    (/perf du 18/11 : 15 ms par seconde) ; les secondes affichees sont des
    nombres entiers. Pas de passe-droit : settingsDirty reste vrai des qu'un
    effet nouveau est vu, tant que la page des reglages n'est pas ouverte (il
    aurait coupe la cadence presque tout le temps) ; un appel direct attend
    donc 50 ms au plus, l'appel de l'image suivante fait le travail."""
    return [
        _bloc(it, "function A:update()\n if not game or not game.InGameDbInitialized then return end\n",
              "function A:update()\n if not game or not game.InGameDbInitialized then return end\n"
              " " + AURAS_CADENCE + " (avant, a chaque image : 15 ms par\n"
              " -- seconde) ; les secondes affichees sont des nombres entiers.\n"
              " local cadence=nltime.getLocalTime()\n"
              " if A.cadence and cadence>=A.cadence and cadence-A.cadence<50 then return end\n"
              " A.cadence=cadence\n"),
    ]


def blocs_lune(origine, modules):
    """Les ajouts de la Lune, par module : {module: {fichier: [blocs]}}."""
    out = {"environs": {}, "cible": {}, "barre": {}}

    # Environs : deux boutons au debut de chaque ligne, G (guilde) et E
    # (equipe, seulement en equipe) ; le nom se decale d'autant.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "environs"])
    debut = ix.index('<group type="container" id="padui_mobs"')
    blocs = []
    for n in range(MAX_LIGNES_ENVIRONS):
        i = ix.index(f'<group id="row{n}" ', debut)
        fin = ix.index(f'params_l="PadUIMobs:target({n})" /></group>', i) + len(f'params_l="PadUIMobs:target({n})" /></group>')
        ligne = ix[i:fin]
        neuve = re.sub(r'(<view type="text" id="name" posref="TL TL") x="3" (y="-3" fontsize="10") line_maxw="214"',
                       r'\1 x="45" \2 line_maxw="176"', ligne, count=1)
        boutons = "".join(
            f'<view type="bitmap" id="{b}_back" posref="TL TL" x="{x}" y="-2" w="19" h="15" texture="blank.tga" '
            f'scale="true" color="35 45 53 230" global_color="false" />'
            f'<view type="text" id="{b}_text" posref="TL TL" x="{x + 6}" y="-3" fontsize="10" hardtext="{t}" '
            f'color="{c}" shadow="true" global_color="false" />'
            f'<ctrl type="button" id="{b}" posref="TL TL" x="{x}" y="-2" w="19" h="15" button_type="push_button" '
            f'scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" '
            f'col_pushed="0 0 0 0" col_over="110 235 225 70" tooltip="{tip}" tooltip_parent="win" '
            f'onclick_l="lua" params_l="PadUIMobs:announce({n},{mode})" />'
            for b, x, t, c, tip, mode in (("gu", 2, "G", "120 200 255 255", "Annoncer à la guilde", 3),
                                         ("eq", 23, "E", "150 245 120 255", "Annoncer à l'équipe", 2)))
        neuve = neuve[:-len("</group>")] + boutons + "</group>"
        if neuve.count('x="45"') != 1:
            sys.exit(f"Environs ligne {n} : nom introuvable")
        blocs.append(_bloc(ix, ligne, neuve))
    titre = re.search(r'<view type="text" id="name_heading" posref="TL TL" x="8" y="-52" fontsize="9" line_maxw="220"', ix)
    blocs.append(_bloc(ix, titre.group(0), titre.group(0).replace('x="8"', 'x="50"').replace('"220"', '"178"')))
    out["environs"]["interaction.xml"] = blocs
    mobs = _texte_courant(origine, modules, "padui_mobs.lua", ["base", "environs"])
    out["environs"]["padui_mobs.lua"] = [
        _bloc(mobs, "   text('row'..index..':force',entry.force and tostring(entry.force) or '--')\n",
              "   text('row'..index..':force',entry.force and tostring(entry.force) or '--')\n"
              "   -- Ajout : le bouton d'equipe seulement en equipe.\n"
              "   for _,id in ipairs({'eq_back','eq_text','eq'}) do\n"
              "    local b=getUI(ROOT..':content:row'..index..':'..id);if b and b.active~=team then b.active=team end\n"
              "   end\n"),
        _bloc(mobs, " for index=0,SIZE-1 do\n  local entry=rows[M.page*SIZE+index+1]\n",
              " local team=M:inTeam()\n for index=0,SIZE-1 do\n  local entry=rows[M.page*SIZE+index+1]\n"),
        _bloc(mobs, "function M:start()\n", ANNONCE_LUA + "function M:start()\n"),
    ]
    # La table des lieux, en fin de fichier (apres M:start).
    fin = mobs[mobs.index("function M:start()\n"):]
    out["environs"]["padui_mobs.lua"].append(_bloc(mobs, fin, fin + lieux_lua()))

    # Cible : la fleche a gauche de la distance.
    ix = _texte_courant(origine, modules, "interaction.xml", ["base", "cible"])
    distance = re.search(r'<view type="text" id="target_distance" [^>]*/>', ix).group(0)
    out["cible"]["interaction.xml"] = [_bloc(ix, distance, distance + (
        '\n      <view type="bitmap" id="target_arrow" posparent="target_distance" posref="ML MR" x="-3" y="0" '
        'w="14" h="14" texture="padui_fleche_00.tga" color="200 215 225 255" global_color="false" active="false" />'))]
    td = _texte_courant(origine, modules, "target_distance.lua", ["base", "cible"])
    cache = '        label.hardtext = "-- m"\n'
    out["cible"]["target_distance.lua"] = [
        _bloc(td, a + cache, a + cache + "        D:hideArrow()\n")
        for a in ('    if isPlayerReady and not isPlayerReady() then\n',
                  '        or type(tx) ~= "number" or type(ty) ~= "number" then\n',
                  '    if distance ~= distance or distance == math.huge then\n')] + [
        _bloc(td, '    label.hardtext = tostring(math.floor(distance + 0.5)) .. " m"\nend\n',
              '    label.hardtext = tostring(math.floor(distance + 0.5)) .. " m"\n'
              '    D:arrow(px, py, tx, ty, distance)\nend\n\n' + FLECHE_LUA)]

    out["barre"] = blocs_barre(origine, modules)
    out["mappins"] = blocs_case_reperes(origine, modules)
    for module, fichiers in (list(blocs_correctifs(origine, modules).items()) + list(blocs_defense(origine, modules).items())
                             + [("base", blocs_tchat(origine, modules)), ("base", blocs_chef(origine, modules))]):
        for nom, liste in fichiers.items():
            out.setdefault(module, {}).setdefault(nom, []).extend(liste)
    return out


MAX_LIGNES_ENVIRONS = 30

FLECHE_LUA = """-- Ajout : la fleche a gauche de la distance. Elle montre la cible par rapport
-- au regard du personnage (vers le haut : devant), comme le compas : seize
-- images (padui_fleche_00 a 15), une tous les 22,5 degres.
local atan2 = math.atan2 or math.atan
function D:hideArrow()
    local arrow = getUI(ROOT .. ":header_opened:target_arrow")
    if arrow and arrow.active then arrow.active = false end
end

function D:arrow(px, py, tx, ty, distance)
    local arrow = getUI(ROOT .. ":header_opened:target_arrow")
    if not arrow then return end
    -- getPlayerFront : un angle, ou les composantes x, y du regard.
    local ok, a, b = pcall(getPlayerFront)
    local heading
    if ok and type(a) == "number" and type(b) == "number" then
        heading = atan2(b, a)
    elseif ok and type(a) == "number" then
        heading = a
    end
    if not heading or distance < 0.5 then
        D:hideArrow()
        return
    end
    local step = math.floor((atan2(ty - py, tx - px) - heading) / (math.pi / 8) + 0.5) % 16
    if D.arrowStep ~= step then
        D.arrowStep = step
        arrow.texture = string.format("padui_fleche_%02d.tga", step)
    end
    if not arrow.active then arrow.active = true end
end
"""


def fichiers_du_jeu(dossier):
    """Extrait JEU de gamedev.bnp dans dossier. Format bnp : les fichiers bout
    a bout, puis la table (nombre, puis nom, taille, position de chacun), dont
    la position est dans les 4 derniers octets."""
    import struct
    with open(GAMEDEV, "rb") as f:
        data = f.read()
    p = struct.unpack("<I", data[-4:])[0]
    n = struct.unpack("<I", data[p:p + 4])[0]
    p += 4
    table = {}
    for _ in range(n):
        longueur = data[p]
        nom = data[p + 1:p + 1 + longueur].decode("latin-1")
        taille, position = struct.unpack("<II", data[p + 1 + longueur:p + 9 + longueur])
        table[nom] = (position, taille)
        p += 9 + longueur
    os.makedirs(dossier, exist_ok=True)
    for nom in JEU:
        position, taille = table[nom]
        with open(os.path.join(dossier, nom), "wb") as f:
            f.write(data[position:position + taille])


def main() -> int:
    if os.path.isdir(PAQUET):
        shutil.rmtree(os.path.join(ICI, "paquet"))
    os.makedirs(os.path.join(PAQUET, "fichiers"))
    shutil.copytree(ORIGINE, os.path.join(PAQUET, "origine"))
    modules = {m["id"]: dict(m, blocs={}, fichiers=FICHIERS.get(m["id"], [])) for m in MODULES}
    vus = set()
    for nom in sorted(os.listdir(ORIGINE)):
        if lignes(os.path.join(ORIGINE, nom)) == lignes(os.path.join(MODIFIE, nom)):
            continue
        for numeros, bloc in blocs_du_fichier(nom):
            for k in numeros:
                regle = next(r for r in BLOCS if r[0] == nom and r[1] == k)
                if regle[3] not in bloc["nouveau"]:
                    sys.exit(f"{nom} bloc {k} : « {regle[3]} » attendu, la numérotation a changé")
                vus.add((nom, k))
            modules[regle[2]]["blocs"].setdefault(nom, []).append(bloc)
    manquants = [r for r in BLOCS if (r[0], r[1]) not in vus]
    if manquants:
        sys.exit(f"blocs de la table introuvables : {manquants}")
    for m in modules.values():
        for nom in m["fichiers"]:
            source = os.path.join(ICI, nom) if nom.startswith("mods/") else os.path.join(MODIFIE, nom)
            os.makedirs(os.path.dirname(os.path.join(PAQUET, "fichiers", nom)), exist_ok=True)
            shutil.copy(source, os.path.join(PAQUET, "fichiers", nom))
    for module, blocs in blocs_a_la_main(os.path.join(PAQUET, "origine")).items():
        for nom, liste in blocs.items():
            modules[module]["blocs"].setdefault(nom, []).extend(liste)
    for module, blocs in blocs_lune(os.path.join(PAQUET, "origine"), modules).items():
        for nom, liste in blocs.items():
            modules[module]["blocs"].setdefault(nom, []).extend(liste)
    modules["cible"]["fichiers"] += fleches(os.path.join(PAQUET, "fichiers"))
    poignee_equipe(os.path.join(PAQUET, "fichiers", "team_compact.lua"))
    menu_chef_equipe(os.path.join(PAQUET, "fichiers", "team_compact.lua"))
    fichiers_du_jeu(os.path.join(PAQUET, "jeu"))
    # Ajouts aux mods d'Atys Workshop, poses a l'installation apres leur
    # telechargement (atys/<mod>/, voir moteur.fichiers_mods).
    shutil.copytree(os.path.join(ICI, "atys"), os.path.join(PAQUET, "fichiers", "atys"))
    couleurs, tailles = curseurs(os.path.join(PAQUET, "curseurs"))
    n_gis, n_cat = donnees(os.path.join(PAQUET, "donnees"))
    liste = cartes_du_site()
    modules["cartes"]["telecharger"] = {"adresse": URL_CARTES, "fichiers": liste, "anciens": CARTES_PNG}
    print(f"cartes du site : {len(liste)} fichiers, {sum(c['taille'] for c in liste) / 1e6:.0f} Mo")
    with open(os.path.join(PAQUET, "modules.json"), "w", encoding="utf-8") as f:
        # La version de l'installateur : celle de la derniere publication
        # (packaging/version.txt, que publier.sh augmente).
        with open(os.path.join(ICI, "packaging", "version.txt"), encoding="utf-8") as v:
            version = v.read().strip()
        json.dump({"version": version, "modules": list(modules.values()),
                   "curseur": {"couleurs": couleurs, "tailles": tailles,
                               "defaut": ["rouge", "moyen"]}},
                  f, ensure_ascii=False, indent=1)
    for m in modules.values():
        print(f"{m['id']:11} {sum(len(v) for v in m['blocs'].values()):3} blocs, "
              f"{len(m['fichiers'])} fichiers")
    print(f"curseurs {len(couleurs)}×{len(tailles)}, {n_gis} matières, {n_cat} rois/nommés")
    return 0


if __name__ == "__main__":
    sys.exit(main())
