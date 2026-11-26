"""Les fenêtres de PadUI à la carte.

PadUI remplace des fichiers entiers de l'interface du jeu (interaction.xml,
player.xml, map.xml...) : c'est sa « refonte » des fenêtres du jeu. Ses
propres fenêtres (Environs, Minuteurs...) sont déclarées dans interaction.xml
et ont un bouton dans la barre des fenêtres (taskbar.xml).

- Avec la refonte, une fenêtre décochée est retirée de ces deux fichiers, et
  son Lua n'est pas installé.
- Sans la refonte, on repart des fichiers d'origine du jeu (paquet/jeu/) et on
  n'y greffe que le socle de PadUI et les fenêtres cochées.

Les fichiers XML sont découpés à l'octet près (expat donne la position de
chaque élément) : ce qui n'est ni retiré ni greffé reste tel quel.
"""

import re
import xml.parsers.expat

# Le socle : toujours installe (traductions, reglages, demarrage).
# globaux : les tables Lua du composant ; un <link> de premier niveau qui les
# appelle (a chaque tick du serveur) lui appartient.
SOCLE = {"lua": ["padui_core.lua", "padui_style.lua", "padui_settings.lua"],
         "fenetres": ["padui_settings"], "boutons": ["padui_settings"], "globaux": ["PadUISettings"]}

# Les fenetres propres a PadUI, dans l'ordre d'affichage. sans_refonte : la
# fenetre se greffe aussi sur l'interface d'origine du jeu (elle ne touche a
# aucune fenetre du jeu).
COMPOSANTS = [
    {"id": "fen_environs", "nom": "Environs",
     "texte": "Créatures autour de toi, rois et nommés, alerte de boss.",
     "lua": ["padui_mob_catalog.lua", "padui_mobs.lua"], "fenetres": ["padui_mobs", "padui_boss_alert"],
     "boutons": ["padui_mobs"], "globaux": ["PadUIMobs"], "sans_refonte": True},
    {"id": "fen_minuteurs", "nom": "Minuteurs",
     "texte": "Trois comptes à rebours ou chronomètres nommés.",
     "lua": ["padui_timers.lua"], "fenetres": ["padui_timers"], "boutons": ["padui_timers"],
     "globaux": ["PadUITimers"], "sans_refonte": True},
    {"id": "fen_auras", "nom": "Auras",
     "texte": "Icônes de compte à rebours des effets en cours.",
     "lua": ["padui_auras.lua"], "fenetres": ["padui_auras"], "boutons": ["padui_auras"],
     "globaux": ["PadUIAuras"], "sans_refonte": True},
    {"id": "fen_objets", "nom": "Barre d'objets rapide",
     "texte": "Raccourcis d'objets gardés d'une connexion à l'autre.",
     "lua": ["padui_items.lua"], "fenetres": ["padui_items", "padui_item_menu", "padui_item_choose"],
     "boutons": ["padui_items"], "globaux": ["PadUIQuickbar"], "sans_refonte": True},
    {"id": "fen_equipe", "nom": "Équipe compacte",
     "texte": "Jusqu'à neuf fenêtres d'équipe compactes, triées par nom ou par PV.",
     "lua": ["team_compact.lua"], "fenetres": ["team_compact", "team_compact_menu", "team_compact_sort_menu"],
     "boutons": ["team_compact"], "globaux": ["RyzomTeamUI"], "sans_refonte": False},
    {"id": "fen_inventaire", "nom": "Encombrement du sac",
     "texte": "Le poids de ton sac et l'humidité ; avec le zoom de la fenêtre Personnage, "
              "Esquive / Parade passent sous la fenêtre joueur.",
     "lua": ["inventory_compact.lua"], "fenetres": ["inventory_compact"], "boutons": ["inventory_compact"],
     # Ne touche a aucune fenetre du jeu : defines bag / bag_bulk_max, fenetre
     # inventory et meteo de la carte existent dans l'interface d'origine.
     "globaux": ["RyzomInventoryCompact"], "sans_refonte": True},
    {"id": "fen_comparaison", "nom": "Comparaison d'objets",
     "texte": "Compare un objet à celui que tu portes, dans son infobulle.",
     "lua": ["padui_compare.lua"], "fenetres": ["padui_compare_probe"], "boutons": [],
     "globaux": ["PadUICompare"], "sans_refonte": False},
]
PAR_ID = {c["id"]: c for c in COMPOSANTS}

