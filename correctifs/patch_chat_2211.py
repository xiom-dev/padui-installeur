#!/usr/bin/env python3
"""Patch du jeu du 22/11/2026 (chat, carte) : ses ajouts reportes dans le
paquet de PadUI, sinon les joueurs PadUI gardent l'interface d'avant.

    python3 patch_chat_2211.py paquet    reporte (copie de paquet/ d'avant gardee)
    python3 patch_chat_2211.py annuler   remet les fichiers d'avant

Les fichiers neufs sont lus dans data/gamedev.bnp du jeu (Ryzom Atys).
- paquet/jeu/interaction.xml, inventory.xml, map.xml (sans la refonte) :
  ceux du jeu, tels quels.
- paquet/origine/config.xml : celui du jeu (PadUI n'y change rien).
- paquet/fichiers/macros.xml, game_config.xml : ceux du jeu + les retouches
  de PadUI (fenetres des macros en bleu ; fleches -/+ des options).
- paquet/origine/interaction.xml, inventory.xml, map.xml, phrase.xml,
  player.lua (la refonte, au format de PadUI) : les ajouts du patch poses un
  par un ; les fenetres de chat aussi dans les blocs du module de base de
  paquet/modules.json (ils les remplacent en entier).
Liste des fichiers du patch : GitHub ryzom/ryzomcore, branche main/atys-live,
fusion 3c29303cf du 22/11/2026.
"""
import json
import os
import shutil
import struct
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
PAQUET = os.path.join(os.path.dirname(ICI), "paquet")
COPIE = os.path.join(ICI, "patch-chat-2211-avant")
GAMEDEV = os.path.expanduser("~/.local/share/Ryzom/ryzom_live/data/gamedev.bnp")
TOUCHES = ["jeu/interaction.xml", "jeu/inventory.xml", "jeu/map.xml", "origine/config.xml",
           "fichiers/macros.xml", "fichiers/game_config.xml", "origine/interaction.xml",
           "origine/inventory.xml", "origine/map.xml", "origine/phrase.xml", "origine/player.lua",
           "modules.json"]
MARQUE = 'id="emoji_picker"'


def bnp(chemin):
    """{nom: octets} d'une archive .bnp du jeu."""
    with open(chemin, "rb") as f:
        d = f.read()
    p = struct.unpack("<I", d[-4:])[0]
    n = struct.unpack("<I", d[p:p + 4])[0]
    p += 4
    out = {}
    for _ in range(n):
        lg = d[p]
        nom = d[p + 1:p + 1 + lg].decode("latin-1")
        p += 1 + lg
        taille, pos = struct.unpack("<II", d[p:p + 8])
        p += 8
        out[nom] = d[pos:pos + taille]
    return out


def lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def ecrire(chemin, texte):
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def remplacer(texte, ancien, nouveau, quoi, fois=1):
    n = texte.count(ancien)
    if n != fois:
        sys.exit(f"Rien de modifie : {quoi}, repere trouve {n} fois (attendu {fois}) : {ancien[:90]!r}")
    return texte.replace(ancien, nouveau)


def extrait(texte, debut, fin, quoi):
    """Le morceau du fichier du jeu de debut (inclus) a fin (inclus)."""
    if texte.count(debut) != 1:
        sys.exit(f"Rien de modifie : {quoi}, debut trouve {texte.count(debut)} fois dans le jeu")
    i = texte.index(debut)
    j = texte.index(fin, i) + len(fin)
    return texte[i:j]


# Le bouton emoji des fenetres de chat (template du jeu, sur une ligne).
EMOJI_TEMPLATE = (
    '  <template name="chat_emoji_button" keep="true" id="but_emoji" posparent="parent" posref="BR BL" x="2" y="1">\n'
    '    <ctrl type="button" button_type="push_button" id="#id" posparent="#posparent" posref="#posref" x="#x" y="#y" '
    'scale="true" w="18" h="18" tx_normal="emoji_u1f600.tga" tx_pushed="emoji_u1f600.tga" tx_over="emoji_u1f600.tga" '
    'color="255 255 255 170" col_over="255 255 255 255" col_pushed="255 255 255 255" global_color_normal="false" '
    'global_color_over="false" global_color_pushed="false" tooltip="uittEmojiPicker" tooltip_parent="win" '
    'onclick_l="emoji_picker_open" />\n'
    '  </template>\n')
