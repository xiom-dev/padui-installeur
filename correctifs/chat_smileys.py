#!/usr/bin/env python3
"""Chat : les smileys tapes ( :) ;) :D <3 ...) deviennent les codes emoji du jeu (22/11/2026).

    python3 chat_smileys.py essai     applique dans le jeu de Xiom (user/)
    python3 chat_smileys.py annuler   remet le fichier d'avant l'essai
    python3 chat_smileys.py refaire   annuler puis essai (lua modifie)
    python3 chat_smileys.py paquet    ajoute le bloc au module de base
                                                de paquet/modules.json (apres l'essai)
Essai et annuler refusent tant que Ryzom tourne.
"""
import json
import os
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
USER = os.path.expanduser("~/.local/share/Ryzom/0/user")
MODULES = os.path.join(RACINE, "paquet", "modules.json")
FICHIER = "padui_core.lua"
COPIE = os.path.join(ICI, FICHIER + ".avant-smileys")
MARQUE = "function PadUISmileysBrancher()"
ANCRE = " P:localize(true)\nend\n"
NOUVEAUTE = ("Chat : les smileys tapés deviennent des émojis pour tout le monde : :) ;) :D :( :'( :P xD x) <3 "
             "(un smiley collé à un mot ne change pas).")


def lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def ecrire(chemin, texte):
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def bloc():
    smileys = lire(os.path.join(ICI, "chat_smileys.lua"))
    return ANCRE, " pcall(PadUISmileysBrancher)\n" + ANCRE + smileys


def ryzom_tourne():
    return subprocess.run(["pgrep", "-x", "ryzom_client|ryzom_client.vr"],
                          stdout=subprocess.DEVNULL).returncode == 0


def essai():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    chemin = os.path.join(USER, FICHIER)
    texte = lire(chemin)
    if MARQUE in texte:
        print("Deja applique : rien a faire.")
        return
    ancien, nouveau = bloc()
    if texte.count(ancien) != 1:
        sys.exit(f"Rien de modifie : repere trouve {texte.count(ancien)} fois dans {FICHIER}.")
    if not os.path.exists(COPIE):
        shutil.copy2(chemin, COPIE)
    ecrire(chemin, texte.replace(ancien, nouveau))
    print("Applique : smileys du chat convertis en emojis.")


def annuler():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    if not os.path.exists(COPIE):
        sys.exit(f"Pas de copie a remettre : {COPIE}")
    shutil.copy2(COPIE, os.path.join(USER, FICHIER))
    print("Annule : padui_core.lua d'avant remis.")


def refaire():
    annuler()
    essai()


def paquet():
    with open(MODULES, encoding="utf-8") as f:
        d = json.load(f)
    env = next(m for m in d["modules"] if m["id"] == "base")
    if any(MARQUE in b["nouveau"] for b in env["blocs"].get(FICHIER, [])):
        print("Deja dans le paquet : rien a faire.")
        return
    ancien, nouveau = bloc()
    env["blocs"].setdefault(FICHIER, []).append({"ancien": ancien, "nouveau": nouveau})
    entrees = d.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("Ajoute au module de base de paquet/modules.json, avec la nouveaute « prochaine ».")


if __name__ == "__main__":
    {"essai": essai, "annuler": annuler, "refaire": refaire, "paquet": paquet}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