# Le module carte (pop de sources, rois et nommes) : son Lua et ses <link> ne
# tiennent a aucune fenetre de PadUI ; sans la refonte, greffer() les prend
# aussi quand le module est coche. Sa legende va sur la carte du jeu
# (greffer_carte).
CARTE = {"lua": ["padui_sources_data.lua", "padui_sources.lua", "padui_mobmap.lua"],
         "fenetres": [], "boutons": [], "globaux": ["PadUISources", "PadUIMobMap"]}

# Sans la refonte : les fichiers du jeu que PadUI remplace et qui reprennent
# leur version d'origine (supprimes du dossier user), sauf ceux-ci, ecrits :
# interaction.xml et taskbar.xml greffes, info_player.lua qui demarre PadUI
# (le seul changement de PadUI dans ce fichier).
ECRITS_SANS_REFONTE = {"interaction.xml", "taskbar.xml", "info_player.lua"}

# La barre des fenetres du jeu d'origine : 590 de haut (en-tetes 570) pour ses
# boutons. Chaque bouton greffe l'allonge d'une ligne (14 + 4 d'ecart). Le bloc
# Options est accroche au bas de la barre : si elle ne grandit pas, il recouvre
# Animaux. h, max_h, pop_max_h et les en-tetes grandissent ensemble (le client
# borne la hauteur par max_h et, sans resizer, la tire des en-tetes).
LIGNE_BOUTON = 18

# Sans la refonte, padui_style.lua ne garde que les styles des fenetres de
# PadUI : ses autres chemins visent des elements que seule la refonte cree.
FILTRE_STYLE = """
-- Ajout de l'installateur PadUI (interface d'origine du jeu, sans la refonte) :
-- seuls les styles des fenetres de PadUI restent, les autres visent des
-- elements que seule la refonte cree.
do
 local garde = {}
 for _, spec in ipairs(PadUIStyle or {}) do
  if string.sub(spec[1], 1, 19) == "ui:interface:padui_" then garde[#garde + 1] = spec end
 end
 PadUIStyle = garde
end
"""


class ErreurXml(Exception):
    pass


def _fin_balise(data, debut):
    """La position juste après le '>' de la balise ouvrante qui commence à debut."""
    guillemet = None
    i = debut
    while i < len(data):
        c = data[i:i + 1]
        if guillemet:
            if c == guillemet:
                guillemet = None
        elif c in (b'"', b"'"):
            guillemet = c
        elif c == b">":
            return i + 1
        i += 1
    raise ErreurXml("balise non fermée")


def elements(data):
    """Tous les éléments d'un XML : [{prof, balise, attrs, debut, fin, parent}],
    debut et fin en octets (fin exclue), dans l'ordre du document."""
    analyse = xml.parsers.expat.ParserCreate()
    analyse.ordered_attributes = False
    liste, pile = [], []

    def ouvre(balise, attrs):
        e = {"prof": len(pile), "balise": balise, "attrs": attrs, "debut": analyse.CurrentByteIndex,
             "fin": None, "parent": pile[-1] if pile else None}
        liste.append(e)
        pile.append(e)

    def ferme(_balise):
        e = pile.pop()
        # Element vide (<a ... />) : il finit avec sa balise ouvrante ; sinon
        # expat est sur la balise fermante.
        ouvrante = _fin_balise(data, e["debut"])
        if data[ouvrante - 2:ouvrante] == b"/>":
            e["fin"] = ouvrante
        else:
            e["fin"] = data.index(b">", analyse.CurrentByteIndex) + 1

    analyse.StartElementHandler = ouvre
    analyse.EndElementHandler = ferme
    try:
        analyse.Parse(data, True)
    except xml.parsers.expat.ExpatError as ex:
        raise ErreurXml(str(ex))
    return liste


