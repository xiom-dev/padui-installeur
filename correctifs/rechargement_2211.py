#!/usr/bin/env python3
"""Environs : les enveloppes (ossements dans la liste, examen, lien de position)
remises apres un rechargement de padui_mobs.lua par le jeu (22/11/2026).

PadUIMobs garde ses champs quand le jeu recharge le fichier, mais les
fonctions d'origine (M.render, M.announce, M.reference...) y sont redefinies :
un drapeau « deja branche » empechait de les envelopper de nouveau. La garde
compare maintenant la fonction en place a l'enveloppe.

    python3 rechargement_2211.py sources   correctifs/*.lua et paquet/modules.json
    python3 rechargement_2211.py essai     le jeu de Xiom (user/padui_mobs.lua),
                                           avec la correction « moins d'1 heure »
Essai refuse tant que Ryzom tourne ; copie d'avant : padui_mobs.lua.avant-rechargement.
"""
import json
import os
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
MODULES = os.path.join(RACINE, "paquet", "modules.json")
USER = os.path.expanduser("~/.local/share/Ryzom/0/user/padui_mobs.lua")
COPIE = os.path.join(ICI, "padui_mobs.lua.avant-rechargement")

OSSEMENTS = (
    "-- Une seule fois : chaque fonction d'origine est gardee et appelee.\n"
    "function M:brancherOssements()\n"
    " if M.ossementsBranches then return end\n"
    " M.ossementsBranches=true\n"
    " for _,nomFonction in ipairs({'referenceListe','reference'}) do\n"
    "  local avant=M[nomFonction]\n"
    "  if avant then\n"
    "   M[nomFonction]=function(self,name,...)\n"
    "    if M.estOssements(name) then return {kind='named',ossements=true} end\n"
    "    return avant(self,name,...)\n"
    "   end\n"
    "  end\n"
    " end\n"
    " local ciblable=M.listeCiblable\n"
    " if ciblable then\n"
    "  M.listeCiblable=function(self)\n",
    "-- Chaque fonction d'origine est gardee et appelee. Le jeu peut recharger\n"
    "-- ce fichier : PadUIMobs garde ses champs mais les fonctions d'origine\n"
    "-- reviennent ; elles sont alors enveloppees de nouveau, jamais deux fois.\n"
    "function M:brancherOssements()\n"
    " M.ossementsEnv=M.ossementsEnv or {}\n"
    " local env=M.ossementsEnv\n"
    " for _,nomFonction in ipairs({'referenceListe','reference'}) do\n"
    "  local avant=M[nomFonction]\n"
    "  if avant and avant~=env[nomFonction] then\n"
    "   env[nomFonction]=function(self,name,...)\n"
    "    if M.estOssements(name) then return {kind='named',ossements=true} end\n"
    "    return avant(self,name,...)\n"
    "   end\n"
    "   M[nomFonction]=env[nomFonction]\n"
    "  end\n"
    " end\n"
    " local ciblable=M.listeCiblable\n"
    " if ciblable and ciblable~=env.listeCiblable then\n"
    "  env.listeCiblable=function(self)\n")
OSSEMENTS_FIN = (
    "    if not M.estOssements(e.name) then l[#l+1]=e end\n"
    "   end\n"
    "   return l\n"
    "  end\n"
    " end\n"
    "end\n",
    "    if not M.estOssements(e.name) then l[#l+1]=e end\n"
    "   end\n"
    "   return l\n"
    "  end\n"
    "  M.listeCiblable=env.listeCiblable\n"
    " end\n"
    "end\n")
EXAMEN = (
    "-- (M:render est retouche par plusieurs passes de l'installateur : on n'y\n"
    "-- touche pas). Branche une seule fois, depuis M:scan.\n"
    "function M:nomsRois()\n",
    "-- (M:render est retouche par plusieurs passes de l'installateur : on n'y\n"
    "-- touche pas). Branche depuis M:scan, de nouveau si le jeu a recharge ce\n"
    "-- fichier (M.render d'origine revenue), jamais deux fois.\n"
    "function M:nomsRois()\n")
EXAMEN_GARDE = (
    "function M:brancherExamen()\n"
    " if M.examenBranche then return end\n"
    " M.examenBranche=true\n"
    " local rendu=M.render\n"
    " M.render=function(self,...)\n"
    "  local r=rendu(self,...)\n"
    "  pcall(M.nomsRois,M)\n"
    "  return r\n"
    " end\n"
    "end\n",
    "function M:brancherExamen()\n"
    " if M.render==M.renduExamen then return end\n"
    " local rendu=M.render\n"
    " M.renduExamen=function(self,...)\n"
    "  local r=rendu(self,...)\n"
    "  pcall(M.nomsRois,M)\n"
    "  return r\n"
    " end\n"
    " M.render=M.renduExamen\n"
    "end\n")