EMOJI_INSTANCE = '        <instance template="chat_emoji_button" id="but_emoji" posparent="ebw" />\n'


SAISIE = 'id="ebw" posref="BR TR" y="0" posparent="cb" child_resize_h="true" sizeref="w" w="%s" '
EMOTE = '        <ctrl style="text_button_16" id="but_emote" posref="BR TR" posparent="cb"'


def fenetres_chat(t):
    """(texte, nombre de retouches) : les zones de saisie des fenetres de chat
    laissent 20 px a droite pour le bouton emoji (comme le jeu), et la fenetre
    principale a le bouton emoji a gauche du bouton Emotes. Sert au fichier
    origine/ et aux blocs du module de base qui remplacent ces fenetres."""
    n = 0
    sortie = []
    for l in t.split("\n"):
        for w, neuf_w in (("-10", "-30"), ("-26", "-46")):
            if (SAISIE % w) in l and 'template="padui_chat_edit"' in l:
                l = l.replace(SAISIE % w, (SAISIE % neuf_w).replace(' w=', ' x="-20" w='))
                l += "\n" + EMOJI_INSTANCE.rstrip("\n")
                n += 1
        if l.startswith(EMOTE):
            l = ('        <instance template="chat_emoji_button" id="but_emoji" posparent="but_emote" posref="ML MR" '
                 'x="-4" y="0" />\n' + l)
            n += 1
        sortie.append(l)
    return "\n".join(sortie), n


def interaction_refonte(t, neuf):
    q = "origine/interaction.xml"
    # Le niveau de la cible disparue (correction du jeu).
    t = remplacer(t, '<link expr="depends(@%target_uid)" action="proc" params="proc_target_changed" />',
                  '<link expr="depends(@UI:VARIABLES:TARGET:SLOT,@%target_uid)" action="proc" '
                  'params="proc_target_changed" />', q)
    t = remplacer(t, '<template name="chat_id" keep="true"', EMOJI_TEMPLATE + '<template name="chat_id" keep="true"', q)
    t, n = fenetres_chat(t)
    if n != 7:
        sys.exit(f"Rien de modifie : {q}, {n} retouches des fenetres de chat (attendu 7)")
    # Couleur des mentions @nom (celle du jeu).
    t = remplacer(t, '  <define id="chat_group_tab_color_newmsg" value="255 195 95 255" />\n',
                  '  <define id="chat_group_tab_color_newmsg" value="255 195 95 255" />\n'
                  '  <define id="chat_group_tab_color_mention" value="45 80 158 255" />\n'
                  '  <define id="chat_message_color_mention" value="45 80 158 255" />\n', q)
    # La fenetre des emojis, mot pour mot.
    picker = extrait(neuf, '  <!-- ***************** -->\n  <!-- *  EMOJI PICKER  * -->',
                     '<tree node="emoji_picker" />\n', "emoji_picker")
    t = remplacer(t, '  <link expr="@UI:SAVE:CHAT:COLORS" action="chat_group_update_prompt" />\n',
                  '  <link expr="@UI:SAVE:CHAT:COLORS" action="chat_group_update_prompt" />\n' + picker, q)
    # Menu d'un message : citer, reagir, MP, ami, copier la fiche ; apercu de
    # citation et fenetre d'une position partagee, mot pour mot.
    actions = extrait(neuf, '    <action id="copy_sheet_id"', '  </group>\n', "chat_copy_action_menu")
    suite = extrait(neuf, '  <template name="chat_quote_preview"', '<tree node="chat_position_map" />\n',
                    "chat_position_map")
    t = remplacer(t, '    <action id="copy" name="uiCopy" handler="copy_chat" params="from_modal" />\n  </group>\n',
                  '    <action id="copy" name="uiCopy" handler="copy_chat" params="from_modal" />\n' + actions
                  + "\n" + suite, q)
    return t