def cle(e):
    """Ce qui nomme un élément de premier niveau : (balise, id/name/node/entry/file)."""
    a = e["attrs"]
    return (e["balise"], a.get("id") or a.get("name") or a.get("node") or a.get("entry") or a.get("file") or "")


def _premier_niveau(data):
    return [e for e in elements(data) if e["prof"] == 1]


def _possede(e, parts):
    """Vrai si l'élément de premier niveau d'interaction.xml appartient à l'un
    de ces composants : son Lua, ses fenêtres, ou un <link> qui l'appelle."""
    balise, nom = cle(e)
    if balise == "lua":
        return any(nom in c["lua"] for c in parts)
    if balise in ("group", "tree"):
        return any(nom in c["fenetres"] for c in parts)
    if balise == "link":
        appel = e["attrs"].get("params", "")
        return any(re.search(r"\b" + g + r"\b", appel) for c in parts for g in c["globaux"])
    return False


def _remplacer(data, morceaux):
    """data avec les morceaux [(debut, fin, texte)] remplacés (sans chevauchement)."""
    for debut, fin, texte in sorted(morceaux, reverse=True):
        data = data[:debut] + texte + data[fin:]
    return data


def _boutons(taskbar):
    """Les boutons de la barre des fenêtres : {id: élément}."""
    tous = elements(taskbar)
    barre = next((e for e in tous if e["attrs"].get("id") == "gestion_windows"), None)
    if barre is None:
        raise ErreurXml("taskbar.xml sans gestion_windows")

    def dans_barre(e):
        while e is not None:
            if e is barre:
                return True
            e = e["parent"]
        return False
    return {e["attrs"]["id"]: e for e in tous if e["balise"] == "instance" and e["attrs"].get("id") and dans_barre(e)}


def _posparent(data, e, nouveau):
    """Le morceau qui change le posparent de la balise ouvrante de e."""
    fin = _fin_balise(data, e["debut"])
    balise = data[e["debut"]:fin]
    neuve, n = re.subn(rb'posparent="[^"]*"', b'posparent="' + nouveau.encode() + b'"', balise, count=1)
    if n != 1:
        raise ErreurXml(f"bouton {e['attrs'].get('id')} sans posparent")
    return (e["debut"], fin, neuve)


def retirer(interaction, taskbar, composants):
    """Avec la refonte : interaction.xml et taskbar.xml sans ces composants.
    Rend (interaction, taskbar)."""
    interaction = _remplacer(interaction, [(e["debut"], e["fin"], b"") for e in _premier_niveau(interaction)
                                           if _possede(e, composants)])
    # Un bouton retire : celui qui se placait sous lui prend sa place.
    boutons = _boutons(taskbar)
    retires = {b for c in composants for b in c["boutons"]}
    morceaux = []
    for nom in retires:
        e = boutons[nom]
        au_dessus = e["attrs"].get("posparent")
        while au_dessus in retires:
            au_dessus = boutons[au_dessus]["attrs"].get("posparent")
        morceaux.append((e["debut"], e["fin"], b""))
        for autre in boutons.values():
            if autre["attrs"].get("posparent") == nom and autre["attrs"]["id"] not in retires:
                morceaux.append(_posparent(taskbar, autre, au_dessus))
    return interaction, _remplacer(taskbar, morceaux)


