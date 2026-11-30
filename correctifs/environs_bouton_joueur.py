#!/usr/bin/env python3
"""Environs : bouton J (joueur) sur chaque ligne, a cote de G et E (22/11/2026).

J ouvre la fenetre « Destinataire » (celle du jeu pour partager un lien en
message prive, reprise dans PadUI) ; le roi part en message prive au joueur
choisi, avec le lien de position (environs_lien_position.lua).
Pour faire la place sans decaler le nom (60 px), G, E et J prennent la
largeur du bouton - (13 px au lieu de 19).

    python3 environs_bouton_joueur.py essai     applique dans le jeu de Xiom (user/interaction.xml)
    python3 environs_bouton_joueur.py annuler   remet le fichier d'avant l'essai
Essai et annuler refusent tant que Ryzom tourne.
"""
import os
import re
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
USER = os.path.expanduser("~/.local/share/Ryzom/0/user/interaction.xml")
COPIE = os.path.join(ICI, "interaction.xml.avant-bouton-joueur")
LIGNES = 30
MARQUE = 'id="padui_joueur"'

# La fenetre du jeu (widgets.xml, chat_link_tell), avec l'envoi de PadUI.
FENETRE = (
    '<group type="modal" id="padui_joueur" active="false" exit_click_out="true" posref="MM MM" w="260" '
    'child_resize_h="true" child_resize_hmargin="14" options="skin_modal" escapable="true" '
    'on_active="set_keyboard_focus" on_active_params="target=ui:interface:padui_joueur:receiver:eb|select_all=false">'
    '<view type="text" id="text" posref="TL TL" x="8" y="-8" color="255 255 255 255" global_color="false" '
    'fontsize="12" shadow="true" hardtext="uiTellCmdDest" />'
    '<instance template="edit_box_widget" id="receiver" posref="TL TL" x="6" y="-24" child_resize_h="true" w="248" '
    'onenter="lua" params="PadUIMobs:envoyerJoueur()" onchange="" max_num_chars="255" entry_type="playername" '
    'max_historic="0" enter_loose_focus="false" enter_recover_focus="false" />'
    '<instance template="button_ok_cancel" posparent="receiver" posref="BR TR" onclick_ok="lua" '
    'onclick_ok_param="PadUIMobs:envoyerJoueur()" onclick_cancel="leave_modal" />'
    '</group>\n')


def remplacer(texte, motif, neuf, n, quoi):
    texte, nb = re.subn(motif, neuf, texte)
    if nb != n:
        sys.exit(f"Rien de modifie : {quoi}, trouve {nb} fois (attendu {n}).")
    return texte


def transformer(t):
    """interaction.xml avec le bouton J et la fenetre Destinataire."""
    if MARQUE in t:
        sys.exit("Deja applique : rien a faire.")
    # G : x 2 -> 1 ; E : x 23 -> 15 ; - : x 44 -> 43 ; largeur 19 -> 13.
    for b, x, neuf_x in (("gu", 2, 1), ("eq", 23, 15)):
        t = remplacer(t, rf'(<view type="bitmap" id="{b}_back" posref="TL TL") x="{x}" (y="-2") w="19"',
                      rf'\1 x="{neuf_x}" \2 w="13"', LIGNES, f"{b}_back")
        t = remplacer(t, rf'(<ctrl type="button" id="{b}" posref="TL TL") x="{x}" (y="-2") w="19"',
                      rf'\1 x="{neuf_x}" \2 w="13"', LIGNES, b)
        t = remplacer(t, rf'(<view type="text" id="{b}_text" posref="TL TL") x="{x + 6}"',
                      rf'\1 x="{neuf_x + 3}"', LIGNES, f"{b}_text")
    t = remplacer(t, r'(<view type="bitmap" id="mq_back" posref="TL TL") x="44"', r'\1 x="43"', LIGNES, "mq_back")
    t = remplacer(t, r'(<ctrl type="button" id="mq" posref="TL TL") x="44"', r'\1 x="43"', LIGNES, "mq")
    t = remplacer(t, r'(<view type="text" id="mq_text" posref="TL TL") x="48"', r'\1 x="47"', LIGNES, "mq_text")
    # J apres E, a 29 px, meme police que G et E.
    for n in range(LIGNES):
        fin = f'params_l="PadUIMobs:announce({n},2)" />'
        if t.count(fin) != 1:
            sys.exit(f"Rien de modifie : bouton E de la ligne {n} trouve {t.count(fin)} fois.")
        i = t.index(fin)
        police = re.findall(r'id="eq_text" posref="TL TL" x="\d+" y="-3" fontsize="(\d+)"', t[:i])[-1]
        j = (f'<view type="bitmap" id="jo_back" posref="TL TL" x="29" y="-2" w="13" h="15" texture="blank.tga" '
             f'scale="true" color="35 45 53 230" global_color="false" />'
             f'<view type="text" id="jo_text" posref="TL TL" x="33" y="-3" fontsize="{police}" hardtext="J" '
             f'color="255 210 120 255" shadow="true" global_color="false" />'
             f'<ctrl type="button" id="jo" posref="TL TL" x="29" y="-2" w="13" h="15" button_type="push_button" '
             f'scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" '
             f'col_pushed="0 0 0 0" col_over="110 235 225 70" tooltip="Envoyer à un joueur" tooltip_parent="win" '
             f'onclick_l="lua" params_l="PadUIMobs:annonceJoueur({n})" />')
        t = t[:i + len(fin)] + j + t[i + len(fin):]
    if t.count("</interface_config>") != 1:
        sys.exit("Rien de modifie : fin du fichier introuvable.")
    return t.replace("</interface_config>", FENETRE + "</interface_config>")


def lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def ecrire(chemin, texte):
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def ryzom_tourne():
    return subprocess.run(["pgrep", "-x", "ryzom_client|ryzom_client.vr"],
                          stdout=subprocess.DEVNULL).returncode == 0


def essai():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    neuf = transformer(lire(USER))
    if not os.path.exists(COPIE):
        shutil.copy2(USER, COPIE)
    ecrire(USER, neuf)
    print("Applique : bouton J dans Environs.")


def annuler():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    if not os.path.exists(COPIE):
        sys.exit(f"Pas de copie a remettre : {COPIE}")
    shutil.copy2(COPIE, USER)
    print("Annule : interaction.xml d'avant remis.")


if __name__ == "__main__":
    {"essai": essai, "annuler": annuler}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                              lambda: sys.exit(__doc__))()