def inventory_refonte(t, neuf):
    q = "origine/inventory.xml"
    lien = extrait(neuf, '    <action id="phrase_chat_link"', '    </action>\n', "phrase_chat_link")
    menu = extrait(neuf, '  <!-- context menu for a linked action -->', '  </group>\n', "cm_chat_link_phrase")
    t = remplacer(t, '    <action id="inf" name="uimInfos" handler="open_phraseid_help" icon="brick_default.tga" />\n'
                     '    <action id="cut" name="uiEditCut"',
                  '    <action id="inf" name="uimInfos" handler="open_phraseid_help" icon="brick_default.tga" />\n'
                  + lien + '    <action id="cut" name="uiEditCut"', q)
    t = remplacer(t, '  <group type="menu" id="cm_memory_phrase_empty" extends="base_menu">\n',
                  menu + '  <group type="menu" id="cm_memory_phrase_empty" extends="base_menu">\n', q)
    return t


def map_refonte(t, neuf):
    q = "origine/map.xml"
    drapeau = extrait(neuf, '\t<action id="share_landmark"', '\t</action>\n', "share_landmark")
    position = extrait(neuf, '\t<action id="share_position"', '\t</action>\n', "share_position")
    carte = extrait(neuf, '\t<action id="share_map_position"', '\t</action>\n', "share_map_position")
    t = remplacer(t, '  <group type="menu" id="user_land_mark_menu_base" extends="land_mark_menu">\n',
                  '  <group type="menu" id="user_land_mark_menu_base" extends="land_mark_menu">\n' + drapeau, q)
    a = ('    <action id="create_at_user_pos" name="uiCreateUserLMAtUserPos" handler="create_user_landmark_at_user_pos"'
         ' params="" icon="r2ed_entry_point_over.tga" />\n')
    return remplacer(t, a, a + position + carte, q)


def phrase_refonte(t):
    """Livre des actions : le clic droit ouvre le menu de l'action (avec
    « partager dans le chat ») au lieu de l'aide, comme le jeu."""
    return remplacer(t, 'onclick_r="open_help_auto" oncandrag="phrase_can_drag_castable"',
                     'onclick_r="proc" params_r="memory_phrase_check" menu_r="ui:interface:cm_memory_phrase" '
                     'oncandrag="phrase_can_drag_castable"', "origine/phrase.xml", fois=2)


def player_refonte(t, neuf):
    """game:staticMapImage, la petite carte d'une position partagee (le jeu
    l'appelle) : mot pour mot, apres la table game.Animal."""
    fonction = extrait(neuf, "-------------------------------------------------------------------\n"
                             "function game:staticMapImage", "\nend\n", "staticMapImage")
    a = "\tgame.Animal.index_old = 0;\nend\n\n"
    return remplacer(t, a, a + fonction + "\n", "origine/player.lua")


def macros(t_padui, neuf):
    """Le macros.xml du jeu + la retouche de PadUI (fenetres en bleu)."""
    q = "fichiers/macros.xml"
    tete = t_padui.split("\n", 1)[0] + "\n"
    if "PadUI de la Lune" not in tete:
        sys.exit(f"Rien de modifie : {q}, entete de PadUI absente")
    t = remplacer(neuf, 'header_color="UI:SAVE:WIN:COLORS:OPT"', 'header_color="UI:SAVE:WIN:COLORS:INV"', q, fois=4)
    return tete + t


def game_config(t_padui, neuf):
    """Le game_config.xml du jeu + les fleches -/+ de PadUI."""
    q = "fichiers/game_config.xml"
    lignes = t_padui.split("\n")
    tete = lignes[0] + "\n"
    if "PadUI de la Lune" not in tete:
        sys.exit(f"Rien de modifie : {q}, entete de PadUI absente")
    t = neuf
    for i, l in enumerate(lignes):
        if l.strip() == "<!-- PadUI de la Lune : fleches pour regler pas a pas -->":
            ajout = "\n".join(lignes[i:i + 3]) + "\n"
            avant = "\n".join(lignes[i - 6:i]) + "\n"
            t = remplacer(t, avant, avant + ajout, q)
    if t.count("PadUI de la Lune : fleches") != 2:
        sys.exit(f"Rien de modifie : {q}, fleches trouvees {t.count('PadUI de la Lune : fleches')} fois")
    return tete + t