def greffer(jeu_interaction, jeu_taskbar, interaction, taskbar, composants, extras=()):
    """Sans la refonte : les fichiers d'origine du jeu, avec le socle de PadUI
    et ces composants greffés. interaction et taskbar sont ceux de PadUI (modules
    déjà appliqués). extras : d'autres parts sans fenêtre (CARTE). Rend
    (interaction, taskbar)."""
    parts = [SOCLE] + list(composants) + list(extras)
    deja = {cle(e) for e in _premier_niveau(jeu_interaction)}
    # Toutes les variables de PadUI (sans effet si leur fenetre manque), puis le
    # Lua, les fenetres et les <link> choisis, dans l'ordre de PadUI.
    greffe = [interaction[e["debut"]:e["fin"]] for e in _premier_niveau(interaction)
              if (e["balise"] == "variable" and cle(e) not in deja) or _possede(e, parts)]
    fin = jeu_interaction.rindex(b"</interface_config>")
    jeu_interaction = jeu_interaction[:fin] + b"\n<!-- PadUI, greffe par l'installateur -->\n" \
        + b"\n".join(greffe) + b"\n" + jeu_interaction[fin:]

    # Les boutons : sous Inventaire, dans l'ordre de PadUI, puis Actions dessous.
    pad = _boutons(taskbar)
    voulus = set(SOCLE["boutons"]) | {b for c in composants for b in c["boutons"]}
    ordre = [nom for nom in pad if nom in voulus]
    jeu = _boutons(jeu_taskbar)
    for ancre in ("invent", "action_book"):
        if ancre not in jeu:
            raise ErreurXml(f"taskbar.xml du jeu sans le bouton {ancre}")
    morceaux, dessus, textes = [], "invent", []
    for nom in ordre:
        e = pad[nom]
        debut, fin_balise, balise = _posparent(taskbar, e, dessus)
        textes.append(balise + taskbar[fin_balise:e["fin"]])
        dessus = nom
    morceaux.append((jeu["invent"]["fin"], jeu["invent"]["fin"], b"".join(b"\n\t\t" + t for t in textes)))
    morceaux.append(_posparent(jeu_taskbar, jeu["action_book"], dessus))
    morceaux += _agrandir_barre(jeu_taskbar, LIGNE_BOUTON * len(ordre))
    return jeu_interaction, _remplacer(jeu_taskbar, morceaux)


def _agrandir_barre(taskbar, plus):
    """Les morceaux qui allongent la barre des fenetres de plus pixels : h,
    max_h, pop_max_h et la hauteur de ses deux en-tetes."""
    tous = elements(taskbar)
    barre = next(e for e in tous if e["attrs"].get("id") == "gestion_windows")
    morceaux = []

    def allonger(e, attributs):
        fin = _fin_balise(taskbar, e["debut"])
        balise = re.sub(rb'(\s(?:%s))="(\d+)"' % attributs,
                        lambda m: m.group(1) + b'="%d"' % (int(m.group(2)) + plus), taskbar[e["debut"]:fin])
        morceaux.append((e["debut"], fin, balise))
    allonger(barre, rb"h|max_h|pop_max_h")
    for e in tous:
        if e["parent"] is barre and e["attrs"].get("id") in ("header_opened", "header_closed"):
            allonger(e, rb"h")
    return morceaux


# Le bouton du Menu de la Lune (mod lune_menu), dans le bloc Atelier, juste
# au-dessus d'Actions. Sa variable est allumee par lune_menu.lua quand la
# fenetre s'ouvre (le bouton reste enfonce tant qu'elle est ouverte).
BOUTON_LUNE = (b'<instance template="win_button" id="lune_menu" color="UI:SAVE:WIN:COLORS:INV" '
               b'text="Menu de la Lune" posparent="%s" posref="BL TL" x="0" y="-4" '
               b'pushflag="UI:VARIABLES:ISACTIVE:LUNE_MENU" win_name="lune_menu_main" />\n\t\t')
VARIABLE_LUNE = b'<variable entry="UI:VARIABLES:ISACTIVE:LUNE_MENU" type="sint32" value="0" />\n\n'


def bouton_lune(taskbar):
    """taskbar.xml avec le bouton du Menu de la Lune dans le bloc Atelier."""
    boutons = _boutons(taskbar)
    if "action_book" not in boutons:
        raise ErreurXml("taskbar.xml sans le bouton action_book")
    if "lune_menu" in boutons:
        return taskbar
    actions = boutons["action_book"]
    dessus = actions["attrs"].get("posparent")
    if not dessus:
        raise ErreurXml("bouton action_book sans posparent")
    barre = next(e for e in elements(taskbar) if e["attrs"].get("id") == "gestion_windows")
    morceaux = [(barre["debut"], barre["debut"], VARIABLE_LUNE),
                (actions["debut"], actions["debut"], BOUTON_LUNE % dessus.encode()),
                _posparent(taskbar, actions, "lune_menu")]
    morceaux += _agrandir_barre(taskbar, LIGNE_BOUTON)
    return _remplacer(taskbar, morceaux)


