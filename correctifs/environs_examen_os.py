#!/usr/bin/env python3
"""Environs : clic droit sur une ligne Ossements = examen du tas et nom du
roi (22/11/2026).

    python3 environs_examen_os.py essai     applique dans le jeu de Xiom (user/)
    python3 environs_examen_os.py annuler   remet les fichiers d'avant l'essai
    python3 environs_examen_os.py paquet    ajoute les blocs au module Environs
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
FICHIERS = ("padui_mobs.lua", "interaction.xml")
MARQUE = "function M:examiner(index)"
NOUVEAUTE = ("Environs : clic droit sur une ligne Ossements : le tas est ciblé et examiné "
             "(le perso s'en approche), puis le nom du roi s'affiche au centre de l'écran. "
             "La ligne devient « Ossements (nom du roi) » et les boutons G/E annoncent "
             "« Ossements de … » avec le lieu.")


def lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def ecrire(chemin, texte):
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def blocs():
    """{fichier: [(ancien, nouveau)]}, dans l'ordre."""
    examen = lire(os.path.join(ICI, "environs_examen_os.lua"))
    mobs = []
    a = "function M:scan()\n M:brancherOssements()\n"
    mobs.append((a, examen + a + " M:brancherExamen()\n"))
    a = "   local key='name:'..name..':'..tostring(rawSheet)\n"
    mobs.append((a, a + "   -- Ajout : un tas examine garde le nom de son roi (une ligne par roi).\n"
                         "   local roiOs=M.estOssements(name) and M:roiDuTas(slot,base) or nil\n"
                         "   if roiOs then key=key..':'..roiOs.roi end\n"))
    a = "    entry={key=key,nameId=nameId,rawSheet=rawSheet,count=0,slots={},name=name,reference=reference}\n"
    mobs.append((a, a + "    entry.roiOs=roiOs\n"))
    a = " if not entry.patrouille then parts[2]=entry.niveauClic and ('niv '..entry.niveauClic) or nil end\n"
    mobs.append((a, a + " -- Ajout : un tas d'Ossements, sans \"nommé\", avec son roi s'il a ete examine.\n"
                         " if M.estOssements(entry.name) then parts[1]=M.texteOs(entry.name,entry.roiOs) end\n"))
    a = " if root then pcall(M.memoirePlace,M,root,now) end -- Correctif : memoire de la place\n"
    mobs.append((a, a + " if M.examen then pcall(M.examenSuite,M,now) end -- Ajout : examen des ossements\n"))
    ix = []
    for n in range(30):
        a = f'params_l="PadUIMobs:target({n})" />'
        ix.append((a, f'params_l="PadUIMobs:target({n})" onclick_r="lua" params_r="PadUIMobs:examiner({n})" />'))
    return {"padui_mobs.lua": mobs, "interaction.xml": ix}


def appliquer(textes):
    """Les textes modifies ; sort si un ancien n'y est pas exactement une fois."""
    out = {}
    for nom, liste in blocs().items():
        t = textes[nom]
        for ancien, nouveau in liste:
            if t.count(ancien) != 1:
                sys.exit(f"Rien de modifie : {nom}, repere trouve {t.count(ancien)} fois : {ancien[:70]!r}")
            t = t.replace(ancien, nouveau)
        out[nom] = t
    return out


def ryzom_tourne():
    return subprocess.run(["pgrep", "-x", "ryzom_client|ryzom_client.vr"],
                          stdout=subprocess.DEVNULL).returncode == 0


def essai():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    textes = {n: lire(os.path.join(USER, n)) for n in FICHIERS}
    if MARQUE in textes["padui_mobs.lua"]:
        print("Deja applique : rien a faire.")
        return
    neufs = appliquer(textes)
    for n in FICHIERS:
        copie = os.path.join(ICI, n + ".avant-examen-os")
        if not os.path.exists(copie):
            shutil.copy2(os.path.join(USER, n), copie)
    for n in FICHIERS:
        ecrire(os.path.join(USER, n), neufs[n])
    print("Applique : dans Environs, clic droit sur une ligne Ossements.")


def annuler():
    if ryzom_tourne():
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    for n in FICHIERS:
        copie = os.path.join(ICI, n + ".avant-examen-os")
        if not os.path.exists(copie):
            sys.exit(f"Pas de copie a remettre : {copie}")
    for n in FICHIERS:
        shutil.copy2(os.path.join(ICI, n + ".avant-examen-os"), os.path.join(USER, n))
    print("Annule : padui_mobs.lua et interaction.xml d'avant remis.")


def paquet():
    with open(MODULES, encoding="utf-8") as f:
        d = json.load(f)
    env = next(m for m in d["modules"] if m["id"] == "environs")
    if any(MARQUE in b["nouveau"] for b in env["blocs"].get("padui_mobs.lua", [])):
        print("Deja dans le paquet : rien a faire.")
        return
    for nom, liste in blocs().items():
        env["blocs"].setdefault(nom, []).extend({"ancien": a, "nouveau": n} for a, n in liste)
    entrees = d.setdefault("nouveautes", [])
    if entrees and entrees[0].get("version") == "prochaine":
        entrees[0]["texte"] = entrees[0]["texte"].rstrip() + " " + NOUVEAUTE
    else:
        entrees.insert(0, {"version": "prochaine", "date": "", "texte": NOUVEAUTE})
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("Ajoute au module Environs de paquet/modules.json, avec la nouveaute « prochaine ».")


if __name__ == "__main__":
    {"essai": essai, "annuler": annuler, "paquet": paquet}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
