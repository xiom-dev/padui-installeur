"""Recalcule dans paquet/modules.json les blocs de construire.blocs_retours.

A lancer apres un changement de construire.blocs_retours :
    python3 injecter.py
Rien n'est ecrit si un seul bloc ne s'applique plus (meme regle que
moteur.fabriquer) ; injecter() sert aussi aux tests."""
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import construire  # noqa: E402

MODULES = os.path.join(ICI, "paquet", "modules.json")
ORIGINE = os.path.join(ICI, "paquet", "origine")

# Les blocs que blocs_retours sait refaire : retires puis recalcules. Un bloc
# est reconnu a l'une de ces marques dans son texte nouveau.
MARQUES = ("Q:fillChooser", "CHOOSE_EMPTY", "Q:openAnimals", "context_help:text:fontsize", 'pop_min_h="460"',
           'h="384"', 'id="saved" posref="BL BL"', 'x="-98" y="-24"', 'x="-98" y="-40"', 'w="19" h="19"',
           'fontsize="13" shadow="true" hardtext="= ', 'padui_oeil', "-96, -6", 'posref="ML MR" posparent="slot_force"',
           'max_w="420"', 'tooltip_posref="BM TM"', 'id="page_back"', '+22\n', '/></group>\n    <group id="molette"', "Couleur d’en-tête", ' 190"', 'x="-98"', 'x="-112"',
           "184, 14}", "184 * k", 'w="184"', "184 * ratio", "h = h + 6", "zround(30 * k)", 'id="fond" posref',
           ' h="22" texture', ' h="22" button_type', "zround(26 * k)\n        defense.w", "h = h + 26 end", "return 62 +",
           "moved and 48", 'text_y="2"', 'child_resize_hmargin="4"', 'text_y="4"',
           'x="4" y="-4" child_resize_h="true" child_resize_hmargin="8"', "-- Ajout : la transparence", "160, 14}", "160, 16}", "-33, -24", "fullCible", "w_text_button_normal", "choose_text", "back.w = full - zround", 'col_over="255 255 255 56"', 'id="title_line"', 'x="6" y="-1"', 'x="-6" y="-1"', 'x="4" y="-18"', "le fond natif suit", "le texte suit son bouton", "padui_skill_choose:title", "centre.hardtext", "un roi en orange", ', "jauge"', ",'jauge'", ',"jauge"', "une jauge ne devient jamais transparente", 'pop_min_h="540"', "toggleWindow(11)", 'id="self_text" posref="TL TL" x="0" y="-325"', 'id="self_text" posref="TL TL" x="0" y="-361"', "spec[1]~=''", "les fenetres des mods ajoutes depuis", "padui_groupe_0", "function PadUIContactGroup", "{'header_opened:target_name', 13}", 'x="-3" y="0" w="18" h="18"', 'text_y="6"', 'x="4" y="-4" child_resize_h="true" child_resize_hmargin="10"', "le fond natif (un groupe", "_track\" posparent=", 'text="Vie"', 'text="Sève"', 'text="Endu"', 'text="Concentr"', 'posparent="dodge_back" posref="MM MM"', 'posparent="parry_back" posref="MM MM"', 'params_l="PadUISkill:showRoots()"', 'params_l="PadUISkill:clear(true)"', 'color="166 166 166 255" active="false"', "184, 16}", "n.h = zround(22 * k) end", "padui_skill:fond')", 'id="croix" button_type', 'menu=ui:interface:base_chat_box_menu"', ' -- Ajout : la patrouille de Kirosta.\n', 'function S:windowOn', 'S:windowOn(spec,w)', 'label.color = active and "255 255 255 255"', 'id="back" inherit_gc_alpha="true" posref="TL TL" w="376"', 'Ajout : distance et fleche', 'line_maxw="118"', 'id="dist" posref="TL TL" x="182"', 'line_maxw="105"', 'id="dist" posref="TL TL" x="170"', "put(p..':arrow'", 'M:distance(index,entry)', 'w="620" h="730"', "l'epee de chaque cote", 'son onDraw ne tourne pas', "la taille du texte se regle dans l'installateur", 'id="font_text" active="false"', 'id="font-1_back" active="false"', 'id="font-1_text" active="false"', 'id="font-1" active="false"', 'id="font0_back" active="false"', 'id="font0_text" active="false"', 'id="font0" active="false"', 'id="font1_back" active="false"', 'id="font1_text" active="false"', 'id="font1" active="false"', 'id="sel" posref="TL TL" x="3" y="-3"', 'recolorer les annonces', 'color="0 0 0 0" texture="consider_impossible.tga"', "note=''", 'ISACTIVE:MAP_SEARCH" target="lm_search:active"', 'params_l="map_search_toggle" tooltip="uittMapSearch"', "la recherche reste fermee a l'ouverture de la carte", 'col_over="255 255 255 0" global_color_normal="false"', 'UI:SAVE:PADUI:MAP_BANDEAU', 'memoireOpacite', 'jamais un joueur a la place de la creature voulue', 'skill_choose="Erfahrungsleiste"', 'skill_choose="Experience bar"', 'skill_choose="Barre d\'expérience"', 'id="auto_back" posref="TL TL" x="226"', 'le bouton Ciblage auto, l', 'savable="true" title="" header_color="UI:SAVE:WIN:COLORS:LAB"', 'compass:padui_direction_back","jauge"', 'compass:header_closed:padui_back","jauge"', 'compass:padui_direction_back","jauge","255', 'compass:header_closed:padui_back","jauge","255', 'skin_blank.tga" scale="true" tile="true" global_color="true"', 'render_layer="-1" inherit_gc_alpha="true" />', 'right_button="false" group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" header_color="UI:SAVE:WIN:COLORS:PLA"', 'header_active="false" right_button="false" group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" on_active="lua" on_active_params="PadUIMobs:onActive()"', 'PadUIMP:connu', 'UI:SAVE:PADUI:ALPHA_MP', "PadUI de la Lune : memoire d'opacite", 'id="map_back" button_type="push_button" posref="TL TL" y="0" x="24"', 'id="zoom_in" button_type="push_button" posparent="parent" posref="TL TL" y="0" x="50"', 'id="zoom_out" button_type="push_button" posparent="parent" posref="TL TL" y="0" x="76"', 'id="center" button_type="push_button" posparent="parent" posref="TL TL" y="0" x="102"', 'id="lm_search_btn" button_type="push_button" posparent="parent" posref="TL TL" y="0" x="128"', 'id="lm_dynicons_btn" button_type="push_button" posparent="parent" posref="TL TL" global_color="false" scale="true" y="0" x="154"', 'id="lm_events_btn" button_type="push_button" posparent="parent" posref="TL TL" global_color="false" scale="true" y="0" x="180"', 'id="phrase_composition" w="512" h="580"', '312,380),66)" target="back:', 'max_h="344"', '274,342)" target="back:col', '276,344)" target="bricks:max_h"', '190,492)" target="header_opened:h"', 'PadUIPhrase', 'PadUIBoussole', 'compass:header_opened:', 'id="header_opened" x="0" y="0" w="166" h="156"', 'group_onclick_r="active_menu" opened="true" options="compass"', 'pop_min_h="158" pop_max_w', 'w_radar.tga" scale="true"', '-- Ajout : les infobulles du jeu dans une case sombre PadUI.', 'if PadUIInfobulles then pcall(PadUIInfobulles) end', 'tooltip_posref="BL TL" tooltip_posref_alt="TL BL"', 'MOBS:ENTETE', 'PadUIMobs:entete(', '<!-- ** DEFENSE ** -->', 'win_name="defense"', '"ui:interface:defense",', 'BOSS_ALERT_OFF', 'PadUISettings:toggleBossAlert()', 'params_l="PadUILuneMoi()" tooltip="uittCenter"', 'PadUITpNiveaux', 'id="modicon', 'Q:modNombre', '-- Ajout (18/11) : le sac range par fiche', '-- Ajout (18/11) : seules les 8 cases de la barre affichee', '-- Ajout (18/11) : 20 fois par seconde au plus')