NOUVEAUTE = ("Compatible avec le patch du jeu du 22/11 : bouton et fenêtre des émojis dans les fenêtres de chat, "
             "partage d'actions, de macros, de sa position et de drapeaux, menu d'un message (citer, réagir…), "
             "couleur des mentions @, option « Zoom auto » de la carte.")


def modules_json(texte):
    """modules.json avec les fenetres de chat du module de base retouchees
    (ancien et nouveau, comme origine/) et la nouveaute « prochaine »."""
    d = json.loads(texte)
    base = next(m for m in d["modules"] if m["id"] == "base")
    total = {"ancien": 0, "nouveau": 0}
    for b in base["blocs"].get("interaction.xml", []):
        for k in ("ancien", "nouveau"):
            b[k], n = fenetres_chat(b[k])
            total[k] += n
    if total != {"ancien": 7, "nouveau": 7}:
        sys.exit(f"Rien de modifie : modules.json, retouches des fenetres de chat {total} (attendu 7 et 7)")
    entrees = d.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    return json.dumps(d, ensure_ascii=False, indent=1)


def paquet():
    if os.path.isdir(COPIE):
        sys.exit(f"Deja fait (copie d'avant : {COPIE}). Pour refaire : annuler d'abord.")
    if MARQUE in lire(os.path.join(PAQUET, "origine", "interaction.xml")):
        sys.exit("Le paquet a deja la fenetre des emojis : rien a faire.")
    jeu = {n: v.decode("utf-8", "surrogateescape") for n, v in bnp(GAMEDEV).items()
           if n in ("interaction.xml", "inventory.xml", "map.xml", "config.xml", "macros.xml", "game_config.xml",
                    "player.lua")}
    if MARQUE not in jeu["interaction.xml"]:
        sys.exit("Le jeu n'a pas encore le patch du chat : rien a faire.")
    vieux = {c: lire(os.path.join(PAQUET, c)) for c in TOUCHES}
    neufs = {
        "jeu/interaction.xml": jeu["interaction.xml"],
        "jeu/inventory.xml": jeu["inventory.xml"],
        "jeu/map.xml": jeu["map.xml"],
        "origine/config.xml": jeu["config.xml"],
        "fichiers/macros.xml": macros(vieux["fichiers/macros.xml"], jeu["macros.xml"]),
        "fichiers/game_config.xml": game_config(vieux["fichiers/game_config.xml"], jeu["game_config.xml"]),
        "origine/interaction.xml": interaction_refonte(vieux["origine/interaction.xml"], jeu["interaction.xml"]),
        "origine/inventory.xml": inventory_refonte(vieux["origine/inventory.xml"], jeu["inventory.xml"]),
        "origine/map.xml": map_refonte(vieux["origine/map.xml"], jeu["map.xml"]),
        "origine/phrase.xml": phrase_refonte(vieux["origine/phrase.xml"]),
        "origine/player.lua": player_refonte(vieux["origine/player.lua"], jeu["player.lua"]),
        "modules.json": modules_json(vieux["modules.json"]),
    }
    for c in TOUCHES:
        os.makedirs(os.path.dirname(os.path.join(COPIE, c)), exist_ok=True)
        shutil.copy2(os.path.join(PAQUET, c), os.path.join(COPIE, c))
    for c in TOUCHES:
        ecrire(os.path.join(PAQUET, c), neufs[c])
    print("Patch du chat reporte dans le paquet (copie d'avant : correctifs/patch-chat-2211-avant/).")


def annuler():
    if not os.path.isdir(COPIE):
        sys.exit("Pas de copie a remettre.")
    for c in TOUCHES:
        shutil.copy2(os.path.join(COPIE, c), os.path.join(PAQUET, c))
    shutil.rmtree(COPIE)
    print("Annule : fichiers du paquet d'avant le patch remis.")


if __name__ == "__main__":
    {"paquet": paquet, "annuler": annuler}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                                lambda: sys.exit(__doc__))()