LIEN = (
    "function M:brancherLien()\n"
    " if M.lienBranche then return end\n"
    " M.lienBranche=true\n"
    " local annonce=M.announce\n"
    " M.announce=function(self,index,mode)\n",
    "function M:brancherLien()\n"
    " -- De nouveau si le jeu a recharge ce fichier (M.announce d'origine\n"
    " -- revenue), jamais deux fois.\n"
    " if M.announce==M.annonceLien then return end\n"
    " local annonce=M.announce\n"
    " M.annonceLien=function(self,index,mode)\n")
LIEN_FIN = (
    "  return annonce(self,index,mode)\n"
    " end\n"
    "end\n",
    "  return annonce(self,index,mode)\n"
    " end\n"
    " M.announce=M.annonceLien\n"
    "end\n")
# Correction du soir deja dans le paquet et la source, pas encore dans le jeu.
MOINS_1H = (
    "-- minute, jour ; apostrophe droite ou typographique).\n"
    "function M.lireExamen(s)\n"
    " if type(s)=='userdata' then s=s:toUtf8() end\n"
    " if type(s)~='string' then return nil end\n"
    " s=s:gsub('@%b{}','')\n"
    " local roi,mort,n,unite=s:match('ceux d.-une? (.-) (morte?) voici environ (%d+) (%a+)')\n"
    " if not roi or roi=='' then return nil end\n"
    " return {roi=roi,mort=mort,n=tonumber(n) or 0,unite=unite}\n"
    "end\n",
    "-- minute, jour ; apostrophe droite ou typographique). Un roi tue depuis\n"
    "-- peu : \"mort voici moins d'1 heure\" (22/11, Kirokin pas reconnu).\n"
    "function M.lireExamen(s)\n"
    " if type(s)=='userdata' then s=s:toUtf8() end\n"
    " if type(s)~='string' then return nil end\n"
    " s=s:gsub('@%b{}','')\n"
    " local roi,mort=s:match('ceux d.-une? (.-) (morte?) voici ')\n"
    " if not roi or roi=='' then return nil end\n"
    " local n,unite=s:match('voici environ (%d+) (%a+)')\n"
    " return {roi=roi,mort=mort,n=tonumber(n) or 0,unite=unite or 'heure'}\n"
    "end\n")


def appliquer(texte, paires, quoi, exiger=True):
    """texte avec chaque paire appliquee ; une paire deja faite est sautee."""
    for ancien, nouveau in paires:
        if texte.count(nouveau) == 1 and ancien not in texte:
            continue
        if texte.count(ancien) != 1:
            if exiger:
                sys.exit(f"Rien de modifie : {quoi}, repere trouve {texte.count(ancien)} fois : {ancien[:70]!r}")
            continue
        texte = texte.replace(ancien, nouveau)
    return texte


def lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def ecrire(chemin, texte):
    with open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(texte)


def sources():
    p = os.path.join(ICI, "environs_examen_os.lua")
    ecrire(p, appliquer(lire(p), [EXAMEN, EXAMEN_GARDE], p))
    p = os.path.join(ICI, "environs_lien_position.lua")
    ecrire(p, appliquer(lire(p), [LIEN, LIEN_FIN], p))
    with open(MODULES, encoding="utf-8") as f:
        brut = f.read()
    d = json.loads(brut)
    env = next(m for m in d["modules"] if m["id"] == "environs")
    faits = {"ossements": 0, "examen": 0}
    for b in env["blocs"]["padui_mobs.lua"]:
        if "function M:brancherOssements()" in b["nouveau"]:
            b["nouveau"] = appliquer(b["nouveau"], [OSSEMENTS, OSSEMENTS_FIN], "modules.json ossements")
            faits["ossements"] += 1
        if "function M:brancherExamen()" in b["nouveau"]:
            b["nouveau"] = appliquer(b["nouveau"], [EXAMEN, EXAMEN_GARDE], "modules.json examen")
            faits["examen"] += 1
    if faits != {"ossements": 1, "examen": 1}:
        sys.exit(f"Rien de modifie dans modules.json : blocs trouves {faits}")
    with open(MODULES, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("Sources et paquet corriges.")


def essai():
    if subprocess.run(["pgrep", "-x", "ryzom_client|ryzom_client.vr"], stdout=subprocess.DEVNULL).returncode == 0:
        sys.exit("Ryzom tourne : ferme-le d'abord, rien n'est modifie.")
    texte = lire(USER)
    neuf = appliquer(texte, [OSSEMENTS, OSSEMENTS_FIN, EXAMEN, EXAMEN_GARDE, MOINS_1H], "user/padui_mobs.lua")
    neuf = appliquer(neuf, [LIEN, LIEN_FIN], "user/padui_mobs.lua (lien)", exiger=False)
    if neuf == texte:
        print("Deja applique : rien a faire.")
        return
    if not os.path.exists(COPIE):
        shutil.copy2(USER, COPIE)
    ecrire(USER, neuf)
    print("Applique dans le jeu : enveloppes remises apres rechargement, ossements de moins d'1 heure.")


if __name__ == "__main__":
    {"sources": sources, "essai": essai}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                              lambda: sys.exit(__doc__))()