def greffer_carte(jeu_map, padui_map):
    """La carte d'origine du jeu avec les ajouts du module carte (légende Sup/XL,
    case « Tout afficher ») : ce que la carte de PadUI met entre la météo
    (weather_tt) et le fond (back), posé au même endroit sur celle du jeu."""
    def ancre(data):
        tous = elements(data)
        meteo = [e for e in tous if e["attrs"].get("id") == "weather_tt"]
        if len(meteo) != 1:
            raise ErreurXml("map.xml : la météo de la carte est introuvable")
        return tous, meteo[0]
    tous, meteo = ancre(padui_map)
    fond = next((e for e in tous if e["parent"] is meteo["parent"] and e["debut"] > meteo["debut"]
                 and e["attrs"].get("id") == "back"), None)
    if fond is None:
        raise ErreurXml("map.xml de PadUI : pas de fond après la météo")
    ajout = padui_map[meteo["fin"]:fond["debut"]]
    if b"padui_" not in ajout:
        raise ErreurXml("map.xml de PadUI sans les ajouts du module carte")
    _, meteo_jeu = ancre(jeu_map)
    return _remplacer(jeu_map, [(meteo_jeu["fin"], meteo_jeu["fin"], ajout.rstrip() + b"\n")])


def curseur_carte(jeu_map):
    """La carte d'origine du jeu avec le curseur du module curseur
    (padui_player_pos.tga) sur ses deux cartes, celle du monde et celle de la
    mort."""
    neuve, n = re.subn(rb'player_pos_tex="player_pos\.tga"', b'player_pos_tex="padui_player_pos.tga"', jeu_map)
    if n == 0:
        raise ErreurXml("map.xml : le curseur de la carte est introuvable")
    return neuve


# Module barre, sans la refonte : la barre des poches du jeu (inv_hotbar) sans
# barre de titre bleue ni croix, avec la bande fine des fenetres PadUI pour la
# deplacer. Memes attributs et memes bandes que l'inventory.xml de PadUI.
POCHES_ATTRIBUTS = (("title", ""), ("options", "compass"), ("header_active", "false"), ("right_button", "false"))
POCHES_BANDES = (b'\n    <!-- PadUI modifie : barre des poches sans barre de titre bleue ni croix -->'
                 b'\n    <group id="header_closed" h="4" posref="TL TL" />'
                 b'\n    <group id="header_opened" h="4" posref="TL TL" />')


def poches_sur_jeu(jeu_inventaire):
    """L'inventory.xml d'origine du jeu avec la barre des poches épurée."""
    tous = elements(jeu_inventaire)
    poches = [e for e in tous if e["attrs"].get("id") == "inv_hotbar" and e["balise"] == "group"]
    if len(poches) != 1:
        raise ErreurXml("inventory.xml : la barre des poches est introuvable")
    e = poches[0]
    if any(f["parent"] is e and f["attrs"].get("id") in ("header_opened", "header_closed") for f in tous):
        raise ErreurXml("inventory.xml : la barre des poches a déjà ses en-têtes")
    fin = _fin_balise(jeu_inventaire, e["debut"])
    balise = jeu_inventaire[e["debut"]:fin]
    for nom, valeur in POCHES_ATTRIBUTS:
        if nom in e["attrs"]:
            balise = re.sub(rb'(\s%s)="[^"]*"' % nom.encode(), rb'\1="%s"' % valeur.encode(), balise, count=1)
        else:
            balise = balise[:-1].rstrip(b"/ \t\r\n") + b' %s="%s">' % (nom.encode(), valeur.encode())
    return _remplacer(jeu_inventaire, [(e["debut"], fin, balise + POCHES_BANDES)])