# 28/11 : les bulles des cases de la page Fenetres des reglages.
MARQUES = MARQUES + tuple(f'toggleWindow({n})" tooltip="' for n in range(1, 19))

# Les modules dont modules.json fait foi : jamais retires ni recalcules.
GARDES = ("cible",)


class BlocCasse(Exception):
    """Un bloc qui ne s'applique pas : (module, fichier, rang)."""


def _lire(nom):
    with open(os.path.join(ORIGINE, nom), encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def appliquer(d):
    """Les fichiers une fois appliques tous les blocs, module par module dans
    l'ordre du paquet (comme moteur.fabriquer) : {fichier: texte}. Un bloc qui
    ne s'applique pas leve BlocCasse."""
    textes = {}
    for m in d["modules"]:
        for nom, blocs in m["blocs"].items():
            texte = textes[nom] if nom in textes else _lire(nom)
            for i, b in enumerate(blocs):
                if texte.count(b["ancien"]) != 1:
                    raise BlocCasse(m["id"], nom, i)
                texte = texte.replace(b["ancien"], b["nouveau"])
            textes[nom] = texte
    return textes


def injecter(d):
    """d (le contenu de modules.json) avec les blocs de blocs_retours
    recalcules. Leve BlocCasse si le resultat ne s'applique pas en entier."""
    m = {x["id"]: x for x in d["modules"]}
    for mod in m.values():
        # La Cible n'est plus calculee par blocs_retours : ses blocs restent.
        if mod["id"] in GARDES:
            continue
        for nom in list(mod["blocs"]):
            mod["blocs"][nom] = [b for b in mod["blocs"][nom] if not any(k in b["nouveau"] for k in MARQUES)
                                 and not (b["nouveau"] == "" and 'id="molette"' in b["ancien"])]
            if not mod["blocs"][nom]:
                del mod["blocs"][nom]
    for mod, f in construire.blocs_retours(ORIGINE, m).items():
        for nom, l in f.items():
            m[mod]["blocs"].setdefault(nom, []).extend(l)
    for mod in m.values():
        for nom in [n for n, l in mod["blocs"].items() if not l]:
            del mod["blocs"][nom]
    if "padui_oeil.tga" in m["cible"]["fichiers"]:
        m["cible"]["fichiers"].remove("padui_oeil.tga")
    appliquer(d)
    return d


def main():
    with open(MODULES, encoding="utf-8") as f:
        d = json.load(f)
    try:
        injecter(d)
    except BlocCasse as e:
        sys.exit(f"Rien d'ecrit : un bloc de {e.args[0]} ne s'applique pas dans {e.args[1]} (rang {e.args[2]})")
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("paquet/modules.json a jour")


if __name__ == "__main__":
    main()
