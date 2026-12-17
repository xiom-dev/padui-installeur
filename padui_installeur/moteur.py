"""Le métier de l'installateur PadUI, sans interface graphique.

- trouver les profils Ryzom (Linux et Windows) et les personnages ;
- fabriquer les fichiers à installer : PadUI d'origine, puis les blocs des
  modules choisis, le curseur choisi et les données de la carte ;
- sauvegarder les fichiers du jeu qui vont être remplacés, dans le dossier
  que le joueur a choisi, avec un manifeste pour pouvoir tout remettre ;
- installer, et restaurer une sauvegarde.
"""

import datetime
import hashlib
import json
import os
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import io

from . import composants as fenetres_padui

ICI = os.path.dirname(os.path.abspath(__file__))


def _trouver_paquet():
    """Le paquet est à côté du programme, ou dans le dossier d'un exécutable figé."""
    for dossier in (os.path.join(getattr(sys, "_MEIPASS", ""), "paquet"),
                    os.path.join(os.path.dirname(ICI), "paquet")):
        if os.path.isdir(dossier):
            return dossier
    return ""


PAQUET = _trouver_paquet()
MANIFESTE = "padui-sauvegarde.json"
# Le dernier releve de xiom.be/forage et les drapeaux partages de Xiom,
# derriere le mot de passe de la page padui.
URL_DONNEES = "https://xiom.be/padui/donnees.php"
# Le Mod Loader et les mods d'Atys Workshop : leurs archives d'origine sont
# gardees sur xiom.be (padui/mods.php), au cas ou atysworkshop.mepham.uk
# fermerait ; Atys Workshop reste le secours si xiom.be ne repond pas.
# Chaque source : (adresse de base, renommages propres a cette source).
SOURCES_MODS = [("https://xiom.be/padui/mods.php?f=", {}),
                ("https://atysworkshop.mepham.uk/downloads/", {"modloader-1.12.0.zip": "modloader.zip"})]
# 26/10 : passage au 1.5.0, verifie avant : meme ligne de barre (LIGNE_BARRE),
# meme liste ModLoader.known, memes fonctions pour nos mods ; son API passe a
# 2 mais il accepte toujours les mods en API 1 (tous ceux d'Atys Workshop).
# 27/11 : passage au 1.12.0 (le Marche 0.2.1 l'exige), verifie avant : meme
# LIGNE_BARRE, meme ModLoader.known, mods en API 1 toujours acceptes ; son
# commands2.xml a 256 places de fenetres au lieu de 128. Toujours sans sa
# barre ni son magasin (BARRE_MODLOADER) : les cles d'API se saisissent dans
# le magasin, donc le partage "Chez les marchands" du Marche reste coupe.
ARCHIVE_MODLOADER = "modloader-1.12.0.zip"
# Un Mod Loader plus ancien que celui-ci est remplace.
VERSION_MODLOADER = (1, 12, 0)
# Seuls ces fichiers du zip sont installes : le chargeur et ses commandes.
FICHIERS_MODLOADER = ("modloader.lua", "commands2.xml")
# Les fenetres propres du Mod Loader depuis la 1.3.0 (ModLoader.OWN_FILES) :
# la petite barre de mods et sa boutique, qui laisse installer l'Artisanat
# de Chris (doublon de lune_craft) et desinstaller nos mods. Jamais installees,
# retirees si elles sont la ; le Menu de la Lune lance les mods.
BARRE_MODLOADER = ("modloader_strings.lua", "modloader_menu.lua", "modloader_store.lua")
# Sans elles, le Mod Loader le dit dans le tchat a chaque connexion : cette
# ligne de modloader.lua est remplacee a l'installation (archive 1.12.0 figee
# sur xiom.be). La marque dit qu'un modloader.lua l'a deja.
LIGNE_BARRE = b'\t\tself:say(L("own_missing", table.concat(self:candidateRoots(), ", ")))\n'
MARQUE_BARRE = b"\t\t-- PadUI de la Lune : pas de barre ni de boutique, voulu (Menu de la Lune).\n"
# Les mods d'Atys Workshop que l'installateur propose : module -> (id du mod,
# archive). Leurs donnees (DONNEES_ATYS) sont dans le paquet.
# L'Artisanat d'Atys Workshop (craft) n'y est plus : la guilde a le sien,
# lune_craft (MODS_LUNE), qui le remplace.
MODS_ATYS = {"actions": ("actionbars", "actionbars-0.1.2.zip"),
             "mappins": ("mappins", "mappins-0.15.0.zip"),
             "mapview": ("mapview", "mapview-0.3.0.zip"),
             "winmemory": ("winmemory", "winmemory-0.1.1.zip"),
             "xpbar": ("xpbar", "xpbar-0.2.2.zip"),
             # Depuis le Mod Loader 1.3.0, Atys Workshop sert ses mods fichier par
             # fichier (downloads/files/<mod>/<version>/) : ces archives-ci sont
             # faites de ces fichiers, et seulement sur xiom.be.
             "compass": ("compass", "compass-0.1.5.zip"),
             "resists": ("resists", "resists-0.2.1.zip"),
             "tracker": ("tracker", "tracker-0.16.0.zip"),
             "beacon": ("beacon", "beacon-0.1.8.zip"),
             "apartment": ("apartment", "apartment-0.1.0.zip"),
             # 27/11 : Balises 0.1.8, Bandeau radar 0.1.5, Resistances 0.2.1, XP Bar
             # 0.2.2, Map View 0.3.0 : nos retouches s'y posent comme avant.
             # Marche 0.2.1 (27/11) : exige le Mod Loader 1.12.0 (ARCHIVE_MODLOADER).
             "market": ("market", "market-0.2.1.zip"),
             # Zig Rappel (Zig Recall de Chris, 27/11) : renomme a l'installation
             # (RENOMMAGES_ATYS).
             "zigrecall": ("zigrecall", "zigrecall-0.6.0.zip"),
             # Les gisements de forage ont quitte Map Pins (0.15.0) pour Prospector
             # (Harvest Tracker 0.19 les a aussi, mais exige le Mod Loader 1.7.0).
             "prospector": ("prospector", "prospector-0.1.1.zip")}
# Les mods que le Mod Loader charge sans liste (ModLoader.known, la meme en
# 1.3.0 et en 1.5.0). Les
# autres mods d'Atys Workshop, sortis apres lui (Balises, Resistances, Bandeau
# radar), ne se chargent que s'ils sont dans mods/modloader_list.lua.
CONNUS_MODLOADER = ("sheetdb", "actionbars", "craft", "mappins", "mapview", "tracker", "winmemory", "xpbar")
# Les donnees de Map Pins et de l'Artisanat, que l'archive du Mod Loader
# n'a plus depuis la 1.3.0 : reprises de la 1.0.0 dans le paquet
# (fichiers/atys/donnees/<mod>/).
DONNEES_ATYS = {}  # Map Pins 0.9.1 fournit ses propres donnees (mappins_data*.lua)


class Erreur(Exception):
    """Une erreur à montrer telle quelle au joueur."""


# ---------------------------------------------------------------- paquet

def charger_paquet(dossier=None):
    dossier = dossier or PAQUET
    with open(os.path.join(dossier, "modules.json"), encoding="utf-8") as f:
        paquet = json.load(f)
    paquet["dossier"] = dossier
    return paquet


def dans_le_jeu(dossier=None):
    """Le dossier « user » de Ryzom qui contient l'installateur, ou "".

    Le jeu lit tout ce qu'il y a sous « user », sous-dossiers compris : posé
    là, l'installateur ferait passer ses copies avant les fichiers installés."""
    chemin = os.path.abspath(dossier or PAQUET)
    while True:
        parent = os.path.dirname(chemin)
        # Un dossier user du jeu a un client.cfg (ou client_default.cfg) a cote
        if os.path.basename(chemin).lower() == "user" and any(
                os.path.isfile(os.path.join(parent, n)) for n in ("client.cfg", "client_default.cfg")):
            return chemin
        if parent == chemin:
            return ""
        chemin = parent


# ---------------------------------------------------------------- profils

def profils():
    """Les dossiers de profil Ryzom trouvés : [(libellé, dossier)].

    Le dossier `user` où s'installe PadUI est dans ce dossier de profil.
    """
    racines = []
    if sys.platform.startswith("win"):
        for var in ("APPDATA", "LOCALAPPDATA"):
            if os.environ.get(var):
                racines.append(os.path.join(os.environ[var], "Ryzom"))
    else:
        racines.append(os.path.expanduser("~/.local/share/Ryzom"))
    racines += ryzom_steam()
    trouves = []
    for racine in racines:
        if not os.path.isdir(racine):
            continue
        # Ce qui a ete trouve avant cette racine : un profil AppData (Ryztart)
        # ne doit pas cacher l'installation Steam (cas de Naoloute, 13/11).
        avant = len(trouves)
        noms = _noms_des_profils(racine)
        for nom in sorted(os.listdir(racine)):
            dossier = os.path.join(racine, nom)
            # Les profils de l'installateur Ryzom sont numérotés (0, 1, 2…) ;
            # ryzom_live, ryzom_dev… sont les dossiers des clients eux-mêmes.
            if (nom.isdigit() or nom in noms) and os.path.isdir(dossier) and (
                    os.path.isfile(os.path.join(dossier, "client.cfg"))
                    or os.path.isdir(os.path.join(dossier, "save"))):
                trouves.append((f"{noms.get(nom, 'Profil ' + nom)} — {dossier}", dossier))
        # Installation Steam : le dossier user est directement à la racine.
        if len(trouves) == avant and os.path.isdir(os.path.join(racine, "user")):
            trouves.append((f"Ryzom (Steam) — {racine}", racine))
    return trouves


# Ou Steam s'installe. Sous Linux, chaque distribution a son habitude :
# ~/.steam/steam et ~/.steam/root sont des liens (souvent vers l'un des
# autres), debian-installation est celui du paquet Debian, le dernier celui
# du Steam en Flatpak.
STEAM_LINUX = ("~/.steam/steam", "~/.steam/root", "~/.steam/debian-installation", "~/.local/share/Steam",
               "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
               "~/.var/app/com.valvesoftware.Steam/data/Steam")


def _steam_registre():
    """Les dossiers de Steam notes dans le registre de Windows."""
    try:
        import winreg
    except ImportError:
        return []
    dossiers = []
    for cle, chemin, valeur in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(cle, chemin) as k:
                dossiers.append(os.path.normpath(winreg.QueryValueEx(k, valeur)[0]))
        except OSError:
            pass
    return dossiers


def dossiers_steam():
    """Les dossiers d'installation de Steam possibles, existants ou non."""
    if sys.platform.startswith("win"):
        dossiers = _steam_registre()
        for prog in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(prog):
                dossiers.append(os.path.join(os.environ[prog], "Steam"))
        return dossiers
    return [os.path.expanduser(d) for d in STEAM_LINUX]


def bibliotheques_steam(steam):
    """Les bibliotheques de jeux d'une installation de Steam : la sienne,
    puis celles de steamapps/libraryfolders.vdf (D:\\SteamLibrary...)."""
    biblios = [steam]
    for sous in ("steamapps", "SteamApps"):
        try:
            with open(os.path.join(steam, sous, "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
                texte = f.read()
        except OSError:
            continue
        # "path"  "D:\\SteamLibrary" : les \ y sont doubles.
        for m in re.finditer(r'"path"\s+"((?:[^"\\]|\\.)*)"', texte):
            biblios.append(os.path.normpath(m.group(1).replace("\\\\", "\\")))
        break
    return biblios


def ryzom_steam():
    """Les dossiers de Ryzom installes par Steam, dans toutes ses
    bibliotheques, sans doublon (les liens de ~/.steam menent souvent au
    meme endroit)."""
    vus, dossiers = set(), []
    for steam in dossiers_steam():
        if not os.path.isdir(steam):
            continue
        for biblio in bibliotheques_steam(steam):
            for sous in ("steamapps", "SteamApps"):
                ryzom = os.path.join(biblio, sous, "common", "Ryzom")
                if os.path.isdir(ryzom):
                    reel = os.path.normcase(os.path.realpath(ryzom))
                    if reel not in vus:
                        vus.add(reel)
                        dossiers.append(ryzom)
                    break
    return dossiers


def _noms_des_profils(racine):
    """Profil -> nom, d'après ryzom_installer.ini (« Ryzom (Atys) »…)."""
    noms, courant = {}, None
    try:
        with open(os.path.join(racine, "ryzom_installer.ini"), encoding="utf-8") as f:
            for ligne in f:
                m = re.match(r"\[profile_(\d+)\]", ligne.strip())
                if m:
                    courant = m.group(1)
                elif courant and ligne.startswith("name="):
                    noms[courant] = ligne.split("=", 1)[1].strip()
    except OSError:
        pass
    return noms


def dossier_user(profil):
    return os.path.join(profil, "user")


def personnages(profil):
    """Les personnages qui ont des drapeaux dans ce profil, le plus récent d'abord."""
    save = os.path.join(profil, "save")
    if not os.path.isdir(save):
        return []
    trouves = [(os.path.getmtime(os.path.join(save, n)), m.group(1)) for n in os.listdir(save)
               if (m := re.fullmatch(r"landmarks_(.+)\.xml", n)) and m.group(1)]
    return [p for _t, p in sorted(trouves, reverse=True)]


def ryzom_lance():
    """Vrai si un client Ryzom tourne : il réécrirait les fichiers en quittant."""
    try:
        if sys.platform.startswith("win"):
            sortie = subprocess.run(["tasklist"], capture_output=True, text=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return "ryzom_client" in sortie.lower()
        return subprocess.run(["pgrep", "-x", "ryzom_client"], capture_output=True).returncode == 0
    except OSError:
        return False


# ---------------------------------------------------------------- fabrication

def _lire(chemin):
    with open(chemin, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


# ---------------------------------------------------------------- telechargement

def _contexte_tls():
    """Contexte HTTPS. Le Python fige de Linux ne connait pas toujours les
    certificats du systeme : on les lui montre aux emplacements habituels."""
    contexte = ssl.create_default_context()
    if contexte.cert_store_stats().get("x509_ca", 0) == 0:
        for chemin in ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
                       "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem"):
            if os.path.isfile(chemin):
                contexte.load_verify_locations(chemin)
                break
    return contexte


def deja_la(profil, nom, taille, sha256):
    """Vrai si le dossier user du profil a déjà ce fichier, à l'octet près
    (même taille, même empreinte) : inutile de le télécharger à nouveau."""
    if not profil:
        return False
    chemin = os.path.join(dossier_user(profil), nom)
    try:
        if os.path.getsize(chemin) != taille:
            return False
        h = hashlib.sha256()
        with open(chemin, "rb") as f:
            for bloc in iter(lambda: f.read(1024 * 1024), b""):
                h.update(bloc)
        return h.hexdigest() == sha256
    except OSError:
        return False


def telecharger(module, progression=None, profil=None):
    """Les fichiers d'un module à télécharger : {nom: bytes}, vérifiés. Ceux
    que le profil a déjà, identiques, ne sont pas téléchargés (ni réécrits).

    progression(nom, octets_recus, octets_total) est appelée régulièrement ;
    si elle rend False, le téléchargement est abandonné."""
    infos = module["telecharger"]
    a_prendre = [f for f in infos["fichiers"] if not deja_la(profil, f["nom"], f["taille"], f["sha256"])]
    total = sum(f["taille"] for f in a_prendre)
    recus, fichiers, contexte = 0, {}, _contexte_tls()
    for f in a_prendre:
        morceaux = []
        try:
            with urllib.request.urlopen(infos["adresse"] + f["nom"], timeout=60, context=contexte) as r:
                while True:
                    bloc = r.read(256 * 1024)
                    if not bloc:
                        break
                    morceaux.append(bloc)
                    recus += len(bloc)
                    if progression and progression(f["nom"], recus, total) is False:
                        raise Erreur("Téléchargement annulé.")
        except (urllib.error.URLError, OSError) as e:
            raise Erreur(f"Téléchargement de {f['nom']} impossible : {e}")
        contenu = b"".join(morceaux)
        if hashlib.sha256(contenu).hexdigest() != f["sha256"]:
            raise Erreur(f"{f['nom']} est arrivé abîmé (empreinte différente) : réessaie.")
        fichiers[f["nom"]] = contenu
    return fichiers



# ---------------------------------------------------------------- textures HD

# Les textures HD (x2) de la Lune, sur xiom.be/padui/textures/ : des paquets
# .tar.xz d'environ 100 Mo (packaging/textures.py) et leur liste
# textures.json. Deux jeux : "hd", et "creatif", qui remplace une partie des
# HD par les versions repeintes. Trop gros pour passer par fabriquer() (tout
# en memoire) et par la sauvegarde : ils ont leur propre chemin, sur disque.
FICHE_TEXTURES = "padui_textures.json"
JEUX_TEXTURES = {"hd": "HD", "creatif": "HD + créatif", "origine": "Origine (HD gardées de côté)"}
# Trois jeux chez le joueur, comme chez Ludo (01/11) : celui qui est en jeu
# dans user/, les autres rangés a cote, dans <profil>/padui-textures/ (hors
# de user/, que le jeu lit) : hd/ pour les HD qui ne sont pas en jeu,
# creatif/ pour les creatives. Passer de l'un a l'autre se fait par
# renommages, sans retelecharger. Origine : celles des archives du jeu,
# toutes les HD rangees. event/ : les HD que remplace un event en cours
# (Anlo Winn...) ; dans user/, elles cacheraient son decor (le jeu prefere
# user/ a ses archives). Elles y retournent a la fin de l'event.
RANGEMENT_TEXTURES = "padui-textures"
# Les paquets recus restent ici jusqu'a la decompression : un telechargement
# interrompu reprend la ou il s'etait arrete.
TEMP_TEXTURES = os.path.join(tempfile.gettempdir(), "padui-textures")


def fiche_textures(profil):
    """Ce que l'installateur a pose comme textures dans ce profil : {"jeu",
    "paquets": {nom: sha256}, "fichiers": [noms]}, ou None."""
    try:
        with open(os.path.join(dossier_user(profil), FICHE_TEXTURES), encoding="utf-8") as f:
            fiche = json.load(f)
        return fiche if isinstance(fiche, dict) else None
    except (OSError, ValueError):
        return None


def manifeste_textures(adresse):
    """La liste des paquets de textures (textures.json) sur le site."""
    try:
        with urllib.request.urlopen(adresse + "textures.json", timeout=30, context=_contexte_tls()) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Erreur(f"Liste des textures introuvable sur xiom.be : {e}")


def _paquets_hd(manifeste):
    """Les paquets de HD : "hd", et "event" (les HD d'un event en cours chez
    Ludo, envoyees a part depuis la 1.2.12 : les installateurs d'avant ne
    lisent pas ce jeu et ne les posent donc pas dans user/)."""
    return manifeste["jeux"]["hd"] + manifeste["jeux"].get("event", [])


def _hd_ecrasees(manifeste, fiche):
    """Une installation d'avant les trois dossiers (1.2.5 a 1.2.8) en HD +
    creatif : les HD des creatives ont ete ecrasees dans user/ par les
    creatives ; il faut les reposer."""
    if not fiche or fiche.get("rangement") or fiche.get("jeu") != "creatif":
        return set()
    return {n for p in manifeste["jeux"].get("creatif", []) for n in p["noms"]} & set(fiche.get("fichiers", []))


def textures_presentes(profil, fiche):
    """Deux tests sur le disque, d'apres la fiche : (une HD est la, une
    creative est la). Une HD est dans user/ (sauf si une creative y est en
    jeu a sa place) ou rangee ; une creative est rangee, ou dans user/ quand
    le jeu en place est HD + creatif."""
    user = dossier_user(profil)
    cote_hd = os.path.join(profil, RANGEMENT_TEXTURES, "hd")
    cote_cr = os.path.join(profil, RANGEMENT_TEXTURES, "creatif")
    # Mise de cote pour un event, une texture garde son role (HD ou creative en jeu).
    cote_ev = os.path.join(profil, RANGEMENT_TEXTURES, "event")
    creatif_en_jeu = (fiche or {}).get("jeu") == "creatif"
    en_jeu = set((fiche or {}).get("creatives", [])) if creatif_en_jeu else set()

    def la(n):
        return os.path.isfile(os.path.join(user, n)) or os.path.isfile(os.path.join(cote_ev, n))

    def hd(n):
        if os.path.isfile(os.path.join(cote_hd, n)):
            return True
        return la(n) and n not in en_jeu

    def cr(n):
        return os.path.isfile(os.path.join(cote_cr, n)) or (creatif_en_jeu and la(n))
    return hd, cr


def paquets_a_poser(manifeste, jeu, fiche, profil=None):
    """Les paquets a telecharger et decompresser : les HD qui manquent ou ont
    change (et ceux des HD ecrasees par une ancienne installation) ; les
    creatives qui manquent ou ont change, si on les veut maintenant ou si on
    les avait deja (elles restent rangees, a jour). Avec profil, un paquet
    n'est compte comme pose que si tous ses fichiers sont sur le disque : une
    texture effacee fait reposer son paquet, et lui seul."""
    deja = (fiche or {}).get("paquets", {})
    ecrasees = _hd_ecrasees(manifeste, fiche)
    hd_la, cr_la = textures_presentes(profil, fiche) if profil else (lambda n: True, lambda n: True)
    hd = [p for p in _paquets_hd(manifeste)
          if deja.get(p["nom"]) != p["sha256"] or ecrasees & set(p["noms"])
          or not all(hd_la(n) for n in p["noms"] if n not in ecrasees)]
    creatif = [p for p in manifeste["jeux"].get("creatif", [])
               if (jeu == "creatif" or p["nom"] in deja)
               and (deja.get(p["nom"]) != p["sha256"] or not all(cr_la(n) for n in p["noms"]))]
    return hd + creatif


def textures_nouvelles(manifeste, profil):
    """Les paquets en ligne plus recents que ceux poses dans ce profil (ou
    pas encore poses), pour le jeu de textures qui y est en place : HD, ou
    HD + creatif. Rien sans textures de l'installateur, ni en Origine (les
    HD n'y sont pas en jeu : du neuf n'y changerait rien a l'ecran). Seules
    les empreintes comptent : une texture effacee a la main n'est pas une
    nouveaute (l'installation la repose quand meme)."""
    fiche = fiche_textures(profil) if profil else None
    if not fiche or fiche.get("jeu") not in ("hd", "creatif"):
        return []
    return paquets_a_poser(manifeste, fiche["jeu"], fiche)


def _telecharger_paquet(adresse, p, dossier, progression, deja, total):
    """Un paquet dans dossier, repris s'il y est en partie, verifie. Rend son
    chemin. progression(texte, fait, total) ; False l'annule."""
    chemin = os.path.join(dossier, p["nom"])
    # Deja recu en entier lors d'un essai precedent.
    if os.path.isfile(chemin) and os.path.getsize(chemin) == p["taille"] and _sha256(chemin) == p["sha256"]:
        return chemin
    debut = os.path.getsize(chemin) if os.path.isfile(chemin) else 0
    if debut >= p["taille"]:
        os.remove(chemin)
        debut = 0
    requete = urllib.request.Request(adresse + p["nom"], headers={"Range": f"bytes={debut}-"} if debut else {})
    try:
        with urllib.request.urlopen(requete, timeout=60, context=_contexte_tls()) as r:
            # Un serveur qui ne sait pas reprendre renvoie tout (200) : on repart de zero.
            if debut and r.status != 206:
                debut = 0
            with open(chemin, "ab" if debut else "wb") as f:
                recus = debut
                while True:
                    bloc = r.read(1024 * 1024)
                    if not bloc:
                        break
                    f.write(bloc)
                    recus += len(bloc)
                    texte = f"Téléchargement des textures : {(deja + recus) / 1e6:.0f} / {total / 1e6:.0f} Mo"
                    if progression and progression(texte, deja + recus, total) is False:
                        raise Erreur("Téléchargement annulé : il reprendra où il s'est arrêté.")
    except (urllib.error.URLError, OSError) as e:
        raise Erreur(f"Téléchargement de {p['nom']} interrompu : {e}. Relance l'installation, il reprendra.")
    if _sha256(chemin) != p["sha256"]:
        os.remove(chemin)
        raise Erreur(f"{p['nom']} est arrivé abîmé (empreinte différente) : relance l'installation.")
    return chemin


def _sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def _deplacer(de, vers):
    os.makedirs(os.path.dirname(vers), exist_ok=True)
    os.replace(de, vers)


def installer_textures(module, profil, jeu, progression=None, journal=print):
    """Met en jeu "hd", "creatif" ou "origine" : telecharge ce qui manque
    (tout est verifie avant d'ecrire), puis range par renommages, sans
    retelecharger ce qui est deja la. progression(texte, fait, total) ;
    False annule (avant la decompression seulement : une decompression
    commencee va au bout)."""
    adresse = module["textures"]
    user = dossier_user(profil)
    fiche = fiche_textures(profil)
    if jeu == "origine" and fiche is None:
        journal("Textures : Origine, rien à poser.")
        return
    manifeste = manifeste_textures(adresse)
    a_poser = paquets_a_poser(manifeste, jeu, fiche, profil)
    if not a_poser:
        journal("Textures : toutes déjà sur le disque, rien à télécharger.")
    os.makedirs(TEMP_TEXTURES, exist_ok=True)
    total = sum(p["taille"] for p in a_poser)
    decompresse = sum(p["octets"] for p in a_poser)
    # La place : les paquets, plus ce qu'ils donnent une fois decompresses.
    for dossier, besoin in ((TEMP_TEXTURES, total), (user, decompresse)):
        libre = shutil.disk_usage(dossier).free
        if libre < besoin + 200 * 1024 * 1024:
            raise Erreur(f"Pas assez de place : il faut {besoin / 1e9:.1f} Go libres dans {dossier} "
                         f"({libre / 1e9:.1f} Go aujourd'hui).")
    chemins, recu = [], 0
    for p in a_poser:
        chemins.append(_telecharger_paquet(adresse, p, TEMP_TEXTURES, progression, recu, total))
        recu += p["taille"]
    if a_poser:
        journal(f"Textures : {len(a_poser)} paquets reçus et vérifiés ({total / 1e6:.0f} Mo).")
    if ryzom_lance():
        raise Erreur("Ryzom est lancé : ferme-le, puis relance l'installation (les paquets reçus sont gardés).")

    rangement = os.path.join(profil, RANGEMENT_TEXTURES)
    cote_hd, cote_cr = os.path.join(rangement, "hd"), os.path.join(rangement, "creatif")
    deja = (fiche or {}).get("paquets", {})
    paquets_cr = manifeste["jeux"].get("creatif", [])
    hd_noms = {n for p in _paquets_hd(manifeste) for n in p["noms"]}
    cr_tous = {n for p in paquets_cr for n in p["noms"]} | set((fiche or {}).get("creatives", []))

    # 1. La disposition de base : toutes les HD dans user/, les creatives
    # rangees. D'apres les fichiers presents (une coupure en cours de
    # rangement se rattrape a l'installation suivante). Celles mises de cote
    # pour un event reviennent d'abord a leur place (synchroniser_event les
    # remet de cote a la fin).
    cote_ev = os.path.join(rangement, "event")
    if os.path.isdir(cote_ev):
        for n in sorted(os.listdir(cote_ev)):
            if not os.path.isfile(os.path.join(user, n)):
                _deplacer(os.path.join(cote_ev, n), os.path.join(user, n))
    for n in sorted(_hd_ecrasees(manifeste, fiche)):
        if os.path.isfile(os.path.join(user, n)):
            _deplacer(os.path.join(user, n), os.path.join(cote_cr, n))
    # Les creatives sans HD rangee (arbres Sketchfab, zones, tonneaux, scripts :
    # rien du meme nom dans cote_hd) que « HD + creatif » a mises dans user/.
    # Avant le 07/11, elles y restaient en HD et en Origine. Jeu d'avant
    # creatif : le fichier en jeu est la creative, il est range. Sinon (restes
    # d'un ancien installateur) : seulement un nom qui n'a jamais ete une HD ;
    # une ancienne HD (fiche "fichiers") n'ecrase pas la creative qui attend.
    ancien_jeu = (fiche or {}).get("jeu")
    anciennes_hd = set((fiche or {}).get("fichiers", []))
    for n in sorted(cr_tous):
        jeu_n, cote_n = os.path.join(user, n), os.path.join(cote_cr, n)
        if "/" in n or not os.path.isfile(jeu_n) or os.path.isfile(os.path.join(cote_hd, n)):
            continue
        if ancien_jeu == "creatif":
            _deplacer(jeu_n, cote_n)
        elif n not in hd_noms and n not in anciennes_hd:
            if os.path.isfile(cote_n):
                os.remove(jeu_n)
            else:
                _deplacer(jeu_n, cote_n)
    if os.path.isdir(cote_hd):
        for n in sorted(os.listdir(cote_hd)):
            if os.path.isfile(os.path.join(user, n)) and n in cr_tous:
                _deplacer(os.path.join(user, n), os.path.join(cote_cr, n))
            if n in cr_tous and n not in hd_noms and n not in anciennes_hd:
                # Pas une HD : une creative sans HD que l'ancien installateur
                # rangeait ici en reinstallant « HD + creatif ». Elle ne va pas
                # en jeu ; la creative qui attend dans cote_cr est gardee.
                if os.path.isfile(os.path.join(cote_cr, n)):
                    os.remove(os.path.join(cote_hd, n))
                else:
                    _deplacer(os.path.join(cote_hd, n), os.path.join(cote_cr, n))
                continue
            _deplacer(os.path.join(cote_hd, n), os.path.join(user, n))

    # 2. Les paquets recus : les HD dans user/, les creatives rangees.
    os.makedirs(cote_cr, exist_ok=True)
    creatifs_recus = {p["nom"] for p in paquets_cr}
    for i, (p, chemin) in enumerate(zip(a_poser, chemins)):
        if progression:
            progression(f"Décompression des textures : paquet {i + 1} / {len(a_poser)}", i, len(a_poser))
        noms, vers = set(p["noms"]), (cote_cr if p["nom"] in creatifs_recus else user)
        with tarfile.open(chemin, "r:xz") as tar:
            for membre in tar:
                # Seulement les textures annoncees, a plat.
                if not membre.isfile() or membre.name not in noms or "/" in membre.name or "\\" in membre.name:
                    continue
                with tar.extractfile(membre) as src, open(os.path.join(vers, membre.name), "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)

    # 3. Ce qui est en place a present, et les textures d'une version
    # precedente qui ne sont plus dans la liste.
    poses = {p["nom"]: p["sha256"] for p in a_poser}
    paquets = {p["nom"]: p["sha256"] for p in _paquets_hd(manifeste) + paquets_cr
               if poses.get(p["nom"], deja.get(p["nom"])) == p["sha256"]}
    creatives = {n for p in paquets_cr if p["nom"] in paquets for n in p["noms"]}
    retirees = 0
    anciennes = set((fiche or {}).get("fichiers", [])) | set((fiche or {}).get("creatives", []))
    # 18/11 : un ancien nom qui ne differe d'un nom garde que par la casse
    # (75_cm.ig, garde : 75_CM.ig) est, sous Windows, le meme fichier : ne pas
    # l'effacer (os.path.samefile) ; sous Linux, deux fichiers, l'ancien part.
    gardes = {}
    for k in hd_noms | creatives:
        gardes.setdefault(k.lower(), []).append(k)

    def meme_fichier(dossier, n):
        for k in gardes.get(n.lower(), []):
            if k != n and os.path.isfile(os.path.join(dossier, k)) \
                    and os.path.samefile(os.path.join(dossier, n), os.path.join(dossier, k)):
                return True
        return False
    for n in anciennes - hd_noms - creatives:
        for dossier in (user, cote_hd, cote_cr, cote_ev):
            if "/" not in n and os.path.isfile(os.path.join(dossier, n)) and not meme_fichier(dossier, n):
                os.remove(os.path.join(dossier, n))
                retirees += 1
    # Une creative dont la HD n'est plus envoyee (ramenee a la texture du
    # jeu par l'allegement des paquets, 06/11) : son ancienne HD, remise dans
    # user/ par l'etape 1, est effacee ; la creative, rangee, est gardee.
    # Sans regarder la fiche : un ancien installateur passe avant celui-ci
    # l'a deja recrite sans cette HD, et l'aurait laissee sur le disque.
    for n in creatives - hd_noms:
        if ("/" not in n and os.path.isfile(os.path.join(user, n))
                and os.path.isfile(os.path.join(cote_cr, n))):
            os.remove(os.path.join(user, n))
            retirees += 1

    # 4. Le jeu voulu.
    if jeu == "creatif":
        for n in sorted(creatives):
            if os.path.isfile(os.path.join(user, n)):
                _deplacer(os.path.join(user, n), os.path.join(cote_hd, n))
            _deplacer(os.path.join(cote_cr, n), os.path.join(user, n))
    elif jeu == "origine":
        for n in sorted(hd_noms):
            if os.path.isfile(os.path.join(user, n)):
                _deplacer(os.path.join(user, n), os.path.join(cote_hd, n))

    with open(os.path.join(user, FICHE_TEXTURES), "w", encoding="utf-8") as f:
        json.dump({"jeu": jeu, "version": manifeste.get("version"), "rangement": 1, "paquets": paquets,
                   "fichiers": sorted(hd_noms), "creatives": sorted(creatives),
                   "events": manifeste.get("events", {})},
                  f, ensure_ascii=False, indent=0)
    for chemin in chemins:
        os.remove(chemin)
    # Les HD que remplace un event en cours : de cote.
    synchroniser_event(profil, journal)
    # La ligne Textures du jeu du Menu de la Lune, chez ce joueur.
    marquer_lune_textures(profil)
    journal(f"Textures {JEUX_TEXTURES[jeu]} : {len(hd_noms)} textures HD"
            + (f" et {len(creatives)} créatives" if creatives else "")
            + (f", {retirees} anciennes retirées." if retirees else "."))


# Le choix des textures dans le jeu (Menu de la Lune, Textures du jeu), pour
# les joueurs (01/11, Ludo). Le Lua ne touche pas aux fichiers : le choix est
# retenu par le Mod Loader, et l'installateur l'applique a sa prochaine
# ouverture. LuneTextures dans client.cfg montre la ligne du menu : 1 chez
# Ludo (son enveloppe applique au lancement, hd.py), 2 chez qui a les
# textures de l'installateur (pose ici, jamais retire : un joueur qui a
# choisi Origine dans le jeu doit pouvoir revenir aux HD par le menu).
FICHE_CHOIX_TEXTURES = "padui_textures_choix.json"
CHOIX_TEXTURES = {1: None, 2: "hd", 3: "creatif"}


def lune_textures_cfg(profil):
    """La valeur de LuneTextures dans client.cfg (0 si absente)."""
    try:
        with open(os.path.join(profil, "client.cfg"), encoding="latin-1") as f:
            m = re.search(r"^\s*LuneTextures\s*=\s*(\d+)\s*;", f.read(), re.M)
    except OSError:
        return 0
    return int(m.group(1)) if m else 0


def marquer_lune_textures(profil):
    """LuneTextures = 2 dans client.cfg, s'il n'y a encore aucune valeur. Pas
    de client.cfg : rien (un fichier sans le reste des reglages casserait le
    jeu)."""
    cfg = os.path.join(profil, "client.cfg")
    if not os.path.isfile(cfg) or lune_textures_cfg(profil):
        return
    with open(cfg, "rb") as f:
        fin = b"\r\n" if b"\r\n" in f.read() else b"\n"
    with open(cfg, "ab") as f:
        f.write(fin + b"LuneTextures = 2;" + fin)


def choix_textures_jeu(profil):
    """Le choix de la fenetre Textures du menu : 1 Origine, 2 HD, 3 HD +
    creatif, 0 si jamais choisi. Le reglage "textures" du mod lune_menu, que
    le Mod Loader range dans UI:SAVE:MODLOADER (Kn = code du reglage, Vn =
    valeur) ; le jeu l'ecrit en quittant dans interface_<perso>.icfg : nom de
    la variable precede de sa longueur sur 4 octets, puis la valeur sur 8.
    Le dernier personnage enregistre. Meme lecture que hd.py (choix_menu)."""
    save = os.path.join(profil, "save")
    try:
        fichiers = [os.path.join(save, n) for n in os.listdir(save)
                    if n.startswith("interface_") and n.endswith(".icfg")]
        if not fichiers:
            return 0
        with open(max(fichiers, key=os.path.getmtime), "rb") as f:
            d = f.read()
    except OSError:
        return 0

    def lire(nom):
        cle = nom.encode()
        i = d.find(struct.pack("<I", len(cle)) + cle)
        if i < 0 or i + 4 + len(cle) + 8 > len(d):
            return None
        return struct.unpack_from("<q", d, i + 4 + len(cle))[0]

    # Code du reglage : FNV-1a de "mod:cle", sur 31 bits, jamais 0 (modloader.lua).
    code = 2166136261
    for b in b"lune_menu:textures":
        code = ((code ^ b) * 16777619) & 0xffffffff
    code = (code & 0x7fffffff) or 1
    for n in range(128):
        if lire(f"UI:SAVE:MODLOADER:K{n}") == code:
            v = lire(f"UI:SAVE:MODLOADER:V{n}")
            return v if v in CHOIX_TEXTURES else 0
    return 0


def _choix_vu(profil):
    try:
        with open(os.path.join(dossier_user(profil), FICHE_CHOIX_TEXTURES), encoding="utf-8") as f:
            return json.load(f).get("vu", 0)
    except (OSError, ValueError, AttributeError):
        return 0


def choix_textures_a_appliquer(profil):
    """Le choix fait dans le jeu depuis la derniere installation (1, 2 ou
    3), ou None : seulement chez qui a les textures de l'installateur
    (LuneTextures = 2), jamais deux fois le meme."""
    if not profil or lune_textures_cfg(profil) != 2:
        return None
    choix = choix_textures_jeu(profil)
    return choix if choix in CHOIX_TEXTURES and choix != _choix_vu(profil) else None


def noter_choix_textures(profil):
    """Apres une installation : le choix du jeu du moment est pris en compte."""
    if lune_textures_cfg(profil) != 2:
        return
    with open(os.path.join(dossier_user(profil), FICHE_CHOIX_TEXTURES), "w", encoding="utf-8") as f:
        json.dump({"vu": choix_textures_jeu(profil)}, f)


def textures_event_actives(profil, fiche):
    """Les textures posees que remplacent les events actifs du jeu : les
    archives citees par user/enable_events_bnp.csv (en .bnpe, ou .bnp selon
    la version), croisees avec la liste de textures.json (fiche["events"])."""
    events = (fiche or {}).get("events") or {}
    try:
        with open(os.path.join(dossier_user(profil), "enable_events_bnp.csv"), encoding="utf-8") as f:
            actives = {l.split(",")[0].strip().removesuffix("e") for l in f if l.strip()}
    except OSError:
        actives = set()
    return {n for a in actives for n in events.get(a, [])} & set((fiche or {}).get("fichiers", []))


def synchroniser_event(profil, journal=print):
    """Met de cote (padui-textures/event/) les textures que remplace un event
    en cours, et remet en place celles d'un event fini. A l'installation et a
    chaque ouverture de l'installateur ; rien si Ryzom tourne (il lit user/).
    Rend (mises de cote, remises)."""
    fiche = fiche_textures(profil)
    cote_ev = os.path.join(profil, RANGEMENT_TEXTURES, "event")
    if fiche is None or ryzom_lance():
        return 0, 0
    user = dossier_user(profil)
    origine = fiche.get("jeu") == "origine"
    actives = set() if origine else textures_event_actives(profil, fiche)
    cote = remises = 0
    for n in sorted(actives):
        if "/" not in n and os.path.isfile(os.path.join(user, n)):
            _deplacer(os.path.join(user, n), os.path.join(cote_ev, n))
            cote += 1
    if os.path.isdir(cote_ev):
        # Event fini : retour dans user/ (Origine : avec les HD rangees).
        vers = os.path.join(profil, RANGEMENT_TEXTURES, "hd") if origine else user
        for n in sorted(os.listdir(cote_ev)):
            if n not in actives and not os.path.isfile(os.path.join(vers, n)):
                _deplacer(os.path.join(cote_ev, n), os.path.join(vers, n))
                remises += 1
    if cote:
        journal(f"Textures : {cote} mises de côté le temps d'un event du jeu (son décor reste visible).")
    if remises:
        journal(f"Textures : {remises} remises en jeu (event terminé).")
    return cote, remises


def retirer_textures(profil, journal=print):
    """Retire les textures posees par l'installateur (celles de sa fiche),
    en jeu comme rangees."""
    fiche = fiche_textures(profil)
    if fiche is None:
        return
    user = dossier_user(profil)
    rangement = os.path.join(profil, RANGEMENT_TEXTURES)
    n = 0
    for nom in set(fiche.get("fichiers", [])) | set(fiche.get("creatives", [])):
        for dossier in (user, os.path.join(rangement, "hd"), os.path.join(rangement, "creatif"),
                        os.path.join(rangement, "event")):
            if "/" not in nom and os.path.isfile(os.path.join(dossier, nom)):
                os.remove(os.path.join(dossier, nom))
                n += 1
    # Les dossiers du rangement, s'ils sont vides (rien d'autre n'y est efface).
    for dossier in (os.path.join(rangement, "hd"), os.path.join(rangement, "creatif"),
                    os.path.join(rangement, "event"), rangement):
        try:
            os.rmdir(dossier)
        except OSError:
            pass
    os.remove(os.path.join(user, FICHE_TEXTURES))
    journal(f"Textures HD retirées : {n} fichiers.")


def verifier_choix(paquet, modules, fenetres=None, refonte=True):
    """Lève Erreur si les modules choisis demandent une fenêtre décochée ou la
    refonte quand elle est décochée."""
    fenetres = [c["id"] for c in fenetres_padui.COMPOSANTS] if fenetres is None else fenetres
    for f in fenetres:
        c = fenetres_padui.PAR_ID[f]
        if not refonte and not c["sans_refonte"]:
            raise Erreur(f"La fenêtre « {c['nom']} » demande le style PadUI des fenêtres.")
    for m in paquet["modules"]:
        if m["id"] not in modules and not m.get("obligatoire"):
            continue
        if m.get("refonte") and not refonte:
            raise Erreur(f"Le module « {m['nom']} » demande le style PadUI des fenêtres.")
        for f in m.get("fenetres", []):
            if f not in fenetres:
                raise Erreur(f"Le module « {m['nom']} » demande la fenêtre « {fenetres_padui.PAR_ID[f]['nom']} ».")
    return fenetres


def _composer(paquet, fichiers, fenetres, refonte, modules=()):
    """Retire les fenêtres décochées ; sans la refonte, greffe le socle et les
    fenêtres cochées sur les fichiers d'origine du jeu (paquet/jeu/). Un
    fichier à None est à supprimer du dossier user."""
    def octets(nom):
        return fichiers[nom].encode("utf-8", "surrogateescape")

    def texte(data):
        return data.decode("utf-8", "surrogateescape")
    garde = [c for c in fenetres_padui.COMPOSANTS if c["id"] in fenetres]
    otees = [c for c in fenetres_padui.COMPOSANTS if c["id"] not in fenetres]
    try:
        if refonte:
            if not otees:
                return
            i, t = fenetres_padui.retirer(octets("interaction.xml"), octets("taskbar.xml"), otees)
        else:
            jeu = os.path.join(paquet["dossier"], "jeu")
            with open(os.path.join(jeu, "interaction.xml"), "rb") as f:
                jeu_i = f.read()
            with open(os.path.join(jeu, "taskbar.xml"), "rb") as f:
                jeu_t = f.read()
            extras = [fenetres_padui.CARTE] if "carte" in modules else []
            i, t = fenetres_padui.greffer(jeu_i, jeu_t, octets("interaction.xml"), octets("taskbar.xml"), garde,
                                          extras)
            # La carte du jeu, avec les ajouts des modules carte et curseur.
            carte = None
            if "carte" in modules or "curseur" in modules:
                with open(os.path.join(jeu, "map.xml"), "rb") as f:
                    carte = f.read()
                if "carte" in modules:
                    carte = fenetres_padui.greffer_carte(carte, octets("map.xml"))
                if "curseur" in modules:
                    carte = fenetres_padui.curseur_carte(carte)
    except fenetres_padui.ErreurXml as e:
        raise Erreur(f"Fichiers d'interface inattendus : {e}")
    fichiers["interaction.xml"], fichiers["taskbar.xml"] = texte(i), texte(t)
    for c in otees:
        for nom in c["lua"]:
            fichiers[nom] = None
    if not refonte:
        # Les autres fichiers de PadUI reprennent leur version d'origine.
        gardes = fenetres_padui.ECRITS_SANS_REFONTE | set(fenetres_padui.SOCLE["lua"]) \
            | {nom for c in garde for nom in c["lua"]}
        de_padui = set(os.listdir(os.path.join(paquet["dossier"], "origine"))) | {"team_compact.lua"}
        for nom in de_padui - gardes:
            fichiers[nom] = None
        if carte is not None:
            fichiers["map.xml"] = texte(carte)
        if "barre" in modules:
            with open(os.path.join(paquet["dossier"], "jeu", "inventory.xml"), "rb") as f:
                try:
                    fichiers["inventory.xml"] = texte(fenetres_padui.poches_sur_jeu(f.read()))
                except fenetres_padui.ErreurXml as e:
                    raise Erreur(f"Fichiers d'interface inattendus : {e}")
        fichiers["padui_style.lua"] += fenetres_padui.FILTRE_STYLE


# L'aspect des fenetres du jeu d'origine pour les fenetres de PadUI (demande
# de Ludo, 23/10). PadUI leur donne le cadre compass du jeu, qui n'a ni bord
# ni fond (no_bord.tga), et un fond plat sombre (blank.tga, 12 18 24). Elles
# prennent a la place le fond du cadre standard du jeu (layer0 : skin_blank)
# avec le bord fin (4 px) de ses fenetres modales (w_modal_*), sans bandeau de
# titre : le bandeau de 16 px de layer0 decalait leur contenu et ses bords de
# 8 px coupaient leurs jauges, posees a 5 px du bord. C'est le cadre
# padui_jeu_<fichier>, declare avant la premiere fenetre qui s'en sert. Les fonds de leurs boutons, dessines sous la fenetre (render_layer
# negatif), passent au-dessus du fond du cadre, sinon ils disparaissent.
# Les cadres propres a PadUI des tchats et barres d'action partent (le jeu
# n'en met pas). La carte garde le sien (padui_map_layer : son titre et sa
# croix sont dedans), qui prend le fond du jeu et le bord fin.
CADRES_PADUI = ("padui_chat_layer", "padui_action_layer")
COMPASS_PADUI = {"target", "player", "inv_hotbar", "team_compact", "inventory_compact", "padui_items",
                 "padui_auras", "padui_settings", "padui_timers", "padui_mobs", "padui_boss_alert"}
# Les fonds a garder : les lignes d'equipe (leur couleur dit soi / present /
# absent), les alertes d'auras, et le fond du champ de recherche de la carte.
# phrase_composition (Editer action) n'a pas le cadre du jeu : sans ses
# fonds, elle devenait transparente. La boussole (compass, cadre compass
# sans fond) non plus : sans son fond, l'opacite reglee au clic droit
# n'avait rien a montrer ; il suit maintenant l'opacite (inherit_gc_alpha).
FONDS_GARDES = {"team_compact", "padui_auras", "phrase_composition", "compass"}
IDS_GARDES = {"bg"}
SANS_ASPECT = set()
CADRE_CARTE = {"tx_tl": "w_modal_tl.tga", "tx_t": "w_modal_t.tga", "tx_tr": "w_modal_tr.tga",
               "tx_l": "w_modal_l.tga", "tx_r": "w_modal_r.tga", "tx_blank": "skin_blank.tga",
               "tx_bl": "w_modal_bl.tga", "tx_b": "w_modal_b.tga", "tx_br": "w_modal_br.tga",
               "tx_bl_open": "w_modal_bl.tga", "tx_b_open": "w_modal_b.tga", "tx_br_open": "w_modal_br.tga"}
CADRE_LAYER0 = [
    ("title_font_size", "0"), ("title_offset_x", "0"), ("title_offset_y", "0"),
    ("title_offset_openable_x", "0"), ("title_offset_openable_y", "0"),
    ("scrollbar_offset_x", "6"), ("scrollbar_size_w", "8"), ("scrollbar_tx_b", "skin_scroll_b.tga"),
    ("scrollbar_tx_m", "skin_scroll_m.tga"), ("scrollbar_tx_t", "skin_scroll_t.tga"), ("header_h", "0"),
    ("open_state_tx_opened", "no_bord.tga"), ("open_state_tx_closed", "no_bord.tga"),
    ("open_state_offset_x", "0"), ("open_state_offset_y", "0"),
    ("right_button_offset_x", "0"), ("right_button_offset_y", "0"), ("right_button_tx_deactive", "none"),
    ("right_button_tx_popup", "none"), ("right_button_tx_popin", "none"), ("right_button_tx_over", "none"),
    ("right_button_tx_locked", "none"), ("help_button_offset_x", "0"), ("help_button_offset_y", "0"),
    ("help_button_tx", "none"), ("help_button_tx_over", "none"),
    ("tx_l_header", "no_bord.tga"), ("tx_m_header", "no_bord.tga"), ("tx_r_header", "no_bord.tga"),
    ("tx_tl", "w_modal_tl.tga"), ("tx_t", "w_modal_t.tga"), ("tx_tr", "w_modal_tr.tga"), ("tx_l", "w_modal_l.tga"),
    ("tx_r", "w_modal_r.tga"), ("tx_blank", "skin_blank.tga"), ("tx_bl", "w_modal_bl.tga"), ("tx_b", "w_modal_b.tga"),
    ("tx_br", "w_modal_br.tga"), ("tx_bl_open", "w_modal_bl.tga"), ("tx_b_open", "w_modal_b.tga"),
    ("tx_br_open", "w_modal_br.tga"), ("tx_el_open", "none"), ("tx_em_open", "none"),
    ("tx_er_open", "none"), ("tx_m_open", "none"), ("tx_e_open", "none"),
    ("tile_t", "3"), ("tile_b", "3"), ("tile_l", "3"), ("tile_r", "3"), ("tile_blank", "3"),
    ("tile_m_header", "3"), ("tile_b_open", "3"), ("tile_em_open", "3"), ("tile_m_open", "3"),
    ("tile_m_scrollbar", "3"),
    ("tx_tl_highlight", "w_hl_tl.tga"), ("tx_t_highlight", "w_hl_t.tga"), ("tx_tr_highlight", "w_hl_tr.tga"),
    ("tx_l_highlight", "w_hl_l.tga"), ("tx_r_highlight", "w_hl_r.tga"), ("tx_bl_highlight", "w_hl_bl.tga"),
    ("tx_b_highlight", "w_hl_b.tga"), ("tx_br_highlight", "w_hl_br.tga")]


def _zones(texte, idents):
    """Les fenetres idents de texte : [(debut, fin)], de leur balise a leur <tree node>."""
    zones = []
    # type="container", ou un style de conteneur (style="container_modal"...),
    # ou la boussole (id avant type="compas").
    for m in re.finditer(r'<group\s+(?:(?:type="container"|style="container[^"]*")\s+id="([^"]*)"'
                         r'|id="([^"]*)"\s+type="compas")', texte):
        ident = m.group(1) or m.group(2)
        if ident in idents:
            fin = texte.find(f'<tree node="{ident}"', m.start())
            zones.append((m.start(), fin if fin >= 0 else len(texte)))
    return zones


# La taille du texte, choisie dans l'installateur : le jeu ne laisse pas le
# Lua changer la taille d'un texte (fontsize n'est pas une propriete Lua de
# CViewText), le reglage en jeu de PadUI 0.8.10 ne faisait donc rien. Elle
# est ecrite dans les fichiers d'interface : points ajoutes a chaque fontsize.
POLICES = {-1: "Plus petit", 0: "Normal", 1: "Plus grand", 2: "Très grand"}
POLICE_MIN = 8


def taille_texte(texte, police=0):
    """Chaque fontsize="N" du texte XML devient N + police ; en plus petit,
    jamais sous POLICE_MIN (un texte deja plus petit reste tel quel)."""
    if not police:
        return texte
    if police not in POLICES:
        raise Erreur(f"Taille du texte inconnue : {police}")
    return re.sub(r'(\bfontsize=")(\d+)(")',
                  lambda m: f"{m.group(1)}{_taille(int(m.group(2)), police)}{m.group(3)}", texte)


def _taille(n, police):
    return n + police if police > 0 else max(min(n, POLICE_MIN), n + police)


def aspect_du_jeu(texte, nom="interaction.xml", refonte=True):
    """texte (le .xml d'interface nom) avec le cadre et le fond du jeu pour
    les fenetres de PadUI. Sans la refonte, cible, joueur et poches sont les
    fenetres du jeu lui-meme : on n'y touche pas."""
    if nom in SANS_ASPECT:
        return texte
    compass = COMPASS_PADUI if refonte else COMPASS_PADUI - {"target", "player", "inv_hotbar"}
    cadre_jeu = "padui_jeu_" + os.path.splitext(nom)[0]
    remplaces = []

    def cadre(m):
        balise = m.group(0)
        ident = re.search(r'\bid="([^"]*)"', balise)
        balise = re.sub(r'\s+options="(?:%s)"' % "|".join(CADRES_PADUI), "", balise)
        if ident and ident.group(1) in compass and 'options="compass"' in balise:
            remplaces.append(ident.group(1))
            balise = balise.replace('options="compass"', f'options="{cadre_jeu}"')
        return balise
    texte = re.sub(r'<group\s+type="container"[^>]*>', cadre, texte)

    def carte(m):
        bloc = m.group(0)
        for n, v in CADRE_CARTE.items():
            bloc = re.sub(rf'(name="{n}"\s+value=")[^"]*"', rf'\g<1>{v}"', bloc)
        return bloc
    texte = re.sub(r'<options type="layer" name="padui_map_layer">.*?</options>', carte, texte, flags=re.S)
    if remplaces:
        # Declare juste avant la premiere fenetre qui s'en sert : le reste du
        # fichier (celui du jeu, sans la refonte) ne bouge pas.
        debut = texte.rfind("<group", 0, texte.index(f'options="{cadre_jeu}"'))
        options = (f'<options type="layer" name="{cadre_jeu}">'
                   + "".join(f'\n    <param name="{n}" value="{v}" />' for n, v in CADRE_LAYER0)
                   + "\n  </options>\n  ")
        texte = texte[:debut] + options + texte[debut:]

    gardes = _zones(texte, FONDS_GARDES)

    def fond(m):
        balise = m.group(0)
        ident = re.search(r'\bid="([^"]*)"', balise)
        if (any(a <= m.start() < b for a, b in gardes) or (ident and ident.group(1) in IDS_GARDES)
                or 'texture="blank.tga"' not in balise):
            return balise
        if re.search(r'\bactive="[^"]*"', balise):
            return re.sub(r'\bactive="[^"]*"', 'active="false"', balise)
        return balise[:-2].rstrip() + ' active="false" />'
    texte = re.sub(r'<view type="bitmap"[^>]*\bcolor="12 18 24 \d+"[^>]*/>', fond, texte)

    # Dans ces fenetres, plus rien sous le fond du cadre.
    morceaux, fin = [], 0
    for a, b in _zones(texte, set(remplaces)):
        morceaux.append(texte[fin:a])
        morceaux.append(re.sub(r'render_layer="-\d+"', 'render_layer="0"', texte[a:b]))
        fin = b
    morceaux.append(texte[fin:])
    return "".join(morceaux)


def fabriquer(paquet, modules, curseur=None, profil=None, perso=None, progression=None,
              fenetres=None, refonte=True, police=0):
    """Les fichiers à installer : {nom: contenu (str ou bytes), ou None pour un
    fichier de PadUI à retirer du dossier user}.

    fenetres : les fenêtres de PadUI cochées (composants.COMPOSANTS), toutes
    par défaut. refonte : la refonte PadUI des fenêtres du jeu ; sans elle, on
    repart de l'interface d'origine. Les modules à télécharger (les cartes)
    le sont ici ; progression est passée à telecharger(). police : les
    points ajoutés à la taille de tous les textes des fichiers d'interface
    installés (POLICES)."""
    dossier = paquet["dossier"]
    par_id = {m["id"]: m for m in paquet["modules"]}
    fenetres = verifier_choix(paquet, modules, fenetres, refonte)
    choisis = [m for m in paquet["modules"] if m.get("obligatoire") or m["id"] in modules]
    fichiers = {}
    for nom in sorted(os.listdir(os.path.join(dossier, "origine"))):
        fichiers[nom] = _lire(os.path.join(dossier, "origine", nom))
    for m in choisis:
        for nom, blocs in m["blocs"].items():
            texte = fichiers[nom]
            for bloc in blocs:
                if texte.count(bloc["ancien"]) != 1:
                    raise Erreur(f"Module « {m['nom']} » : {nom} ne correspond pas au PadUI attendu.")
                texte = texte.replace(bloc["ancien"], bloc["nouveau"])
            fichiers[nom] = texte
        for nom in m["fichiers"]:
            with open(os.path.join(dossier, "fichiers", nom), "rb") as f:
                fichiers[nom] = f.read()
        if m.get("telecharger"):
            fichiers.update(telecharger(m, progression, profil))
    _composer(paquet, fichiers, fenetres, refonte, modules)
    for nom, contenu in fichiers.items():
        if nom.endswith(".xml") and isinstance(contenu, str):
            fichiers[nom] = taille_texte(aspect_du_jeu(contenu, nom, refonte), police)
            # Sans la refonte, les fichiers du jeu restent intacts.
            if refonte:
                fichiers[nom] = etirables(fichiers[nom])
        elif refonte and nom.endswith(".xml") and isinstance(contenu, bytes) and "/" not in nom:
            # Les copies de fichiers du jeu (macros.xml, game_config.xml).
            fichiers[nom] = etirables(contenu.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
    infobulles_accents(fichiers)
    verrou_barre(fichiers)
    exclure_equipe(fichiers)
    patrouille_environs(fichiers)
    masque_environs(fichiers)
    environs_evenement(fichiers)
    environs_bouton_joueur(fichiers)
    aide_chat_cachee(fichiers)
    barre_objets_glisser(fichiers)
    ami_message_prive(fichiers)
    equipe_une_ligne(fichiers)
    equipe_ordre(fichiers)
    equipe_colonne(fichiers)
    equipe_etirer(fichiers)
    equipe_opacite(fichiers)
    auras_amont(fichiers)
    vie_basse(fichiers)
    joueur_jauges_lignes(fichiers)
    reglages_et_equipe(fichiers)
    equipe_opacite_menu(fichiers)
    carte_tout_afficher(fichiers)
    carte_drapeaux_padui(fichiers)
    carte_rois(fichiers)
    releve_rois(fichiers)
    allegement(fichiers)
    # La version de l'installateur dans les reglages du jeu : on n'y lisait que
    # "PadUI 0.8.10", la version d'origine, et l'on se croyait pas a jour.
    if isinstance(fichiers.get("padui_core.lua"), str) and paquet.get("version"):
        lune = str(paquet["version"]).removesuffix("-lune")
        fichiers["padui_core.lua"] = fichiers["padui_core.lua"].replace(
            'P.version = "0.8.10"', f'P.version = "0.8.10 · Lune {lune}"', 1)
    if "menu_lune" in modules:
        # Le Menu de la Lune a son bouton dans le bloc Atelier : sans lui, une
        # fois ferme, on ne le retrouvait que par /menulune.
        try:
            taskbar = fenetres_padui.bouton_lune(fichiers["taskbar.xml"].encode("utf-8", "surrogateescape"))
        except fenetres_padui.ErreurXml as e:
            raise Erreur(f"Fichiers d'interface inattendus : {e}")
        fichiers["taskbar.xml"] = taskbar.decode("utf-8", "surrogateescape")
    if "curseur" in modules:
        couleur, taille = curseur or paquet["curseur"]["defaut"]
        with open(os.path.join(dossier, "curseurs", f"{couleur}_{taille}.tga"), "rb") as f:
            fichiers["padui_player_pos.tga"] = f.read()
    fichiers.update(fichiers_mods(dossier, profil, modules))
    if "carte" in modules:
        if not (profil and perso):
            raise Erreur("Le module carte a besoin d'un personnage : ce sont ses drapeaux qui sont triés.")
        drapeaux = os.path.join(profil, "save", f"landmarks_{perso}.xml")
        # Les drapeaux PadUI (de Xiom et deposes via le site) : toujours, la
        # case "Drapeaux PadUI" de la carte les montre ou les cache en jeu
        # (01/11 soir ; avant, une case de l'installateur).
        partages = _charge(dossier, "drapeaux.json")["drapeaux"]
        fichiers["padui_sources_data.lua"] = donnees_carte(dossier, drapeaux, perso, partages=partages,
                                                           spots=spots_zyroom(dossier))[0]
    assert set(modules) <= set(par_id)
    # Ce qui est decoche s'en va ; la fiche garde ce qui est installe.
    if profil:
        for nom, contenu in retraits(paquet, profil, modules).items():
            fichiers.setdefault(nom, contenu)
        fichiers[FICHE] = fiche([m for m in modules if not par_id[m].get("obligatoire")], fenetres, refonte,
                                code_paquet(paquet))
    return fichiers


# ---------------------------------------------------------------- carte

# Noms français des matières dans les titres des drapeaux -> nom du relevé.
ALIAS = {"colle": "Glue", "corne": "Horny", "cornee": "Horny", "grosse": "Big",
         "ardente": "Redhot", "mignone": "Cuty", "mignonne": "Cuty",
         "patee": "Patee", "scratch": "Scrath", "splint": "Splinter", "shal": "Sha"}
PRIMES = ("terre", "sources")
LOIN = 600  # m : au-delà, le drapeau n'est pas sur un gisement de sa matière


def _sans_accent(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower())
                   if unicodedata.category(c) != "Mn")


def _lua(texte):
    return "'" + texte.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _charge(dossier, nom):
    with open(os.path.join(dossier, "donnees", nom), encoding="utf-8") as f:
        return json.load(f)


def lire_drapeaux(chemin):
    """Les drapeaux d'un fichier landmarks_<perso>.xml : [(continent, x, y, titre)]."""
    try:
        racine = ET.parse(chemin).getroot()
    except (OSError, ET.ParseError) as e:
        raise Erreur(f"Drapeaux illisibles : {chemin} ({e})")
    liste = []
    for groupe in racine:
        continent = groupe.get("continent") or ""
        for d in groupe:
            try:
                x, y = float(d.get("x")), float(d.get("y"))
            except (TypeError, ValueError):
                continue
            liste.append((continent, x, y, (d.get("title") or "").strip()))
    return liste


def _trier(dossier, drapeaux, releve):
    """Reconnaît les drapeaux de forage (matière près d'un gisement des Primes)
    et ceux des rois et nommés. Rend (moments, forage, tous) ; tous garde
    chaque drapeau avec son mob éventuel."""
    gisements, catalogue = _charge(dossier, "gisements.json"), _charge(dossier, "catalogue.json")
    moments = {}
    for cle, valeur in releve["cases"].items():
        if valeur == "x":
            zone, saison, matiere, qualite, temps = cle.split("|")
            moments.setdefault((zone, matiere), {}).setdefault(qualite, set()).add(saison + "|" + temps)
    matieres = {_sans_accent(m): m for (_z, m) in moments}
    matieres.update(ALIAS)
    cat = {_sans_accent(n): (n, roi) for n, roi in catalogue.items()}
    forage, tous = [], []
    for continent, x, y, titre in drapeaux:
        mots = re.findall(r"[\w'-]+", _sans_accent(titre))
        mob = next((cat[w] for w in mots if w in cat), None)
        tous.append((continent, x, y, titre, mob))
        if continent not in PRIMES:
            continue
        matiere = next((matieres[w] for w in re.findall(r"\w+", _sans_accent(titre)) if w in matieres), None)
        infos = gisements.get(matiere or "")
        if not infos or not infos["positions"]:
            continue
        p = min(infos["positions"], key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
        if (p[0] - x) ** 2 + (p[1] - y) ** 2 <= LOIN ** 2:
            forage.append((matiere, p[2], infos["famille"], x, y, titre))
    return moments, forage, tous


def drapeaux_a_partager(dossier, chemin, releve=None):
    """Les drapeaux de Xiom à publier pour les Luneux : seulement ceux de
    forage et de rois/nommés, jamais les autres (maison, rendez-vous...)."""
    _m, forage, tous = _trier(dossier, lire_drapeaux(chemin), releve or _charge(dossier, "releve.json"))
    gardes = {(x, y) for _m, _z, _f, x, y, _t in forage}
    return [{"c": c, "x": x, "y": y, "title": t} for c, x, y, t, mob in tous
            if mob or (x, y) in gardes]


# Un drapeau partagé à moins de cette distance d'un drapeau du joueur est un
# doublon : seul celui du joueur reste.
DOUBLON = 30  # m
# Les spots suprêmes de ZyRoom sont à quelques dizaines de mètres des
# drapeaux posés sur place (160 m au plus chez Xiom) : en deçà, c'est le même.
DOUBLON_SPOT = 200  # m
# Zone des Primes -> continent du fichier des drapeaux.
CONTINENT_DE_ZONE = {"Sources Interdites": "sources", "Terre de la Continuité": "terre",
                     "Cité Engloutie": "terre", "Profondeurs Interdites": "terre"}


def spots_zyroom(dossier):
    """Tous les spots suprêmes des minicartes de ZyRoom, en drapeaux :
    [{c, x, y, title}], titre « <matière> sup (ZyRoom) »."""
    return [{"c": CONTINENT_DE_ZONE[p[2]], "x": float(p[0]), "y": float(p[1]),
             "title": f"{matiere} sup (ZyRoom)"}
            for matiere, infos in sorted(_charge(dossier, "gisements.json").items())
            for p in infos["positions"] if p[2] in CONTINENT_DE_ZONE]


def donnees_carte(dossier, drapeaux, perso, releve=None, partages=None, spots=None):
    """padui_sources_data.lua : les drapeaux du joueur triés pour la carte.

    Même calcul que outils/padui-sources.py du dépôt xiom-dev. Rend (texte,
    nombre de drapeaux de forage, nombre de drapeaux de nommés et rois).
    Sans releve, c'est celui figé dans le paquet qui sert. partages : les
    drapeaux de Xiom ([{c, x, y, title}]), ajoutés à ceux du joueur sauf
    doublons ; ils portent s=true dans le fichier. spots : ceux de ZyRoom
    (spots_zyroom), ajoutés là où aucun drapeau n'est déjà à DOUBLON_SPOT.
    """
    releve = releve or _charge(dossier, "releve.json")
    siens = lire_drapeaux(drapeaux)
    autres = [(d["c"], float(d["x"]), float(d["y"]), str(d["title"])) for d in partages or []]
    autres = [d for d in autres if not any(c == d[0] and (x - d[1]) ** 2 + (y - d[2]) ** 2 <= DOUBLON ** 2
                                           for c, x, y, _t in siens)]
    deja = siens + autres
    zyroom = [(d["c"], float(d["x"]), float(d["y"]), str(d["title"])) for d in spots or []]
    # Doublon : un drapeau de la meme matiere, tout pres.
    matieres = {_sans_accent(m) for m in _charge(dossier, "gisements.json")} | set(ALIAS)
    alias = {k: _sans_accent(v) for k, v in ALIAS.items()}

    def matiere(titre):
        return next((alias.get(w, w) for w in re.findall(r"\w+", _sans_accent(titre)) if w in matieres), None)
    zyroom = [d for d in zyroom if not any(
        c == d[0] and (x - d[1]) ** 2 + (y - d[2]) ** 2 <= DOUBLON_SPOT ** 2 and matiere(t) == matiere(d[3])
        for c, x, y, t in deja)]
    # Les drapeaux PadUI (de Xiom et du site, pas les spots ZyRoom) portent
    # aussi p=true : la case "Drapeaux PadUI" de la carte les cache en jeu.
    padui = {(c, x, y) for c, x, y, _t in autres}
    padui_forage = {(round(x, 2), round(y, 2), t) for _c, x, y, t in autres}
    autres += zyroom
    moments, forage, tous = _trier(dossier, siens + autres, releve)
    partage = {(c, x, y) for c, x, y, _t in autres}

    def table(ensemble):
        return ",".join("[%s]=true" % _lua(m) for m in sorted(ensemble))

    lignes_m = [" [%s]={supp={%s},xl={%s}}," % (_lua(z + "|" + m), table(q.get("Supp", ())), table(q.get("XL", ())))
                for (z, m), q in sorted(moments.items())]
    lignes_f = [" {mp=%s,zone=%s,famille=%s,x=%.2f,y=%.2f,title=%s%s}," % (
        _lua(m), _lua(z), _lua(fam), x, y, _lua(t), ",p=true" if (round(x, 2), round(y, 2), t) in padui_forage else "")
        for m, z, fam, x, y, t in forage]
    lignes_l = [" {c=%s,x=%.2f,y=%.2f,title=%s%s%s%s}," % (
        _lua(c), x, y, _lua(t), (",mob=%s,king=%s" % (_lua(mob[0]), "true" if mob[1] else "false")) if mob else "",
        ",s=true" if (c, x, y) in partage else "", ",p=true" if (c, x, y) in padui else "")
        for c, x, y, t, mob in tous]
    texte = ("-- Fichier produit par l'installateur PadUI : ne pas modifier a la main.\n"
             "-- Drapeaux de %s (+%d partages par Xiom et spots ZyRoom), releve de xiom.be/forage du %s, gisements de ZyRoom.\n"
             "PadUISourcesData = {\n releve=%s,\n moments={\n%s\n },\n flags={\n%s\n },\n landmarks={\n%s\n }\n}\n"
             % (perso, len(autres), releve.get("_releve_le", "?"), _lua(releve.get("_releve_le", "?")),
                "\n".join(lignes_m), "\n".join(lignes_f), "\n".join(lignes_l)))
    return texte, len(forage), sum(1 for t in tous if t[4])


# Le mod Forage de la Lune (paquet/mods/lune_forage) : ses fichiers vont dans
# user/mods/lune_forage/, et son releve dans lune_forage_data.lua.
MOD_FORAGE = "lune_forage"
# Les modules de l'installateur qui sont des mods du Mod Loader : leur id de mod.
# L'Artisanat de la Lune (paquet/mods/lune_craft) remplace le mod craft d'Atys
# Workshop : memes donnees (craft_data*.lua, de l'archive du Mod Loader),
# rangees dans son propre dossier ; le dossier mods/craft est retire.
MOD_CRAFT = "lune_craft"
MODS_LUNE = {"forage": MOD_FORAGE, "deplacer": "lune_deplacer", "menu_lune": "lune_menu",
             "craft": MOD_CRAFT, "usure": "lune_usure"}
# Nos mods qui suivent la case d'un mod d'Atys Workshop (une seule case pour
# les deux) : Partage de balise avec Balises.
MODS_LUNE_JOINTS = {"beacon": "lune_balise"}
ZONES_FORAGE = ("Sources Interdites", "Terre de la Continuité", "Cité Engloutie", "Profondeurs Interdites")
SAISONS_FORAGE = {"Printemps": 1, "Été": 2, "Automne": 3, "Hiver": 4}
METEOS_FORAGE = {"Best": 1, "Good": 2, "Bad": 3, "Worst": 4}
QUALITES_FORAGE = {"Supp": "supp", "XL": "xl"}


def donnees_forage(releve):
    """lune_forage_data.lua : les cases du relevé de xiom.be/forage, une ligne
    par case {z, s, m, t, w, v} (zone, saison, matière, qualité, météo, valeur)."""
    lignes = []
    for cle, valeur in sorted(releve["cases"].items()):
        v = valeur.get("v", "") if isinstance(valeur, dict) else str(valeur)
        morceaux = cle.split("|")
        if len(morceaux) != 5 or v not in ("x", "?", "-"):
            continue
        zone, saison, matiere, qualite, meteo = morceaux
        if zone not in ZONES_FORAGE or saison not in SAISONS_FORAGE or qualite not in QUALITES_FORAGE \
                or meteo not in METEOS_FORAGE:
            continue
        lignes.append(" {z=%d,s=%d,m=%s,t=%s,w=%d,v=%s}," % (
            ZONES_FORAGE.index(zone) + 1, SAISONS_FORAGE[saison], _lua(matiere.replace("Scratch", "Scrath")),
            _lua(QUALITES_FORAGE[qualite]), METEOS_FORAGE[meteo], _lua(v)))
    # "2026-10-21" -> "21/10/2026", comme on l'ecrit.
    date = str(releve.get("_releve_le", "?"))
    if re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        date = "/".join(reversed(date.split("-")))
    return ("-- Fichier produit par l'installateur PadUI : ne pas modifier a la main.\n"
            "-- Releve de xiom.be/forage du %s.\n"
            "LuneForageData = {\n releve_le=%s,\n zones={%s},\n sorties={\n%s\n }\n}\n"
            % (date, _lua(date), ",".join(_lua(z) for z in ZONES_FORAGE), "\n".join(lignes)))


def liste_modloader(user, nouveaux=(MOD_FORAGE,), retires=()):
    """mods/modloader_list.lua avec nos mods en plus de ceux que le joueur y a
    deja mis (le Mod Loader ne charge un mod qu'il ne connait pas que s'il est
    dans cette liste), sans ceux qu'il a decoches."""
    ids = []
    chemin = os.path.join(user, "mods", "modloader_list.lua")
    if os.path.isfile(chemin):
        with open(chemin, encoding="utf-8", errors="replace") as f:
            texte = f.read()
        bloc = re.search(r"ModLoader\.installed\s*=\s*\{(.*?)\}", texte, re.S)
        ids = re.findall(r"[\"']([a-z][a-z0-9_]*)[\"']", bloc.group(1)) if bloc else []
    for nouveau in nouveaux:
        if nouveau not in ids:
            ids.append(nouveau)
    ids = [i for i in ids if i not in retires]
    return ("-- Liste des mods pour le Mod Loader, tenue par l'installateur PadUI.\n"
            "ModLoader.installed = { %s }\n" % ", ".join('"%s"' % i for i in ids))


def _zip_atys(nom, quoi):
    """Une archive d'origine d'Atys Workshop, ouverte (ZipFile) : xiom.be
    d'abord, puis Atys Workshop."""
    erreurs = []
    for base, renommages in SOURCES_MODS:
        try:
            with urllib.request.urlopen(base + renommages.get(nom, nom), timeout=60,
                                        context=_contexte_tls()) as r:
                contenu = r.read(20 * 1024 * 1024)
            return zipfile.ZipFile(io.BytesIO(contenu))
        except (urllib.error.URLError, OSError, zipfile.BadZipFile) as e:
            erreurs.append(e)
    # Absente partout (404) : l'archive d'une ancienne version du mod, retiree
    # de xiom.be, qu'Atys Workshop ne sert plus. Un installateur perime la
    # demande encore (1.0.12 et tracker 0.15, 26/10) : on le dit au joueur.
    if all(isinstance(e, urllib.error.HTTPError) and e.code == 404 for e in erreurs) \
            and _code_en_ligne() > code_paquet({"dossier": PAQUET}):
        raise Erreur(f"{quoi} n'est plus disponible pour cette version de l'installateur, "
                     "qui est périmée.\n\nClique sur « Actualiser » en haut à droite pour "
                     "prendre la nouvelle version, puis recommence l'installation.")
    raise Erreur(f"{quoi} n'a pas pu être téléchargé (xiom.be, puis Atys Workshop) : "
                 f"{' ; '.join(str(e) for e in erreurs)}")


def _code_en_ligne():
    """Le versionCode de la derniere version publiee sur xiom.be, 0 sans reponse."""
    try:
        with urllib.request.urlopen("https://xiom.be/padui/maj.php", timeout=15,
                                    context=_contexte_tls()) as r:
            return int(json.loads(r.read(64_000).decode("utf-8")).get("versionCode", 0))
    except Exception:                                   # noqa: BLE001
        return 0


def telecharger_modloader():
    """Le Mod Loader d'Atys Workshop : {nom: bytes} pour FICHIERS_MODLOADER."""
    with _zip_atys(ARCHIVE_MODLOADER, "Le Mod Loader") as z:
        try:
            fichiers = {nom: z.read(nom) for nom in FICHIERS_MODLOADER}
        except KeyError as e:
            raise Erreur(f"Le Mod Loader téléchargé est incomplet : {e}")
    if b"ModLoader" not in fichiers["modloader.lua"]:
        raise Erreur("Le Mod Loader téléchargé est illisible.")
    if fichiers["modloader.lua"].count(LIGNE_BARRE) != 1:
        raise Erreur("Le Mod Loader téléchargé n'est pas la version attendue ("
                     + ".".join(map(str, VERSION_MODLOADER)) + ").")
    fichiers["modloader.lua"] = fichiers["modloader.lua"].replace(LIGNE_BARRE, MARQUE_BARRE)
    return fichiers


def telecharger_mod_atys(module, dossier):
    """Les fichiers d'un mod d'Atys Workshop (MODS_ATYS) : {nom: bytes}, seulement
    les .lua de son dossier mods/<id>/, et ses icônes (.png et leur .txt,
    comme celles de Harvest Tracker)."""
    ident, archive = MODS_ATYS[module]
    with _zip_atys(archive, f"Le mod {ident}") as z:
        fichiers = {n: z.read(n) for n in z.namelist()
                    if re.fullmatch(rf"mods/{ident}/{ident}[a-z0-9_]*\.(lua|png|txt)", n)}
    if f"mods/{ident}/{ident}_mod.lua" not in fichiers:
        raise Erreur(f"Le mod {ident} téléchargé est incomplet.")
    # Ses donnees, prises dans le paquet.
    if module in DONNEES_ATYS:
        source = os.path.join(dossier, "fichiers", "atys", "donnees", DONNEES_ATYS[module])
        for n in sorted(os.listdir(source)):
            with open(os.path.join(source, n), "rb") as f:
                fichiers.setdefault(f"mods/{ident}/{n}", f.read())
    return fichiers


def donnees_craft(profil, dossier):
    """Les données de l'Artisanat de la Lune : {nom: bytes}, ses craft_data*.lua
    dans mods/lune_craft/ et la bibliothèque sheetdb (les noms). Rien pour ce qui
    est déjà là ; les données du mod craft d'Atys Workshop, s'il est encore
    installé, sont reprises telles quelles ; le reste vient de l'archive du Mod
    Loader (sheetdb) et du paquet (craft_data)."""
    user = dossier_user(profil)
    fichiers = {}
    donnees = not os.path.isfile(os.path.join(user, "mods", MOD_CRAFT, "craft_data.lua"))
    if donnees:
        ancien = os.path.join(user, "mods", "craft")
        noms = sorted(n for n in os.listdir(ancien) if re.fullmatch(r"craft_data[a-z_]*\.lua", n)) \
            if os.path.isdir(ancien) else []
        if "craft_data.lua" in noms:
            for n in noms:
                with open(os.path.join(ancien, n), "rb") as f:
                    fichiers[f"mods/{MOD_CRAFT}/{n}"] = f.read()
            donnees = False
    if donnees:
        source = os.path.join(dossier, "fichiers", "atys", "donnees", "craft")
        for n in sorted(os.listdir(source)) if os.path.isdir(source) else []:
            if re.fullmatch(r"craft_data[a-z_]*\.lua", n):
                with open(os.path.join(source, n), "rb") as f:
                    fichiers[f"mods/{MOD_CRAFT}/{n}"] = f.read()
        if f"mods/{MOD_CRAFT}/craft_data.lua" not in fichiers:
            raise Erreur("Les données de l'Artisanat manquent dans le paquet de l'installateur.")
    sheetdb = not os.path.isfile(os.path.join(user, "mods", "sheetdb", "sheetdb_mod.lua"))
    if sheetdb:
        with _zip_atys(ARCHIVE_MODLOADER, "Le Mod Loader") as z:
            for n in z.namelist():
                d = n.split("/")
                if len(d) == 3 and d[0] == "mods" and d[1] == "sheetdb" and re.fullmatch(r"[a-z0-9_]+\.lua", d[2]):
                    fichiers[n] = z.read(n)
    return fichiers


# Map Pins dessine ses epingles a la taille de leur image (40 x 40), si grosses
# qu'elles cachent la carte. Le bouton d'une epingle charge aussi une image
# posee a cote (createTexture) : on lui donne des copies en 24 x 24
# (atys/mappins/lune_pin_<image>), sur la carte seulement ; sa fenetre garde
# ses icones.
TRACE_EPINGLE = 'addLandMark(p[1], p[2], p[3], p[4], "", "", "lua", RIGHT_CLICK, "", "")'


DEBUT_REBUILD = "function MapPins:rebuild()\n"
LIGNE_CATEGORY = "\t\tlocal category = PLACE_KIND_CATEGORY[p[3]]\n"
FILTRE_MOBS_CHOIX = ("\t\t-- Ajout de l'installateur PadUI : pas d'epingle pour les mobs au butin Choix (destructeurs, demolisseurs, ravageurs, egorgeurs).\n"
                    "\t\tif (p[3] == 7 or p[3] == 8) and p[7] == 3 then category = nil end\n")
ICONE_MAPPINS = 'icon = "tb_map.tga"'
SYNCHRO_CASE_CARTE = ("\t-- Ajout de l'installateur PadUI : la case Reperes de la carte.\n"
                      "\tlocal lunePins = getUI(\"ui:interface:map:content:map_content:lune_pins\")\n"
                      "\tif lunePins and self.allOn then lunePins.pushed = self:allOn() end\n")
# Map Pins 0.13.0 a retire enabled() (interrupteur general) : la case est
# enfoncee quand tous les filtres sont allumes, comme son bouton Tout
# deselectionner (06/11). Avec self:enabled(), le redessin echouait.


# Resistances : le clic droit sur sa fenetre ouvre le menu du jeu (opacite),
# comme sur les fenetres de PadUI. Pose a l'installation dans resists.lua
# (archive 0.2.0 figee sur xiom.be, 28/10) ; une autre version reste telle quelle.
TETE_RESISTS = '<group id="header_opened" x="0" y="0" sizeref="w" w="0" h="%d" posref="TL TL">'
CLIC_RESISTS = TETE_RESISTS[:-1] + ' group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color">'
# Son cadre, invisible tant que l'opacite n'est pas changee, etait coupe en
# bas une fois rendu visible par le clic droit : son en-tete garde la hauteur
# de dix lignes (WIN_H_MAX) quand la fenetre n'en montre qu'une ou deux. Il
# prend maintenant la hauteur de la fenetre, moins le bas du cadre (SLACK_H).
CADRE_RESISTS = "\t\t\tfunction() win.w = w end, function() win.h = h end,\n"
CADRE_RESISTS_NEUF = ("\t\t\tfunction() win.w = w end, function() win.h = h end,\n"
                      "\t\t\t-- PadUI de la Lune : l'en-tete suit la fenetre (cadre coupe en bas sinon).\n"
                      "\t\t\tfunction() win:find(\"header_opened\").h = h - SLACK_H end,\n")


# Et son cadre : le jeu le dessinait coupe en bas des qu'on montait
# l'opacite (fenetre faite pour rester invisible). Plus de cadre du tout
# (no_bordure, comme Bandeau radar), et a la place un fond PadUI sous les
# icones, qui suit l'opacite de la fenetre (inherit_gc_alpha) : invisible
# par defaut, comme le mod le veut, visible quand on monte l'opacite.
CONTENEUR_RESISTS = '<group type="container" id="%s" x="0" y="-70" w="%d" h="%d" posref="TM TM"'
# 25/10 : Ludo veut le cadre natif. Celui des fenetres de PadUI
# (padui_jeu_interaction, declare par aspect_du_jeu dans interaction.xml :
# fond du jeu et bord fin de 4 px, sans bandeau) ne se coupe pas en bas ; il
# remplace no_bordure, et le fond PadUI ajoute (FOND_RESISTS) n'a plus lieu
# d'etre.
SANS_CADRE_RESISTS = CONTENEUR_RESISTS + ' options="padui_jeu_interaction"'
# Le fond est celui des fenetres du jeu (skin_blank en motif, teinte par la
# couleur de l'interface), et plus le noir de PadUI (demande de Ludo, 25/10).
FOND_RESISTS = ('\n\t\t<view type="bitmap" id="lune_fond" posref="TL TL" x="0" y="0" sizeref="wh" w="0" h="0" '
                'texture="skin_blank.tga" scale="true" tile="true" global_color="true" inherit_gc_alpha="true" '
                'color="255 255 255 255" render_layer="-1" />')


# Et ses infobulles : le jeu lit un texte Lua pose dans .tooltip comme du
# Latin-1 : les accents sortent en double caractere a l ecran. Elles passent par un ucstring, rempli
# depuis l'UTF-8 (fromUtf8) ; le texte brut reste en secours.
DEBUT_TOOLTIP_RESISTS = "function R.tooltip(damage, pct)\n"
UC_RESISTS = ("-- PadUI de la Lune : texte UTF-8 vers ucstring, pour les infobulles (accents).\n"
              "function R.uc(text)\n"
              "\tlocal ok, u = pcall(function() local v = ucstring(); v:fromUtf8(text); return v end)\n"
              "\tif ok and u then return u end\n"
              "\treturn text\n"
              "end\n\n")
BULLES_RESISTS = {
    "tip.tooltip = R.tooltip(item.type, item.pct)": "tip.tooltip = R.uc(R.tooltip(item.type, item.pct))",
    'win:find("wintip").tooltip = mod:t("window.tip")': 'win:find("wintip").tooltip = R.uc(mod:t("window.tip"))',
    # 0.2.0 : la ligne des attaques (types de degats et effets).
    "tip.tooltip = R.attackTooltip(item)": "tip.tooltip = R.uc(R.attackTooltip(item))",
}
# Et les boss (15/11, Ludo : "affiche les resistances des varinx pour aen
# quand on clic sur les gardiens d'aen, sur aen elle-meme n'affiche rien") :
# le mod reconnait une creature par les 3 premieres lettres de sa fiche
# (R.sheetPrefix) ; une fiche de boss commence par "boss_", que ses
# donnees n'ont pas : fenetre cachee. Les boss dont la famille est connue
# prennent ses resistances (BOSS_RESISTS : fiche -> prefixe de la famille,
# noms lus dans sheet_id.bin). Aen (boss_mainland_fyros_aen, une homine) n'y
# est pas : rien, comme avant.
BOSS_RESISTS = {"boss_mainland_fyros_varinx": ("cch", "Gardien d'Aen : Varinx")}
DEBUT_PREFIXE_RESISTS = "function R.sheetPrefix(sheet)\n"
FIN_PREFIXE_RESISTS = "\treturn string.lower(string.sub(stem, 1, 3))\nend\n"
TABLE_BOSS_RESISTS = ("-- PadUI de la Lune : les boss dont la fiche ne commence pas par leur famille.\n"
                      "R.BOSS = {\n"
                      + "".join(f'\t{fiche} = "{prefixe}",   -- {note}\n'
                                for fiche, (prefixe, note) in sorted(BOSS_RESISTS.items()))
                      + "}\n\n")
FIN_PREFIXE_RESISTS_NEUF = ("\t-- PadUI de la Lune : un boss connu prend les resistances de sa famille.\n"
                            "\tlocal boss = R.BOSS[string.lower(stem)]\n"
                            "\tif boss then return boss end\n" + FIN_PREFIXE_RESISTS)


# Son nom : la 0.2.0 s'appelle Mob Info, en francais Infos monstre ; la
# guilde garde Resistances (demande de Ludo, 28/10). Ses textes francais et
# le nom de son manifeste (dans le tchat : [Mob Info] ...).
NOM_RESISTS = {
    "mods/resists/resists_mod.lua": [('name        = "Mob Info",', 'name        = "Resists",')],
    "mods/resists/resists_strings.lua": [
        ('["window.tip"] = "Infos monstre. ', '["window.tip"] = "Résistances. '),
        ('["window.on"] = "Infos monstre : activées', '["window.on"] = "Résistances : activées'),
        ('["window.off"] = "Infos monstre : désactivées', '["window.off"] = "Résistances : désactivées'),
        ('désactiver la fenêtre Infos monstre (elle', 'désactiver la fenêtre Résistances (elle'),
        ('désactiver la fenêtre Infos monstre ; debug', 'désactiver la fenêtre Résistances ; debug')],
}


# Les infobulles posees en Lua (.tooltip = texte) : le jeu lit le texte comme
# du Latin-1, et les accents sortent en double caractere (pour
# l'humidite). Elles passent par PadUIuc, ajoutee a padui_core.lua : le texte
# UTF-8 converti par getUCtf8, la fonction du jeu (rien si elle manque).
UC_PADUI = ("\n-- PadUI de la Lune : texte UTF-8 vers ucstring, pour les infobulles (accents).\n"
            "function PadUIuc(text)\n"
            " if text==nil then return '' end\n"
            " text=tostring(text)\n"
            " if getUCtf8 then local ok,u=pcall(getUCtf8,text);if ok and u then return u end end\n"
            " return text\n"
            "end\n")
BULLES_PADUI = [
    ("padui_auras.lua", "icon.tooltip=text[entry.kind]", "icon.tooltip=PadUIuc(text[entry.kind])"),
    ("padui_auras.lua", "toggle.tooltip=excluded and text.excluded or text.included",
     "toggle.tooltip=PadUIuc(excluded and text.excluded or text.included)"),
    ("padui_auras.lua", "reset.tooltip=text.default_tip", "reset.tooltip=PadUIuc(text.default_tip)"),
    ("padui_items.lua", "control.tooltip=hint", "control.tooltip=PadUIuc(hint)"),
    ("inventory_compact.lua",
     'button.tooltip = spec[2] .. ": " .. current .. " / " .. PadUI:tr("base") .. " " .. base\n'
     '                .. " / " .. PadUI:tr("modifier") .. " " .. modifier .. " / " .. PadUI:tr(active and "active" or "activate") end',
     'button.tooltip = PadUIuc(spec[2] .. ": " .. current .. " / " .. PadUI:tr("base") .. " " .. base\n'
     '                .. " / " .. PadUI:tr("modifier") .. " " .. modifier .. " / " .. PadUI:tr(active and "active" or "activate")) end'),
    ("inventory_compact.lua", 'tooltip.tooltip=PadUI:tr("humidity_tip")', 'tooltip.tooltip=PadUIuc(PadUI:tr("humidity_tip"))'),
    ("padui_timers.lua",
     "start.tooltip=T:name(index)..': '..text[state.status=='running' and 'pause' or (state.status=='paused' and 'resume' or 'start')]",
     "start.tooltip=PadUIuc(T:name(index)..': '..text[state.status=='running' and 'pause' or (state.status=='paused' and 'resume' or 'start')])"),
    ("padui_timers.lua", "resetButton.tooltip=T:name(index)..': '..text.reset",
     "resetButton.tooltip=PadUIuc(T:name(index)..': '..text.reset)"),
    ("padui_timers.lua", "check.tooltip=text.mini_tip", "check.tooltip=PadUIuc(text.mini_tip)"),
    ("padui_timers.lua", "button.tooltip=text.compact", "button.tooltip=PadUIuc(text.compact)"),
    ("padui_timers.lua", "edit.tooltip=text.name_tip", "edit.tooltip=PadUIuc(text.name_tip)"),
    ("padui_skill.lua",
     'button.tooltip=S:name(id).." / "..PadUI:tr("skill_level").." "..base.."\\n"\n'
     '   ..(maxed and PadUI:tr("skill_max") or (math.floor(100*progress/255+0.5).."% / "..PadUI:tr("skill_progress")))\n'
     '   .."\\n"..PadUI:tr("skill_tip")',
     'button.tooltip=PadUIuc(S:name(id).." / "..PadUI:tr("skill_level").." "..base.."\\n"\n'
     '   ..(maxed and PadUI:tr("skill_max") or (math.floor(100*progress/255+0.5).."% / "..PadUI:tr("skill_progress")))\n'
     '   .."\\n"..PadUI:tr("skill_tip"))'),
    ("padui_skill.lua", 'button.tooltip=PadUI:tr("skill_tip")', 'button.tooltip=PadUIuc(PadUI:tr("skill_tip"))'),
    ("padui_skill.lua", ':button").tooltip=entry.name', ':button").tooltip=PadUIuc(entry.name)'),
    ("padui_skill.lua", ':previous").tooltip=PadUI:tr("skill_previous")', ':previous").tooltip=PadUIuc(PadUI:tr("skill_previous"))'),
    ("padui_skill.lua", ':next").tooltip=PadUI:tr("skill_next")', ':next").tooltip=PadUIuc(PadUI:tr("skill_next"))'),
    ("padui_skill.lua", ':back").tooltip=PadUI:tr("skill_back")', ':back").tooltip=PadUIuc(PadUI:tr("skill_back"))'),
    ("padui_skill.lua", ':close").tooltip=PadUI:tr("close")', ':close").tooltip=PadUIuc(PadUI:tr("close"))'),
    ("padui_settings.lua", "slider.tooltip=t.transparency..' (0–100%)'", "slider.tooltip=PadUIuc(t.transparency..' (0–100%)')"),
    # Ces deux-la comparent avant de poser : la comparaison se fait sur le
    # texte garde a part, le jeu rendant un ucstring.
    ("padui_mobs.lua", "if tip.tooltip~=value then tip.tooltip=value end",
     "if M.luneTip~=value then M.luneTip=value;tip.tooltip=PadUIuc(value) end"),
    ("target_distance.lua", "if tip and tip.tooltip~=tooltip then tip.tooltip=tooltip end",
     "if tip and D.luneTip~=tooltip then D.luneTip=tooltip;tip.tooltip=PadUIuc(tooltip) end"),
    ("target_distance.lua", "tip.tooltip='PadUI: '..tostring(err)", "tip.tooltip=PadUIuc('PadUI: '..tostring(err))"),
]


def infobulles_accents(fichiers):
    """Les infobulles de PadUI posées en Lua, accents compris (BULLES_PADUI) ;
    une ligne absente (module non choisi, autre version) reste telle quelle."""
    if not isinstance(fichiers.get("padui_core.lua"), str):
        return
    fichiers["padui_core.lua"] = fichiers["padui_core.lua"].rstrip("\n") + "\n" + UC_PADUI
    for nom, ancien, neuf in BULLES_PADUI:
        texte = fichiers.get(nom)
        if isinstance(texte, str) and texte.count(ancien) == 1:
            fichiers[nom] = texte.replace(ancien, neuf)


# Barre d'objets rapides (28/10, Yzatis) : verrouillee par le menu du jeu
# (clic droit, lock_unlock), elle ne se deverrouillait plus - elle n'a ni
# en-tete ni bouton de verrou, et le jeu retient le verrou d'une connexion a
# l'autre. Son menu a elle (clic droit sur une case) le bascule. Et elle
# changeait de place a la connexion : le jeu la remet avant qu'elle ait sa
# taille et l'ecran la sienne, puis la repousse dans l'ecran. PadUI retient sa
# place (UI:SAVE:PADUI:ITEMS_PLACE) et la remet 5 s apres la connexion.
VERROU_BARRE_FONCTIONS = '''-- Ajout : le verrou de la barre, dans son menu (elle n'a pas de bouton de
-- verrou ; verrouillee par le menu du jeu, rien ne la deverrouillait).
function Q:toggleLock()
 local window=getUI(ROOT)
 if window and type(window.locked)=="boolean" then window.locked=not window.locked end
end
-- Ajout : la place de la barre, retenue par PadUI. Le jeu la remettait avant
-- qu'elle ait sa taille, puis la repoussait dans l'ecran : elle changeait de
-- place d'une connexion a l'autre. 5 s apres la connexion, elle reprend la
-- place retenue ; ensuite, chaque deplacement est retenu.
local PLACE="UI:SAVE:PADUI:ITEMS_PLACE"
function Q:keepPlace()
 local window=getUI(ROOT)
 if not window or type(window.x)~="number" or type(window.y)~="number" then return end
 local now=nltime.getLocalTime()
 if not Q.placeStart or now<Q.placeStart then Q.placeStart=now end
 if not Q.placed then
  if now-Q.placeStart<5000 then return end
  Q.placed=true
  if db(PLACE)==1 then
   window.x=db(PLACE.."_X");window.y=db(PLACE.."_Y")
   window:invalidateCoords()
   return
  end
 end
 if db(PLACE)~=1 or db(PLACE.."_X")~=window.x or db(PLACE.."_Y")~=window.y then
  setDbProp(PLACE.."_X",window.x);setDbProp(PLACE.."_Y",window.y);setDbProp(PLACE,1)
 end
end
function Q:update()
'''
VERROU_BARRE = [
    ("padui_items.lua", "function Q:update()\n", VERROU_BARRE_FONCTIONS),
    ("padui_items.lua", " Q:layout()\n PadUI:localize()\n", " Q:layout()\n Q:keepPlace()\n PadUI:localize()\n"),
    ("padui_items.lua", ' PadUI:buildMenu("ui:interface:padui_item_menu",entries)\n',
     ' local window=getUI(ROOT)\n'
     ' if window and type(window.locked)=="boolean" then\n'
     '  entries[#entries+1]={window.locked and "bar_unlock" or "bar_lock","PadUIQuickbar:toggleLock()"}\n'
     ' end\n'
     ' PadUI:buildMenu("ui:interface:padui_item_menu",entries)\n'),
    ("padui_core.lua", 'close="Schließen",', 'close="Schließen", bar_lock="Leiste sperren", bar_unlock="Leiste entsperren",'),
    ("padui_core.lua", 'close="Close",', 'close="Close", bar_lock="Lock the bar", bar_unlock="Unlock the bar",'),
    ("padui_core.lua", 'close="Fermer",', 'close="Fermer", bar_lock="Verrouiller la barre", bar_unlock="Déverrouiller la barre",'),
    ("interaction.xml", '  <group type="container" id="padui_items" ',
     '  <variable entry="UI:SAVE:PADUI:ITEMS_PLACE" type="sint32" value="0" />\n'
     '  <variable entry="UI:SAVE:PADUI:ITEMS_PLACE_X" type="sint32" value="0" />\n'
     '  <variable entry="UI:SAVE:PADUI:ITEMS_PLACE_Y" type="sint32" value="0" />\n'
     '  <group type="container" id="padui_items" '),
]


def verrou_barre(fichiers):
    """La barre d'objets rapides : verrou dans son menu et place retenue
    (VERROU_BARRE) ; tout ou rien, rien si une ligne manque (barre absente)."""
    if not all(isinstance(fichiers.get(nom), str) and fichiers[nom].count(ancien) == 1
               for nom, ancien, _ in VERROU_BARRE):
        return
    for nom, ancien, neuf in VERROU_BARRE:
        fichiers[nom] = fichiers[nom].replace(ancien, neuf)


# Fenetre d'equipe (28/10, Nizyros) : on ne pouvait pas exclure. Le serveur
# veut le rang du membre (TEAM:KICK), que le Lua ne sait pas envoyer ; seule
# l'action du jeu dismiss_member le fait, et elle lit le membre dans la fiche
# de la liste d'equipe du jeu qui a ouvert le menu (ui:interface:team_list_<k>,
# k = rang dans SERVER:GROUP, creees une fois pour toutes). PadUI ouvre donc
# le menu du jeu depuis cette fiche, lance l'action et le referme. Le texte
# est celui du jeu (uimDismiss), visible pour le chef seulement, comme dans
# le menu du jeu.
# 11/11 (Ludo : « Renvoyer » ne faisait rien) : la fiche n'a pas de
# header_opened ni de content, seulement header_closed (modele mate_id,
# openable="false", dans le jeu comme dans PadUI) ; kickMember ne trouvait
# rien et s'arretait sans bruit. dismiss_member veut un groupe dont le parent
# est la fiche (getPeopleFromCurrentMenu) : header_closed l'est.
EXCLURE_EQUIPE = [
    ("interaction.xml",
     '''    <action id="leader" name="uimSetTeamLeader" handler="lua" params="RyzomTeamUI:menuAction('leader')" icon="r2_toolbar_group_small.tga" />\n''',
     '''    <action id="leader" name="uimSetTeamLeader" handler="lua" params="RyzomTeamUI:menuAction('leader')" icon="r2_toolbar_group_small.tga" />\n'''
     '''    <action id="kick" name="uimDismiss" handler="lua" params="RyzomTeamUI:menuAction('kick')" icon="r2ed_kicked_char.tga" />\n'''),
    ("interaction.xml",
     '<link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" target="ui:interface:team_compact_menu:leader:active" />',
     '<link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" target="ui:interface:team_compact_menu:leader:active" />\n'
     '  <link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" target="ui:interface:team_compact_menu:kick:active" />'),
    ("team_compact.lua", " elseif action=='leader' then T:makeLeader(m) end\n",
     " elseif action=='leader' then T:makeLeader(m)\n elseif action=='kick' then T:kickMember(m) end\n"),
    ("team_compact.lua", "-- Ajout : nommer chef d'equipe, comme le menu d'equipe du jeu.\n",
     "-- Ajout : exclure de l'equipe, par le menu du jeu ouvert depuis la fiche du\n"
     "-- membre dans la liste d'equipe du jeu (dismiss_member y lit son rang).\n"
     "function T:kickMember(m)\n"
     " if m.self or not m.index then return end\n"
     " local path='ui:interface:team_list_'..m.index\n"
     " if not getUI(path) then return end\n"
     " -- Corrige : la fiche d'un membre (modele mate_id) n'a que header_closed ;\n"
     " -- c'est par lui que le jeu ouvre son propre menu (clic droit).\n"
     " local caller=getUI(path..':header_closed') or getUI(path..':header_opened')\n"
     " if not caller then return end\n"
     " runAH(caller,'active_menu','menu=ui:interface:team_member_menu')\n"
     " runAH(caller,'dismiss_member','')\n"
     " runAH(caller,'leave_modal','')\n"
     "end\n"
     "-- Ajout : nommer chef d'equipe, comme le menu d'equipe du jeu.\n"),
]


def exclure_equipe(fichiers):
    """La fenetre d'equipe : Exclure dans son menu (EXCLURE_EQUIPE) ; tout ou
    rien, rien si une ligne manque (fenetre absente)."""
    textes = {}
    for nom in {n for n, _, _ in EXCLURE_EQUIPE}:
        v = fichiers.get(nom)
        textes[nom] = v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    if not all(isinstance(textes[nom], str) and textes[nom].count(ancien) == 1
               for nom, ancien, _ in EXCLURE_EQUIPE):
        return
    for nom, ancien, neuf in EXCLURE_EQUIPE:
        textes[nom] = textes[nom].replace(ancien, neuf)
    for nom, texte in textes.items():
        fichiers[nom] = texte.encode("utf-8", "surrogateescape") if isinstance(fichiers[nom], bytes) else texte



# Environs, masquer chez soi (29/10, Ludo : des joueurs veulent epurer leur
# liste) : un bouton - / + apres G et E sur chaque ligne (M:masquer), le nom
# se decale d'autant ; et la memoire des masques, un bit par feuille de la
# liste des rois et des nommes (51 nombres de 31 bits pour 1565 feuilles).
MASQUE_VARIABLE = ('<variable entry="UI:SAVE:PADUI:MOBS:FILTER" type="sint32" value="0" />',
                   '<variable entry="UI:SAVE:PADUI:MOBS:FILTER" type="sint32" value="0" />'
                   '<variable entry="UI:SAVE:PADUI:MOBS:MASQUE:$i:B" type="sint32" value="0" size="51" />')


def masque_texte_xml(texte):
    """Le bouton - / + dans les lignes d'Environs, la ou elles tombent (aussi
    sur un bloc de module : etat_installe compare avec lui)."""
    def bouton(m):
        police, n = m.group(1), m.group(2)
        return (m.group(0)
                + f'<view type="bitmap" id="mq_back" posref="TL TL" x="44" y="-2" w="13" h="15" texture="blank.tga" '
                  f'scale="true" color="35 45 53 230" global_color="false" />'
                  f'<view type="text" id="mq_text" posref="TL TL" x="48" y="-3" fontsize="{police}" hardtext="-" '
                  f'color="245 235 210 255" shadow="true" global_color="false" />'
                  f'<ctrl type="button" id="mq" posref="TL TL" x="44" y="-2" w="13" h="15" button_type="push_button" '
                  f'scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" '
                  f'col_pushed="0 0 0 0" col_over="110 235 225 70" tooltip="Masquer chez moi (-) / réafficher (+)" '
                  f'tooltip_parent="win" onclick_l="lua" params_l="PadUIMobs:masquer({n})" />')
    texte = re.sub(r'<view type="text" id="eq_text" posref="TL TL" x="29" y="-3" fontsize="(\d+)"[^>]*/>'
                   r'<ctrl type="button" id="eq" [^>]*params_l="PadUIMobs:announce\((\d+),2\)" />',
                   bouton, texte)
    texte = re.sub(r'(<view type="text" id="name" posref="TL TL") x="45" (y="-3" fontsize="\d+") line_maxw="105"',
                   r'\1 x="60" \2 line_maxw="90"', texte)
    return re.sub(r'(<view type="text" id="name_heading" posref="TL TL") x="50" (y="-52" fontsize="\d+") line_maxw="178"',
                  r'\1 x="65" \2 line_maxw="163"', texte)


def masque_environs(fichiers):
    """interaction.xml : le bouton - / + d'Environs et sa memoire ; tout ou
    rien, rien si une ligne manque (Environs absent)."""
    texte = fichiers.get("interaction.xml")
    if isinstance(texte, bytes) or not isinstance(texte, str) or texte.count(MASQUE_VARIABLE[0]) != 1:
        return
    neuf = masque_texte_xml(texte)
    lignes = len(re.findall(r'params_l="PadUIMobs:announce\(\d+,2\)" />', texte))
    if not lignes or neuf.count('params_l="PadUIMobs:masquer(') != lignes or neuf.count('id="name" posref="TL TL" x="60"') != lignes:
        return
    fichiers["interaction.xml"] = neuf.replace(*MASQUE_VARIABLE)


# Environs, boss d'event (08/11, Ludo : Ulukyn DEV, niveau 400, absent d'Environs).
# Un non-joueur vu en cible au-dessus du niveau 270 est retenu pour la session,
# avec son titre, et montre comme un roi, titre devant le nom. Seulement des
# lignes ajoutees : celles des blocs d'Environs restent telles quelles
# (etat_installe les cherche).
ENVIRONS_EVENEMENT = [
    (' end\n'
     ' M:retenirPatrouille(selected,targetName)\n',
     ' end\n'
     " -- Ajout : boss d'event (08/11, Ulukyn DEV, niveau 400, hors des listes) :\n"
     ' -- un non-joueur vu en cible au-dessus du niveau 270 (aucune creature du\n'
     " -- jeu n'y monte), quelle que soit sa feuille. Retenu pour la session avec\n"
     ' -- son titre (2e ligne au-dessus de sa tete, info1) ; Environs le montre\n'
     ' -- comme un roi (M:referenceListe), titre devant le nom (M:render).\n'
     " if selected>=1 and selected<255 and targetName~='' and targetName:sub(1,1)~='#'\n"
     '  and targetLevel and targetLevel>270 and call(isTargetPlayer)==false then\n'
     "  local plaque=getUI('ui:interface:in_scene_entity_info_'..selected..':right:info1')\n"
     "  local titre=plaque and clean(plaque.hardtext) or ''\n"
     '  M.evenements=M.evenements or {}\n'
     '  local ev=M.evenements[targetName]\n'
     "  if not ev or (ev.titre=='' and titre~='') then\n"
     '   M.evenements[targetName]={level=targetLevel,force=targetStars and targetStars>0 and targetStars or nil,titre=titre}\n'
     '  end\n'
     ' end\n'
     ' M:retenirPatrouille(selected,targetName)\n'),
    ('function M:patrouille()\n',
     "-- Ajout : un boss d'event vu en cible (M:scan, M.evenements) passe avant\n"
     "-- les listes ; tout le reste par M:referenceListe d'origine (ci-dessus).\n"
     'local referenceDesListes=M.referenceListe\n'
     'function M:referenceListe(name,feuille)\n'
     ' local ev=M.evenements and M.evenements[name]\n'
     " if ev then return {level=ev.level,force=ev.force,kind='boss',evenement=true} end\n"
     ' return referenceDesListes(self,name,feuille)\n'
     'end\n'
     'function M:patrouille()\n'),
    ("   text('row'..index..':name',entry.name or (id~=0 and ('#'..id) or w.unknown))\n",
     "   text('row'..index..':name',entry.name or (id~=0 and ('#'..id) or w.unknown))\n"
     "   -- Ajout : un boss d'event, son titre devant son nom.\n"
     '   local ev=entry.reference and entry.reference.evenement and M.evenements and M.evenements[entry.name]\n'
     "   if ev and ev.titre~='' then text('row'..index..':name',ev.titre..' ('..entry.name..')') end\n"),
]


# Allegement du 18/11 (/perf de lune_dev) : la derniere retouche de fabriquer,
# sur le texte final ; par fichier, tout ou rien (une ancre absente : ce
# fichier reste tel quel).
ALLEGEMENT_MARQUE = "-- Ajout (18/11) : allege"
ALLEGEMENT = {
    # Le minuteur d'action reecrivait ses deux etiquettes a chaque image, meme
    # sans action en cours (3,7 ms par seconde) : seulement ce qui change,
    # toutes les secondes tout de meme au cas ou le jeu les aurait remises.
    "action_timer.lua": [(
        '    local running = getDbProp("SERVER:USER:ACT_TEND") ~= 0 and ending > start\n'
        '    local seconds = math.max(0, (ending - tick) / 1000)\n',
        '    local running = getDbProp("SERVER:USER:ACT_TEND") ~= 0 and ending > start\n'
        '    -- Ajout (18/11) : allege : seulement ce qui change (avant, chaque image\n'
        '    -- reecrivait les deux etiquettes, meme sans action) ; toutes les secondes\n'
        '    -- tout de meme, au cas ou le jeu les aurait remises.\n'
        '    local maintenant = nltime.getLocalTime()\n'
        '    local recent = T.derniereEcriture ~= nil and maintenant >= T.derniereEcriture\n'
        '        and maintenant - T.derniereEcriture < 1000\n'
        '    if not running and recent and T.derniereCle == "0" then return end\n'
        '    local seconds = math.max(0, (ending - tick) / 1000)\n'), (
        '    local text = running and (formatted .. " s") or ""\n'
        '    for _, path in ipairs(paths) do\n',
        '    local text = running and (formatted .. " s") or ""\n'
        '    local cle = (running and "1" or "0") .. text\n'
        '    if recent and cle == T.derniereCle then return end\n'
        '    T.derniereCle, T.derniereEcriture = cle, maintenant\n'
        '    for _, path in ipairs(paths) do\n')],
    # La langue : relue a chaque appel (340 fois par seconde), la langue du
    # client par un pcall a chaque fois. Le reglage est garde et relu tous
    # les 200 appels (moins d'une seconde) ou des que cycleLanguage le change ;
    # la langue du client, qui ne change pas en cours de partie, une fois.
    "padui_core.lua": [(
        'function P:language()\n'
        ' local mode = tonumber(getDbProp("UI:SAVE:PADUI:LANGUAGE")) or 0\n'
        ' if mode == 1 then return "de" elseif mode == 2 then return "en" elseif mode == 3 then return "fr" end\n'
        ' local ok, lang = pcall(function() return getClientCfgVar("LanguageCode") end)\n'
        ' lang = ok and tostring(lang):lower():sub(1,2) or "en"\n'
        ' return P.texts[lang] and lang or "en"\nend\n',
        'function P:language()\n'
        ' -- Ajout (18/11) : allege : le reglage garde, relu tous les 200 appels\n'
        ' -- (avant, 340 lectures par seconde) ou des que cycleLanguage le change ;\n'
        ' -- la langue du client, qui ne change pas en cours de partie, lue une fois.\n'
        ' local n = (P.langueAppels or 0) - 1\n'
        ' local mode = P.langueMode\n'
        ' if mode == nil or n < 0 then\n'
        '  mode = tonumber(getDbProp("UI:SAVE:PADUI:LANGUAGE")) or 0\n'
        '  P.langueMode = mode;n = 200\n'
        ' end\n'
        ' P.langueAppels = n\n'
        ' if mode == 1 then return "de" elseif mode == 2 then return "en" elseif mode == 3 then return "fr" end\n'
        ' local lang = P.langueClient\n'
        ' if lang == nil then\n'
        '  local ok, lu = pcall(function() return getClientCfgVar("LanguageCode") end)\n'
        '  if not ok then return "en" end\n'
        '  lang = tostring(lu):lower():sub(1,2);P.langueClient = lang\n'
        ' end\n'
        ' return P.texts[lang] and lang or "en"\nend\n'), (
        ' setDbProp("UI:SAVE:PADUI:LANGUAGE", (value + 1) % 4)\n',
        ' setDbProp("UI:SAVE:PADUI:LANGUAGE", (value + 1) % 4)\n P.langueMode = nil\n')],
    # L'inventaire compact reecrivait Esquive, Parade et le volume a chaque
    # refresh (2 par seconde) : seulement si une valeur change, toutes les
    # 5 s tout de meme. Les signatures repartent de zero a chaque chargement
    # du fichier (rechargement de l'interface).
    "inventory_compact.lua": [(
        'T.started = false\n',
        'T.started = false\n'
        '-- Ajout (18/11) : allege : les signatures repartent de zero a chaque chargement.\n'
        'T.signatureDefense, T.signatureVolume = nil, nil\n'
        'T.sacEcoute, T.sacChange, T.volumeLu = nil, nil, nil\n'
        '-- Le volume n\'est recalcule que si le sac ou son maximum ont change :\n'
        '-- abonnement a la branche du sac (comme le modele du jeu, identity(x,@branche)).\n'
        '-- Abonnement refuse : recalcul a chaque refresh, comme avant.\n'
        'function T:ecouterSac(bag, maximumPath)\n'
        '    if T.sacEcoute ~= nil then return end\n'
        '    local window = getUI(ROOT)\n'
        '    if not window or type(addOnDbChange) ~= "function" then return end\n'
        '    local branche = string.gsub(tostring(bag), "%%set_base", getDefine("set_base") or "LOCAL:INVENTORY")\n'
        '    T.sacEcoute = pcall(addOnDbChange, window, "@" .. branche .. ",@" .. tostring(maximumPath),\n'
        '        "RyzomInventoryCompact.sacChange=true") and true or false\n'
        'end\n'), (
        '    local mode = tonumber(getDbProp("SERVER:DEFENSE:DEFENSE_MODE"))\n',
        '    local mode = tonumber(getDbProp("SERVER:DEFENSE:DEFENSE_MODE"))\n'
        '    -- Ajout (18/11) : allege : Esquive et Parade reecrites seulement si une\n'
        '    -- valeur change (avant, a chaque refresh), toutes les 5 s tout de meme.\n'
        '    local valeurs = {tostring(mode), PadUI:language(), tostring(T.defenseMoved),\n'
        '        PadUISettings and PadUISettings.accent and PadUISettings:accent(255) or "", tostring(math.floor(now / 5000))}\n'
        '    for _, code in ipairs({"DODGE", "PARRY"}) do\n'
        '        local prefix = "SERVER:CHARACTER_INFO:" .. code .. ":"\n'
        '        valeurs[#valeurs + 1] = tostring(getDbProp(prefix .. "Current")) .. "/" .. tostring(getDbProp(prefix .. "Base"))\n'
        '            .. "/" .. tostring(getDbProp("SERVER:CHARACTER_INFO:SUCCESS_MODIFIER:" .. code))\n'
        '    end\n'
        '    local signature = table.concat(valeurs, "|")\n'
        '    if signature ~= T.signatureDefense then\n'
        '    T.signatureDefense = signature\n'), (
        '    end\n    local fill = getUI(ROOT .. ":content:bulk_fill")\n',
        '    end\n    end -- Ajout (18/11) : allege (Esquive et Parade)\n'
        '    local fill = getUI(ROOT .. ":content:bulk_fill")\n'), (
        '    if volume and label ~= nil then volume.hardtext = tostring(label) end\n',
        '    -- Ajout (18/11) : allege : le volume reecrit seulement s\'il change.\n'
        '    local signatureVolume = tostring(label) .. "|" .. tostring(math.floor(now / 5000))\n'
        '    local volumeChange = signatureVolume ~= T.signatureVolume\n'
        '    T.signatureVolume = signatureVolume\n'
        '    if volume and label ~= nil and volumeChange then volume.hardtext = tostring(label) end\n'), (
        '    fill.w = math.floor(184 * ratio + 0.5)\n'
        '    fill.color = ratio >= 0.95 and "145 38 25 255"\n'
        '        or (ratio >= 0.80 and "115 75 20 255" or "55 95 25 255")\nend\n',
        '    local largeur = math.floor(184 * ratio + 0.5)\n'
        '    if volumeChange or fill.w ~= largeur then\n'
        '    fill.w = largeur\n'
        '    fill.color = ratio >= 0.95 and "145 38 25 255"\n'
        '        or (ratio >= 0.80 and "115 75 20 255" or "55 95 25 255")\n'
        '    end\nend\n'), (
        '    local volume = getUI(ROOT .. ":content:volume")\n'
        '    local label = runExpr("getBulkStr(\'" .. bag .. "\', @" .. maximumPath .. ")")\n',
        '    -- Ajout (18/11) : allege : le volume (runExpr, calcul du jeu sur tout le\n'
        '    -- sac) seulement si le sac a change, toutes les 5 s tout de meme.\n'
        '    T:ecouterSac(bag, maximumPath)\n'
        '    if T.sacEcoute == true and not T.sacChange and T.volumeLu ~= nil and now >= T.volumeLu\n'
        '        and now - T.volumeLu < 5000 then return end\n'
        '    T.sacChange, T.volumeLu = false, now\n'
        '    local volume = getUI(ROOT .. ":content:volume")\n'
        '    local label = runExpr("getBulkStr(\'" .. bag .. "\', @" .. maximumPath .. ")")\n')],
    # Environs : les plaques de nom lues une fois par balayage (retenirPatrouille
    # les relisait toutes), les chemins des 254 places faits une fois, une
    # place sans nom sautee (jamais retenue : referenceListe('') rend nil).
    "padui_mobs.lua": [(
        "function M:scan()\n M:brancherOssements()\n",
        "-- Ajout (18/11) : allege : les chemins des 254 places, faits une fois.\n"
        "local CHEMINS_E,PLAQUES_E={},{}\n"
        "for slot=1,254 do\n"
        " CHEMINS_E[slot]='SERVER:Entities:E'..slot..':'\n"
        " PLAQUES_E[slot]='ui:interface:in_scene_entity_info_'..slot..':right:info0'\n"
        "end\n"
        "function M:scan()\n M:brancherOssements()\n"), (
        " for slot=1,254 do\n"
        "  local base='SERVER:Entities:E'..slot..':'\n"
        "  local nameId=db(base..'P6')\n",
        " -- Ajout (18/11) : allege : les plaques deja lues par retenirPatrouille.\n"
        " local plaques=M.plaquesLues;M.plaquesLues=nil\n"
        " for slot=1,254 do\n"
        "  local base=CHEMINS_E[slot]\n"), (
        "  local plate=getUI('ui:interface:in_scene_entity_info_'..slot..':right:info0')\n"
        "  local plateName=",
        "  local plate\n"
        "  if plaques then plate=plaques[slot] or nil else plate=getUI(PLAQUES_E[slot]) end\n"
        "  local plateName="), (
        "  if M.estOssements(name) and M.osLoin(base) then name='' end\n",
        "  if M.estOssements(name) and M.osLoin(base) then name='' end\n"
        "  if name~='' then -- Ajout (18/11) : allege : une place sans nom n'est jamais retenue\n"
        "  local nameId=db(base..'P6')\n"), (
        "\n   end\n  end\n end\n local rows={}\n",
        "\n   end\n  end\n  end -- Ajout (18/11) : allege\n end\n local rows={}\n"), (
        "function M:retenirPatrouille(selected,targetName)\n local presents,grands,gardes,groupe={},{},{},{}\n",
        "function M:retenirPatrouille(selected,targetName)\n local presents,grands,gardes,groupe={},{},{},{}\n"
        " local plaques={} -- Ajout (18/11) : allege : gardees pour M:scan\n"), (
        "  local plate=getUI('ui:interface:in_scene_entity_info_'..slot..':right:info0')\n"
        "  local name=plate and clean(plate.hardtext) or ''\n",
        "  local plate=getUI(PLAQUES_E[slot])\n"
        "  plaques[slot]=plate or false\n"
        "  local name=plate and clean(plate.hardtext) or ''\n"), (
        " M.patrouilleSlots=gardes;M.patrouilleGroupe=groupe\nend\n",
        " M.plaquesLues=plaques\n M.patrouilleSlots=gardes;M.patrouilleGroupe=groupe\nend\n")],
}


def allegement_texte(nom, texte):
    """Les retouches ALLEGEMENT de nom sur un morceau de texte, la ou elles
    tombent (pour comparer avec ce qu'une autre retouche a pose)."""
    for a, b in ALLEGEMENT.get(nom, []):
        texte = texte.replace(a, b)
    return texte


def allegement(fichiers):
    """Les retouches ALLEGEMENT, fichier par fichier, tout ou rien."""
    for nom, paires in ALLEGEMENT.items():
        texte = fichiers.get(nom)
        if not isinstance(texte, str) or ALLEGEMENT_MARQUE in texte:
            continue
        if not all(texte.count(a) == 1 for a, _b in paires):
            continue
        for a, b in paires:
            texte = texte.replace(a, b)
        fichiers[nom] = texte


def environs_evenement(fichiers):
    """padui_mobs.lua : les boss d'event dans Environs ; tout ou rien, rien
    si une ligne manque (Environs absent)."""
    texte = fichiers.get("padui_mobs.lua")
    # Des ajouts seulement : les ancres restent, la marque dit si c'est deja fait.
    if not isinstance(texte, str) or "-- Ajout : boss d'event" in texte \
            or not all(texte.count(a) == 1 for a, _b in ENVIRONS_EVENEMENT):
        return
    for a, b in ENVIRONS_EVENEMENT:
        texte = texte.replace(a, b)
    fichiers["padui_mobs.lua"] = texte


# Environs, bouton J (22/11/2026, Ludo) : a cote de G et E, le roi part en
# message prive a un joueur, choisi dans la fenetre "Destinataire" (celle du
# jeu pour partager un lien en message prive, chat_link_tell de widgets.xml,
# reprise ici : celle du jeu n'envoie que le lien). Le Lua est dans le module
# Environs (PadUIMobs:annonceJoueur, envoyerJoueur). Pour faire la place sans
# decaler le nom (60 px), G, E et J prennent la largeur du bouton - (13 px au
# lieu de 19). Tout ou rien : rien si une ligne manque (Environs absent).
ENVIRONS_LIGNES_J = 30
ENVIRONS_FENETRE_J = (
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


def environs_bouton_joueur(fichiers):
    """interaction.xml : le bouton J sur chaque ligne d'Environs et la fenetre
    Destinataire."""
    t = fichiers.get("interaction.xml")
    if not isinstance(t, str) or 'id="padui_joueur"' in t or "function M:annonceJoueur(index)" not in (
            fichiers.get("padui_mobs.lua") or ""):
        return
    n = ENVIRONS_LIGNES_J
    motifs = []
    for b, x, neuf_x in (("gu", 2, 1), ("eq", 23, 15)):
        motifs += [(rf'(<view type="bitmap" id="{b}_back" posref="TL TL") x="{x}" (y="-2") w="19"',
                    rf'\1 x="{neuf_x}" \2 w="13"'),
                   (rf'(<ctrl type="button" id="{b}" posref="TL TL") x="{x}" (y="-2") w="19"',
                    rf'\1 x="{neuf_x}" \2 w="13"'),
                   (rf'(<view type="text" id="{b}_text" posref="TL TL") x="{x + 6}"', rf'\1 x="{neuf_x + 3}"')]
    motifs += [(r'(<view type="bitmap" id="mq_back" posref="TL TL") x="44"', r'\1 x="43"'),
               (r'(<ctrl type="button" id="mq" posref="TL TL") x="44"', r'\1 x="43"'),
               (r'(<view type="text" id="mq_text" posref="TL TL") x="48"', r'\1 x="47"')]
    if any(len(re.findall(m, t)) != n for m, _r in motifs) or t.count("</interface_config>") != 1 \
            or any(t.count(f'params_l="PadUIMobs:announce({i},2)" />') != 1 for i in range(n)):
        return
    for m, r in motifs:
        t = re.sub(m, r, t)
    for i in range(n):
        fin = f'params_l="PadUIMobs:announce({i},2)" />'
        k = t.index(fin) + len(fin)
        police = re.findall(r'id="eq_text" posref="TL TL" x="\d+" y="-3" fontsize="(\d+)"', t[:k])[-1]
        t = t[:k] + (
            f'<view type="bitmap" id="jo_back" posref="TL TL" x="29" y="-2" w="13" h="15" texture="blank.tga" '
            f'scale="true" color="35 45 53 230" global_color="false" />'
            f'<view type="text" id="jo_text" posref="TL TL" x="33" y="-3" fontsize="{police}" hardtext="J" '
            f'color="255 210 120 255" shadow="true" global_color="false" />'
            f'<ctrl type="button" id="jo" posref="TL TL" x="29" y="-2" w="13" h="15" button_type="push_button" '
            f'scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0" '
            f'col_pushed="0 0 0 0" col_over="110 235 225 70" tooltip="Envoyer à un joueur" tooltip_parent="win" '
            f'onclick_l="lua" params_l="PadUIMobs:annonceJoueur({i})" />') + t[k:]
    fichiers["interaction.xml"] = t.replace("</interface_config>", ENVIRONS_FENETRE_J + "</interface_config>")


# Environs, patrouille de Kirosta (29/10, Ludo) : quand les 4 sont en vue et
# ensemble, une seule ligne PATROUILLE en rouge a la place de leurs 4 noms ;
# s'il en manque un, les noms des restants. "Ensemble" : 30 m au plus entre
# deux Kirostas (avant : leurs distances au joueur a 20 m pres, ce qui ratait
# une patrouille en file qui arrive de face). Le mot n'est plus dans le
# resume. Le clic sur la ligne vise le premier encore en vie, dans l'ordre.
# 31/10 : une ligne par patrouille (PATROUILLE 1, 2... de la plus proche a
# la plus lointaine), chaque Kirosta rattache a son Grand.
DEBUT_GROUPEE = "-- Ajout : la patrouille au complet (les 4 en vue) et groupee (leurs distances\n"
FIN_GROUPEE = " return (vus[1] and vus[2] and vus[3] and vus[4] and dmax-dmin<=20) or false\nend\n"
# Les rois (feuille en 7) et les nommes (feuille en 5) de la macro de ciblage
# de Ludo (save/keys_xiom.xml, 29/10) : Environs n'affiche qu'eux, plus la
# patrouille de Kirosta.
FEUILLES_ROIS_NOMMES = (
    "chgdb5 chdfb5 ckbib5 chfjb5 chhdc5 chpdc5 ccafc5 chafc5 hegc5 ckbic5 ccdjc5 ckijc5\n"
    "cdalc5 chblc5 chclc5 ccfcd5 cdcdd5 cchdd5 chhdd5 ckhdd5 ccidd5 chmdd5 ccafd5 ccjfd5\n"
    "chnfd5 ckbid5 ccajd5 chcjd5 ccijd5 cbcld5 cheld5 ccfld5 cdapd5 chbpd5 chgpd5 ckhpd5\n"
    "ccipd5 ckjpd5 cbbde5 ccbde5 cdcde5 ckdde5 ckede5 chgde5 cchde5 ckhde5 ckide5 chkde5\n"
    "cclde5 chwde5 chafe5 cdbfe5 ccdfe5 ckdfe5 ckefe5 ckffe5 ckgfe5 ckhfe5 ckife5 ckjfe5\n"
    "cckfe5 chlfe5 chqfe5 chrfe5 ckbie5 ccaje5 cdbje5 ccdje5 ckdje5 cheje5 ckeje5 ckfje5\n"
    "ckije5 chuje5 chale5 ccdle5 ckdle5 ccele5 ckgle5 chhle5 ckhle5 chsle5 chape5 chbpe5\n"
    "ckdpe5 ckepe5 ckfpe5 ckgpe5 cchpe5 ckipe5 chlpe5 ccope5 chxpe5 cbacf5 cdccf5 cpfcf5\n"
    "ccgcf5 ckedf5 ckfdf5 ccidf5 chldf5 chsdf5 ccdff5 ckgff5 cckff5 chlff5 chvff5 ckbif5\n"
    "cbajf5 chajf5 cdbjf5 ckdjf5 ccfjf5 chtjf5 ccdlf5 ckdlf5 ccflf5 ckglf5 chrlf5 ckdpf5\n"
    "ckepf5 ckfpf5 ccgpf5 chgpf5 ckgpf5 chhpf5 ckhpf5 ckipf5 ckjpf5 chlpf5 ccmpf5 ccopf5\n"
    "cbadb7 ccadb7 cdadb7 chadb7 ckadb7 cpadb7 cbbdb7 ccbdb7 cdbdb7 chbdb7 ckbdb7 cpbdb7\n"
    "cbcdb7 cccdb7 cdcdb7 chcdb7 cpcdb7 ccddb7 ckddb7 cpddb7 ccedb7 chedb7 ckedb7 cpedb7\n"
    "ccfdb7 chfdb7 ckfdb7 cpfdb7 ccgdb7 chgdb7 ckgdb7 cchdb7 chhdb7 ckhdb7 ccidb7 ckidb7\n"
    "ccjdb7 ckjdb7 cckdb7 chkdb7 ccldb7 chldb7 ccmdb7 chmdb7 ccndb7 chndb7 ccodb7 ccpdb7\n"
    "chpdb7 chqdb7 chrdb7 chsdb7 chtdb7 chudb7 chvdb7 chwdb7 chxdb7 cbafb7 ccafb7 cdafb7\n"
    "chafb7 ckafb7 cpafb7 cbbfb7 ccbfb7 cdbfb7 chbfb7 ckbfb7 cpbfb7 cbcfb7 cccfb7 cdcfb7\n"
    "chcfb7 cpcfb7 ccdfb7 ckdfb7 cpdfb7 ccefb7 chefb7 ckefb7 cpefb7 ccffb7 chffb7 ckffb7\n"
    "cpffb7 ccgfb7 chgfb7 ckgfb7 cchfb7 chhfb7 ckhfb7 ccifb7 ckifb7 ccjfb7 ckjfb7 cckfb7\n"
    "chkfb7 cclfb7 chlfb7 ccmfb7 chmfb7 ccnfb7 chnfb7 ccofb7 ccpfb7 chpfb7 chqfb7 chrfb7\n"
    "chsfb7 chtfb7 chufb7 chvfb7 chwfb7 chxfb7 ckeib7 cbajb7 ccajb7 cdajb7 chajb7 ckajb7\n"
    "cpajb7 cbbjb7 ccbjb7 cdbjb7 chbjb7 ckbjb7 cpbjb7 cbcjb7 cccjb7 cdcjb7 chcjb7 cpcjb7\n"
    "ccdjb7 ckdjb7 cpdjb7 ccejb7 chejb7 ckejb7 cpejb7 ccfjb7 chfjb7 ckfjb7 cpfjb7 ccgjb7\n"
    "chgjb7 ckgjb7 cchjb7 chhjb7 ckhjb7 ccijb7 ckijb7 ccjjb7 ckjjb7 cckjb7 chkjb7 ccljb7\n"
    "chljb7 ccmjb7 chmjb7 ccnjb7 chnjb7 ccojb7 ccpjb7 chpjb7 chqjb7 chrjb7 chsjb7 chtjb7\n"
    "chujb7 chvjb7 chwjb7 chxjb7 cbalb7 ccalb7 cdalb7 chalb7 ckalb7 cpalb7 cbblb7 ccblb7\n"
    "cdblb7 chblb7 ckblb7 cpblb7 cbclb7 ccclb7 cdclb7 chclb7 cpclb7 ccdlb7 ckdlb7 cpdlb7\n"
    "ccelb7 chelb7 ckelb7 cpelb7 ccflb7 chflb7 ckflb7 cpflb7 ccglb7 chglb7 ckglb7 cchlb7\n"
    "chhlb7 ckhlb7 ccilb7 ckilb7 ccjlb7 ckjlb7 ccklb7 chklb7 ccllb7 chllb7 ccmlb7 chmlb7\n"
    "ccnlb7 chnlb7 ccolb7 ccplb7 chplb7 chqlb7 chrlb7 chslb7 chtlb7 chulb7 chvlb7 chwlb7\n"
    "chxlb7 cbapb7 ccapb7 cdapb7 chapb7 ckapb7 cpapb7 cbbpb7 ccbpb7 cdbpb7 chbpb7 ckbpb7\n"
    "cpbpb7 cbcpb7 cccpb7 cdcpb7 chcpb7 cpcpb7 ccdpb7 ckdpb7 cpdpb7 ccepb7 chepb7 ckepb7\n"
    "cpepb7 ccfpb7 chfpb7 ckfpb7 cpfpb7 ccgpb7 chgpb7 ckgpb7 cchpb7 chhpb7 ckhpb7 ccipb7\n"
    "ckipb7 ccjpb7 ckjpb7 cckpb7 chkpb7 cclpb7 chlpb7 ccmpb7 chmpb7 ccnpb7 chnpb7 ccopb7\n"
    "ccppb7 chppb7 chqpb7 chrpb7 chspb7 chtpb7 chupb7 chvpb7 chwpb7 chxpb7 cbadc7 ccadc7\n"
    "cdadc7 chadc7 ckadc7 cpadc7 cbbdc7 ccbdc7 cdbdc7 chbdc7 ckbdc7 cpbdc7 cbcdc7 cccdc7\n"
    "cdcdc7 chcdc7 cpcdc7 ccddc7 ckddc7 cpddc7 ccedc7 chedc7 ckedc7 cpedc7 ccfdc7 chfdc7\n"
    "ckfdc7 cpfdc7 ccgdc7 chgdc7 ckgdc7 cchdc7 chhdc7 ckhdc7 ccidc7 ckidc7 ccjdc7 ckjdc7\n"
    "cckdc7 chkdc7 ccldc7 chldc7 ccmdc7 chmdc7 ccndc7 chndc7 ccodc7 ccpdc7 chpdc7 chqdc7\n"
    "chrdc7 chsdc7 chtdc7 chudc7 chvdc7 chwdc7 chxdc7 cbafc7 ccafc7 cdafc7 chafc7 ckafc7\n"
    "cpafc7 cbbfc7 ccbfc7 cdbfc7 chbfc7 ckbfc7 cpbfc7 cbcfc7 cccfc7 cdcfc7 chcfc7 cpcfc7\n"
    "ccdfc7 ckdfc7 cpdfc7 ccefc7 chefc7 ckefc7 cpefc7 ccffc7 chffc7 ckffc7 cpffc7 ccgfc7\n"
    "chgfc7 ckgfc7 cchfc7 chhfc7 ckhfc7 ccifc7 ckifc7 ccjfc7 ckjfc7 cckfc7 chkfc7 cclfc7\n"
    "chlfc7 ccmfc7 chmfc7 ccnfc7 chnfc7 ccofc7 ccpfc7 chpfc7 chqfc7 chrfc7 chsfc7 chtfc7\n"
    "chufc7 chvfc7 chwfc7 chxfc7 ckeic7 cbajc7 ccajc7 cdajc7 chajc7 ckajc7 cpajc7 cbbjc7\n"
    "ccbjc7 cdbjc7 chbjc7 ckbjc7 cpbjc7 cbcjc7 cccjc7 cdcjc7 chcjc7 cpcjc7 ccdjc7 ckdjc7\n"
    "cpdjc7 ccejc7 chejc7 ckejc7 cpejc7 ccfjc7 chfjc7 ckfjc7 cpfjc7 ccgjc7 chgjc7 ckgjc7\n"
    "cchjc7 chhjc7 ckhjc7 ccijc7 ckijc7 ccjjc7 ckjjc7 cckjc7 chkjc7 ccljc7 chljc7 ccmjc7\n"
    "chmjc7 ccnjc7 chnjc7 ccojc7 ccpjc7 chpjc7 chqjc7 chrjc7 chsjc7 chtjc7 chujc7 chvjc7\n"
    "chwjc7 chxjc7 cbalc7 ccalc7 cdalc7 chalc7 ckalc7 cpalc7 cbblc7 ccblc7 cdblc7 chblc7\n"
    "ckblc7 cpblc7 cbclc7 ccclc7 cdclc7 chclc7 cpclc7 ccdlc7 ckdlc7 cpdlc7 ccelc7 chelc7\n"
    "ckelc7 cpelc7 ccflc7 chflc7 ckflc7 cpflc7 ccglc7 chglc7 ckglc7 cchlc7 chhlc7 ckhlc7\n"
    "ccilc7 ckilc7 ccjlc7 ckjlc7 ccklc7 chklc7 ccllc7 chllc7 ccmlc7 chmlc7 ccnlc7 chnlc7\n"
    "ccolc7 ccplc7 chplc7 chqlc7 chrlc7 chslc7 chtlc7 chulc7 chvlc7 chwlc7 chxlc7 cbapc7\n"
    "ccapc7 cdapc7 chapc7 ckapc7 cpapc7 cbbpc7 ccbpc7 cdbpc7 chbpc7 ckbpc7 cpbpc7 cbcpc7\n"
    "cccpc7 cdcpc7 chcpc7 cpcpc7 ccdpc7 ckdpc7 cpdpc7 ccepc7 chepc7 ckepc7 cpepc7 ccfpc7\n"
    "chfpc7 ckfpc7 cpfpc7 ccgpc7 chgpc7 ckgpc7 cchpc7 chhpc7 ckhpc7 ccipc7 ckipc7 ccjpc7\n"
    "ckjpc7 cckpc7 chkpc7 cclpc7 chlpc7 ccmpc7 chmpc7 ccnpc7 chnpc7 ccopc7 ccppc7 chppc7\n"
    "chqpc7 chrpc7 chspc7 chtpc7 chupc7 chvpc7 chwpc7 chxpc7 cbadd7 ccadd7 cdadd7 chadd7\n"
    "ckadd7 cpadd7 cbbdd7 ccbdd7 cdbdd7 chbdd7 ckbdd7 cpbdd7 cbcdd7 cccdd7 cdcdd7 chcdd7\n"
    "cpcdd7 ccddd7 ckddd7 cpddd7 ccedd7 chedd7 ckedd7 cpedd7 ccfdd7 chfdd7 ckfdd7 cpfdd7\n"
    "ccgdd7 chgdd7 ckgdd7 cchdd7 chhdd7 ckhdd7 ccidd7 ckidd7 ccjdd7 ckjdd7 cckdd7 chkdd7\n"
    "ccldd7 chldd7 ccmdd7 chmdd7 ccndd7 chndd7 ccodd7 ccpdd7 chpdd7 chqdd7 chrdd7 chsdd7\n"
    "chtdd7 chudd7 chvdd7 chwdd7 chxdd7 cbafd7 ccafd7 cdafd7 chafd7 ckafd7 cpafd7 cbbfd7\n"
    "ccbfd7 cdbfd7 chbfd7 ckbfd7 cpbfd7 cbcfd7 cccfd7 cdcfd7 chcfd7 cpcfd7 ccdfd7 ckdfd7\n"
    "cpdfd7 ccefd7 chefd7 ckefd7 cpefd7 ccffd7 chffd7 ckffd7 cpffd7 ccgfd7 chgfd7 ckgfd7\n"
    "cchfd7 chhfd7 ckhfd7 ccifd7 ckifd7 ccjfd7 ckjfd7 cckfd7 chkfd7 cclfd7 chlfd7 ccmfd7\n"
    "chmfd7 ccnfd7 chnfd7 ccofd7 ccpfd7 chpfd7 chqfd7 chrfd7 chsfd7 chtfd7 chufd7 chvfd7\n"
    "chwfd7 chxfd7 ckeid7 cbajd7 ccajd7 cdajd7 chajd7 ckajd7 cpajd7 cbbjd7 ccbjd7 cdbjd7\n"
    "chbjd7 ckbjd7 cpbjd7 cbcjd7 cccjd7 cdcjd7 chcjd7 cpcjd7 ccdjd7 ckdjd7 cpdjd7 ccejd7\n"
    "chejd7 ckejd7 cpejd7 ccfjd7 chfjd7 ckfjd7 cpfjd7 ccgjd7 chgjd7 ckgjd7 cchjd7 chhjd7\n"
    "ckhjd7 ccijd7 ckijd7 ccjjd7 ckjjd7 cckjd7 chkjd7 ccljd7 chljd7 ccmjd7 chmjd7 ccnjd7\n"
    "chnjd7 ccojd7 ccpjd7 chpjd7 chqjd7 chrjd7 chsjd7 chtjd7 chujd7 chvjd7 chwjd7 chxjd7\n"
    "cbald7 ccald7 cdald7 chald7 ckald7 cpald7 cbbld7 ccbld7 cdbld7 chbld7 ckbld7 cpbld7\n"
    "cbcld7 cccld7 cdcld7 chcld7 cpcld7 ccdld7 ckdld7 cpdld7 cceld7 cheld7 ckeld7 cpeld7\n"
    "ccfld7 chfld7 ckfld7 cpfld7 ccgld7 chgld7 ckgld7 cchld7 chhld7 ckhld7 ccild7 ckild7\n"
    "ccjld7 ckjld7 cckld7 chkld7 cclld7 chlld7 ccmld7 chmld7 ccnld7 chnld7 ccold7 ccpld7\n"
    "chpld7 chqld7 chrld7 chsld7 chtld7 chuld7 chvld7 chwld7 chxld7 cbapd7 ccapd7 cdapd7\n"
    "chapd7 ckapd7 cpapd7 cbbpd7 ccbpd7 cdbpd7 chbpd7 ckbpd7 cpbpd7 cbcpd7 cccpd7 cdcpd7\n"
    "chcpd7 cpcpd7 ccdpd7 ckdpd7 cpdpd7 ccepd7 chepd7 ckepd7 cpepd7 ccfpd7 chfpd7 ckfpd7\n"
    "cpfpd7 ccgpd7 chgpd7 ckgpd7 cchpd7 chhpd7 ckhpd7 ccipd7 ckipd7 ccjpd7 ckjpd7 cckpd7\n"
    "chkpd7 cclpd7 chlpd7 ccmpd7 chmpd7 ccnpd7 chnpd7 ccopd7 ccppd7 chppd7 chqpd7 chrpd7\n"
    "chspd7 chtpd7 chupd7 chvpd7 chwpd7 chxpd7 cbade7 ccade7 cdade7 chade7 ckade7 cpade7\n"
    "cbbde7 ccbde7 cdbde7 chbde7 ckbde7 cpbde7 cbcde7 cccde7 cdcde7 chcde7 cpcde7 ccdde7\n"
    "ckdde7 cpdde7 ccede7 chede7 ckede7 cpede7 ccfde7 chfde7 ckfde7 cpfde7 ccgde7 chgde7\n"
    "ckgde7 cchde7 chhde7 ckhde7 ccide7 ckide7 ccjde7 ckjde7 cckde7 chkde7 cclde7 chlde7\n"
    "ccmde7 chmde7 ccnde7 chnde7 ccode7 ccpde7 chpde7 chqde7 chrde7 chsde7 chtde7 chude7\n"
    "chvde7 chwde7 chxde7 cbafe7 ccafe7 cdafe7 chafe7 ckafe7 cpafe7 cbbfe7 ccbfe7 cdbfe7\n"
    "chbfe7 ckbfe7 cpbfe7 cbcfe7 cccfe7 cdcfe7 chcfe7 cpcfe7 ccdfe7 ckdfe7 cpdfe7 ccefe7\n"
    "chefe7 ckefe7 cpefe7 ccffe7 chffe7 ckffe7 cpffe7 ccgfe7 chgfe7 ckgfe7 cchfe7 chhfe7\n"
    "ckhfe7 ccife7 ckife7 ccjfe7 ckjfe7 cckfe7 chkfe7 cclfe7 chlfe7 ccmfe7 chmfe7 ccnfe7\n"
    "chnfe7 ccofe7 ccpfe7 chpfe7 chqfe7 chrfe7 chsfe7 chtfe7 chufe7 chvfe7 chwfe7 chxfe7\n"
    "ckeie7 cbaje7 ccaje7 cdaje7 chaje7 ckaje7 cpaje7 cbbje7 ccbje7 cdbje7 chbje7 ckbje7\n"
    "cpbje7 cbcje7 cccje7 cdcje7 chcje7 cpcje7 ccdje7 ckdje7 cpdje7 cceje7 cheje7 ckeje7\n"
    "cpeje7 ccfje7 chfje7 ckfje7 cpfje7 ccgje7 chgje7 ckgje7 cchje7 chhje7 ckhje7 ccije7\n"
    "ckije7 ccjje7 ckjje7 cckje7 chkje7 cclje7 chlje7 ccmje7 chmje7 ccnje7 chnje7 ccoje7\n"
    "ccpje7 chpje7 chqje7 chrje7 chsje7 chtje7 chuje7 chvje7 chwje7 chxje7 cbale7 ccale7\n"
    "cdale7 chale7 ckale7 cpale7 cbble7 ccble7 cdble7 chble7 ckble7 cpble7 cbcle7 cccle7\n"
    "cdcle7 chcle7 cpcle7 ccdle7 ckdle7 cpdle7 ccele7 chele7 ckele7 cpele7 ccfle7 chfle7\n"
    "ckfle7 cpfle7 ccgle7 chgle7 ckgle7 cchle7 chhle7 ckhle7 ccile7 ckile7 ccjle7 ckjle7\n"
    "cckle7 chkle7 cclle7 chlle7 ccmle7 chmle7 ccnle7 chnle7 ccole7 ccple7 chple7 chqle7\n"
    "chrle7 chsle7 chtle7 chule7 chvle7 chwle7 chxle7 cbape7 ccape7 cdape7 chape7 ckape7\n"
    "cpape7 cbbpe7 ccbpe7 cdbpe7 chbpe7 ckbpe7 cpbpe7 cbcpe7 cccpe7 cdcpe7 chcpe7 cpcpe7\n"
    "ccdpe7 ckdpe7 cpdpe7 ccepe7 chepe7 ckepe7 cpepe7 ccfpe7 chfpe7 ckfpe7 cpfpe7 ccgpe7\n"
    "chgpe7 ckgpe7 cchpe7 chhpe7 ckhpe7 ccipe7 ckipe7 ccjpe7 ckjpe7 cckpe7 chkpe7 cclpe7\n"
    "chlpe7 ccmpe7 chmpe7 ccnpe7 chnpe7 ccope7 ccppe7 chppe7 chqpe7 chrpe7 chspe7 chtpe7\n"
    "chupe7 chvpe7 chwpe7 chxpe7 cdbcf7 ckfcf7 cbadf7 ccadf7 cdadf7 chadf7 ckadf7 cpadf7\n"
    "cbbdf7 ccbdf7 cdbdf7 chbdf7 ckbdf7 cpbdf7 cbcdf7 cccdf7 cdcdf7 chcdf7 cpcdf7 ccddf7\n"
    "ckddf7 cpddf7 ccedf7 chedf7 ckedf7 cpedf7 ccfdf7 chfdf7 ckfdf7 cpfdf7 ccgdf7 chgdf7\n"
    "ckgdf7 cchdf7 chhdf7 ckhdf7 ccidf7 ckidf7 ccjdf7 ckjdf7 cckdf7 chkdf7 ccldf7 chldf7\n"
    "ccmdf7 chmdf7 ccndf7 chndf7 ccodf7 ccpdf7 chpdf7 chqdf7 chrdf7 chsdf7 chtdf7 chudf7\n"
    "chvdf7 chwdf7 chxdf7 cbaff7 ccaff7 cdaff7 chaff7 ckaff7 cpaff7 cbbff7 ccbff7 cdbff7\n"
    "chbff7 ckbff7 cpbff7 cbcff7 cccff7 cdcff7 chcff7 cpcff7 ccdff7 ckdff7 cpdff7 cceff7\n"
    "cheff7 ckeff7 cpeff7 ccfff7 chfff7 ckfff7 cpfff7 ccgff7 chgff7 ckgff7 cchff7 chhff7\n"
    "ckhff7 cciff7 ckiff7 ccjff7 ckjff7 cckff7 chkff7 cclff7 chlff7 ccmff7 chmff7 ccnff7\n"
    "chnff7 ccoff7 ccpff7 chpff7 chqff7 chrff7 chsff7 chtff7 chuff7 chvff7 chwff7 chxff7\n"
    "cpegf7 ckeif7 cbajf7 ccajf7 cdajf7 chajf7 ckajf7 cpajf7 cbbjf7 ccbjf7 cdbjf7 chbjf7\n"
    "ckbjf7 cpbjf7 cbcjf7 cccjf7 cdcjf7 chcjf7 cpcjf7 ccdjf7 ckdjf7 cpdjf7 ccejf7 chejf7\n"
    "ckejf7 cpejf7 ccfjf7 chfjf7 ckfjf7 cpfjf7 ccgjf7 chgjf7 ckgjf7 cchjf7 chhjf7 ckhjf7\n"
    "ccijf7 ckijf7 ccjjf7 ckjjf7 cckjf7 chkjf7 ccljf7 chljf7 ccmjf7 chmjf7 ccnjf7 chnjf7\n"
    "ccojf7 ccpjf7 chpjf7 chqjf7 chrjf7 chsjf7 chtjf7 chujf7 chvjf7 chwjf7 chxjf7 cbalf7\n"
    "ccalf7 cdalf7 chalf7 ckalf7 cpalf7 cbblf7 ccblf7 cdblf7 chblf7 ckblf7 cpblf7 cbclf7\n"
    "ccclf7 cdclf7 chclf7 cpclf7 ccdlf7 ckdlf7 cpdlf7 ccelf7 chelf7 ckelf7 cpelf7 ccflf7\n"
    "chflf7 ckflf7 cpflf7 ccglf7 chglf7 ckglf7 cchlf7 chhlf7 ckhlf7 ccilf7 ckilf7 ccjlf7\n"
    "ckjlf7 ccklf7 chklf7 ccllf7 chllf7 ccmlf7 chmlf7 ccnlf7 chnlf7 ccolf7 ccplf7 chplf7\n"
    "chqlf7 chrlf7 chslf7 chtlf7 chulf7 chvlf7 chwlf7 chxlf7 cbapf7 ccapf7 cdapf7 chapf7\n"
    "ckapf7 cpapf7 cbbpf7 ccbpf7 cdbpf7 chbpf7 ckbpf7 cpbpf7 cbcpf7 cccpf7 cdcpf7 chcpf7\n"
    "cpcpf7 ccdpf7 ckdpf7 cpdpf7 ccepf7 chepf7 ckepf7 cpepf7 ccfpf7 chfpf7 ckfpf7 cpfpf7\n"
    "ccgpf7 chgpf7 ckgpf7 cchpf7 chhpf7 ckhpf7 ccipf7 ckipf7 ccjpf7 ckjpf7 cckpf7 chkpf7\n"
    "cclpf7 chlpf7 ccmpf7 chmpf7 ccnpf7 chnpf7 ccopf7 ccppf7 chppf7 chqpf7 chrpf7 chspf7\n"
    "chtpf7 chupf7 chvpf7 chwpf7 chxpf7\n"
)

GROUPEE_NEUVE = (
    "-- Ajout : une ligne par patrouille au complet (ses 4 noms en vue), a la\n"
    "-- place de ses membres, en rouge : PATROUILLE, ou PATROUILLE 1, 2... de\n"
    "-- la plus proche a la plus lointaine quand plusieurs sont en vue (13\n"
    "-- Kirostas le 29/10). Chaque Kirosta compte dans la patrouille de son\n"
    "-- Grand (M.patrouilleGroupe, M:retenirPatrouille). Le jeu ne vise qu'au\n"
    "-- nom, la creature la plus proche (getEntityByName) : le clic sur une\n"
    "-- patrouille lointaine peut viser un Kirosta de la plus proche.\n"
    "-- 12/11 (Ludo) : les memes 4 noms sont aussi ceux de Kirostas ordinaires\n"
    "-- (meute des Profondeurs avec son Grand Kirosta). Un groupe n'est une\n"
    "-- patrouille que s'il a ete vu au complet (M.patrouillesVues, oublie quand\n"
    "-- plus aucun de ses membres n'est en vue) ; ses restants gardent alors leurs\n"
    "-- lignes (un membre tue). Les Kirostas d'un groupe jamais vu au complet ne\n"
    "-- sont ni affiches ni cibles par le ciblage auto (M.patrouilleAffichee).\n"
    "-- Correctif (18/11, Ludo : « la patrouille m'a trouve et elle n'est pas\n"
    "-- detectee ») : le tueur et l'epouvantable de la patrouille l'attaquaient\n"
    "-- sans leur Grand a 30 m (journal 08:17, coups de 1324 et 1214). Un\n"
    "-- Kirosta a moins de KIROSTA_PROCHE m du joueur est toujours affiche :\n"
    "-- patrouille ou meute ordinaire, il est sur lui. La cible d'une entite\n"
    "-- (P7) ne le dit pas : 0 aussi pour les creatures sans cible (/entites\n"
    "-- du 18/11 08:37).\n"
    "M.KIROSTA_PROCHE=40\n"
    "function M:kirostaProche(slot)\n"
    " local ok,px,py=pcall(getPlayerPos)\n"
    " if not ok or type(px)~='number' or type(py)~='number' then return false end\n"
    " local base='SERVER:Entities:E'..slot..':'\n"
    " local x=(tonumber(getDbProp(base..'P0')) or 0)/1000\n"
    " local y=(tonumber(getDbProp(base..'P1')) or 0)/1000\n"
    " if x==0 and y==0 then return false end\n"
    " return (x-px)*(x-px)+(y-py)*(y-py)<=M.KIROSTA_PROCHE*M.KIROSTA_PROCHE\n"
    "end\n"
    "function M:patrouilles(rows)\n"
    " local groupes,ordre={},{}\n"
    " for _,e in ipairs(rows) do\n"
    "  local r=rangPatrouille(e.name)\n"
    "  if r then\n"
    "   for _,s in ipairs(e.slots or {}) do\n"
    "    local g=(M.patrouilleGroupe or {})[s] or 0\n"
    "    if not groupes[g] then groupes[g]={};ordre[#ordre+1]=g end\n"
    "    groupes[g][r]=groupes[g][r] or {entree=e,slots={}}\n"
    "    local ms=groupes[g][r].slots;ms[#ms+1]=s\n"
    "   end\n"
    "  end\n"
    " end\n"
    " local lignes,pris={},{}\n"
    " local ok,px,py=pcall(getPlayerPos)\n"
    " if not ok or type(px)~='number' or type(py)~='number' then px,py=nil,nil end\n"
    " M.patrouillesVues=M.patrouillesVues or {}\n"
    " local enVue={}\n"
    " for _,g in ipairs(ordre) do\n"
    "  local m=groupes[g]\n"
    "  enVue[g]=true\n"
    "  if g~=0 and m[1] and m[2] and m[3] and m[4] then\n"
    "   M.patrouillesVues[g]=true\n"
    "   local membres,slots,best={},{},nil\n"
    "   for r=1,4 do\n"
    "    local c={}\n"
    "    for k,v in pairs(m[r].entree) do c[k]=v end\n"
    "    c.slots=m[r].slots;c.count=#m[r].slots;membres[r]=c\n"
    "    for _,s in ipairs(m[r].slots) do\n"
    "     slots[#slots+1]=s;pris[s]=true\n"
    "     local base='SERVER:Entities:E'..s..':'\n"
    "     local x=(tonumber(getDbProp(base..'P0')) or 0)/1000\n"
    "     local y=(tonumber(getDbProp(base..'P1')) or 0)/1000\n"
    "     if px and (x~=0 or y~=0) then\n"
    "      local d=(x-px)*(x-px)+(y-py)*(y-py)\n"
    "      if not best or d<best then best=d end\n"
    "     end\n"
    "    end\n"
    "   end\n"
    "   lignes[#lignes+1]={name='PATROUILLE',patrouille=membres,slots=slots,count=#slots,\n"
    "    key='patrouille:'..g,sheet='',rawSheet=0,reference={},kind='patrouille',dist=best or math.huge}\n"
    "  end\n"
    " end\n"
    " for g in pairs(M.patrouillesVues) do if not enVue[g] then M.patrouillesVues[g]=nil end end\n"
    " table.sort(lignes,function(a,b)\n"
    "  if a.dist~=b.dist then return a.dist<b.dist end\n"
    "  return a.key<b.key\n"
    " end)\n"
    " if #lignes>1 then for i,l in ipairs(lignes) do l.name='PATROUILLE '..i end end\n"
    " -- Les membres restants d'une patrouille deja vue au complet gardent leurs\n"
    " -- lignes ; les Kirostas des autres groupes sont caches.\n"
    " local vue,affiches={},{}\n"
    " for _,l in ipairs(lignes) do\n"
    "  vue[#vue+1]=l\n"
    "  for _,c in ipairs(l.patrouille) do affiches[c.key]=true end\n"
    " end\n"
    " for _,e in ipairs(rows) do\n"
    "  if rangPatrouille(e.name) then\n"
    "   local reste={}\n"
    "   for _,s in ipairs(e.slots or {}) do\n"
    "    local g=(M.patrouilleGroupe or {})[s] or 0\n"
    "    if not pris[s] and (M.patrouillesVues[g] or M:kirostaProche(s)) then reste[#reste+1]=s end\n"
    "   end\n"
    "   if #reste>0 then\n"
    "    local c={}\n"
    "    for k,v in pairs(e) do c[k]=v end\n"
    "    c.slots=reste;c.count=#reste;vue[#vue+1]=c;affiches[e.key]=true\n"
    "   end\n"
    "  else vue[#vue+1]=e end\n"
    " end\n"
    " M.patrouilleAffichee=affiches\n"
    " return vue\n"
    "end\n"
    "-- Ajout : ce que le ciblage auto peut viser, les lignes de M.rows sans les\n"
    "-- Kirostas caches par M:patrouilles (M:render passe avant M:autoTarget).\n"
    "function M:listeCiblable()\n"
    " local l={}\n"
    " for _,e in ipairs(M.rows or {}) do\n"
    "  if not rangPatrouille(e.name) or (M.patrouilleAffichee or {})[e.key] then l[#l+1]=e end\n"
    " end\n"
    " return l\n"
    "end\n"
    "-- Ajout : la signature du Grand Kirosta. Meme feuille pour un Kirosta de\n"
    "-- patrouille et un Kirosta d'un groupe ordinaire (ckfpf2 dans les deux cas,\n"
    "-- 29/10) ; seule la patrouille a un Grand Kirosta. Un Kirosta a 30 m au\n"
    "-- plus d'un Grand est retenu (par son numero d'entite), et le reste tant\n"
    "-- qu'il est en vue, meme apres la mort du Grand. Les autres ne sont pas\n"
    "-- affiches (M:scan). Chacun est rattache au Grand le plus proche, son\n"
    "-- numero d'entite dans M.patrouilleGroupe (une ligne par patrouille).\n"
    "function M:retenirPatrouille(selected,targetName)\n"
    " local presents,grands,gardes,groupe={},{},{},{}\n"
    " for slot=1,254 do\n"
    "  local plate=getUI('ui:interface:in_scene_entity_info_'..slot..':right:info0')\n"
    "  local name=plate and clean(plate.hardtext) or ''\n"
    "  if slot==selected and targetName~='' then name=targetName end\n"
    "  local r=rangPatrouille(name)\n"
    "  if r then\n"
    "   local base='SERVER:Entities:E'..slot..':'\n"
    "   local p={slot=slot,name=name:lower(),x=(tonumber(getDbProp(base..'P0')) or 0)/1000,\n"
    "    y=(tonumber(getDbProp(base..'P1')) or 0)/1000}\n"
    "   presents[slot]=p\n"
    "   if r==4 and (p.x~=0 or p.y~=0) then grands[#grands+1]=p end\n"
    "  end\n"
    " end\n"
    " for slot,p in pairs(presents) do\n"
    "  if (M.patrouilleSlots or {})[slot]==p.name then\n"
    "   gardes[slot]=p.name;groupe[slot]=(M.patrouilleGroupe or {})[slot]\n"
    "  elseif p.x~=0 or p.y~=0 then\n"
    "   local proche\n"
    "   for _,g in ipairs(grands) do\n"
    "    local dx,dy=p.x-g.x,p.y-g.y\n"
    "    local d=dx*dx+dy*dy\n"
    "    if d<=30*30 and (not proche or d<proche) then proche=d;gardes[slot]=p.name;groupe[slot]=g.slot end\n"
    "   end\n"
    "  end\n"
    " end\n"
    " M.patrouilleSlots=gardes;M.patrouilleGroupe=groupe\n"
    "end\n"
    "-- Ajout : Environs ne garde que les rois (feuille en 7) et les nommes (en 5)\n"
    "-- de la liste, plus la patrouille. Le jeu donne la force 7 a d'autres\n"
    "-- creatures (Gingo violent, Torbak imposant, 29/10) : PadUI les prenait\n"
    "-- pour des rois. Chaque feuille a son rang dans la liste (FEUILLES_RANG).\n"
    "local FEUILLES,FEUILLES_RANG={},{}\n"
    "for f in ([[\n" + FEUILLES_ROIS_NOMMES + "]]):gmatch('%S+') do\n"
    " FEUILLES[#FEUILLES+1]=f;FEUILLES_RANG[f]=#FEUILLES\n"
    "end\n"
    "-- Ajout : les rois et les nommes masques chez soi (bouton - d'une ligne\n"
    "-- d'Environs), un bit par feuille de la liste, 31 par nombre :\n"
    "-- UI:SAVE:PADUI:MOBS:MASQUE:<n>:B, garde dans la configuration du\n"
    "-- personnage. Le filtre Avec les masques les montre en gris, avec un +.\n"
    "local MASQUE='UI:SAVE:PADUI:MOBS:MASQUE:'\n"
    "function M:estMasque(i)\n"
    " local v=math.floor(db(MASQUE..((i-1)//31)..':B'))\n"
    " return (v>>((i-1)%31))&1==1\n"
    "end\n"
    "function M:poserMasque(i,oui)\n"
    " local k=MASQUE..((i-1)//31)..':B'\n"
    " local v=math.floor(db(k));local b=1<<((i-1)%31)\n"
    " local n=oui and (v|b) or (v&~b)\n"
    " if n~=v then setDbProp(k,n) end\n"
    "end\n"
    "-- Un roi a plusieurs feuilles (une par region, la 5e lettre) : on masque\n"
    "-- ou reaffiche toutes celles du meme nom de feuille.\n"
    "function M:masquer(index)\n"
    " local entry=(M.vue or M.rows or {})[(M.page or 0)*SIZE+index+1]\n"
    " local i=entry and entry.reference and entry.reference.index\n"
    " if not i then return end\n"
    " local f=FEUILLES[i];local groupe=f:sub(1,4)..f:sub(6)\n"
    " local oui=not M:estMasque(i)\n"
    " for j,g in ipairs(FEUILLES) do\n"
    "  if g:sub(1,4)..g:sub(6)==groupe then M:poserMasque(j,oui) end\n"
    " end\n"
    " M:scan();M:render()\n"
    "end\n"
    "-- Ajout : un roi ou un nomme est reconnu a son nom (catalogue de la\n"
    "-- guilde, avec ses feuilles). Le jeu n'ecrit jamais la feuille d'une\n"
    "-- creature dans SERVER:Entities:E<n>:P4 (network_connection.cpp) : seule\n"
    "-- la cible donne la sienne (getTargetSheet), et une creature hors catalogue\n"
    "-- n'est retenue que si sa feuille, vue en cible, est dans la liste.\n"
    "function M:referenceListe(name,feuille)\n"
    " if rangPatrouille(name) then return {kind='named'} end\n"
    " local ref=M:catalogReference(name)\n"
    " local appris=M.byName and M.byName[name]\n"
    " if not feuille or feuille=='' then feuille=appris and appris.sheet or '' end\n"
    " local i=FEUILLES_RANG[(feuille:gsub('%.creature$',''))]\n"
    " if ref then\n"
    "  for _,f in ipairs(ref.sheets or {}) do i=i or FEUILLES_RANG[f] end\n"
    " elseif not i then return nil end\n"
    " local masque=i~=nil and M:estMasque(i)\n"
    " if masque and db('UI:SAVE:PADUI:MOBS:FILTER')~=1 then return nil end\n"
    " local kind=ref and ref.kind or (FEUILLES[i]:sub(-1)=='7' and 'boss' or 'named')\n"
    " ref=ref or {}\n"
    " return {level=ref.level,force=ref.force or (kind=='boss' and 7 or 6),kind=kind,index=i,masque=masque}\n"
    "end\n")
PATROUILLE_ENVIRONS = [
    # Environs : le bouton - / + d'une ligne (masquer chez soi), seulement
    # pour un roi ou un nomme de la liste.
    ("   -- Ajout : le bouton d'equipe seulement en equipe.\n",
     "   -- Ajout : - masque ce roi ou ce nomme chez soi, + le reaffiche.\n"
     "   local mq=entry.reference~=nil and entry.reference.index~=nil\n"
     "   for _,id in ipairs({'mq_back','mq_text','mq'}) do\n"
     "    local b=getUI(ROOT..':content:row'..index..':'..id);if b and b.active~=mq then b.active=mq end\n"
     "   end\n"
     "   if mq then text('row'..index..':mq_text',entry.reference.masque and '+' or '-') end\n"
     "   -- Ajout : le bouton d'equipe seulement en equipe.\n", 1),
    # Le 2e filtre (le meme que le 1er) devient : avec les masques.
    ("filters={'Nommés + boss','Nommés + boss','Boss uniquement'}",
     "filters={'Nommés + boss','Avec les masqués','Boss uniquement'}", 1),
    ("filters={'Named + bosses','Named + bosses','Bosses only'}",
     "filters={'Named + bosses','With hidden ones','Bosses only'}", 1),
    ("filters={'Named + Bosse','Named + Bosse','Nur Bosse'}",
     "filters={'Named + Bosse','Mit ausgeblendeten','Nur Bosse'}", 1),
    # Environs : la liste des rois et des nommes (M:referenceListe).
    ("  local reference=M:reference(name)\n",
     "  local reference=M:referenceListe(name,slot==selected and targetSheet or nil)\n", 1),
    # Les Kirostas retenus seuls (signature du Grand, M:retenirPatrouille).
    (" for slot=1,254 do\n  local base='SERVER:Entities:E'..slot..':'\n  local nameId=db(base..'P6')\n",
     " M:retenirPatrouille(selected,targetName)\n"
     " for slot=1,254 do\n  local base='SERVER:Entities:E'..slot..':'\n  local nameId=db(base..'P6')\n", 1),
    ("  if name~='' and name:sub(1,1)~='#' and not name:find('_',1,true) and M:allowsReference(reference) then\n",
     "  if name~='' and name:sub(1,1)~='#' and not name:find('_',1,true) and M:allowsReference(reference)\n"
     "   and (not rangPatrouille(name) or (M.patrouilleSlots or {})[slot] or M:kirostaProche(slot)) then\n", 1),
    # La ligne PATROUILLE a la place des 4 (M.vue : ce qui est affiche).
    (" local pages=math.max(1,math.ceil(#rows/SIZE))\n",
     " -- Ajout : une ligne par patrouille au complet, a la place de ses 4.\n"
     " rows=M:patrouilles(rows)\n"
     " M.vue=rows\n"
     " local pages=math.max(1,math.ceil(#rows/SIZE))\n", 1),
    (" if M:patrouilleGroupee() then resume='PATROUILLE — '..resume end\n", "", 1),
    ("   text('row'..index..':count',tostring(entry.count))\n",
     "   text('row'..index..':count',entry.patrouille and '' or tostring(entry.count))\n"
     "   -- Ajout : PATROUILLE en rouge, les autres noms de leur couleur.\n"
     "   local nom=getUI(ROOT..':content:row'..index..':name')\n"
     "   if nom then\n"
     "    M.couleurNom=M.couleurNom or nom.color\n"
     "    local c=entry.patrouille and '255 60 60 255'\n"
     "     or (entry.reference and entry.reference.masque and '130 130 130 255') or M.couleurNom\n"
     "    if c and nom.color~=c then nom.color=c end\n"
     "   end\n", 1),
    ("(M.rows or {})[(M.page or 0)*SIZE+index+1]", "(M.vue or M.rows or {})[(M.page or 0)*SIZE+index+1]", 2),
    ("(M.rows or {})[(M.page or 0)*SIZE+i+1]", "(M.vue or M.rows or {})[(M.page or 0)*SIZE+i+1]", 1),
    (" if not entry or not entry.name or entry.name=='' then return end\n M:aim(entry)\nend\n",
     " if not entry or not entry.name or entry.name=='' then return end\n"
     " -- Ajout : la ligne PATROUILLE vise le premier encore en vie, dans l'ordre.\n"
     " if entry.patrouille then\n"
     "  local suivant\n"
     "  for _,e in ipairs(entry.patrouille) do\n"
     "   if not (M.patrouilleMorts or {})[(e.name or ''):lower()] then suivant=e;break end\n"
     "  end\n"
     "  entry=suivant or entry.patrouille[1]\n"
     "  if not entry then return end\n"
     " end\n"
     " M:aim(entry)\nend\n", 1),
    (" local parts={quoi..entry.name,'niv '..(entry.level and tostring(entry.level) or '?')}\n",
     " local parts=entry.patrouille and {'patrouille de Kirosta'}\n"
     "  or {quoi..entry.name,'niv '..(entry.level and tostring(entry.level) or '?')}\n", 1),
    # 12/11 : le ciblage auto ne vise pas les Kirostas caches (M:listeCiblable).
    ("function M:autoTarget()\n local present,new={},nil\n for _,entry in ipairs(M.rows or {}) do\n",
     "function M:autoTarget()\n local present,new={},nil\n"
     " -- Ajout : sans les Kirostas hors patrouille, caches dans la liste.\n"
     " local liste=M:listeCiblable()\n"
     " for _,entry in ipairs(liste) do\n", 1),
    ("  new=M.rows and M.rows[1]\n", "  new=liste[1]\n", 1),
]


# La saisie du chat de PadUI (padui_chat_edit) : sous la zone ou l'on ecrit,
# une 2e zone "ebh" ou le jeu ecrit en transparence l'aide des commandes
# (SearchCommand:write_command_help, search_command.lua). Elle se declenche
# des qu'un / est tape, meme au milieu d'une phrase, et double le texte
# (capture de Ludo du 31/10) : cachee.
AIDE_CHAT = ('id="ebh" posref="TL TL" x="4" y="-4" child_resize_h="true"',
             'id="ebh" active="false" posref="TL TL" x="4" y="-4" child_resize_h="true"')


def aide_chat_cachee(fichiers):
    """interaction.xml : l'aide des commandes en fond de la saisie du chat
    cachee ; rien si la ligne n'y est pas une seule fois."""
    texte = fichiers.get("interaction.xml")
    if isinstance(texte, str) and texte.count(AIDE_CHAT[0]) == 1:
        fichiers["interaction.xml"] = texte.replace(*AIDE_CHAT)


# Barre d'objets rapide (31/10, Ludo) : une icone glissee sur une autre case
# de la barre y passe, ou les deux s'echangent. Pas quand la barre est
# verrouillee. Lachee ailleurs, rien : la case n'a pas d'ondrag, le jeu ne
# commence aucun glisser d'inventaire et inv_drop ne fait rien
# (CHandlerInvDropTo, inventory_manager.cpp).
GLISSER_OBJETS = [
    ("function Q:canDrop(slot, sourceId)\n",
     "-- Ajout : ranger la barre a la souris (Q:swap).\n"
     "function Q:barSlot(sourceId)\n"
     " return slotNumber(tostring(sourceId):match(\"^\"..ROOT..\":content:item(%d+)$\"))\n"
     "end\n"
     "function Q:canSwap(a,b)\n"
     " a,b=slotNumber(a),slotNumber(b)\n"
     " local window=getUI(ROOT)\n"
     " if not a or not b or a==b or (window and window.locked==true) then return false end\n"
     " return db(SAVE..a..\":SHEET\")~=0\n"
     "end\n"
     "function Q:swap(a,b)\n"
     " local champs={\"INDEX\"}\n"
     " for _,field in ipairs(FIELDS) do champs[#champs+1]=field end\n"
     " for _,field in ipairs(champs) do\n"
     "  local va,vb=db(SAVE..a..\":\"..field),db(SAVE..b..\":\"..field)\n"
     "  setDbProp(SAVE..a..\":\"..field,vb);setDbProp(SAVE..b..\":\"..field,va)\n"
     " end\n"
     " Q.lastRefresh=nil;Q:update()\n"
     "end\n"
     "function Q:canDrop(slot, sourceId)\n"),
    (" if caller then caller.can_drop = fromBag ~= nil and slotNumber(slot) ~= nil and Q:sourceIndex(getUI(sourceId)) ~= nil end\n",
     " -- Ajout : une case de la barre glissee sur une autre.\n"
     " local depuis=Q:barSlot(sourceId)\n"
     " if depuis then\n"
     "  if caller then caller.can_drop=Q:canSwap(depuis,slot) end\n"
     "  return\n"
     " end\n"
     " if caller then caller.can_drop = fromBag ~= nil and slotNumber(slot) ~= nil and Q:sourceIndex(getUI(sourceId)) ~= nil end\n"),
    ("function Q:drop(slot, sourceId)\n",
     "function Q:drop(slot, sourceId)\n"
     " -- Ajout : une case de la barre glissee sur une autre.\n"
     " local depuis=Q:barSlot(sourceId)\n"
     " if depuis then\n"
     "  if Q:canSwap(depuis,slot) then Q:swap(depuis,slot) end\n"
     "  return\n"
     " end\n"),
]
GLISSER_CASES = re.compile(r'(value="UI:TEMP:PADUI:ITEMS:\d+" )dragable="false"')


def barre_objets_glisser(fichiers):
    """padui_items.lua et interaction.xml : les icones de la barre d'objets
    se rangent a la souris ; tout ou rien (barre absente : rien)."""
    lua, xml = fichiers.get("padui_items.lua"), fichiers.get("interaction.xml")
    if not isinstance(lua, str) or not isinstance(xml, str):
        return
    if not all(lua.count(a) == 1 for a, _b in GLISSER_OBJETS):
        return
    cases = len(GLISSER_CASES.findall(xml))
    if cases != len(re.findall(r'value="UI:TEMP:PADUI:ITEMS:\d+"', xml)) or not cases:
        return
    for a, b in GLISSER_OBJETS:
        lua = lua.replace(a, b)
    fichiers["padui_items.lua"] = lua
    fichiers["interaction.xml"] = GLISSER_CASES.sub(r'\1dragable="true"', xml)


# Messages prives (31/10, Ludo) : le clic droit sur l'en-tete (le pseudo)
# propose aussi "Ajouter aux amis". Le jeu le fait par add_teller_to_friend_list,
# qui cherche l'interlocuteur dans la fenetre de son appelant
# (getFreeTellerName, chat_window.cpp) ; une ligne de menu n'y est pas : on
# retient la fenetre a l'ouverture du menu (PadUIMP:menu) et l'on passe par
# son bouton new_friend. Rien pour une fenetre d'ami (pas un free teller).
AMI_MP_MENU = ('group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_chat_box_menu"',
               'group_onclick_r="lua" group_params_r="PadUIMP:menu(\'#id\')"')
AMI_MP_TETES = ("game:closeTellHeader('#id') if PadUIMP then PadUIMP:connu('#id') end\" sizeref=\"w\" ",
                "game:openTellHeader('#id') if PadUIMP then PadUIMP:connu('#id') end\" sizeref=\"w\" ")
AMI_MP_XML = ('  <group type="menu" id="base_chat_box_menu" extends="base_menu_with_color">\n'
              '    <separator />\n'
              '  </group>\n')
AMI_MP_XML_NEUF = AMI_MP_XML + (
    '  <group type="menu" id="padui_mp_menu" extends="base_chat_box_menu">\n'
    '    <action id="padui_ami" name="uiAddTellerToFriends" handler="lua" params="PadUIMP:ami()" />\n'
    '    <action id="padui_equipe" name="uimGcmInvit" handler="lua" params="PadUIMP:inviter()" />\n'
    '  </group>\n')
# Invitation d'equipe (23/11, Ludo). /invite <nom>, comme game:teamInvite du
# jeu (bouton de la liste d'amis). Dans un message prive : le titre de sa
# fenetre est le nom. Au clic droit d'un message du chat : le jeu ne donne
# pas le nom de l'auteur au Lua (getSelectedPlayerName, chat_text_manager.cpp,
# n'est pas expose) ; on passe par "Envoyer un message" (enter_tell
# from_chat_message), qui le connait et ecarte deja les PNJ et soi-meme : il
# ouvre la fenetre privee free_chat_<nom> (titre = nom). Les fenetres privees
# ouvertes sont cachees le temps de l'appel pour reconnaitre la sienne ; elle
# est refermee si elle ne l'etait pas, et tout est remis comme avant dans le
# meme appel (rien n'est dessine entre deux).
# PIEGE (plantage du 23/11) : ne JAMAIS parcourir les enfants de ui:interface
# (getGroup) : l'un d'eux est d'une classe inconnue du Lua, lire une de ses
# proprietes (meme id) dereference un pointeur nul (CReflectableLuaRef::getProp)
# et fait planter le client, pcall n'y peut rien. Seules les fenetres connues
# par leur id (PadUIMP.ids) sont lues, par getUI. Toute fenetre privee passe
# par createFreeTeller, qui l'ouvre (open) a sa creation, et enter_tell la
# rouvre : le on_open du modele (AMI_MP_OUVERTURE) la fait connaitre.
INVITER_LUA = (
    "-- Ajout (23/11) : Invitation equipe, dans le menu d'un message prive et\n"
    "-- au clic droit d'un message du chat. Jamais de parcours de ui:interface\n"
    "-- (un de ses enfants fait planter le jeu) : seulement les fenetres connues.\n"
    "function PadUIMP:inviter()\n"
    " local w=self.menuId and getUI('ui:interface:'..self.menuId)\n"
    " if w and w.title~='' then runAH(nil,'talk','mode=0|text=/invite '..w.title) end\n"
    "end\n"
    "function PadUIChatInviter()\n"
    " local caller,avant,nom=getUICaller(),{},nil\n"
    " for id in pairs(PadUIMP.ids) do\n"
    "  local g=getUI('ui:interface:'..id)\n"
    "  if not g then PadUIMP.ids[id]=nil\n"
    "  elseif g.active then avant[id]=g.opened;g.active=false end\n"
    " end\n"
    " local ok=pcall(runAH,caller,'enter_tell','from_chat_message')\n"
    " for id in pairs(PadUIMP.ids) do\n"
    "  local g=getUI('ui:interface:'..id)\n"
    "  if g and avant[id]~=nil then\n"
    "   if g.active then nom=g.title;pcall(resetCaptureKeyboard) end\n"
    "   g.active=true;g.opened=avant[id]\n"
    "  elseif g and g.active then\n"
    "   nom=g.title;g.active=false;pcall(resetCaptureKeyboard)\n"
    "  end\n"
    " end\n"
    " if ok and nom and nom~='' then runAH(nil,'talk','mode=0|text=/invite '..nom) end\n"
    "end\n")
# Le modele des fenetres privees : chaque ouverture (open, meme deja ouverte)
# la fait connaitre de PadUIMP.
AMI_MP_OUVERTURE = ('title="#title" resizer="true" openable="true" opened="true" ',
                    'title="#title" resizer="true" openable="true" opened="true" '
                    'on_open="lua" on_open_params="if PadUIMP then PadUIMP:connu(\'#id\') end" ')
# Et sa ligne dans le menu d'un message du chat (patch du jeu du 22/11),
# apres Ajouter aux amis.
CHAT_EQUIPE = ('    <action id="add_friend"\n'
               '        name="uimGcmAddToFriendList"\n'
               '        handler="chat_add_friend"\n'
               '        params="from_modal" />\n',
               '    <action id="add_friend"\n'
               '        name="uimGcmAddToFriendList"\n'
               '        handler="chat_add_friend"\n'
               '        params="from_modal" />\n'
               '    <action id="padui_equipe" name="uimGcmInvit" handler="lua" params="PadUIChatInviter()" />\n')
AMI_MP_LUA = ("function PadUIMP:connu(id) self.ids[id]=true end\n",
              "function PadUIMP:connu(id) self.ids[id]=true end\n"
              "-- Ajout : clic droit sur l'en-tete, le menu du jeu et Ajouter aux amis.\n"
              "function PadUIMP:menu(id)\n"
              " self.menuId=id\n"
              " runAH(getUICaller(),'active_menu','menu=ui:interface:padui_mp_menu')\n"
              "end\n"
              "function PadUIMP:ami()\n"
              " local b=self.menuId and getUI('ui:interface:'..self.menuId..':header_opened:new_friend')\n"
              " if b then runAH(b,'add_teller_to_friend_list','') end\n"
              "end\n" + INVITER_LUA)


def ami_message_prive(fichiers):
    """interaction.xml et padui_settings.lua : Ajouter aux amis au clic droit
    sur l'en-tete d'un message prive ; tout ou rien."""
    xml, lua = fichiers.get("interaction.xml"), fichiers.get("padui_settings.lua")
    if not isinstance(xml, str) or not isinstance(lua, str):
        return
    if lua.count(AMI_MP_LUA[0]) != 1 or xml.count(AMI_MP_XML) != 1:
        return
    if not all(xml.count(tete + AMI_MP_MENU[0]) == 1 for tete in AMI_MP_TETES):
        return
    if xml.count(AMI_MP_OUVERTURE[0]) != 1:
        return
    xml = xml.replace(*AMI_MP_OUVERTURE)
    for tete in AMI_MP_TETES:
        xml = xml.replace(tete + AMI_MP_MENU[0], tete + AMI_MP_MENU[1])
    xml = xml.replace(AMI_MP_XML, AMI_MP_XML_NEUF)
    # Invitation equipe au clic droit d'un message du chat (si le menu du
    # patch du 22/11 est la).
    if xml.count(CHAT_EQUIPE[0]) == 1:
        xml = xml.replace(*CHAT_EQUIPE)
    fichiers["interaction.xml"] = xml
    fichiers["padui_settings.lua"] = lua.replace(*AMI_MP_LUA)


# Equipe compacte (01/11, Ludo) : la vie, la seve et l'endurance l'une sous
# l'autre, chacune comme la vie (pleine largeur, meme hauteur, meme taille de
# texte, le pourcentage seul ; taille 8 depuis le 01/11 soir, 10 debordait
# d'une jauge collee sur l'autre) ; la carte passe de 34 a 39 px de haut (jauges
# de 8 px collees depuis le 01/11 soir ; avant 10 px, 1 px d'ecart, carte de 47). Sous la
# poignee de deplacement (meme colonne, 2 px plus bas ; avant le 01/11 soir :
# sur la ligne du nom), un bouton message prive : enter_tell player=<nom>, l'action de
# /tell et de "Parler" sur la cible (CHandlerContextTalk), qui ouvre la
# fenetre privee. Declare apres les boutons de ciblage : le jeu donne le clic
# au dernier a profondeur egale (CWidgetManager). Rien sur sa propre carte.
EQUIPE_LIGNE = [
    ("local BASE_FONT = {name=11, status=10, hp_text=10, sap_text=9, sta_text=9}\n",
     "local BASE_FONT = {name=11, status=10, hp_text=8, sap_text=8, sta_text=8}\n"),
    ("  a[#a+1] = '</group><group id=\"content\" w=\"0\" h=\"0\" /></group><tree node=\"'..id..'\" />'\n",
     "  -- Ajout : le bouton message prive, apres les boutons de ciblage.\n"
     "  a[#a+1] = '<ctrl type=\"button\" id=\"tell_button\" posref=\"TL TL\" x=\"0\" y=\"0\" w=\"16\" h=\"12\" button_type=\"push_button\" scale=\"true\" tx_normal=\"contact_chat.tga\" tx_pushed=\"contact_chat.tga\" tx_over=\"contact_chat.tga\" color=\"220 220 205 255\" col_pushed=\"255 255 255 255\" col_over=\"255 255 255 255\" global_color_normal=\"false\" global_color_pushed=\"false\" global_color_over=\"false\" onclick_l=\"lua\" params_l=\"RyzomTeamUI:tell('..i..')\" />'\n"
     "  a[#a+1] = '</group><group id=\"content\" w=\"0\" h=\"0\" /></group><tree node=\"'..id..'\" />'\n"),
    # Depuis la reprise de PadUI-Public (06/11) : references par chemin
    # (ref), comme les autres elements de la carte ; rien si l'element manque.
    ("  for _,part in ipairs(GRIP_HEADS) do v.nodes['grip_'..part]=ref(path..':header_opened:grip_'..part) end\n",
     "  -- Ajout : absent d'une interface chargee avant la mise a jour : rien.\n"
     "  v.nodes.tell_button=ui(path..':header_opened:tell_button') and ref(path..':header_opened:tell_button') or nil\n"
     "  for _,part in ipairs(GRIP_HEADS) do v.nodes['grip_'..part]=ref(path..':header_opened:grip_'..part) end\n"),
    (" T.cellW,T.cellH,T.gap=px(200),px(34),px(2)\n",
     " T.cellW,T.cellH,T.gap=px(200),px(39),px(2)\n"),
    (" T.hpW=T.cellW-px(12);T.halfW=math.floor((T.hpW-px(4))/2)\n",
     " T.hpW=T.cellW-px(12);T.halfW=math.floor((T.hpW-px(4))/2)\n"
     " -- Ajout : trois jauges l'une sous l'autre, avant la colonne de la\n"
     " -- poignee (T:inputGeometry) ; le bouton message prive sous la poignee.\n"
     " T.gripS=math.max(14,round(14*T.scale))\n"
     " T.tellW=px(16);T.tellX=T.cellW-T.gripS-4+math.floor((T.gripS-T.tellW)/2)\n"
     " T.barW=T.tellX-px(3)-px(8)\n"),
    ("   local width=score=='hp' and T.hpW or T.halfW\n"
     "   local x=score=='sta' and px(12)+T.halfW or px(8)\n"
     "   for _,suffix in ipairs({'_back','_fill'}) do\n"
     "    put(v,score..suffix,'x',x);put(v,score..suffix,'y',score=='hp' and -px(13) or -px(23));put(v,score..suffix,'h',px(10))\n"
     "   end\n"
     "   put(v,score..'_back','w',width)\n"
     "  end\n",
     "   local width=T.barW\n"
     "   local y=-px(13+8*((score=='hp' and 0) or (score=='sap' and 1) or 2))\n"
     "   for _,suffix in ipairs({'_back','_fill'}) do\n"
     "    put(v,score..suffix,'x',px(8));put(v,score..suffix,'y',y);put(v,score..suffix,'h',px(8))\n"
     "   end\n"
     "   put(v,score..'_back','w',width)\n"
     "  end\n"
     "  put(v,'tell_button','x',T.tellX);put(v,'tell_button','y',-(4+T.gripS+px(2)))\n"
     "  put(v,'tell_button','w',T.tellW);put(v,'tell_button','h',px(12))\n"),
    ("    local width=score=='hp' and T.hpW or T.halfW\n"
     "    local prefix=score=='hp' and '' or tr[score=='sap' and 'sap' or 'stamina']\n",
     "    local width=T.barW\n"
     "    local prefix=''\n"),
    ("   for _,id in ipairs({'target_button','target_top','target_bottom','target_rim'}) do put(v,id,'tooltip',m.name) end\n",
     "   for _,id in ipairs({'target_button','target_top','target_bottom','target_rim'}) do put(v,id,'tooltip',m.name) end\n"
     "   put(v,'tell_button','active',not m.self)\n"
     "   put(v,'tell_button','tooltip','MP : '..m.name)\n"),
    ("function T:render(ownName)\n",
     "-- Ajout : le bouton message prive d'une carte.\n"
     "function T:tell(slot)\n"
     " local v=T.cards[tonumber(slot)];local m=v and v.member\n"
     " if m and not m.self and m.name and m.name~='' then runAH(nil,'enter_tell','player='..m.name) end\n"
     "end\n"
     "function T:render(ownName)\n"),
]


# Equipe compacte (01/11, Ludo) : le membre cible mieux marque. Un cadre dore
# de 2 px autour de sa carte (par-dessus les jauges) et un fond dore sombre,
# en plus de la barre jaune a gauche et du nom en jaune. Apres EQUIPE_LIGNE.
CADRE_EQUIPE = ("sel_t", "sel_b", "sel_l", "sel_r")
EQUIPE_SELECTION = [
    ("  bitmap('sta_fill',104,-23,92,10,'100 45 105 255')\n",
     "  bitmap('sta_fill',104,-23,92,10,'100 45 105 255')\n"
     "  -- Ajout : le cadre du membre cible (T:geometry, T:render).\n"
     "  for _,bord in ipairs({'sel_t','sel_b','sel_l','sel_r'}) do bitmap(bord,0,0,1,1,'255 215 110 255') end\n"),
    ("  v.nodes.tell_button=ui(path..':header_opened:tell_button') and ref(path..':header_opened:tell_button') or nil\n",
     "  v.nodes.tell_button=ui(path..':header_opened:tell_button') and ref(path..':header_opened:tell_button') or nil\n"
     "  for _,bord in ipairs({'sel_t','sel_b','sel_l','sel_r'}) do\n"
     "   local chemin=path..':header_opened:'..bord;v.nodes[bord]=ui(chemin) and ref(chemin) or nil\n"
     "  end\n"),
    ("  put(v,'tell_button','w',T.tellW);put(v,'tell_button','h',px(12))\n",
     "  put(v,'tell_button','w',T.tellW);put(v,'tell_button','h',px(12))\n"
     "  local e=math.max(2,px(2))\n"
     "  for bord,r in pairs({sel_t={0,0,T.cellW,e},sel_b={0,-(T.cellH-e),T.cellW,e},\n"
     "   sel_l={0,0,e,T.cellH},sel_r={T.cellW-e,0,e,T.cellH}}) do\n"
     "   put(v,bord,'x',r[1]);put(v,bord,'y',r[2]);put(v,bord,'w',r[3]);put(v,bord,'h',r[4])\n"
     "  end\n"),
    ("   put(v,'selected','active',selected);put(v,'self_marker','active',m.self)\n",
     "   put(v,'selected','active',selected);put(v,'self_marker','active',m.self)\n"
     "   for _,bord in ipairs({'sel_t','sel_b','sel_l','sel_r'}) do put(v,bord,'active',selected) end\n"),
    ("   put(v,'background','color',color(m.self and '16 43 55 255' or (m.present and '12 18 24 255' or '18 18 18 255')))\n",
     "   put(v,'background','color',color(selected and '58 46 12 255' or (m.self and '16 43 55 255' or (m.present and '12 18 24 255' or '18 18 18 255'))))\n"),
]


# Fenetre Joueur (01/11, Ludo) : la seve et l'endurance chacune sur sa ligne,
# pleine largeur comme la vie et la concentration (avant : cote a cote, a
# demi-largeur). Deux variantes : avec le zoom Personnage (largeurs lues dans
# W_FULL / W_HALF, hauteur de base pour le zoom) ou sans (largeurs fixes).
JOUEUR_ZOOM = [
    ("player.xml", 'id="jsap" text="Sève" x="5" y="-16" w="92" wvar="UI:VARIABLES:PADUI:PLAYER:W_HALF"',
     'id="jsap" text="Sève" x="5" y="-16" w="188" wvar="UI:VARIABLES:PADUI:PLAYER:W_FULL"'),
    ("player.xml", 'id="jsta" text="Endu" x="101" y="-16" w="92" wvar="UI:VARIABLES:PADUI:PLAYER:W_HALF"',
     'id="jsta" text="Endu" x="5" y="-32" w="188" wvar="UI:VARIABLES:PADUI:PLAYER:W_FULL"'),
    ("player.lua",
     "    if getDbProp('UI:SAVE:PLAYER:DISP_SAP') == 1 or getDbProp('UI:SAVE:PLAYER:DISP_STA') == 1 then rows = rows + 1 end\n",
     "    -- Ajout : seve et endurance chacune sur sa ligne.\n"
     "    if getDbProp('UI:SAVE:PLAYER:DISP_SAP') == 1 then rows = rows + 1 end\n"
     "    if getDbProp('UI:SAVE:PLAYER:DISP_STA') == 1 then rows = rows + 1 end\n"),
    ("player.lua",
     "    place(ui.jsap, x0, -row, half)\n"
     "    place(ui.jsta, x0 + half + zround(4 * k), -row, half)\n"
     "    ui.b_sap.y = -row; ui.b_sta.y = -row\n"
     "    if middle then height = height + row end\n",
     "    -- Ajout : seve et endurance chacune sur sa ligne, pleine largeur, comme la vie.\n"
     "    if sap then place(ui.jsap, x0, -height, full); ui.b_sap.y = -height; height = height + row end\n"
     "    if sta then place(ui.jsta, x0, -height, full); ui.b_sta.y = -height; height = height + row end\n"),
]
JOUEUR_SIMPLE = [
    ("player.xml", 'id="jsap" text="S" x="5" y="-16" w="92"', 'id="jsap" text="S" x="5" y="-16" w="188"'),
    ("player.xml", 'id="jsta" text="A" x="101" y="-16" w="92"', 'id="jsta" text="A" x="5" y="-32" w="188"'),
    ("player.lua",
     "    place(ui.jsap, 5, -16, 92)\n"
     "    place(ui.jsta, 101, -16, 92)\n"
     "    if middle then height = height + 16 end\n",
     "    -- Ajout : seve et endurance chacune sur sa ligne, pleine largeur, comme la vie.\n"
     "    if sap then place(ui.jsap, 5, -height, 188); height = height + 16 end\n"
     "    if sta then place(ui.jsta, 5, -height, 188); height = height + 16 end\n"),
]


def joueur_jauges_lignes(fichiers):
    """player.xml et player.lua : seve et endurance sur une ligne chacune ;
    la variante qui correspond aux fichiers, tout ou rien."""
    textes = {}
    for nom in ("player.xml", "player.lua"):
        texte = fichiers.get(nom)
        if isinstance(texte, bytes):
            texte = texte.decode("utf-8")
        if not isinstance(texte, str):
            return
        textes[nom] = texte
    for paires in (JOUEUR_ZOOM, JOUEUR_SIMPLE):
        if all(textes[nom].count(a) == 1 for nom, a, _b in paires):
            for nom, a, b in paires:
                textes[nom] = textes[nom].replace(a, b)
            fichiers.update(textes)
            return


# Reglages PadUI, page Fenetres (01/11, Ludo) : la partie Equipe, descendue
# pour les cases des mods, mettait les boutons du tri (Nom, PV, PV manquants)
# a 386 px dans une page de 384 : le groupe les decoupait (makeNewClip), on
# ne voyait que "Tri de l'equipe". La page passe a 420 (fenetre de 540, la
# ligne "Modifications enregistrees" reste dessous). Et le clic droit d'une
# carte d'equipe propose "Quitter l'equipe" : quit_team du jeu, celui du menu
# du canal Equipe, qui envoie TEAM:LEAVE.
# 27/11 : 456, pour la ligne des deux cases de Zig Rappel (Equipe 36 px plus bas).
PAGE_FENETRES = ('<group id="page1" w="342" h="384" x="8" y="-44" posref="TL TL" active="false">',
                 '<group id="page1" w="342" h="456" x="8" y="-44" posref="TL TL" active="false">')
QUITTER_EQUIPE = (
    "    <action id=\"kick\" name=\"uimDismiss\" handler=\"lua\" params=\"RyzomTeamUI:menuAction('kick')\" icon=\"r2ed_kicked_char.tga\" />\n",
    "    <action id=\"kick\" name=\"uimDismiss\" handler=\"lua\" params=\"RyzomTeamUI:menuAction('kick')\" icon=\"r2ed_kicked_char.tga\" />\n"
    "    <action id=\"quit\" name=\"uimQuitTeam\" handler=\"quit_team\" params=\"\" icon=\"w_answer_16_cancel.tga\" />\n")


def reglages_et_equipe(fichiers):
    """interaction.xml : la page Fenetres des reglages a la hauteur de ses
    boutons, et Quitter l'equipe au clic droit ; chacun si sa ligne y est
    une seule fois."""
    texte = fichiers.get("interaction.xml")
    if not isinstance(texte, str):
        return
    for a, b in (PAGE_FENETRES, QUITTER_EQUIPE):
        if texte.count(a) == 1:
            texte = texte.replace(a, b)
    fichiers["interaction.xml"] = texte


# Carte (01/11, Ludo, pour Yzatis) : "Tout afficher" coche = seulement les
# drapeaux du joueur. Les drapeaux partages et les spots ZyRoom (s=true) sont
# des points PadUI poses sur la carte : des boutons qui prennent le clic
# (CGroupMap::createArkPointButton, aucune propriete Lua ne les rend
# transparents), on ne pouvait ni poser ni viser un drapeau dessous.
MOBMAP_TOUT = [
    ("-- - Les drapeaux partages par Xiom (s=true, ajoutes par l'installateur sauf\n"
     "--   doublons) n'existent pas dans le jeu du joueur : PadUI les pose aussi\n"
     "--   quand la carte est normale ou \"Tout afficher\" cochee.\n",
     "-- - Les drapeaux partages par Xiom (s=true, ajoutes par l'installateur sauf\n"
     "--   doublons) n'existent pas dans le jeu du joueur : PadUI les pose aussi\n"
     "--   quand la carte est normale. \"Tout afficher\" cochee : seulement les\n"
     "--   drapeaux du joueur (les points PadUI prennent le clic : on ne pouvait\n"
     "--   ni poser ni viser un drapeau dessous).\n"),
    ("    -- Carte normale : ceux du joueur y sont deja, on ajoute les partages.\n"
     "    show = l.s\n",
     "    -- Carte normale : ceux du joueur y sont deja, on ajoute les partages.\n"
     "    -- Modifie : pas avec \"Tout afficher\", seulement ceux du joueur.\n"
     "    show = l.s and not M:showAll()\n"),
]


# La case de la carte prend le nom de ce qu'elle fait (01/11, Ludo).
MAP_MES_DRAPEAUX = [
    ('tooltip="Afficher tous mes drapeaux (rois, nommes, sources), sans le tri de PadUI"',
     'tooltip="Seulement mes drapeaux (rois, nommes, sources), sans le tri ni les drapeaux PadUI"'),
    ('hardtext="Tout afficher"', 'hardtext="Mes drapeaux"'),
]


# La case "Drapeaux PadUI" de la carte (01/11 soir, Ludo) : sous "Mes
# drapeaux" et "Reperes", dans la meme colonne. Cochee (par defaut), les
# drapeaux PadUI (de Xiom et deposes via le site, p=true dans
# padui_sources_data.lua) sont poses ; decochee, ils sont caches, sources
# des Primes comprises. UI:SAVE:PADUI:MAP_SANS_PADUI : 1 = caches. Le bandeau
# replie la cache comme les autres cases.
MOBMAP_PADUI = [
    ("function M:showAll() return db(ALL) == 1 end\n",
     "function M:showAll() return db(ALL) == 1 end\n"
     "-- Ajout : la case \"Drapeaux PadUI\" (de Xiom et deposes via le site, p=true).\n"
     "local SANS = 'UI:SAVE:PADUI:MAP_SANS_PADUI'\n"
     "function M:showPadUI() return db(SANS) ~= 1 end\n"
     "function M:togglePadUI()\n"
     " setDbProp(SANS, M:showPadUI() and 1 or 0)\n"
     " M.key = nil\n"
     " if PadUISources then PadUISources.key = nil; pcall(PadUISources.update, PadUISources) end\n"
     " pcall(M.update, M)\n"
     "end\n"),
    ("  if l.c == continent then\n",
     "  -- Modifie : sans les drapeaux PadUI quand leur case est decochee.\n"
     "  if l.c == continent and (not l.p or M:showPadUI()) then\n"),
]
SOURCES_PADUI = [
    ("  if when and CONTINENT[flag.zone] == continent then\n",
     "  -- Modifie : sans les drapeaux PadUI quand leur case est decochee.\n"
     "  if when and CONTINENT[flag.zone] == continent\n"
     "   and (not flag.p or not PadUIMobMap or not PadUIMobMap.showPadUI or PadUIMobMap:showPadUI()) then\n"),
]
MAP_ALL_VAR = '<variable entry="UI:SAVE:PADUI:MAP_ALL" type="sint32" value="0" />'
# Le bandeau grandit de 16 px pour elle (01/11, capture de Ludo : la ligne
# meteo, longue, passait sous la case) : la meteo et sa legende descendent
# sous la colonne des cases (-38 -> -54), la carte commence a -98 au lieu de
# -82 (aussi quand la fleche redeplie le bandeau), la recherche suit.
BANDEAU_PLUS_HAUT = [
    ('<view type="text" id="weather" x="4" y="-38"', '<view type="text" id="weather" x="4" y="-54"'),
    ('<group id="back" posref="TL TL" sizeref="wh" w="-2" h="-82" x="1" y="-82"',
     '<group id="back" posref="TL TL" sizeref="wh" w="-2" h="-98" x="1" y="-98"'),
    ('ifthenelse(eq(@UI:SAVE:PADUI:MAP_BANDEAU,0),-82,-2)" target="back:y,back:h"',
     'ifthenelse(eq(@UI:SAVE:PADUI:MAP_BANDEAU,0),-98,-2)" target="back:y,back:h"'),
    ('<group id="lm_search" posparent="parent" posref="TR TR" sizeref="h" x="-4" y="-54" h="-70"',
     '<group id="lm_search" posparent="parent" posref="TR TR" sizeref="h" x="-4" y="-70" h="-86"'),
]
BANDEAU_LUA = [(" if b then b.y=(v==1) and -2 or -82;b.h=b.y end\n",
                " if b then b.y=(v==1) and -2 or -98;b.h=b.y end -- Modifie : bandeau de 98 px (82 avant).\n")]
MAP_ALL_LIEN = '<link expr="@UI:SAVE:PADUI:MAP_ALL" target="padui_all:pushed" />'


def _case_drapeaux_padui(y):
    return ('\n        <!-- PadUI de la Lune : la case Drapeaux PadUI -->'
            '\n        <ctrl type="button" id="padui_xiom" button_type="toggle_button" posparent="parent" posref="TR TR" '
            f'x="-112" y="{y}" w="14" h="14" scale="true" tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" '
            'tx_over="w_slot_on.tga" color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0" '
            'global_color_normal="false" global_color_pushed="false" global_color_over="false" onclick_l="lua" '
            'params_l="PadUIMobMap:togglePadUI()" '
            'tooltip="Les drapeaux PadUI : ceux de Xiom et ceux déposés via le site (forage, rois, nommés)" />'
            '\n        <view type="text" id="padui_xiom_t" posparent="padui_xiom" posref="MR ML" x="4" y="0" '
            'color="245 235 210 255" fontsize="11" shadow="true" hardtext="Drapeaux PadUI" global_color="false" />'
            '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_SANS_PADUI,0)" target="padui_xiom:pushed" />'
            '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="padui_xiom:active,padui_xiom_t:active" />')


# La case "Rois" de la carte (11/11, Ludo) : cochee, la carte ne montre que
# les spots de pop des rois (drapeaux dont le titre nomme un roi du
# catalogue : ceux du joueur et ceux deposes via le site, meme si la case
# "Drapeaux PadUI" est decochee) ; tout le reste est cache, sources des
# Primes comprises. UI:SAVE:PADUI:MAP_ROIS : 1 = rois seulement. Sur la ligne
# de "Mes drapeaux", a sa gauche (la colonne des cases est pleine). Posee
# apres carte_drapeaux_padui, sur ce qu'elle a ecrit.
MOBMAP_ROIS = [
    ("function M:toggleAll()\n",
     "-- Ajout : la case \"Rois\" : seulement les spots de pop des rois.\n"
     "local ROIS = 'UI:SAVE:PADUI:MAP_ROIS'\n"
     "function M:showRois() return db(ROIS) == 1 end\n"
     "function M:toggleRois()\n"
     " setDbProp(ROIS, M:showRois() and 0 or 1)\n"
     " M.key = nil\n"
     " if PadUISources then PadUISources.key = nil; pcall(PadUISources.update, PadUISources) end\n"
     " pcall(M.update, M)\n"
     "end\n"
     "function M:toggleAll()\n"),
    (" local on = (primes or deadHere) and not M:showAll()\n"
     " local points, key = {}, {tostring(on)}\n",
     " local rois = M:showRois()\n"
     " local on = ((primes or deadHere) and not M:showAll()) or rois -- Modifie : la case Rois filtre aussi.\n"
     " local points, key = {}, {tostring(on), tostring(rois)}\n"),
    ("  if l.c == continent and (not l.p or M:showPadUI()) then\n"
     "   local show\n"
     "   if on then\n",
     "  if l.c == continent and (not l.p or M:showPadUI() or rois) then\n"
     "   local show\n"
     "   if rois then\n"
     "    -- Ajout : la case Rois, les spots des rois seulement.\n"
     "    show = l.mob and l.king\n"
     "   elseif on then\n"),
]
SOURCES_ROIS = [
    ("   and (not flag.p or not PadUIMobMap or not PadUIMobMap.showPadUI or PadUIMobMap:showPadUI()) then\n",
     "   and (not flag.p or not PadUIMobMap or not PadUIMobMap.showPadUI or PadUIMobMap:showPadUI())\n"
     "   -- Ajout : rien des sources quand la case Rois est cochee.\n"
     "   and not (PadUIMobMap and PadUIMobMap.showRois and PadUIMobMap:showRois()) then\n"),
]
CASE_ROIS = ('\n        <!-- PadUI de la Lune : la case Rois -->'
             '\n        <ctrl type="button" id="padui_rois" button_type="toggle_button" posparent="parent" posref="TR TR" '
             'x="-212" y="-4" w="14" h="14" scale="true" tx_normal="w_slot_on.tga" tx_pushed="w_opacity_on.tga" '
             'tx_over="w_slot_on.tga" color="255 255 255 255" col_pushed="255 255 255 255" col_over="255 255 255 0" '
             'global_color_normal="false" global_color_pushed="false" global_color_over="false" onclick_l="lua" '
             'params_l="PadUIMobMap:toggleRois()" '
             'tooltip="Seulement les spots de pop des rois : tes drapeaux et ceux déposés via le site" />'
             '\n        <view type="text" id="padui_rois_t" posparent="padui_rois" posref="MR ML" x="4" y="0" '
             'color="245 235 210 255" fontsize="12" shadow="true" hardtext="Rois" global_color="false" />'
             '\n        <link expr="@UI:SAVE:PADUI:MAP_ROIS" target="padui_rois:pushed" />'
             '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="padui_rois:active,padui_rois_t:active" />')
CASE_XIOM_FIN = '\n        <link expr="eq(@UI:SAVE:PADUI:MAP_BANDEAU,0)" target="padui_xiom:active,padui_xiom_t:active" />'
VAR_SANS_PADUI = '<variable entry="UI:SAVE:PADUI:MAP_SANS_PADUI" type="sint32" value="0" />'


def carte_rois(fichiers):
    """La case "Rois" de la carte : map.xml (la case), interaction.xml (sa
    variable), padui_mobmap.lua et padui_sources.lua (le tri). Tout ou rien,
    et seulement si la case "Drapeaux PadUI" est posee."""
    def texte(nom):
        v = fichiers.get(nom)
        return v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    textes = {n: texte(n) for n in ("map.xml", "interaction.xml", "padui_mobmap.lua", "padui_sources.lua")}
    if not all(isinstance(t, str) for t in textes.values()):
        return
    paires = {"map.xml": [(CASE_XIOM_FIN, CASE_XIOM_FIN + CASE_ROIS)],
              "interaction.xml": [(VAR_SANS_PADUI, VAR_SANS_PADUI +
                  '\n  <variable entry="UI:SAVE:PADUI:MAP_ROIS" type="sint32" value="0" />')],
              "padui_mobmap.lua": MOBMAP_ROIS, "padui_sources.lua": SOURCES_ROIS}
    if not all(textes[n].count(a) == 1 for n, l in paires.items() for a, _b in l):
        return
    for n, l in paires.items():
        t = textes[n]
        for a, b in l:
            t = t.replace(a, b)
        fichiers[n] = t.encode("utf-8", "surrogateescape") if isinstance(fichiers[n], bytes) else t


# Releve des rois (11/11, Ludo : « faire un releve regulier pour determiner
# le temps de repop de chaque roi »). PadUI note dans une memoire circulaire
# de 48 places (UI:SAVE:PADUI:ROIS:<i>, gardee par le jeu dans
# save/interface_<perso>.icfg) : 1 un roi qui apparait dans Environs (une
# fois tant qu'il reste en vue, de nouveau apres 2 min d'absence), 2 « Vous
# avez tue le <roi> », 3 « Vous ciblez Ossements » ; avec l'heure (os.time),
# le nom et la position (celle de la creature, sinon du joueur). Le script
# outils/rois-releve.py (xiom-dev) relit l'icfg et calcule les repops.
RELEVE_PLACES = 48
RELEVE_VARIABLES = "".join(
    '\n<variable entry="UI:SAVE:PADUI:ROIS:$i:%s" type="sint32" value="0" size="%d" />' % (c, RELEVE_PLACES)
    for c in ["T", "K", "X", "Y", "LEN"] + ["NAME:%d" % b for b in range(8)]) \
    + '\n<variable entry="UI:SAVE:PADUI:ROIS:NEXT" type="sint32" value="0" />'
VAR_MOBMAP_LEN = '<variable entry="UI:SAVE:PADUI:MOBMAP:$i:LEN" type="sint32" value="0" size="64" />'
MOBMAP_RELEVE = [
    ("-- Nommes morts : nom -> {slot, heure de repop (os.time)}.\n",
     "-- Ajout : releve des rois (memoire circulaire, lue dans l'icfg par\n"
     "-- outils/rois-releve.py). Sorte : 1 vu, 2 tue, 3 Ossements cibles.\n"
     "local RELEVE = 'UI:SAVE:PADUI:ROIS:'\n"
     "local RELEVE_PLACES = %d\n"
     "-- La position de la cible (slot de UI:VARIABLES:TARGET:SLOT), sinon du joueur.\n"
     "local function positionCible()\n"
     " local slot = db('UI:VARIABLES:TARGET:SLOT')\n"
     " if slot >= 1 and slot < 255 then\n"
     "  local x = db('SERVER:Entities:E' .. slot .. ':P0') / 1000\n"
     "  local y = db('SERVER:Entities:E' .. slot .. ':P1') / 1000\n"
     "  if x ~= 0 or y ~= 0 then return x, y end\n"
     " end\n"
     " local ok, px, py = pcall(getPlayerPos)\n"
     " if ok and type(px) == 'number' and type(py) == 'number' then return px, py end\n"
     "end\n"
     "function M:releve(name, sorte, x, y)\n"
     " if not x or not y then x, y = positionCible() end\n"
     " if not x or not y or not name or name == '' then return end\n"
     " name = name:sub(1, NAME_BYTES)\n"
     " local i = db(RELEVE .. 'NEXT') %% RELEVE_PLACES\n"
     " local base = RELEVE .. i .. ':'\n"
     " setDbProp(base .. 'T', now())\n"
     " setDbProp(base .. 'K', sorte)\n"
     " setDbProp(base .. 'X', math.floor(x + 0.5))\n"
     " setDbProp(base .. 'Y', math.floor(y + 0.5))\n"
     " for block = 0, NAME_BYTES / 4 - 1 do\n"
     "  local packed = 0\n"
     "  for offset = 0, 3 do packed = packed + (name:byte(block * 4 + offset + 1) or 0) * 256 ^ offset end\n"
     "  if packed >= 2147483648 then packed = packed - 4294967296 end\n"
     "  setDbProp(base .. 'NAME:' .. block, packed)\n"
     " end\n"
     " setDbProp(base .. 'LEN', #name)\n"
     " setDbProp(RELEVE .. 'NEXT', i + 1)\n"
     "end\n"
     "-- Un roi du catalogue (les rois y sont 'boss').\n"
     "function M:estRoi(name)\n"
     " if not (PadUIMobs and PadUIMobs.catalogReference) then return false end\n"
     " local ok, ref = pcall(PadUIMobs.catalogReference, PadUIMobs, name)\n"
     " return ok and type(ref) == 'table' and ref.kind == 'boss'\n"
     "end\n"
     "\n"
     "-- Nommes morts : nom -> {slot, heure de repop (os.time)}.\n" % RELEVE_PLACES),
    ("     if M:isNamed(victim) then M:killed(victim) end\n"
     "    end\n",
     "     if M:isNamed(victim) then M:killed(victim) end\n"
     "     -- Ajout : releve des rois, un roi tue.\n"
     "     if M:estRoi(victim) then M:releve(victim, 2) end\n"
     "    end\n"
     "    -- Ajout : releve des rois, des Ossements cibles.\n"
     "    if M.started and line:find('Vous ciblez Ossements', 1, true) then M:releve('Ossements', 3) end\n"),
]
MOBS_RELEVE = [
    ("function M:tick(force)\n",
     "-- Ajout : releve des rois (11/11) : un roi qui apparait dans Environs est\n"
     "-- note une fois (PadUIMobMap:releve, sorte 1), de nouveau apres 2 min\n"
     "-- sans l'avoir vu.\n"
     "function M:releverRois()\n"
     " if not (PadUIMobMap and PadUIMobMap.releve and PadUIMobMap.estRoi) then return end\n"
     " local t=os.time()\n"
     " M.roisVus=M.roisVus or {}\n"
     " for _,entry in ipairs(M.rows or {}) do\n"
     "  if entry.name and PadUIMobMap:estRoi(entry.name) then\n"
     "   if not M.roisVus[entry.name] then\n"
     "    for _,slot in ipairs(entry.slots or {}) do\n"
     "     local x=(tonumber(getDbProp('SERVER:Entities:E'..slot..':P0')) or 0)/1000\n"
     "     local y=(tonumber(getDbProp('SERVER:Entities:E'..slot..':P1')) or 0)/1000\n"
     "     if x~=0 or y~=0 then PadUIMobMap:releve(entry.name,1,x,y);break end\n"
     "    end\n"
     "   end\n"
     "   M.roisVus[entry.name]=t\n"
     "  end\n"
     " end\n"
     " for name,vu in pairs(M.roisVus) do if t-vu>120 then M.roisVus[name]=nil end end\n"
     "end\n"
     "function M:tick(force)\n"),
    (" local ok,err=pcall(function()M:scan();M:render();M:autoTarget();M:notifyBosses()end)\n",
     " local ok,err=pcall(function()M:scan();M:render();M:autoTarget();M:notifyBosses()end)\n"
     " pcall(M.releverRois,M) -- Ajout : releve des rois.\n"),
]


def releve_rois(fichiers):
    """Le releve des rois : interaction.xml (la memoire), padui_mobmap.lua
    (la note, les rois tues et les Ossements cibles), padui_mobs.lua (les rois
    vus dans Environs). Tout ou rien."""
    def texte(nom):
        v = fichiers.get(nom)
        return v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    textes = {n: texte(n) for n in ("interaction.xml", "padui_mobmap.lua", "padui_mobs.lua")}
    if not all(isinstance(t, str) for t in textes.values()):
        return
    paires = {"interaction.xml": [(VAR_MOBMAP_LEN, VAR_MOBMAP_LEN + RELEVE_VARIABLES)],
              "padui_mobmap.lua": MOBMAP_RELEVE, "padui_mobs.lua": MOBS_RELEVE}
    if not all(textes[n].count(a) == 1 for n, l in paires.items() for a, _b in l):
        return
    for n, l in paires.items():
        t = textes[n]
        for a, b in l:
            t = t.replace(a, b)
        fichiers[n] = t.encode("utf-8", "surrogateescape") if isinstance(fichiers[n], bytes) else t


def carte_drapeaux_padui(fichiers):
    """La case "Drapeaux PadUI" de la carte : map.xml (la case, sous Reperes
    s'il y est, sinon sous Mes drapeaux), interaction.xml (sa variable),
    padui_mobmap.lua et padui_sources.lua (le tri). Tout ou rien."""
    def texte(nom):
        v = fichiers.get(nom)
        return v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    textes = {n: texte(n) for n in ("map.xml", "interaction.xml", "padui_mobmap.lua", "padui_sources.lua",
                                    "padui_settings.lua")}
    if not all(isinstance(t, str) for t in textes.values()):
        return
    paires = {"map.xml": [(MAP_ALL_LIEN, MAP_ALL_LIEN + _case_drapeaux_padui(
                  -36 if 'id="lune_pins"' in textes["map.xml"] else -20))] + BANDEAU_PLUS_HAUT,
              "padui_settings.lua": BANDEAU_LUA,
              "interaction.xml": [(MAP_ALL_VAR, MAP_ALL_VAR +
                  '\n  <variable entry="UI:SAVE:PADUI:MAP_SANS_PADUI" type="sint32" value="0" />')],
              "padui_mobmap.lua": MOBMAP_PADUI, "padui_sources.lua": SOURCES_PADUI}
    if not all(textes[n].count(a) == 1 for n, l in paires.items() for a, _b in l):
        return
    for n, l in paires.items():
        t = textes[n]
        for a, b in l:
            t = t.replace(a, b)
        fichiers[n] = t.encode("utf-8", "surrogateescape") if isinstance(fichiers[n], bytes) else t


def carte_tout_afficher(fichiers):
    """padui_mobmap.lua : "Tout afficher" ne montre que les drapeaux du
    joueur ; map.xml : la case s'appelle "Mes drapeaux". Chacun tout ou
    rien."""
    xml = fichiers.get("map.xml")
    if isinstance(xml, str) and all(xml.count(a) == 1 for a, _b in MAP_MES_DRAPEAUX):
        for a, b in MAP_MES_DRAPEAUX:
            xml = xml.replace(a, b)
        fichiers["map.xml"] = xml
    texte = fichiers.get("padui_mobmap.lua")
    octets = isinstance(texte, bytes)
    if octets:
        texte = texte.decode("utf-8", "surrogateescape")
    if not isinstance(texte, str) or not all(texte.count(a) == 1 for a, _b in MOBMAP_TOUT):
        return
    for a, b in MOBMAP_TOUT:
        texte = texte.replace(a, b)
    fichiers["padui_mobmap.lua"] = texte.encode("utf-8", "surrogateescape") if octets else texte


def equipe_une_ligne(fichiers):
    """team_compact.lua : les trois jauges sur une ligne et le bouton message
    prive ; tout ou rien."""
    texte = fichiers.get("team_compact.lua")
    if isinstance(texte, bytes):
        texte = texte.decode("utf-8")
    if not isinstance(texte, str) or not all(texte.count(a) == 1 for a, _b in EQUIPE_LIGNE):
        return
    for a, b in EQUIPE_LIGNE:
        texte = texte.replace(a, b)
    if all(texte.count(a) == 1 for a, _b in EQUIPE_SELECTION):
        for a, b in EQUIPE_SELECTION:
            texte = texte.replace(a, b)
    fichiers["team_compact.lua"] = texte


# Equipe compacte (01/11 soir, Ludo) : le chef toujours en haut, puis les
# membres dans l'ordre ou ils sont arrives, chaque nouveau en dessous des
# autres. Le chef : SERVER:GROUP:LEADER_INDEX vaut sa place (comme le jeu,
# interaction.xml : #team_mate_index) ; ses 4 bits du bas a 15, c'est soi
# (le jeu y allume « Renvoyer » et « Nommer chef »). L'arrivee : un numero a
# chaque membre vu pour la premiere fois, dans l'ordre des places du serveur
# a la connexion ; il le perd en quittant l'equipe. Le tri « Nom » des
# reglages devient « Arrivee » ; les tris par PV restent, le chef en tete.
EQUIPE_ORDRE = [
    ("  local uid=db(p..'UID')\n",
     "  local uid=db(p..'UID')\n"
     "  if nameId~=0 then occupees['uid:'..uid]=true end -- Ajout : places prises (ordre d'arrivee).\n"),
    (" local out, live, roster, sort = {}, {}, {}, {}\n",
     " local out, live, roster, sort = {}, {}, {}, {}\n"
     " local occupees={} -- Ajout : les places prises, nom connu ou non.\n"),
    (" T.members=live\n",
     " T.members=live\n"
     " -- Ajout : l'ordre d'arrivee, garde tant que le membre a sa place.\n"
     " T.arrivee=T.arrivee or {};T.arriveeN=T.arriveeN or 0\n"
     " for _,m in ipairs(out) do\n"
     "  if not T.arrivee[m.key] then T.arriveeN=T.arriveeN+1;T.arrivee[m.key]=T.arriveeN end\n"
     "  m.arrivee=T.arrivee[m.key]\n"
     " end\n"
     " for k in pairs(T.arrivee) do if not live[k] and not occupees[k] then T.arrivee[k]=nil end end\n"),
    ("local function less(a,b)\n if a.present~=b.present then return a.present end\n",
     "-- Ajout : le chef d'abord (soi si LEADER_INDEX finit par 15).\n"
     "local function estChef(m)\n"
     " local chef=db('SERVER:GROUP:LEADER_INDEX')\n"
     " if m.self then return chef%16==15 end\n"
     " return m.index~=nil and m.index==chef\n"
     "end\n"
     "local function less(a,b)\n"
     " local ca,cb=estChef(a),estChef(b)\n"
     " if ca~=cb then return ca end\n"
     " -- Ajout : tri 0 (et positions libres) : l'ordre d'arrivee.\n"
     " if (T:mode()==2 and 0 or T:sortMode())==0 then\n"
     "  if (a.arrivee or 0)~=(b.arrivee or 0) then return (a.arrivee or 0)<(b.arrivee or 0) end\n"
     "  return a.key<b.key\n"
     " end\n"
     " if a.present~=b.present then return a.present end\n"),
    ("  sortKey=mode..':'..T:sortMode()..':'..sortKey\n",
     "  sortKey=mode..':'..T:sortMode()..':'..db('SERVER:GROUP:LEADER_INDEX')..':'..sortKey -- Modifie : le chef compte.\n"),
]
# Le libelle du tri 0 dans les reglages PadUI (onglet Fenetres).
EQUIPE_ORDRE_LIBELLES = {" de={": "Beitritt", " en={": "Joined", " fr={": "Arrivée"}


def equipe_ordre(fichiers):
    """team_compact.lua : le chef en haut, puis l'ordre d'arrivee ;
    padui_settings.lua : le tri « Nom » s'appelle « Arrivee ». Tout ou rien."""
    def lire(nom):
        v = fichiers.get(nom)
        return v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    equipe, reglages = lire("team_compact.lua"), lire("padui_settings.lua")
    if not isinstance(equipe, str) or not isinstance(reglages, str) \
            or not all(equipe.count(a) == 1 for a, _b in EQUIPE_ORDRE):
        return
    lignes = reglages.split("\n")
    rangs = {debut: [i for i, l in enumerate(lignes) if l.startswith(debut) and l.count("sort_name='") == 1]
             for debut in EQUIPE_ORDRE_LIBELLES}
    if not all(len(r) == 1 for r in rangs.values()):
        return
    for a, b in EQUIPE_ORDRE:
        equipe = equipe.replace(a, b)
    for debut, libelle in EQUIPE_ORDRE_LIBELLES.items():
        i = rangs[debut][0]
        lignes[i] = re.sub(r"sort_name='[^']*'", "sort_name='" + libelle + "'", lignes[i])
    fichiers["team_compact.lua"] = equipe
    fichiers["padui_settings.lua"] = "\n".join(lignes)


# Equipe (06/11, Ludo) :
# 1. Une equipe se forme (une place de SERVER:GROUP prise apres aucune) en mode
#    Libre : les fenetres se rangent en une colonne, le chef en haut, la ou
#    etait la fenetre du joueur ; on peut ensuite les deplacer. La colonne
#    attend que les noms soient arrives (le chef peut arriver apres soi),
#    5 s au plus. Vertical et Horizontal ont deja le chef en tete
#    (EQUIPE_ORDRE). Une place sans position enregistree prend la suivante
#    de la colonne (avant : une grille de 3 par ligne, selon la place).
# 2. La fenetre d'equipe du jeu (team_list) ne s'ouvre plus d'elle-meme
#    quand les fenetres PadUI equipe sont allumees : le jeu l'ouvre quand
#    UI:VARIABLES:IS_TEAM_PRESENT passe a 1 (people_interraction.cpp,
#    createTeamList), a la creation comme a la connexion. PadUI la referme
#    pendant 3 s apres ce passage ; le bouton Equipe de la barre des taches
#    l'ouvre encore (Renvoyer passe par elle, T:kickMember).
EQUIPE_COLONNE = [
    (" T.viewportW,T.viewportH=nil,nil\n",
     " T.viewportW,T.viewportH=nil,nil\n"
     " T.equipeVue,T.colonneDepuis,T.natifVu,T.natifJusque=nil,nil,nil,nil -- Ajout : equipe neuve, fenetre du jeu.\n"),
    (" if not T:isEnabled() then T:hideCards();return end\n",
     " if not T:isEnabled() then T:hideCards();T.equipeVue=nil;T.colonneDepuis=nil;return end\n"
     " T:natifFerme() -- Ajout : la fenetre d'equipe du jeu ne s'ouvre plus d'elle-meme.\n"),
    ("  T:arrange(mode,sw,sh);T:render(ownName)\n",
     "  -- Ajout : nouvelle equipe en mode Libre : une colonne, le chef en haut.\n"
     "  if T:equipeNouvelle(tick) and mode==2 then T:colonneLibre(sw,sh) end\n"
     "  T:arrange(mode,sw,sh);T:render(ownName)\n"),
    ("    v.freeX=v.x or (T.anchorX+((v.slot-1)%3)*stepX)\n"
     "    v.freeY=v.y or (T.anchorY-math.floor((v.slot-1)/3)*stepY)\n",
     "    -- Modifie : la place suivante de la colonne, dans l'ordre (chef en haut).\n"
     "    v.freeX=v.x or T.anchorX\n"
     "    v.freeY=v.y or (T.anchorY-(rank-1)*stepY)\n"),
    ("function T:resetPositions()\n",
     "-- Ajout : une equipe vient de se former (une place prise apres aucune) ;\n"
     "-- vrai quand tous les noms sont arrives, ou 5 s apres (50 ticks).\n"
     "function T:equipeNouvelle(tick)\n"
     " local places,connus=0,0\n"
     " for i=0,7 do\n"
     "  local p='SERVER:GROUP:'..i..':'\n"
     "  if db(p..'NAME')~=0 then\n"
     "   places=places+1\n"
     "   if T.members['uid:'..db(p..'UID')] then connus=connus+1 end\n"
     "  end\n"
     " end\n"
     " if T.equipeVue==false and places>0 then T.colonneDepuis=tick end\n"
     " T.equipeVue=places>0\n"
     " if places==0 then T.colonneDepuis=nil end\n"
     " if T.colonneDepuis and (connus>=places or tick-T.colonneDepuis>50) then\n"
     "  T.colonneDepuis=nil;return true\n"
     " end\n"
     " return false\n"
     "end\n"
     "-- Ajout : les fenetres en une colonne qui part de celle du joueur (sinon\n"
     "-- de l'ancre) ; arrange() place chacune dans l'ordre, le chef en haut.\n"
     "function T:colonneLibre(sw,sh)\n"
     " for _,v in ipairs(T.cards) do\n"
     "  if v.member and v.member.self and v.freeSet and v.x~=nil then T.anchorX,T.anchorY=v.x,v.y end\n"
     " end\n"
     " T.anchorX=clamp(T.anchorX,0,math.max(0,sw-T.cellW))\n"
     " T.anchorY=-clamp(-T.anchorY,0,math.max(0,sh-(#T.ordered*(T.cellH+T.gap)-T.gap)))\n"
     " for _,v in ipairs(T.cards) do\n"
     "  v.freeSet=false;v.x=nil;v.y=nil\n"
     "  store(SAVE..'FREE:'..v.slot..':SET',0)\n"
     " end\n"
     " T.layoutKey=nil;T.pendingPositionSave=true\n"
     "end\n"
     "-- Ajout : la fenetre d'equipe du jeu refermee 3 s (30 ticks) apres que le\n"
     "-- jeu l'a ouverte de lui-meme (IS_TEAM_PRESENT passe a 1).\n"
     "function T:natifFerme()\n"
     " local present=db('UI:VARIABLES:IS_TEAM_PRESENT')~=0\n"
     " local tick=db('UI:VARIABLES:CURRENT_SMOOTH_SERVER_TICK')\n"
     " if present and T.natifVu~=true then T.natifJusque=tick+30 end\n"
     " T.natifVu=present\n"
     " if not T.natifJusque then return end\n"
     " if tick>T.natifJusque then T.natifJusque=nil;return end\n"
     " local w=ui('ui:interface:team_list')\n"
     " if w and w.active then w.active=false end\n"
     "end\n"
     "function T:resetPositions()\n"),
]


def equipe_colonne(fichiers):
    """team_compact.lua : colonne a la creation d'une equipe (mode Libre) et
    fenetre d'equipe du jeu refermee ; tout ou rien."""
    texte = fichiers.get("team_compact.lua")
    if isinstance(texte, bytes):
        texte = texte.decode("utf-8", "surrogateescape")
    if not isinstance(texte, str) or not all(texte.count(a) == 1 for a, _b in EQUIPE_COLONNE):
        return
    for a, b in EQUIPE_COLONNE:
        texte = texte.replace(a, b)
    fichiers["team_compact.lua"] = texte


# Equipe (08/11, Ludo) : etirer les cartes. LOCK inactif, tirer le coin en
# bas a droite d'une carte (poignee native rz3 ; le bord du bas rz4 aussi
# jusqu'au 13/11, Ludo veut le coin seul) change sa
# taille, proportions gardees, de 75 a 200 % : en mode Libre la carte seule
# (UI:SAVE:PADUI:TEAM_MODULAR:FREE:<place>:ZOOM), en Vertical ou Horizontal
# toute l'equipe (TEAM_MODULAR:ZOOM). Le curseur Taille de l'equipe remet
# toutes ces tailles a sa valeur (TEAM_MODULAR:ZOOM_BASE). Les poignees du
# haut et de gauche restent eteintes : elles deplaceraient la carte.
EQUIPE_ETIRER = [
    ("note='Name/Balken: Ziel. Eckgriff oben rechts: Ziehen (LOCK aus).'",
     "note='Name/Balken: Ziel. LOCK aus: Griff verschiebt, Ecke unten rechts vergroessert.'"),
    ("note='Name/bars: target. Top-right grip: drag with LOCK off.'",
     "note='Name/bars: target. LOCK off: grip moves, bottom-right corner resizes.'"),
    ("note='Nom/jauges : cible. Poignee en haut a droite : deplacer (LOCK inactif).'",
     "note='Nom/jauges : cible. LOCK inactif : la croix deplace, le coin bas-droite etire.'"),
    (" for _,k in ipairs({'INIT','ENABLED','COLUMNS','ROWS','LOCKED','ANCHOR_X','ANCHOR_Y'}) do leaf(SAVE..k) end\n"
     " for i=1,9 do for _,k in ipairs({'SET','X','Y'}) do leaf(SAVE..'FREE:'..i..':'..k) end end\n",
     ' -- Modifie : ZOOM, ZOOM_BASE et FREE:i:ZOOM, les tailles etirees (T:nativeResize).\n'
     " for _,k in ipairs({'INIT','ENABLED','COLUMNS','ROWS','LOCKED','ANCHOR_X','ANCHOR_Y','ZOOM','ZOOM_BASE'}) do leaf(SAVE..k) end\n"
     " for i=1,9 do for _,k in ipairs({'SET','X','Y','ZOOM'}) do leaf(SAVE..'FREE:'..i..':'..k) end end\n"),
    ("  local id = 'padui_team_member'..i\n",
     "  local id = 'padui_team_member'..i\n"
     '  -- Modifie : resizer="true" et on_resize (T:nativeResize) ; les bornes\n'
     '  -- pop_* sont celles de la carte de 75 a 200 % (200 x 39 a 100 %).\n'),
    ('resizer="false" movable="true" lockable="true"',
     'resizer="true" movable="true" lockable="true"'),
    ('pop_min_w="1" pop_min_h="1" pop_max_w="4096" pop_max_h="4096" escapable="false" on_begin_move="lua"',
     'pop_min_w="150" pop_min_h="29" pop_max_w="400" pop_max_h="78" escapable="false" on_resize="lua" on_resize_params="RyzomTeamUI:nativeResize(\'..i..\')" on_begin_move="lua"'),
    ("  for _,part in ipairs(GRIP_HEADS) do bitmap('grip_'..part,188,-4,1,1,'255 255 255 255') end\n",
     "  for _,part in ipairs(GRIP_HEADS) do bitmap('grip_'..part,188,-4,1,1,'255 255 255 255') end\n"
     "  -- Ajout : le coin d'etirement en bas a droite (T:inputGeometry).\n"
     "  bitmap('rgrip_h',190,-37,10,2,'110 235 225 220');bitmap('rgrip_v',198,-29,2,10,'110 235 225 220')\n"),
    ("  v.nodes.mover=ref(path..':mover')\n",
     "  v.nodes.mover=ref(path..':mover')\n"
     "  -- Ajout : les poignees natives d'etirement (rz0 a rz7, creees par\n"
     '  -- resizer="true") et le coin dessine ; absents d\'une interface chargee\n'
     "  -- avant la mise a jour : la carte ne s'etire pas, rien d'autre.\n"
     "  for n=0,7 do local c=path..':rz'..n;v.nodes['rz'..n]=ui(c) and ref(c) or nil end\n"
     "  for _,id in ipairs({'rgrip_h','rgrip_v'}) do local c=path..':header_opened:'..id;v.nodes[id]=ui(c) and ref(c) or nil end\n"
     '  v.etirable=v.nodes.rz3~=nil and v.nodes.rz4~=nil and v.nodes.rgrip_h~=nil and v.nodes.rgrip_v~=nil\n'),
    ('function T:geometry(scale,delta)\n'
     " local key=scale..':'..delta\n"
     ' if T.geometryKey==key then return end\n'
     ' T:cancelPointer()\n'
     ' T.geometryKey=key;T.layoutKey=nil\n'
     ' T.scale=scale/100\n'
     ' local function px(x) return round(x*T.scale) end\n'
     ' T.cellW,T.cellH,T.gap=px(200),px(39),px(2)\n'
     ' T.nameH=px(13)\n'
     ' T.hpW=T.cellW-px(12);T.halfW=math.floor((T.hpW-px(4))/2)\n'
     " -- Ajout : trois jauges l'une sous l'autre, avant la colonne de la\n"
     ' -- poignee (T:inputGeometry) ; le bouton message prive sous la poignee.\n'
     ' T.gripS=math.max(14,round(14*T.scale))\n'
     ' T.tellW=px(16);T.tellX=T.cellW-T.gripS-4+math.floor((T.gripS-T.tellW)/2)\n'
     ' T.barW=T.tellX-px(3)-px(8)\n'
     ' for _,v in ipairs(T.cards) do\n'
     "  put(v,'window','w',T.cellW);put(v,'window','h',T.cellH)\n"
     "  put(v,'header','w',T.cellW);put(v,'header','h',T.cellH)\n"
     "  put(v,'background','w',T.cellW);put(v,'background','h',T.cellH)\n"
     "  for _,id in ipairs({'selected','self_marker'}) do put(v,id,'h',T.cellH) end\n"
     '  v.inputKey=nil\n'
     "  put(v,'self_marker','w',px(3));put(v,'selected','x',px(4));put(v,'selected','w',px(3))\n"
     '  for _,score in ipairs(SCORES) do\n'
     '   local width=T.barW\n'
     "   local y=-px(13+8*((score=='hp' and 0) or (score=='sap' and 1) or 2))\n"
     "   for _,suffix in ipairs({'_back','_fill'}) do\n"
     "    put(v,score..suffix,'x',px(8));put(v,score..suffix,'y',y);put(v,score..suffix,'h',px(8))\n"
     '   end\n'
     "   put(v,score..'_back','w',width)\n"
     '  end\n'
     "  put(v,'tell_button','x',T.tellX);put(v,'tell_button','y',-(4+T.gripS+px(2)))\n"
     "  put(v,'tell_button','w',T.tellW);put(v,'tell_button','h',px(12))\n"
     '  local e=math.max(2,px(2))\n'
     '  for bord,r in pairs({sel_t={0,0,T.cellW,e},sel_b={0,-(T.cellH-e),T.cellW,e},\n'
     '   sel_l={0,0,e,T.cellH},sel_r={T.cellW-e,0,e,T.cellH}}) do\n'
     "   put(v,bord,'x',r[1]);put(v,bord,'y',r[2]);put(v,bord,'w',r[3]);put(v,bord,'h',r[4])\n"
     '  end\n'
     '  for _,id in ipairs(TEXT_IDS) do\n'
     '   local size=clamp(round(BASE_FONT[id]*T.scale)+delta,7,18)\n'
     "   for s=7,18 do put(v,id..'_s'..s,'active',s==size) end\n"
     "   v.nodes[id]=v.nodes[id..'_s'..size]\n"
     "   -- Alias changed: invalidate the alias's property cache.\n"
     "   for k in pairs(v.cache) do if k:sub(1,#id+1)==id..':' then v.cache[k]=nil end end\n"
     '  end\n'
     "  put(v,'name','x',px(8));put(v,'status','x',-px(4))\n"
     '  v.nodes.name:setLineMaxW(T.cellW-px(80))\n'
     '  v.nodes.status:setLineMaxW(px(70))\n'
     "  T:inputGeometry(v,db(SAVE..'LOCKED')==1)\n"
     ' end\n'
     'end\n',
     '-- Modifie : chaque carte a sa taille (v.scale, v.cellW...) : zooms[place]\n'
     '-- (T:nativeResize ; en mode Libre la carte etiree seule, sinon toute\n'
     "-- l'equipe). T.cellW, T.cellH et T.gap restent ceux de la grille.\n"
     'function T:geometry(scale,delta,zooms)\n'
     ' zooms=zooms or {}\n'
     " local key=scale..':'..delta..':'..table.concat(zooms,',')\n"
     ' if T.geometryKey==key then return end\n'
     ' T:cancelPointer()\n'
     ' T.geometryKey=key;T.layoutKey=nil\n'
     ' T.scale=scale/100\n'
     ' local function px(x) return round(x*T.scale) end\n'
     ' T.cellW,T.cellH,T.gap=px(200),px(39),px(2)\n'
     ' T.nameH=px(13)\n'
     ' T.hpW=T.cellW-px(12);T.halfW=math.floor((T.hpW-px(4))/2)\n'
     " -- Ajout : trois jauges l'une sous l'autre, avant la colonne de la\n"
     ' -- poignee (T:inputGeometry) ; le bouton message prive sous la poignee.\n'
     ' T.gripS=math.max(14,round(14*T.scale))\n'
     ' T.tellW=px(16);T.tellX=T.cellW-T.gripS-4+math.floor((T.gripS-T.tellW)/2)\n'
     ' T.barW=T.tellX-px(3)-px(8)\n'
     ' for _,v in ipairs(T.cards) do\n'
     '  local k=(zooms[v.slot] or scale)/100\n'
     '  local function cx(x) return round(x*k) end\n'
     '  v.scale=k\n'
     '  v.cellW,v.cellH=cx(200),cx(39)\n'
     '  v.gripS=math.max(14,round(14*k))\n'
     '  v.tellW=cx(16);v.tellX=v.cellW-v.gripS-4+math.floor((v.gripS-v.tellW)/2)\n'
     '  v.barW=v.tellX-cx(3)-cx(8)\n'
     "  put(v,'window','w',v.cellW);put(v,'window','h',v.cellH)\n"
     "  put(v,'header','w',v.cellW);put(v,'header','h',v.cellH)\n"
     "  put(v,'background','w',v.cellW);put(v,'background','h',v.cellH)\n"
     "  for _,id in ipairs({'selected','self_marker'}) do put(v,id,'h',v.cellH) end\n"
     '  v.inputKey=nil\n'
     "  put(v,'self_marker','w',cx(3));put(v,'selected','x',cx(4));put(v,'selected','w',cx(3))\n"
     '  for _,score in ipairs(SCORES) do\n'
     '   local width=v.barW\n'
     "   local y=-cx(13+8*((score=='hp' and 0) or (score=='sap' and 1) or 2))\n"
     "   for _,suffix in ipairs({'_back','_fill'}) do\n"
     "    put(v,score..suffix,'x',cx(8));put(v,score..suffix,'y',y);put(v,score..suffix,'h',cx(8))\n"
     '   end\n'
     "   put(v,score..'_back','w',width)\n"
     '  end\n'
     "  put(v,'tell_button','x',v.tellX);put(v,'tell_button','y',-(4+v.gripS+cx(2)))\n"
     "  put(v,'tell_button','w',v.tellW);put(v,'tell_button','h',cx(12))\n"
     '  local e=math.max(2,cx(2))\n'
     '  for bord,r in pairs({sel_t={0,0,v.cellW,e},sel_b={0,-(v.cellH-e),v.cellW,e},\n'
     '   sel_l={0,0,e,v.cellH},sel_r={v.cellW-e,0,e,v.cellH}}) do\n'
     "   put(v,bord,'x',r[1]);put(v,bord,'y',r[2]);put(v,bord,'w',r[3]);put(v,bord,'h',r[4])\n"
     '  end\n'
     '  for _,id in ipairs(TEXT_IDS) do\n'
     '   local size=clamp(round(BASE_FONT[id]*k)+delta,7,18)\n'
     "   for s=7,18 do put(v,id..'_s'..s,'active',s==size) end\n"
     "   v.nodes[id]=v.nodes[id..'_s'..size]\n"
     "   -- Alias changed: invalidate the alias's property cache.\n"
     "   for c in pairs(v.cache) do if c:sub(1,#id+1)==id..':' then v.cache[c]=nil end end\n"
     '  end\n'
     "  put(v,'name','x',cx(8));put(v,'status','x',-cx(4))\n"
     '  v.nodes.name:setLineMaxW(v.cellW-cx(80))\n'
     '  v.nodes.status:setLineMaxW(cx(70))\n'
     "  T:inputGeometry(v,db(SAVE..'LOCKED')==1)\n"
     ' end\n'
     'end\n'),
    ('function T:inputGeometry(v,locked)\n'
     " local key=T.geometryKey..':'..tostring(locked)\n"
     ' if v.inputKey==key then return end\n'
     ' local size=math.max(14,round(14*T.scale))\n'
     ' local margin=4\n'
     ' local x=T.cellW-size-margin\n'
     ' local bottom=margin+size\n'
     ' local function rect(id,rx,ry,rw,rh)\n'
     "  put(v,id,'x',rx);put(v,id,'y',ry);put(v,id,'w',rw);put(v,id,'h',rh)\n"
     ' end\n'
     " rect('grip',x,-margin,size,size)\n"
     ' local mid=math.floor((size-1)/2)\n'
     " rect('grip_h',x,-margin-mid,size,1)\n"
     " rect('grip_v',x+mid,-margin,1,size)\n"
     ' local heads={{mid-1,1},{mid+1,1},{mid-1,size-2},{mid+1,size-2},\n'
     '  {1,mid-1},{1,mid+1},{size-2,mid-1},{size-2,mid+1}}\n'
     ' for i,part in ipairs(GRIP_HEADS) do\n'
     "  rect('grip_'..part,x+heads[i][1],-margin-heads[i][2],1,1)\n"
     "  put(v,'grip_'..part,'active',not locked)\n"
     ' end\n'
     " for _,id in ipairs({'grip','grip_h','grip_v'}) do put(v,id,'active',not locked) end\n"
     ' -- Main rectangle plus three non-overlapping pieces cover everything except\n'
     ' -- the grip. With LOCK on the main button covers the entire card again.\n'
     " rect('target_button',0,0,locked and T.cellW or x,T.cellH)\n"
     " rect('target_top',x,0,size+margin,margin)\n"
     " rect('target_bottom',x,-bottom,size+margin,math.max(0,T.cellH-bottom))\n"
     " rect('target_rim',T.cellW-margin,-margin,margin,size)\n"
     " for _,id in ipairs({'target_top','target_bottom','target_rim'}) do put(v,id,'active',not locked) end\n"
     " put(v,'mover','y',-margin);put(v,'mover','h',size)\n"
     " put(v,'mover','active',not locked)\n"
     ' local right=locked and round(4*T.scale) or size+margin+4\n'
     " put(v,'status','x',-right)\n"
     ' v.nodes.name:setLineMaxW(math.max(1,T.cellW-right-round(82*T.scale)))\n'
     ' v.inputKey=key\n'
     'end\n',
     'function T:inputGeometry(v,locked)\n'
     " local key=T.geometryKey..':'..tostring(locked)\n"
     ' if v.inputKey==key then return end\n'
     ' -- Modifie : la taille de la carte (v.scale, v.cellW, v.cellH), plus celle\n'
     ' -- de la grille.\n'
     ' local size=math.max(14,round(14*v.scale))\n'
     ' local margin=4\n'
     ' local x=v.cellW-size-margin\n'
     ' local bottom=margin+size\n'
     " -- Ajout : LOCK inactif, une bande de 6 px en bas de la colonne de la croix\n"
     " -- n'est plus couverte par les boutons de ciblage : elle laisse passer la\n"
     ' -- poignee native du coin en bas a droite (rz3) ; la tirer etire la carte.\n'
     ' local etire=(v.etirable and not locked) and math.min(6,math.max(0,v.cellH-bottom)) or 0\n'
     ' local function rect(id,rx,ry,rw,rh)\n'
     "  put(v,id,'x',rx);put(v,id,'y',ry);put(v,id,'w',rw);put(v,id,'h',rh)\n"
     ' end\n'
     " rect('grip',x,-margin,size,size)\n"
     ' local mid=math.floor((size-1)/2)\n'
     " rect('grip_h',x,-margin-mid,size,1)\n"
     " rect('grip_v',x+mid,-margin,1,size)\n"
     ' local heads={{mid-1,1},{mid+1,1},{mid-1,size-2},{mid+1,size-2},\n'
     '  {1,mid-1},{1,mid+1},{size-2,mid-1},{size-2,mid+1}}\n'
     ' for i,part in ipairs(GRIP_HEADS) do\n'
     "  rect('grip_'..part,x+heads[i][1],-margin-heads[i][2],1,1)\n"
     "  put(v,'grip_'..part,'active',not locked)\n"
     ' end\n'
     " for _,id in ipairs({'grip','grip_h','grip_v'}) do put(v,id,'active',not locked) end\n"
     ' -- Main rectangle plus three non-overlapping pieces cover everything except\n'
     ' -- the grip. With LOCK on the main button covers the entire card again.\n'
     ' -- Le bouton principal descend jusqu\'en bas : le bord du bas ne sert plus\n'
     ' -- (13/11, Ludo : le coin seul).\n'
     " rect('target_button',0,0,locked and v.cellW or x,v.cellH)\n"
     " rect('target_top',x,0,size+margin,margin)\n"
     " rect('target_bottom',x,-bottom,size+margin,math.max(0,v.cellH-bottom-etire))\n"
     " rect('target_rim',v.cellW-margin,-margin,margin,size)\n"
     " for _,id in ipairs({'target_top','target_bottom','target_rim'}) do put(v,id,'active',not locked) end\n"
     " put(v,'mover','y',-margin);put(v,'mover','h',size)\n"
     " put(v,'mover','active',not locked)\n"
     ' -- Ajout : seule la poignee du coin en bas a droite (rz3) reste active\n'
     ' -- (13/11, Ludo ; le bord du bas rz4 aussi avant) ; celles du haut et\n'
     " -- de gauche deplaceraient la carte en l'etirant (et celle du haut prendrait\n"
     ' -- la croix de deplacement).\n'
     ' for n=0,7 do\n'
     "  if v.nodes['rz'..n] then put(v,'rz'..n,'active',v.etirable and n==3 and not locked or false) end\n"
     ' end\n'
     ' if v.etirable then\n'
     "  rect('rgrip_h',v.cellW-10,-(v.cellH-2),10,2)\n"
     "  rect('rgrip_v',v.cellW-2,-(v.cellH-10),2,10)\n"
     "  put(v,'rgrip_h','active',not locked);put(v,'rgrip_v','active',not locked)\n"
     ' end\n'
     ' local right=locked and round(4*v.scale) or size+margin+4\n'
     " put(v,'status','x',-right)\n"
     ' v.nodes.name:setLineMaxW(math.max(1,v.cellW-right-round(82*v.scale)))\n'
     ' v.inputKey=key\n'
     'end\n'),
    ('  v.freeX=clamp(g.x+dx,0,math.max(0,sw-T.cellW))\n'
     '  v.freeY=-clamp(-(g.y+dy),0,math.max(0,sh-T.cellH))\n',
     '  v.freeX=clamp(g.x+dx,0,math.max(0,sw-v.cellW)) -- Modifie : taille de la carte.\n'
     '  v.freeY=-clamp(-(g.y+dy),0,math.max(0,sh-v.cellH))\n'),
    ('   x=clamp(v.freeX,0,math.max(0,sw-T.cellW))\n'
     '   y=-clamp(-v.freeY,0,math.max(0,sh-T.cellH))\n',
     '   x=clamp(v.freeX,0,math.max(0,sw-v.cellW)) -- Modifie : taille de la carte.\n'
     '   y=-clamp(-v.freeY,0,math.max(0,sh-v.cellH))\n'),
    ('function T:endNativeMove()\n',
     '-- Ajout : etirer une carte en tirant son coin en bas a droite (poignee\n'
     '-- native rz3 ;\n'
     '-- LOCK inactif). Mode Libre : cette carte seule ; Vertical, Horizontal :\n'
     "-- toute l'equipe. Proportions gardees, de 75 a 200 %, gardee pour ce\n"
     '-- personnage.\n'
     "-- Modifie (17/11) : seule la largeur compte, au pixel pres : a chaque\n"
     "-- mouvement le jeu a agrandi la fenetre de dx (elle etait a v.cellW) ;\n"
     "-- 1 % = 2 px, le pixel restant est garde pour le mouvement suivant\n"
     "-- (v.resteEtire). Le coin reste sous la souris, la hauteur suit.\n"
     'function T:nativeResize(slot)\n'
     ' if T.inCoords then return end\n'
     ' slot=tonumber(slot)\n'
     ' local v=slot and T.cards[slot]\n'
     " if not ready() or T.failed or not T.uiReady or not T:isEnabled() or db(SAVE..'LOCKED')==1\n"
     '  or not v or not v.member or not v.window.active or not v.scale then return end\n'
     ' local w=tonumber(v.window.w) or v.cellW\n'
     ' local cur=round(v.scale*100)\n'
     ' local total=(w-v.cellW)+(v.resteEtire or 0)\n'
     ' local pas=total>=0 and math.floor(total/2) or -math.floor(-total/2)\n'
     ' local z=clamp(cur+pas,75,200)\n'
     ' v.resteEtire=(z==cur+pas) and total-2*pas or 0\n'
     " if z==cur then changed(v.window,'w',v.cellW);changed(v.window,'h',v.cellH);return end\n"
     " store(T:mode()==2 and (SAVE..'FREE:'..slot..':ZOOM') or (SAVE..'ZOOM'),z)\n"
     ' T.lastTick=nil;T:update(true)\n'
     " -- Mise a jour differee : la fenetre revient a la taille affichee, sinon\n"
     " -- ce dx compterait deux fois au mouvement suivant.\n"
     " if v.cellW~=2*z then changed(v.window,'w',v.cellW);changed(v.window,'h',v.cellH);v.resteEtire=0 end\n"
     'end\n'
     'function T:endNativeMove()\n'),
    ('    local width=T.barW\n'
     "    local prefix=''\n",
     '    local width=v.barW -- Modifie : taille de la carte.\n'
     "    local prefix=''\n"),
    ("   put(v,'grip','color',gripColor)\n",
     "   put(v,'grip','color',gripColor)\n"
     "   if v.etirable then put(v,'rgrip_h','color',gripColor);put(v,'rgrip_v','color',gripColor) end\n"),
    ("  T:geometry(scale,clamp(db('UI:SAVE:PADUI:FONT_DELTA'),-1,1))\n",
     '  -- Ajout : les tailles etirees par le bas des cartes (T:nativeResize), de\n'
     "  -- 75 a 200 % ; le curseur Taille de l'equipe les remet a sa valeur.\n"
     "  if db(SAVE..'ZOOM_BASE')~=scale then\n"
     "   store(SAVE..'ZOOM',0);for i=1,9 do store(SAVE..'FREE:'..i..':ZOOM',0) end\n"
     "   store(SAVE..'ZOOM_BASE',scale)\n"
     '  end\n'
     '  local function zoom(p,defaut) local z=db(p);return (z>=75 and z<=200) and z or defaut end\n'
     "  local equipe=zoom(SAVE..'ZOOM',scale)\n"
     '  local zooms={}\n'
     "  for i=1,9 do zooms[i]=mode==2 and zoom(SAVE..'FREE:'..i..':ZOOM',equipe) or equipe end\n"
     "  T:geometry(equipe,clamp(db('UI:SAVE:PADUI:FONT_DELTA'),-1,1),zooms)\n"),
    (" 'toggle','toggleFromLegacy','retry'}) do\n",
     " 'toggle','toggleFromLegacy','retry','nativeResize'}) do -- Modifie : nativeResize.\n"),
]


def equipe_etirer(fichiers):
    """team_compact.lua : les cartes d'equipe s'etirent par le bas ; tout ou
    rien (apres equipe_une_ligne, equipe_ordre et equipe_colonne)."""
    texte = fichiers.get("team_compact.lua")
    if isinstance(texte, bytes):
        texte = texte.decode("utf-8", "surrogateescape")
    if not isinstance(texte, str) or not all(texte.count(a) == 1 for a, _b in EQUIPE_ETIRER):
        return
    for a, b in EQUIPE_ETIRER:
        texte = texte.replace(a, b)
    fichiers["team_compact.lua"] = texte


# Equipe (13/11, Ludo) : une opacite pour TOUTES les cartes d'equipe en meme
# temps, quel que soit le membre cible. Reglages PadUI, page Disposition,
# cadre Fenetres d'equipe : ligne "Opacite (toutes les fenetres)" - / + de 10
# a 100 % (UI:SAVE:PADUI:TEAM_MODULAR:ALPHA, retenue par personnage ; 0 = pas
# reglee : les cartes suivent la Transparence de PadUI, comme avant). Fond et
# jauges des cartes la prennent, le texte reste net. La ligne prend 32 px :
# LOCK et Replacer, puis la suite de la page (barre d'objets, minuteurs,
# note, alerte boss, vie basse) descendent d'autant, la page passe a 420 px
# (comme Fenetres, PAGE_FENETRES ; fenetre de 540).
EQUIPE_OPACITE = [
    ("overflow='Raster gr\\195\\182\\195\\159er als Bildschirm: Gr\\195\\182\\195\\159e oder Zeilen/Spalten anpassen.'}",
     "overflow='Raster gr\\195\\182\\195\\159er als Bildschirm: Gr\\195\\182\\195\\159e oder Zeilen/Spalten anpassen.', "
     "alpha='Deckkraft (alle Fenster)'}"),
    ("overflow='Grid exceeds screen: adjust scale or row/column count.'}",
     "overflow='Grid exceeds screen: adjust scale or row/column count.', alpha='Opacity (all windows)'}"),
    ("overflow='Grille trop grande : ajuster la taille ou les lignes/colonnes.'}",
     "overflow='Grille trop grande : ajuster la taille ou les lignes/colonnes.', "
     "alpha='Opacit\\195\\169 (toutes les fen\\195\\170tres)'}"),
    (" for _,k in ipairs({'INIT','ENABLED','COLUMNS','ROWS','LOCKED','ANCHOR_X','ANCHOR_Y','ZOOM','ZOOM_BASE'}) do leaf(SAVE..k) end\n",
     " -- Modifie : ALPHA, l'opacite de toutes les cartes (T:changeAlpha).\n"
     " for _,k in ipairs({'INIT','ENABLED','COLUMNS','ROWS','LOCKED','ANCHOR_X','ANCHOR_Y','ZOOM','ZOOM_BASE','ALPHA'}) do leaf(SAVE..k) end\n"),
    ('<group id="modular_team" posref="TL TL" w="342" h="172">',
     '<group id="modular_team" posref="TL TL" w="342" h="204">'),
    (" button('lock',0,-143,164,'RyzomTeamUI:toggleLock()')\n"
     " button('reset',171,-143,165,'RyzomTeamUI:resetPositions()')\n",
     " -- Ajout : l'opacite de toutes les cartes (T:changeAlpha) ; LOCK et\n"
     " -- Replacer descendent d'une ligne (cadre de 204 px au lieu de 172).\n"
     " label('alpha_label',0,-149,10,210)\n"
     " button('alpha_less',214,-143,28,'RyzomTeamUI:changeAlpha(-1)')\n"
     " label('alpha',252,-149,10,46)\n"
     " button('alpha_more',300,-143,28,'RyzomTeamUI:changeAlpha(1)')\n"
     " button('lock',0,-175,164,'RyzomTeamUI:toggleLock()')\n"
     " button('reset',171,-175,165,'RyzomTeamUI:resetPositions()')\n"),
    ("  local ys={item_layout_text=-180,timer_scale_text=-241,timer_scale_slider=-263,timer_scale_value=-266,layout_note=-296}\n"
     "  for i=0,2 do ys['item_layout'..i]=-202;ys['item_layout'..i..'_back']=-202;ys['item_layout'..i..'_text']=-207 end\n",
     "  -- Modifie : 32 px de plus pour la ligne Opacite (T:changeAlpha) ; l'alerte\n"
     "  -- boss et la vie basse descendent aussi, la page passe a 420 px.\n"
     "  local ys={item_layout_text=-212,timer_scale_text=-273,timer_scale_slider=-295,timer_scale_value=-298,layout_note=-328,\n"
     "   boss_alert_text=-362,boss_alert_back=-356,boss_alert_button_text=-361,boss_alert=-356,lowhp_text=-394}\n"
     "  for i=0,2 do ys['item_layout'..i]=-234;ys['item_layout'..i..'_back']=-234;ys['item_layout'..i..'_text']=-239 end\n"
     "  for _,k in ipairs({'toggle','15','25','35'}) do ys['lowhp_'..k]=-388;ys['lowhp_'..k..'_back']=-388;ys['lowhp_'..k..'_text']=-393 end\n"
     "  changed(page,'h',420)\n"),
    (" label('lock:text',db(SAVE..'LOCKED')==1 and w.locked or w.unlocked)\n",
     " -- Ajout : l'opacite de toutes les cartes (T:changeAlpha).\n"
     " label('alpha_label',w.alpha or '')\n"
     " label('alpha',tostring(math.floor(T:alphaShown()))..' %')\n"
     " label('alpha_less:text','-');label('alpha_more:text','+')\n"
     " label('lock:text',db(SAVE..'LOCKED')==1 and w.locked or w.unlocked)\n"),
    ("function T:toggleLock()\n",
     "-- Ajout (13/11, Ludo) : une opacite pour toutes les cartes d'equipe en meme\n"
     "-- temps, quel que soit le membre cible : de 10 a 100 % par pas de 10\n"
     "-- (TEAM_MODULAR:ALPHA ; 0 = pas reglee, les cartes suivent la Transparence\n"
     "-- de PadUI comme avant). Fond et jauges la prennent, le texte reste net.\n"
     "function T:alpha()\n"
     " local v=db(SAVE..'ALPHA')\n"
     " if v>=10 and v<=100 then return v end\n"
     " return nil\n"
     "end\n"
     "function T:alphaShown()\n"
     " local v=T:alpha()\n"
     " if v then return v end\n"
     " -- Celle que PadUISettings:withTransparency donne aux cartes.\n"
     " local t=tonumber(getDbProp('UI:SAVE:PADUI:TRANSPARENCY'))\n"
     " if t and t>=0 and t<=100 then return 100-math.floor(t) end\n"
     " local a=db('UI:SAVE:PADUI:BACKGROUND_ALPHA')\n"
     " if a==204 or a==230 or a==255 then return round(a*100/255) end\n"
     " return 100\n"
     "end\n"
     "function T:changeAlpha(delta)\n"
     " if not ready() or (delta~=-1 and delta~=1) then return end\n"
     " store(SAVE..'ALPHA',clamp((round(T:alphaShown()/10)+delta)*10,10,100))\n"
     " T:requestUpdate()\n"
     "end\n"
     "function T:toggleLock()\n"),
    (" local function color(c)\n"
     "  if not colors[c] then colors[c]=PadUISettings and PadUISettings:withTransparency(c) or c end\n"
     "  return colors[c]\n"
     " end\n",
     " -- Modifie : l'opacite de l'equipe si elle est reglee (T:changeAlpha), la\n"
     " -- meme pour toutes les cartes ; sinon la Transparence de PadUI.\n"
     " local alpha=T:alpha()\n"
     " local function color(c)\n"
     "  if not colors[c] then\n"
     "   if alpha then colors[c]=(c:gsub('%d+%s*$',tostring(round(255*alpha/100))))\n"
     "   else colors[c]=PadUISettings and PadUISettings:withTransparency(c) or c end\n"
     "  end\n"
     "  return colors[c]\n"
     " end\n"
     " -- Ajout : les jauges (fond et remplissage) restent pleines avec l'opacite\n"
     " -- de l'equipe : seul le fond de la carte la prend (Ludo, 13/11 : a 10 %,\n"
     " -- on ne voyait plus la vie des amis). Sans elle, comme avant.\n"
     " local function gauge(c)\n"
     "  if alpha then return c end\n"
     "  return color(c)\n"
     " end\n"),
    ("    put(v,score..'_back','color',color('35 42 48 255'))\n"
     "    put(v,score..'_fill','color',color(fill))\n",
     "    put(v,score..'_back','color',gauge('35 42 48 255')) -- Modifie : gauge.\n"
     "    put(v,score..'_fill','color',gauge(fill))\n"),
    (" 'toggle','toggleFromLegacy','retry','nativeResize'}) do -- Modifie : nativeResize.\n",
     " 'toggle','toggleFromLegacy','retry','nativeResize','changeAlpha'}) do -- Modifie : nativeResize, changeAlpha.\n"),
]


def equipe_opacite(fichiers):
    """team_compact.lua : une opacite pour toutes les cartes d'equipe, reglee
    dans la page Disposition ; tout ou rien (apres equipe_etirer)."""
    texte = fichiers.get("team_compact.lua")
    if isinstance(texte, bytes):
        texte = texte.decode("utf-8", "surrogateescape")
    if not isinstance(texte, str) or not all(texte.count(a) == 1 for a, _b in EQUIPE_OPACITE):
        return
    for a, b in EQUIPE_OPACITE:
        texte = texte.replace(a, b)
    fichiers["team_compact.lua"] = texte


# Opacite au clic droit (13/11, Ludo) : le clic droit d'une carte d'equipe
# ouvre le menu du membre (team_compact_menu) ; les cartes n'ont pas d'en-tete,
# donc pas le menu d'opacite du jeu. En bas de ce menu, apres Quitter l'equipe
# (reglages_et_equipe), une ligne « Opacite 80 % » avec un curseur a sa droite
# (de 10 a 100 %, par 10 comme la ligne de Disposition), pour toutes les cartes.
# D'abord deux lignes - et + : chaque clic fermait le menu (Ludo, 13/11).
# Source NeL (nel/src/gui) :
# - group_menu.cpp : une ligne selectable="false" ne lance rien et ne ferme
#   pas le menu au clic ; usergroup_r pose a sa droite une copie d'un modele
#   (<template>, comme chat_menu_button du jeu) ; le nom d'une ligne qui ne
#   commence pas par "ui" est affiche tel quel ; la ligne a pour id
#   team_compact_menu:<id> ;
# - widget_manager.cpp : exit_click_b="true" fermait le menu a tout clic
#   relache dedans, curseur compris ; a "false", il se ferme encore sur une
#   ligne d'action (group_menu.cpp) et au clic dehors (exit_click_out).
# Le curseur suit UI:VARIABLES:PADUI:TEAM_ALPHA ; T:click y met l'opacite
# actuelle et le texte de la ligne (langue de PadUI) a l'ouverture du menu,
# T:menuAlpha retient chaque cran (UI:SAVE:PADUI:TEAM_MODULAR:ALPHA).
EQUIPE_OPACITE_MENU_XML = [
    ('  <group type="menu" id="team_compact_menu" extends="base_menu" posref="TL TL" mouse_pos="true" '
     'exit_click_b="true" force_inside_screen="true">\n',
     '  <variable entry="UI:VARIABLES:PADUI:TEAM_ALPHA" type="sint32" value="100" />\n'
     '  <template name="padui_team_alpha" id="curseur" keep="true">\n'
     '    <group id="#id" posref="TL TL" x="0" y="0" w="120" h="16">\n'
     # La barre : le curseur du jeu ne dessine que son bouton (comme
     # slider_back sous les curseurs des Reglages de PadUI), en creux sombre
     # sur le fond du menu (13/11 : sans elle, Ludo ne voyait que le bouton).
     '      <view type="bitmap" id="back" posref="ML ML" x="0" y="0" w="120" h="6" texture="blank.tga" scale="true" '
     'color="20 24 18 230" global_color="false" render_layer="0" />\n'
     '      <ctrl type="scroll" id="slider" posref="ML ML" x="0" y="0" w="120" h="14" scale="true" vertical="false" '
     'align="L" min="10" max="100" step_value="10" tracksize="16" value="UI:VARIABLES:PADUI:TEAM_ALPHA" '
     'tx_bottomleft="w_scroll_L.tga" tx_middle="w_scroll_l123_m.tga" tx_topright="w_scroll_R.tga" onscroll="lua" '
     'params="RyzomTeamUI:menuAlpha()" onscrollend="lua" end_params="RyzomTeamUI:menuAlpha()" global_color="false" />\n'
     '    </group>\n'
     '  </template>\n'
     '  <group type="menu" id="team_compact_menu" extends="base_menu" posref="TL TL" mouse_pos="true" '
     'exit_click_b="false" force_inside_screen="true">\n'),
    ('  </group>\n'
     '  <link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" target="ui:interface:team_compact_menu:leader:active" />\n',
     '    <action id="alpha" name="Opacity" selectable="false" usergroup_r="padui_team_alpha" />\n'
     '  </group>\n'
     '  <link expr="eq(band(@SERVER:GROUP:LEADER_INDEX, 15), 15)" target="ui:interface:team_compact_menu:leader:active" />\n'),
]
EQUIPE_OPACITE_MENU = [
    ("alpha='Deckkraft (alle Fenster)'}",
     "alpha='Deckkraft (alle Fenster)', menu_alpha='Deckkraft'}"),
    ("alpha='Opacity (all windows)'}",
     "alpha='Opacity (all windows)', menu_alpha='Opacity'}"),
    ("alpha='Opacit\\195\\169 (toutes les fen\\195\\170tres)'}",
     "alpha='Opacit\\195\\169 (toutes les fen\\195\\170tres)', menu_alpha='Opacit\\195\\169'}"),
    ("function T:changeAlpha(delta)\n",
     "-- Ajout : la ligne Opacite du clic droit (equipe_opacite_menu) : son texte\n"
     "-- dit la valeur ; chaque cran du curseur vaut pour toutes les cartes.\n"
     "function T:menuAlphaLabel(a)\n"
     " local w=labels()\n"
     " local v=ui('ui:interface:team_compact_menu:alpha')\n"
     " if v and w.menu_alpha then pcall(function() v.hardtext=w.menu_alpha..' '..tostring(a)..' %' end) end\n"
     "end\n"
     "function T:menuAlpha()\n"
     " if not ready() then return end\n"
     " local v=tonumber(getDbProp('UI:VARIABLES:PADUI:TEAM_ALPHA'))\n"
     " if not v then return end\n"
     " v=clamp(round(v/10)*10,10,100)\n"
     " if db(SAVE..'ALPHA')~=v then store(SAVE..'ALPHA',v);T:requestUpdate() end\n"
     " T:menuAlphaLabel(v)\n"
     "end\n"
     "function T:changeAlpha(delta)\n"),
    ("  T.menuMember={name=m.name,self=m.self,index=m.index,uid=m.uid,nameId=m.nameId}\n"
     "  runAH(getUICaller(),'active_menu','menu=ui:interface:team_compact_menu')\n",
     "  T.menuMember={name=m.name,self=m.self,index=m.index,uid=m.uid,nameId=m.nameId}\n"
     "  -- Ajout : le curseur Opacite du menu a la valeur actuelle, et son texte.\n"
     "  local a=clamp(round(T:alphaShown()/10)*10,10,100)\n"
     "  pcall(setDbProp,'UI:VARIABLES:PADUI:TEAM_ALPHA',a)\n"
     "  T:menuAlphaLabel(a)\n"
     "  runAH(getUICaller(),'active_menu','menu=ui:interface:team_compact_menu')\n"),
    ("'retry','nativeResize','changeAlpha'}) do -- Modifie : nativeResize, changeAlpha.",
     "'retry','nativeResize','changeAlpha','menuAlpha'}) do -- Modifie : nativeResize, changeAlpha, menuAlpha."),
]


def equipe_opacite_menu(fichiers):
    """interaction.xml et team_compact.lua : le curseur Opacite au clic droit
    d'une carte d'equipe ; tout ou rien (apres equipe_opacite et
    reglages_et_equipe)."""
    xml, lua = fichiers.get("interaction.xml"), fichiers.get("team_compact.lua")
    if isinstance(lua, bytes):
        lua = lua.decode("utf-8", "surrogateescape")
    if not isinstance(xml, str) or not isinstance(lua, str):
        return
    if not all(xml.count(a) == 1 for a, _b in EQUIPE_OPACITE_MENU_XML):
        return
    if not all(lua.count(a) == 1 for a, _b in EQUIPE_OPACITE_MENU):
        return
    for a, b in EQUIPE_OPACITE_MENU_XML:
        xml = xml.replace(a, b)
    for a, b in EQUIPE_OPACITE_MENU:
        lua = lua.replace(a, b)
    fichiers["interaction.xml"], fichiers["team_compact.lua"] = xml, lua


# PadUI-Public (amont), repris le 06/11 a la demande de Ludo.
# 1. PR no 4 du 25/10 (fix/client-update-window-registry) : PadAuras allume ou
#    eteint (UI:SAVE:PADUI:AURAS:ENABLED, allume par defaut) a part de la
#    fenetre visible ; l'apercu ouvert depuis la barre des taches s'arrete
#    seul ; la fenetre se montre des qu'une alerte existe. Le bouton de la
#    barre des taches (win_button, casse depuis la mise a jour du client)
#    devient un bouton a bascule qui appelle PadUIAuras:menuToggle(). La
#    fenetre Defense de la meme PR est deja la (defense/).
#    AURAS_AMONT : les 4 morceaux du patch de padui_auras.lua, mot pour mot.
AURAS_AMONT = [
    (
     'local A=PadUIAuras\n'
     "local ROOT='ui:interface:padui_auras'\n"
     "local TEMP='UI:VARIABLES:PADUI:AURAS:'\n"
     'local words={\n'
     " de={test='Test',tip='Testanzeige für 5 Sekunden. Testkachel am Hintergrund ziehen.',bonus='Buff läuft aus',malus='Debuff läuft aus',demo='Testanzeige',position='Position in den sichtbaren Bereich zurücksetzen'},\n"
     " en={test='Test',tip='Show a 5-second preview. Drag the preview tile background.',bonus='Buff expires',malus='Debuff expires',demo='Preview',position='Reset position to the visible area'},\n",
     'local A=PadUIAuras\n'
     "local ROOT='ui:interface:padui_auras'\n"
     "local TEMP='UI:VARIABLES:PADUI:AURAS:'\n"
     "local SAVE='UI:SAVE:PADUI:AURAS:'\n"
     'local words={\n'
     " de={test='Test',tip='Testanzeige für 5 Sekunden. Testkachel am Hintergrund ziehen.',bonus='Buff läuft aus',malus='Debuff läuft aus',demo='Testanzeige',position='Position in den sichtbaren Bereich zurücksetzen'},\n"
     " en={test='Test',tip='Show a 5-second preview. Drag the preview tile background.',bonus='Buff expires',malus='Debuff expires',demo='Preview',position='Reset position to the visible area'},\n"),
    (
     ' -- Smooth clock: 100 units per game cycle, 1000 units per second.\n'
     ' return smooth>0 and math.max(current,smooth/100) or current\n'
     'end\n'
     'function A:test()\n'
     ' if not game or not game.InGameDbInitialized then return end\n'
     ' A.placing=not A.placing\n'
     ' if A.placing then\n'
     '  A.demoStart=nltime.getLocalTime()\n'
     '  A.demoSheet=0\n'
     '  for i=0,11 do\n'
     "   local sheet=db('SERVER:MODIFIERS:BONUS:'..i..':SHEET')\n"
     '   if sheet~=0 then A.demoSheet=sheet;break end\n'
     '  end\n'
     "  if A.demoSheet==0 then A.demoSheet=getSheetId('mod_dodge_success.sbrick') end\n"
     '  local window=getUI(ROOT)\n'
     '  if window then window.active=true end\n'
     "  runAH(nil,'set','target_property='..ROOT..':opened|value=1')\n"
     ' end\n'
     ' A:update()\n'
     'end\n'
     'function A:resetPosition()\n'
     ' local window=getUI(ROOT)\n'
     ' if not window then return end\n'
     ' local width,height=getWindowSize()\n',
     ' -- Smooth clock: 100 units per game cycle, 1000 units per second.\n'
     ' return smooth>0 and math.max(current,smooth/100) or current\n'
     'end\n'
     'function A:isEnabled()\n'
     " return db(SAVE..'ENABLED')~=0\n"
     'end\n'
     'function A:setEnabled(enabled,preview)\n'
     ' enabled=enabled and true or false\n'
     " setDbProp(SAVE..'ENABLED',enabled and 1 or 0)\n"
     ' A.placing=false\n'
     ' A.menuPreview=false\n'
     ' A.autoHidden=false\n'
     ' local window=getUI(ROOT)\n'
     ' if not enabled then\n'
     '  if window then window.active=false end\n'
     "  setDbProp('UI:VARIABLES:ISACTIVE:PADUI_AURAS',0)\n"
     '  return\n'
     ' end\n'
     ' if preview then\n'
     '  A:beginPreview()\n'
     '  A.placing=false\n'
     '  A.menuPreview=true\n'
     '  A.menuPreviewStart=A.demoStart\n'
     ' end\n'
     ' if window then\n'
     '  window.active=true\n'
     "  runAH(nil,'set','target_property='..ROOT..':opened|value=1')\n"
     ' end\n'
     ' A:update()\n'
     'end\n'
     'function A:toggleEnabled()\n'
     ' A:setEnabled(not A:isEnabled(),true)\n'
     'end\n'
     'function A:beginPreview()\n'
     ' A.placing=true\n'
     ' A.demoStart=nltime.getLocalTime()\n'
     ' A.demoSheet=0\n'
     ' for i=0,11 do\n'
     "  local sheet=db('SERVER:MODIFIERS:BONUS:'..i..':SHEET')\n"
     '  if sheet~=0 then A.demoSheet=sheet;break end\n'
     ' end\n'
     " if A.demoSheet==0 then A.demoSheet=getSheetId('mod_dodge_success.sbrick') end\n"
     'end\n'
     'function A:test()\n'
     ' if not game or not game.InGameDbInitialized then return end\n'
     " if not A:isEnabled() then setDbProp(SAVE..'ENABLED',1) end\n"
     ' A.menuPreview=false\n'
     ' if A.placing then A.placing=false else A:beginPreview() end\n'
     ' if A.placing then\n'
     '  local window=getUI(ROOT)\n'
     '  if window then window.active=true end\n'
     "  runAH(nil,'set','target_property='..ROOT..':opened|value=1')\n"
     ' end\n'
     ' A:update()\n'
     'end\n'
     'function A:menuToggle()\n'
     ' if not game or not game.InGameDbInitialized then return end\n'
     ' A:toggleEnabled()\n'
     'end\n'
     'function A:resetPosition()\n'
     " setDbProp(SAVE..'ENABLED',1)\n"
     ' local window=getUI(ROOT)\n'
     ' if not window then return end\n'
     ' local width,height=getWindowSize()\n'),
    (
     ' local window=getUI(ROOT)\n'
     " local header=getUI(ROOT..':header_opened')\n"
     ' if not window or not header then return end\n'
     " if db('UI:SAVE:PADUI:AURAS:PLACED_012')==0 then A:resetPosition() end\n"
     " setDbProp('UI:VARIABLES:ISACTIVE:PADUI_AURAS',window.active and 1 or 0)\n"
     ' local tick=A:tickNow()\n'
     ' local entries=A:collect(tick)\n'
     ' -- Hide the native container completely while there are no aura tiles.\n'
     ' -- Remember only automatic hiding so a manually hidden window stays hidden.\n'
     ' if #entries==0 and not A.placing then\n'
     '  if window.active then A.autoHidden=true;window.active=false end\n'
     ' elseif A.autoHidden then\n'
     '  window.active=true\n'
     '  A.autoHidden=false\n'
     ' end\n'
     ' if A.placing then\n'
     '  local duration=A:warningSeconds()\n'
     '  local elapsed=math.max(0,nltime.getLocalTime()-(A.demoStart or nltime.getLocalTime()))/1000\n'
     '  -- Preview stays in the first slot so real effects cannot move the drag target.\n'
     "  table.insert(entries,1,{sheet=A.demoSheet,seconds=duration-(elapsed%duration),kind='demo'})\n"
     ' end\n'
     ' local text,lang=A:texts()\n'
     " local page=getUI('ui:interface:padui_settings:content:page2')\n",
     ' local window=getUI(ROOT)\n'
     " local header=getUI(ROOT..':header_opened')\n"
     ' if not window or not header then return end\n'
     ' if not A:isEnabled() then\n'
     '  A.placing=false\n'
     '  A.menuPreview=false\n'
     '  A.autoHidden=false\n'
     '  if window.active then window.active=false end\n'
     "  setDbProp('UI:VARIABLES:ISACTIVE:PADUI_AURAS',0)\n"
     '  return\n'
     ' end\n'
     " if db('UI:SAVE:PADUI:AURAS:PLACED_012')==0 then A:resetPosition() end\n"
     ' local tick=A:tickNow()\n'
     ' local entries=A:collect(tick)\n'
     ' local duration=A:warningSeconds()\n'
     ' local now=nltime.getLocalTime()\n'
     ' local menuPreviewSeconds=nil\n'
     ' if A.menuPreview then\n'
     '  local elapsed=math.max(0,now-(A.menuPreviewStart or now))/1000\n'
     '  if elapsed>=duration then\n'
     '   A.menuPreview=false\n'
     '  else\n'
     '   menuPreviewSeconds=duration-elapsed\n'
     '  end\n'
     ' end\n'
     ' -- Enabled state is separate from transient window visibility.\n'
     ' -- When enabled, real warnings or previews are always shown; otherwise the\n'
     ' -- container stays hidden without disabling PadAuras itself.\n'
     ' local shouldShow=#entries>0 or A.placing or menuPreviewSeconds~=nil\n'
     ' if window.active~=shouldShow then window.active=shouldShow end\n'
     ' local visible=window.active and 1 or 0\n'
     " if db('UI:VARIABLES:ISACTIVE:PADUI_AURAS')~=visible then\n"
     "  setDbProp('UI:VARIABLES:ISACTIVE:PADUI_AURAS',visible)\n"
     ' end\n'
     ' if A.placing then\n'
     '  local elapsed=math.max(0,now-(A.demoStart or now))/1000\n'
     '  -- Placement preview deliberately loops until the test mode is toggled off.\n'
     "  table.insert(entries,1,{sheet=A.demoSheet,seconds=duration-(elapsed%duration),kind='demo'})\n"
     ' elseif menuPreviewSeconds then\n'
     '  -- Window-registry preview is one-shot and disappears after the warning time.\n'
     "  table.insert(entries,1,{sheet=A.demoSheet,seconds=menuPreviewSeconds,kind='demo'})\n"
     ' end\n'
     ' local text,lang=A:texts()\n'
     " local page=getUI('ui:interface:padui_settings:content:page2')\n"),
    (
     'end\n'
     '\n'
     '-- Settings/catalog are saved per character, independently of alert slot order.\n'
     "local SAVE='UI:SAVE:PADUI:AURAS:'\n"
     "local MODAL='ui:interface:padui_settings:content:page2'\n"
     "local PICK='UI:VARIABLES:PADUI:AURAS_PICK:'\n"
     'local TIMES={3,5,10,15,30}\n',
     'end\n'
     '\n'
     '-- Settings/catalog are saved per character, independently of alert slot order.\n'
     "local MODAL='ui:interface:padui_settings:content:page2'\n"
     "local PICK='UI:VARIABLES:PADUI:AURAS_PICK:'\n"
     'local TIMES={3,5,10,15,30}\n'),
]
AURAS_AUTRES = [
    ("interaction.xml",
     '<variable entry="UI:SAVE:PADUI:AURAS:PLACED_012" type="sint32" value="0" />\n',
     '<variable entry="UI:SAVE:PADUI:AURAS:PLACED_012" type="sint32" value="0" />\n'
     '<variable entry="UI:SAVE:PADUI:AURAS:ENABLED" type="sint32" value="1" />\n'),
    ("padui_settings.lua",
     " local w=getUI('ui:interface:'..spec[1]);if not w then return end\n w.active=not w.active\n",
     " -- Ajout (amont, 25/10) : PadAuras s'allume ou s'eteint, la fenetre suit.\n"
     " if spec[1]=='padui_auras' and PadUIAuras and PadUIAuras.toggleEnabled then\n"
     "  PadUIAuras:toggleEnabled();S:refresh();return\n"
     " end\n"
     " local w=getUI('ui:interface:'..spec[1]);if not w then return end\n w.active=not w.active\n"),
]


# Le bouton de la barre des taches (amont), sous le parent de l'ancien.
AURAS_BOUTON = (
     '<group id="padui_auras" sizeref="w" w="0" h="14" x="0" y="-4" posref="BL TL" posparent="{parent}">\n'
     '\t\t\t<ctrl type="button" id="but" button_type="toggle_button" x="8" y="0" posref="ML ML"\n'
     '\t\t\t\ttx_normal="W_slot_on.tga" tx_pushed="W_opacity_on.tga"\n'
     '\t\t\t\tcolor="UI:SAVE:WIN:COLORS:INV" col_pushed="UI:SAVE:WIN:COLORS:INV" col_over="UI:SAVE:WIN:COLORS:INV"\n'
     '\t\t\t\tglobal_color_normal="false" global_color_over="false" global_color_pushed="false" />\n'
     '\t\t\t<view type="text" id="text" posparent="but" posref="MR ML" x="4" y="-3" fontsize="11" global_color="false"\n'
     '\t\t\t\tcolor="UI:SAVE:WIN:COLORS:INV" shadow="true" hardtext="PadAuras" />\n'
     '\t\t\t<view type="text" id="key" posref="MR MR" x="-8" y="-2" fontsize="8" global_color="false"\n'
     '\t\t\t\tcolor="UI:SAVE:WIN:COLORS:INV" shadow="true" hardtext="uiNotAssigned" />\n'
     '\t\t\t<ctrl type="button" id="over" posref="TL TL" sizeref="w" w="0" h="14" button_type="push_button" scale="true" render_layer="2"\n'
     '\t\t\t\ttx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"\n'
     '\t\t\t\tcolor="0 0 0 0" col_pushed="0 0 0 0" col_over="255 255 255 24"\n'
     '\t\t\t\tglobal_color_normal="false" global_color_pushed="false" global_color_over="false"\n'
     '\t\t\t\tonclick_l="lua" params_l="PadUIAuras:menuToggle()" />\n'
     '\t\t\t<link expr="@UI:SAVE:PADUI:AURAS:ENABLED" target="but:pushed" />\n'
     '\t\t\t<link expr="ifthenelse(eq(@UI:SAVE:PADUI:AURAS:ENABLED,1), makeRGB(255,255,255), intToColor(@UI:SAVE:WIN:COLORS:INV))"\n'
     '\t\t\t\ttarget="text:color_rgba,key:color_rgba" />\n'
     '\t\t\t<link expr="intToColor(@UI:SAVE:WIN:COLORS:INV)" target="but:col_normal_rgba,but:col_over_rgba,but:col_pushed_rgba" />\n'
     '\t\t</group>')
AURAS_WINDOWON = "function S:windowOn(spec,w)\n"
AURAS_FIN = " S.startupRetries=3;S.lastTick=nil;S:apply(true);S:refresh()\nend\n"
AURAS_WINDOWON_ENVELOPPE = (
    "\n-- Ajout (amont, 25/10) : PadAuras coche dans les Reglages s'il est allume.\n"
    "do\n"
    " local windowOn=S.windowOn\n"
    " function S:windowOn(spec,w)\n"
    "  if spec[1]=='padui_auras' and PadUIAuras and PadUIAuras.isEnabled then return PadUIAuras:isEnabled() end\n"
    "  return windowOn(self,spec,w)\n"
    " end\n"
    "end\n")
AURAS_COCHE = "  pl(1,'window'..i..'_text',(w and w.active and '[x] ' or '[ ] ')..t[spec[3]])\n"
AURAS_COCHE_AMONT = ("  local checked=(spec[1]=='padui_auras' and PadUIAuras and PadUIAuras:isEnabled()) or (w and w.active)\n"
                     "  pl(1,'window'..i..'_text',(checked and '[x] ' or '[ ] ')..t[spec[3]])\n")


def auras_amont(fichiers):
    """PadAuras de PadUI-Public (PR no 4) : padui_auras.lua, interaction.xml,
    padui_settings.lua et taskbar.xml ensemble, ou rien."""
    textes = {}
    for nom in ("padui_auras.lua", "interaction.xml", "padui_settings.lua", "taskbar.xml"):
        v = fichiers.get(nom)
        textes[nom] = v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    paires = [("padui_auras.lua", a, b) for a, b in AURAS_AMONT] + AURAS_AUTRES
    # La case cochee des Reglages : PadAuras coche s'il est allume. Avec les
    # mods, notre S:windowOn decide ; sans, l'expression d'origine (amont).
    reglages = textes["padui_settings.lua"]
    if isinstance(reglages, str) and reglages.count(AURAS_WINDOWON) == 1:
        # Enveloppe en fin de fichier : le bloc du module qui ecrit S:windowOn
        # reste entier (l'installateur reconnait ses modules a leurs blocs).
        paires.append(("padui_settings.lua", AURAS_FIN, AURAS_FIN + AURAS_WINDOWON_ENVELOPPE))
    else:
        paires.append(("padui_settings.lua", AURAS_COCHE, AURAS_COCHE_AMONT))
    # Le bouton de la barre des taches, quel que soit son parent (la refonte
    # en retire et en rechaine).
    barre = re.findall(r'<instance template="win_button" id="padui_auras" [^>]*/>', textes["taskbar.xml"] or "")
    parent = re.search(r'posparent="([^"]*)"', barre[0]) if len(barre) == 1 else None
    if not parent:
        return
    paires.append(("taskbar.xml", barre[0], AURAS_BOUTON.replace("{parent}", parent.group(1))))
    if not all(isinstance(textes[n], str) and textes[n].count(a) == 1 for n, a, _b in paires):
        return
    for n, a, b in paires:
        textes[n] = textes[n].replace(a, b)
    fichiers.update(textes)


# 2. Alerte vie basse (PadUI-Public, fusion du 30/10, sans ses retouches de
#    performances) : l'ecran se teinte de rouge, en douce pulsation, quand la
#    vie passe sous 15, 25 ou 35 % (25 par defaut, allumee par defaut) ; plus
#    fort sous 15 %. Le controleur est dans padui_settings.lua, comme en
#    amont (un .lua de plus manquerait aux installations par liens). Ses
#    reglages : page Disposition, une rangee sous la note (en amont : page
#    Fenetres, deja pleine chez nous).
VIE_BASSE_LUA = (
    "\n-- Ajout (PadUI-Public, 30/10) : l'alerte vie basse, teinte rouge de l'ecran.\n"
    "do\n"
    "PadUILowHealth = PadUILowHealth or {}\n"
    "local H = PadUILowHealth\n"
    "local ROOT = 'ui:interface:padui_low_hp_overlay'\n"
    "local ENABLED = 'UI:SAVE:PADUI:LOW_HP:ENABLED'\n"
    "local THRESHOLD = 'UI:SAVE:PADUI:LOW_HP:THRESHOLD'\n"
    "local HP = 'UI:VARIABLES:USER:HP_RATIO'\n"
    "local function read(path)\n"
    " local ok,value=pcall(getDbProp,path)\n"
    " return ok and tonumber(value) or nil\n"
    "end\n"
    "local function put(node,key,value)\n"
    " if node and node[key]~=value then node[key]=value end\n"
    "end\n"
    "function H:limit()\n"
    " local v=read(THRESHOLD)\n"
    " return (v==15 or v==25 or v==35) and v or 25\n"
    "end\n"
    "function H:hide(reset)\n"
    " local group=getUI(ROOT,false)\n"
    " put(group,'active',false)\n"
    " H.warning=false\n"
    " if reset then H.seenHP=false;H.lastTime=nil end\n"
    "end\n"
    "function H:update(force)\n"
    " if not game or not game.InGameDbInitialized or (isPlayerReady and not isPlayerReady()) then\n"
    "  H:hide(true)\n"
    "  return\n"
    " end\n"
    " local now=nltime.getLocalTime()\n"
    " if not force and H.lastTime and now>=H.lastTime and now-H.lastTime<200 then return end\n"
    " H.lastTime=now\n"
    " if read(ENABLED)~=1 then H:hide();return end\n"
    " local ratio=read(HP)\n"
    " if not ratio or ratio<0 or ratio>1024 then H:hide();return end\n"
    " -- DB initialization may expose zero HP before the character is actually ready.\n"
    " if ratio>0 then H.seenHP=true end\n"
    " if not H.seenHP then H:hide();return end\n"
    " local threshold=H:limit()\n"
    " if H.warning then\n"
    "  if ratio*100 >= (threshold+5)*1024 then H.warning=false end\n"
    " elseif ratio*100 <= threshold*1024 then\n"
    "  H.warning=true\n"
    " end\n"
    " if not H.warning then H:hide();return end\n"
    " local group=getUI(ROOT,false)\n"
    " if not group then return end\n"
    " local tint=getUI(ROOT..':tint',false)\n"
    " if not tint then return end\n"
    " local width,height=getWindowSize()\n"
    " width=tonumber(width);height=tonumber(height)\n"
    " if not width or not height or width<1 or height<1 then H:hide();return end\n"
    " width=math.floor(width);height=math.floor(height)\n"
    " put(group,'w',width);put(group,'h',height)\n"
    " put(tint,'w',width);put(tint,'h',height)\n"
    " -- Gentle 1.6 s triangular pulse instead of a hard blink.\n"
    " local wave=(now%1600)/800\n"
    " if wave>1 then wave=2-wave end\n"
    " local critical=ratio*100 <= 15*1024\n"
    " local base=critical and 22 or 12\n"
    " local range=critical and 30 or 24\n"
    " local alpha=math.floor(base+range*wave+0.5)\n"
    " put(tint,'color','185 15 15 '..alpha)\n"
    " put(group,'active',true)\n"
    "end\n"
    "function H:start()\n"
    " H.warning=false;H.seenHP=false;H.lastTime=nil\n"
    " H:update(true)\n"
    "end\n"
    "end\n")
VIE_BASSE_REGLAGES = (
    "-- Ajout (PadUI-Public, 30/10) : l'alerte vie basse, allumee ou coupee, et son seuil.\n"
    "function S:toggleLowHP()\n"
    " local key=SAVE..'LOW_HP:ENABLED'\n"
    " setDbProp(key,(tonumber(getDbProp(key)) or 0)==1 and 0 or 1)\n"
    " if PadUILowHealth then PadUILowHealth:update(true) end\n"
    " S:refresh()\n"
    "end\n"
    "function S:setLowHPThreshold(value)\n"
    " if value~=15 and value~=25 and value~=35 then return end\n"
    " setDbProp(SAVE..'LOW_HP:THRESHOLD',value)\n"
    " if PadUILowHealth then PadUILowHealth:update(true) end\n"
    " S:refresh()\n"
    "end\n")
VIE_BASSE_RANGEE_LUA = (
    "-- Ajout (amont) : la rangee de l'alerte vie basse (LOW_HP).\n"
    " pl(3,'lowhp_text',PadUI:language()=='de' and 'Warnung bei wenig Leben'\n"
    "  or (PadUI:language()=='fr' and 'Alerte vie basse' or 'Low health warning'))\n"
    " pl(3,'lowhp_toggle_text',(tonumber(getDbProp(SAVE..'LOW_HP:ENABLED')) or 0)==1 and t.on or t.off)\n"
    " local hpLimit=tonumber(getDbProp(SAVE..'LOW_HP:THRESHOLD')) or 25\n"
    " for _,v in ipairs({15,25,35}) do pl(3,'lowhp_'..v..'_text',(hpLimit==v and '[x] ' or '')..v..'%') end\n ")


def _vie_basse_bouton(ident, x, w, action):
    return (f'<view type="bitmap" id="{ident}_back" posref="TL TL" x="{x}" y="-356" w="{w}" h="26" '
            'texture="blank.tga" scale="true" color="35 45 53 220" global_color="false" render_layer="0" />'
            f'<view type="text" id="{ident}_text" posref="TL TL" x="{x + 5}" y="-361" hardtext="" fontsize="11" '
            f'line_maxw="{w - 10}" multi_line="false" color="245 235 210 255" shadow="true" global_color="false" />'
            f'<ctrl type="button" id="{ident}" posref="TL TL" x="{x}" y="-356" w="{w}" h="26" '
            'button_type="push_button" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" '
            'color="0 0 0 0" col_pushed="0 0 0 0" col_over="110 235 225 40" onclick_l="lua" '
            f'params_l="{action}" />')


VIE_BASSE_RANGEE_XML = (
    '<view type="text" id="lowhp_text" posref="TL TL" x="0" y="-362" hardtext="" fontsize="12" '
    'line_maxw="112" multi_line="false" color="245 235 210 255" shadow="true" global_color="false" />'
    + _vie_basse_bouton("lowhp_toggle", 118, 60, "PadUISettings:toggleLowHP()")
    + "".join(_vie_basse_bouton(f"lowhp_{v}", x, 48, f"PadUISettings:setLowHPThreshold({v})")
              for v, x in ((15, 184), (25, 236), (35, 288))))
VIE_BASSE_CALQUE = (
    '<!-- Ajout (PadUI-Public, 30/10) : la teinte de l\'alerte vie basse, sans clic ni souris. -->\n'
    '<group id="padui_low_hp_overlay" x="0" y="0" w="1" h="1" posref="BL BL" active="false" use_cursor="false" '
    'child_resize_w="false" child_resize_h="false">\n'
    '  <view type="bitmap" id="tint" x="0" y="0" w="1" h="1" posref="BL BL" texture="blank.tga" scale="true" '
    'color="185 15 15 12" global_color="false" />\n'
    '</group>\n'
    '<tree node="padui_low_hp_overlay" />\n'
    '<link expr="depends(@UI:VARIABLES:CURRENT_SMOOTH_SERVER_TICK)" action="lua" params="PadUILowHealth:update()" />\n')


def vie_basse(fichiers):
    """L'alerte vie basse de PadUI-Public : padui_settings.lua, padui_core.lua
    et interaction.xml ensemble, ou rien."""
    textes = {}
    for nom in ("padui_settings.lua", "padui_core.lua", "interaction.xml"):
        v = fichiers.get(nom)
        textes[nom] = v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
    if not all(isinstance(t, str) for t in textes.values()):
        return
    paires = paires_vie_basse(textes["interaction.xml"])
    if not paires or not all(textes[n].count(a) == 1 for n, a, _b in paires):
        return
    for n, a, b in paires:
        textes[n] = textes[n].replace(a, b)
    fichiers.update(textes)


def paires_vie_basse(interaction):
    """Les (fichier, ancien, nouveau) de l'alerte vie basse ; None si la note
    de la page Disposition n'est pas la une seule fois."""
    note = re.findall(r'<view type="text" id="layout_note" [^>]*/>', interaction)
    if len(note) != 1:
        return None
    variable = '<variable entry="UI:SAVE:PADUI:AURAS:PLACED_012" type="sint32" value="0" />\n'
    return [
        ("padui_settings.lua", "function S:toggleSelf()\n", VIE_BASSE_REGLAGES + "function S:toggleSelf()\n"),
        # Apres l'instruction, avant la note : les blocs d'Environs (alerte
        # boss) restent entiers.
        ("padui_settings.lua", "pl(3,'team_layout_text',t.team_layout);",
         "pl(3,'team_layout_text',t.team_layout);\n" + VIE_BASSE_RANGEE_LUA),
        ("padui_settings.lua", " S.startupRetries=3;S.lastTick=nil;S:apply(true);S:refresh()\nend\n",
         " S.startupRetries=3;S.lastTick=nil;S:apply(true);S:refresh()\nend\n" + VIE_BASSE_LUA),
        ("padui_core.lua", " P.Mobs = PadUIMobs\n", " P.Mobs = PadUIMobs\n P.LowHealth = PadUILowHealth\n"),
        ("padui_core.lua", ' for _,name in ipairs({"Skill","Items","Auras","Settings","Timers","Mobs"}) do\n',
         ' for _,name in ipairs({"Skill","Items","Auras","Settings","Timers","Mobs","LowHealth"}) do\n'),
        ("interaction.xml", variable, variable
         + '<variable entry="UI:SAVE:PADUI:LOW_HP:ENABLED" type="sint32" value="1" />\n'
         + '<variable entry="UI:SAVE:PADUI:LOW_HP:THRESHOLD" type="sint32" value="25" />\n'),
        ("interaction.xml", note[0], VIE_BASSE_RANGEE_XML + note[0]),
        ("interaction.xml", "</interface_config>", VIE_BASSE_CALQUE + "</interface_config>"),
    ]


def patrouille_environs(fichiers):
    """padui_mobs.lua : la patrouille de Kirosta en une ligne PATROUILLE ;
    tout ou rien, rien si une ligne manque (Environs absent)."""
    texte = fichiers.get("padui_mobs.lua")
    if not isinstance(texte, str) or texte.count(DEBUT_GROUPEE) != 1 or texte.count(FIN_GROUPEE) != 1:
        return
    if not all(texte.count(a) == n for a, _b, n in PATROUILLE_ENVIRONS):
        return
    fichiers["padui_mobs.lua"] = patrouille_texte(texte)


def patrouille_texte(texte):
    """Les retouches de la patrouille sur un texte, la ou elles tombent (aussi
    sur un bloc de module : etat_installe compare avec elles)."""
    if DEBUT_GROUPEE in texte and FIN_GROUPEE in texte:
        i, j = texte.index(DEBUT_GROUPEE), texte.index(FIN_GROUPEE) + len(FIN_GROUPEE)
        texte = texte[:i] + GROUPEE_NEUVE + texte[j:]
    for a, b, _n in PATROUILLE_ENVIRONS:
        texte = texte.replace(a, b)
    return texte


# Toutes les fenetres s'etirent en largeur et en hauteur (demande de Ludo du
# 25/10 : d'office, pour les fenetres deja la comme pour les nouvelles). A
# chaque fenetre (conteneur) d'un fichier d'interface qui a une largeur et une
# hauteur chiffrees : resizer="true" ; les bornes egales (min = max) ou
# absentes s'ouvrent jusqu'a ETIRE_W x ETIRE_H, le minimum ajoute est petit
# et fixe (ETIRE_MIN_W x ETIRE_MIN_H).
# Restent telles quelles les fenetres que le jeu dimensionne lui-meme : sans
# resizer, il prend la hauteur de leur contenu (contenu absent, a hauteur 0,
# ou child_resize_h) ou leurs procedures la posent (poches, main#2 : 1.0.3,
# devenues hautes de 150 et 300 px, et bloquees par un minimum a la moitie).
# Une fenetre sans hauteur chiffree reste aussi telle quelle.
ETIRE_W, ETIRE_H = 2000, 1600
ETIRE_MIN_W, ETIRE_MIN_H = 32, 16


def _taille_par_le_jeu(tag, suite):
    """Vrai si le jeu dimensionne lui-meme cette fenetre sans resizer."""
    if re.search(r'\sresizer="true"', tag):
        return False
    fin = suite.find("<tree node")
    contenu = re.search(r'<group\s+id="content"[^>]*>', suite[:fin if fin >= 0 else 20000])
    if not contenu:
        return True
    c = contenu.group(0)
    return 'child_resize_h="true"' in c or not re.search(r'\sh="[1-9]\d*"', c)


def etirables(texte):
    """texte (un .xml d'interface) avec toutes ses fenetres etirables."""
    def balise(m):
        b = m.group(0)
        largeur = re.search(r'\sw="(\d+)"', b)
        hauteur = re.search(r'\sh="(\d+)"', b)
        if not (largeur and hauteur) or _taille_par_le_jeu(b, texte[m.end():]):
            return b

        def attr(nom):
            v = re.search(rf'\s{nom}="(\d+)"', b)
            return int(v.group(1)) if v else None

        def poser(nom, valeur):
            nonlocal b
            if re.search(rf'\s{nom}="[^"]*"', b):
                b = re.sub(rf'(\s{nom}=")[^"]*"', rf'\g<1>{valeur}"', b, count=1)
            else:
                b = b[:-1].rstrip("/").rstrip() + f' {nom}="{valeur}"' + ("/>" if b.endswith("/>") else ">")
        poser("resizer", "true")
        for mini, maxi, petit, grand in (("pop_min_w", "pop_max_w", ETIRE_MIN_W, ETIRE_W),
                                         ("pop_min_h", "pop_max_h", ETIRE_MIN_H, ETIRE_H),
                                         ("min_w", "max_w", None, ETIRE_W), ("min_h", "max_h", None, ETIRE_H)):
            a, z = attr(mini), attr(maxi)
            if petit is None:
                # min_w / max_w : seulement s'ils sont la et egaux.
                if a is not None and z is not None and z <= a:
                    poser(maxi, max(grand, a))
                continue
            if a is None:
                poser(mini, petit)
                a = petit
            if z is None or z <= a:
                poser(maxi, max(grand, a))
        return b
    motif = (r'<group\s+(?:type="container"\s+id="[^"]*"|id="[^"]*"\s+type="container"'
             r'|style="container[^"]*"\s+id="[^"]*")[^>]*>')
    return re.sub(motif, balise, texte)


# XP Bar (Atys Workshop) : sa barre etait coupee en bas (12 px de marge sous
# l'en-tete, pas assez avec le cadre) ; 20 px, et la fenetre s'etire
# (pop_min = pop_max avant). 27/11 (Ludo) : en largeur seulement, la barre
# suit la largeur de la fenetre (avant, seul le cadre s'etirait), la largeur
# etiree est gardee a la connexion (relayout la remettait a sa largeur de
# depart), et une croix ferme la fenetre (w_win_close.tga, celle du jeu).
XPBAR_MARGE = "local SLACK_H = 12 "
XPBAR_BORNES = "WIN, winW, WIN_H, winW, winW, WIN_H, WIN_H, INNER_H,"
XPBAR_LARGEUR = "function() win.pop_max_w = self.winW end,"
XPBAR_REMISE = "function() win.w = self.winW end,"
XPBAR_RENDU = "\tself:relayout(win)\n"
XPBAR_SUIT = ("\tself:relayout(win)\n"
              "\t-- PadUI de la Lune : la barre suit la largeur de la fenetre etiree.\n"
              "\tlocal ww = win.w\n"
              "\tif type(ww) == \"number\" and ww ~= self.luneW then\n"
              "\t\tself.luneW = ww\n"
              "\t\tself.barW = math.max(20, ww - 2 * PAD_X - 2 * FRAME_X)\n"
              "\t\tpcall(function() win:find(\"xp_back\").w = self.barW end)\n"
              "\t\tpcall(function() win:find(\"xp_fill\").w = self.barW end)\n"
              "\t\tforce = true\n"
              "\tend\n")
XPBAR_FIN_XML = ('\t\t\tcolor="255 255 255 255" global_color="false" hardtext="" active="false" />\n'
                 '\t</group>\n</group>\n')
XPBAR_CROIX = ('\t\t\tcolor="255 255 255 255" global_color="false" hardtext="" active="false" />\n'
               '\t\t<ctrl type="button" id="xp_close" button_type="push_button" posref="TR TR" x="0" y="0"\n'
               '\t\t\ttx_normal="w_win_close.tga" tx_pushed="w_win_close.tga" tx_over="W_button_14_over.tga"\n'
               '\t\t\tglobal_color_normal="false" global_color_over="false" global_color_pushed="false"\n'
               '\t\t\tonclick_l="lua" params_l="Xpbar:close()" />\n'
               '\t</group>\n</group>\n')


def xpbar_etirable(fichiers):
    """xpbar.lua avec plus de marge et une fenetre etirable : {nom: bytes},
    vide si une ligne n'y est pas (autre version)."""
    lua = "mods/xpbar/xpbar.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    if not all(texte.count(x) == 1 for x in (XPBAR_MARGE, XPBAR_BORNES, XPBAR_LARGEUR)):
        return {}
    texte = (texte.replace(XPBAR_MARGE, "local SLACK_H = 20 ")
             .replace(XPBAR_BORNES, f"WIN, winW, WIN_H, winW, {ETIRE_W}, WIN_H, WIN_H, INNER_H,")
             .replace(XPBAR_LARGEUR, f"function() win.pop_max_w = math.max(self.winW, {ETIRE_W}) end,"))
    # Barre qui suit la largeur, largeur gardee, croix : chacune si sa ligne y est.
    if texte.count(XPBAR_REMISE) == 1:
        texte = texte.replace(XPBAR_REMISE, "function() if win.w < self.winW then win.w = self.winW end end,")
    if texte.count(XPBAR_RENDU) == 1:
        texte = texte.replace(XPBAR_RENDU, XPBAR_SUIT)
    if texte.count(XPBAR_FIN_XML) == 1:
        texte = texte.replace(XPBAR_FIN_XML, XPBAR_CROIX)
    return {lua: texte.encode("utf-8", "surrogateescape")}

# Balises (Atys Workshop) : les fleches < > se maintiennent. Un appui long
# (onlongclick_l, apres le delai de repetition du jeu) lance PadUIRepete
# (padui_settings.lua), qui rejoue le clic du bouton tant que le bouton de la
# souris reste enfonce.
FLECHES_BALISE = ("params_l=\"Beacon:step('%s', -1)\" />", "params_l=\"Beacon:step('%s', 1)\" />")
REPETE = ' onlongclick_l="lua" params_longclick_l="PadUIRepete()" />'


def balises_maintien(fichiers):
    """beacon.lua avec les fleches qui se maintiennent : {nom: bytes}, vide
    si une ligne n'y est pas (autre version)."""
    lua = "mods/beacon/beacon.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    if not all(texte.count(f) == 1 for f in FLECHES_BALISE):
        return {}
    for f in FLECHES_BALISE:
        texte = texte.replace(f, f[:-3] + REPETE)
    return {lua: texte.encode("utf-8", "surrogateescape")}


# Balises en simple (demande de Ludo du 26/10 : « trop de parametres, on s'y
# perd ») : en haut un Style tout fait et la Couleur ; dessous les boutons des
# balises ; les six reglages d'origine replies sous « Reglages avances ».
STYLES_BALISE = [
    ('local LOOK_ROWS = { "shape", "texture", "colour" }\n'
     'local SIZE_ROWS = { "scale", "stack", "lift" }\n'
     'local ROWS = { "shape", "texture", "colour", "scale", "stack", "lift" }\n',
     '-- PadUI de la Lune : Style et Couleur en haut, le reste replie.\n'
     'local LOOK_ROWS = { "style", "colour" }\n'
     'local SIZE_ROWS = { "shape", "texture", "scale", "stack", "lift" }\n'
     'local ROWS = { "style", "shape", "texture", "colour", "scale", "stack", "lift" }\n'),
    ('local SIZE_Y = LOOK_Y - sectionH(LOOK_ROWS) - SECTION_GAP\n'
     'local DO_Y = SIZE_Y - sectionH(SIZE_ROWS) - SECTION_GAP\n'
     'local DO_H = 2 * ROW_H + 2 * BOX_PAD\n'
     'local WIN_H = -(DO_Y - TITLE_H - DO_H) + 46   -- the title bar and frame cost about 46\n',
     '-- PadUI de la Lune : les balises sous le style, les reglages avances en\n'
     '-- dernier (avec la case Translucide) ; replies, la fenetre s\'arrete avant.\n'
     'local DO_Y = LOOK_Y - sectionH(LOOK_ROWS) - SECTION_GAP\n'
     'local DO_H = 2 * ROW_H + 2 * BOX_PAD\n'
     'local SIZE_Y = DO_Y - TITLE_H - DO_H - SECTION_GAP\n'
     'local WIN_H = -(SIZE_Y - sectionH(SIZE_ROWS) - ROW_H) + 46   -- the title bar and frame cost about 46\n'
     'local WIN_H_COURT = -(DO_Y - TITLE_H - DO_H) + 46\n'),
    ('WIN, WIN_W, WIN_H, WIN_W, WIN_W, WIN_H, WIN_H))',
     'WIN, WIN_W, WIN_H_COURT, WIN_W, WIN_W, WIN_H_COURT, WIN_H))'),
    ('\ty = section("size", SIZE_Y, boxH(SIZE_ROWS))\n'
     '\tfor i, name in ipairs(SIZE_ROWS) do row(name, y - BOX_PAD - (i - 1) * ROW_H - 3) end\n',
     '\tlocal yAvance = section("size", SIZE_Y, boxH(SIZE_ROWS) + ROW_H)\n'
     '\tfor i, name in ipairs(SIZE_ROWS) do row(name, yAvance - BOX_PAD - (i - 1) * ROW_H - 3) end\n'),
    ('\t\t\thardtext="{{win.clearall}}" onclick_l="lua" params_l="Beacon:clearAll()" />\n',
     '\t\t\thardtext="{{win.clearall}}" onclick_l="lua" params_l="Beacon:clearAll()" />\n'
     '\t\t<ctrl style="new_element_content" id="lune_avance" posref="TL TL" x="%d" y="%d"\n'
     '\t\t\thardtext="{{win.advanced}}" onclick_l="lua" params_l="Beacon:luneAvance()" />\n'),
    ('PAD + 12, y - BOX_PAD - 4, CHECK_COLOUR, PAD + 12, y - BOX_PAD - ROW_H - 2, WIN))',
     'PAD + 12, yAvance - BOX_PAD - #SIZE_ROWS * ROW_H - 4, CHECK_COLOUR,\n'
     '\t\tPAD + 12, y - BOX_PAD - 2, PAD + 12, y - BOX_PAD - ROW_H - 2, WIN))'),
    ('\tlocal shown = {\n\t\tshape = tostring(shapeAt),\n',
     '\tif self.luneOuvert == nil then self:luneAvance(false) end\n'
     '\tlocal style = self:luneStyleActuel()\n'
     '\tlocal shown = {\n'
     '\t\tstyle = mod:t(style > 0 and LUNE_STYLES[style].nom or "style.custom"),\n'
     '\t\tshape = tostring(shapeAt),\n'),
    ('\tif row == "shape" then\n\t\tlocal _, n = self:shapeName()\n',
     '\tif row == "style" then\n'
     '\t\tself:luneStyle(by)\n'
     '\t\treturn\n'
     '\telseif row == "shape" then\n'
     '\t\tlocal _, n = self:shapeName()\n'),
    ('-- What each row shows now. Written only when it changed, as every window in this repo does.\n',
     '-- PadUI de la Lune : des styles tout faits. La couleur se choisit a part ;\n'
     '-- un reglage avance change a la main donne « Personnalise ».\n'
     'local LUNE_STYLES = {\n'
     '\t{ nom = "style.beam", shape = 1, scale = 1.0, stack = 1, lift = 10, ghost = true },\n'
     '\t{ nom = "style.column", shape = 1, scale = 1.0, stack = 4, lift = 10, ghost = false },\n'
     '\t{ nom = "style.small", shape = 2, scale = 1.0, stack = 1, lift = 10, ghost = true },\n'
     '}\n\n'
     'function B:luneStyleActuel()\n'
     '\tlocal _, n = self:shapeName()\n'
     '\tfor i, s in ipairs(LUNE_STYLES) do\n'
     '\t\tif s.shape == n and s.scale == self:scale() and s.stack == self:count()\n'
     '\t\t\tand s.lift == self:lift() and s.ghost == self:knobs().ghost then return i end\n'
     '\tend\n'
     '\treturn 0\n'
     'end\n\n'
     'function B:luneStyle(by)\n'
     '\tlocal i = self:luneStyleActuel()\n'
     '\tif i == 0 then i = by > 0 and 1 or #LUNE_STYLES\n'
     '\telse i = (i - 1 + by) % #LUNE_STYLES + 1 end\n'
     '\tlocal s = LUNE_STYLES[i]\n'
     '\tfor _, key in ipairs({ "shape", "scale", "stack", "lift", "ghost" }) do self:set(key, s[key]) end\n'
     '\tself:restyle()\n'
     '\tself:refresh()\n'
     'end\n\n'
     '-- Ouvre ou replie les reglages avances (replies a chaque connexion).\n'
     'function B:luneAvance(ouvert)\n'
     '\tif ouvert == nil then ouvert = not self.luneOuvert end\n'
     '\tself.luneOuvert = ouvert\n'
     '\tlocal win = self:window()\n'
     '\tif win == nil then return end\n'
     '\tlocal ids = { "ghost", "ghost_text" }\n'
     '\tfor _, p in ipairs({ "title", "box", "bg", "tl", "tr", "br", "bl", "t", "b", "l", "r" }) do\n'
     '\t\tids[#ids + 1] = "size_" .. p\n'
     '\tend\n'
     '\tfor _, r in ipairs(SIZE_ROWS) do\n'
     '\t\tfor _, p in ipairs({ "l_", "less_", "v_", "more_" }) do ids[#ids + 1] = p .. r end\n'
     '\tend\n'
     '\tfor _, id in ipairs(ids) do pcall(function() win:find(id).active = ouvert end) end\n'
     '\tpcall(function() win.h = ouvert and WIN_H or WIN_H_COURT end)\n'
     'end\n\n'
     '-- What each row shows now. Written only when it changed, as every window in this repo does.\n'),
]
TEXTES_STYLES_BALISE = {
    '\t\t["section.size"] = "SIZE",\n':
        ("ADVANCED SETTINGS", "Style", "Advanced settings", "Beam", "Column", "Small marker", "Custom"),
    '\t\t["section.size"] = "TAILLE",\n':
        ("RÉGLAGES AVANCÉS", "Style", "Réglages avancés", "Faisceau", "Colonne", "Petit repère", "Personnalisé"),
    '\t\t["section.size"] = "GRÖSSE",\n':
        ("ERWEITERTE EINSTELLUNGEN", "Stil", "Erweiterte Einstellungen", "Strahl", "Säule", "Kleine Markierung", "Eigene"),
    '\t\t["section.size"] = "TAMAÑO",\n':
        ("AJUSTES AVANZADOS", "Estilo", "Ajustes avanzados", "Haz", "Columna", "Marca pequeña", "Personalizado"),
}


def balises_simples(fichiers):
    """beacon.lua et beacon_strings.lua avec les styles tout faits : {nom:
    bytes}, vide si une ligne n'y est pas (autre version)."""
    lua, txt = "mods/beacon/beacon.lua", "mods/beacon/beacon_strings.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    textes = fichiers.get(txt, b"").decode("utf-8", "surrogateescape")
    if not all(texte.count(a) == 1 for a, _n in STYLES_BALISE):
        return {}
    if not all(textes.count(a) == 1 for a in TEXTES_STYLES_BALISE):
        return {}
    for a, n in STYLES_BALISE:
        texte = texte.replace(a, n)
    for a, (avance, style, bouton, beam, column, small, custom) in TEXTES_STYLES_BALISE.items():
        textes = textes.replace(a, (
            f'\t\t["section.size"] = "{avance}",\n'
            f'\t\t["row.style"] = "{style}",\n'
            f'\t\t["win.advanced"] = "{bouton}",\n'
            f'\t\t["style.beam"] = "{beam}",\n'
            f'\t\t["style.column"] = "{column}",\n'
            f'\t\t["style.small"] = "{small}",\n'
            f'\t\t["style.custom"] = "{custom}",\n'))
    return {lua: texte.encode("utf-8", "surrogateescape"), txt: textes.encode("utf-8", "surrogateescape")}

# Balises : un reglage Hauteur (demande de Ludo du 27/10) a la place
# d'Empilage et d'Ecart. Le jeu ne grandit une forme qu'en entier (hauteur et
# largeur ensemble, addShape n'a qu'une echelle) : la hauteur est faite de
# morceaux colles bout a bout, l'ecart etant la hauteur d'un morceau (2 % de
# chevauchement, pas de jour entre deux). Hauteurs des formes lues dans
# sfx.bnp (boite englobante a la fin de chaque .shape), dans l'ordre de SHAPES.
# Avec, le meme jour : la glissiere de la Hauteur et le bouton Partager.
# 28/10 : la glissiere allait trop vite a la souris (1 a 60 m sur 110 px) ;
# a la place, les fleches des autres reglages et une zone de saisie, jusqu'a
# 200 m. L'appui long sur une fleche (PadUIRepete) accelere : 1 m, puis 5,
# puis 10 a chaque pas.
# A appliquer apres balises_simples (ses styles et ses lignes).
HAUTEUR_BALISE = [
    ('local MAX = 12 ', 'local MAX = 200 '),
    ('local DEFAULTS = { shape = 1, scale = 1.0, stack = 1, lift = 10, ghost = true, colour = "", texture = "" }\n',
     'local DEFAULTS = { shape = 1, scale = 1.0, stack = 1, lift = 10, ghost = true, colour = "", texture = "", hauteur = 4 }\n'),
    ('function B:count()\n\treturn math.max(1, math.min(self:knobs().stack, MAX))\nend\n\n'
     'function B:lift()\n\treturn math.max(0, self:knobs().lift)\nend\n',
     '-- PadUI de la Lune : la hauteur choisie, en morceaux colles bout a bout.\n'
     'local LUNE_HAUTS = { 3.847, 2.297, 0.529, 1.496, 1.633, 1.633, 0.106 }\n\n'
     'function B:luneMorceau()\n'
     '\tlocal _, n = self:shapeName()\n'
     '\treturn (LUNE_HAUTS[n] or 1) * self:scale()\n'
     'end\n\n'
     'function B:count()\n'
     '\treturn math.max(1, math.min(math.ceil(self:knobs().hauteur / self:luneMorceau() - 0.1), MAX))\n'
     'end\n\n'
     'function B:lift()\n'
     '\treturn self:luneMorceau() * 0.98\n'
     'end\n'),
    ('local SIZE_ROWS = { "shape", "texture", "scale", "stack", "lift" }\n'
     'local ROWS = { "style", "shape", "texture", "colour", "scale", "stack", "lift" }\n',
     'local SIZE_ROWS = { "shape", "texture", "scale", "hauteur" }\n'
     'local ROWS = { "style", "shape", "texture", "colour", "scale", "hauteur" }\n'),
    ('\t{ nom = "style.beam", shape = 1, scale = 1.0, stack = 1, lift = 10, ghost = true },\n'
     '\t{ nom = "style.column", shape = 1, scale = 1.0, stack = 4, lift = 10, ghost = false },\n'
     '\t{ nom = "style.small", shape = 2, scale = 1.0, stack = 1, lift = 10, ghost = true },\n',
     '\t{ nom = "style.beam", shape = 1, scale = 1.0, hauteur = 4, ghost = true },\n'
     '\t{ nom = "style.column", shape = 1, scale = 1.0, hauteur = 30, ghost = false },\n'
     '\t{ nom = "style.small", shape = 2, scale = 1.0, hauteur = 2, ghost = true },\n'),
    ('\t\tif s.shape == n and s.scale == self:scale() and s.stack == self:count()\n'
     '\t\t\tand s.lift == self:lift() and s.ghost == self:knobs().ghost then return i end\n',
     '\t\tif s.shape == n and s.scale == self:scale() and s.hauteur == self:knobs().hauteur\n'
     '\t\t\tand s.ghost == self:knobs().ghost then return i end\n'),
    ('\tfor _, key in ipairs({ "shape", "scale", "stack", "lift", "ghost" }) do self:set(key, s[key]) end\n',
     '\tfor _, key in ipairs({ "shape", "scale", "hauteur", "ghost" }) do self:set(key, s[key]) end\n'),
    ('\t\tlift = self:lift() .. " m",\n',
     '\t\tlift = self:lift() .. " m",\n'
     '\t\thauteur = string.format("m (%d)", self:count()),\n'),
    ('local STEPS = { scale = 0.5, stack = 1, lift = 5 }\n',
     'local STEPS = { scale = 0.5, stack = 1, lift = 5, hauteur = 1 }\n'),
    ('\t\tlocal value = row == "scale" and self:scale() or (row == "stack" and self:count() or self:lift())\n',
     '\t\tlocal value = row == "scale" and self:scale() or (row == "hauteur" and k.hauteur\n'
     '\t\t\tor (row == "stack" and self:count() or self:lift()))\n'),
    ('\t\tlocal step = STEPS[row]\n',
     '\t\tlocal step = STEPS[row]\n'
     '\t\tif row == "hauteur" then step = self:lunePas(by) end\n'),
    ('\t\telseif row == "stack" then value = math.max(1, math.min(MAX, value))\n',
     '\t\telseif row == "hauteur" then value = math.max(1, math.min(200, value))\n'
     '\t\telseif row == "stack" then value = math.max(1, math.min(MAX, value))\n'),
    # La ligne Hauteur : les fleches des autres lignes et, entre elles, une
    # zone de saisie (Entree pour valider) ; "m (morceaux)" a cote.
    ('\tlocal function row(name, py)\n',
     '\tlocal function row(name, py)\n'
     '\t\tif name == "hauteur" then\n'
     '\t\t\tadd(string.format([[\n'
     '\t\t<view type="text" id="l_%s" posref="TL TL" x="%d" y="%d" fontsize="12" shadow="true"\n'
     '\t\t\tglobal_color="false" color="%s" hardtext="{{row.%s}}" />\n'
     '\t\t<ctrl style="new_element_content" id="less_%s" posref="TL TL" x="%d" y="%d"\n'
     '\t\t\thardtext="&lt;" onclick_l="lua" params_l="Beacon:step(\'%s\', -1)" onlongclick_l="lua" params_longclick_l="PadUIRepete()" />\n'
     '\t\t<view type="bitmap" id="saisie_fond" posref="TL TL" x="%d" y="%d" w="36" h="18" texture="blank.tga"\n'
     '\t\t\tscale="true" color="35 45 53 255" global_color="false" />\n'
     '\t\t<group type="edit_box" id="saisie_hauteur" posref="TL TL" x="%d" y="%d" w="32" h="18"\n'
     '\t\t\tentry_type="positive_integer" prompt="" max_num_chars="3" max_historic="0"\n'
     '\t\t\tenter_loose_focus="true" enter_recover_focus="false" reset_focus_on_hide="true"\n'
     '\t\t\tonenter="lua" params="Beacon:luneSaisie()">\n'
     '\t\t\t<view type="text" id="edit_text" posref="TL TL" x="0" y="0" hardtext="" fontsize="12"\n'
     '\t\t\t\tmulti_line="false" color="%s" shadow="true" global_color="false" />\n'
     '\t\t</group>\n'
     '\t\t<view type="text" id="v_%s" posref="TL TL" x="%d" y="%d" fontsize="12" shadow="true"\n'
     '\t\t\tglobal_color="false" color="%s" hardtext="" />\n'
     '\t\t<ctrl style="new_element_content" id="more_%s" posref="TR TR" x="%d" y="%d"\n'
     '\t\t\thardtext="&gt;" onclick_l="lua" params_l="Beacon:step(\'%s\', 1)" onlongclick_l="lua" params_longclick_l="PadUIRepete()" />]],\n'
     '\t\t\t\tname, PAD + 12, py - 2, LABEL_COLOUR, name,\n'
     '\t\t\t\tname, PAD + 108, py, name,\n'
     '\t\t\t\tPAD + 136, py, PAD + 140, py - 1, VALUE_COLOUR,\n'
     '\t\t\t\tname, PAD + 178, py - 2, VALUE_COLOUR,\n'
     '\t\t\t\tname, -(PAD + 12), py, name))\n'
     '\t\t\treturn\n'
     '\t\tend\n'),

    ('\tfor _, id in ipairs(ids) do pcall(function() win:find(id).active = ouvert end) end\n',
     '\tids[#ids + 1] = "saisie_fond"\n'
     '\tids[#ids + 1] = "saisie_hauteur"\n'
     '\tfor _, id in ipairs(ids) do pcall(function() win:find(id).active = ouvert end) end\n'),
    ('\tpcall(function() win:find("ghost").pushed = k.ghost end)\n',
     '\tpcall(function() win:find("ghost").pushed = k.ghost end)\n'
     '\tif self.luneSaisieVue ~= k.hauteur then\n'
     '\t\tself.luneSaisieVue = k.hauteur\n'
     '\t\tpcall(function() win:find("saisie_hauteur").input_string = tostring(k.hauteur) end)\n'
     '\tend\n'),
    ('function B:luneAvance(ouvert)\n',
     '-- La hauteur tapee a la main (Entree) : 1 a 200 m ; sinon, la valeur revient.\n'
     'function B:luneSaisie()\n'
     '\tlocal win = self:window()\n'
     '\tlocal ok, texte = pcall(function() return win:find("saisie_hauteur").input_string end)\n'
     '\tlocal v = ok and tonumber(tostring(texte or "")) or nil\n'
     '\tif v then self:set("hauteur", math.max(1, math.min(200, math.floor(v)))) end\n'
     '\tself.luneSaisieVue = nil\n'
     '\tself:refresh()\n'
     'end\n\n'
     '-- Le pas de la Hauteur : 1 m au clic ; en restant appuye (PadUIRepete\n'
     '-- relance le clic a chaque tic du serveur), 5 m apres 10 pas, 10 m apres 25.\n'
     'function B:lunePas(by)\n'
     '\tlocal now = nltime.getLocalTime()\n'
     '\tlocal r = self.luneRepete\n'
     '\tif r and r.by == by and now >= r.t and now - r.t < 400 then r.n = r.n + 1\n'
     '\telse r = { n = 0, by = by } end\n'
     '\tr.t = now\n'
     '\tself.luneRepete = r\n'
     '\treturn r.n >= 25 and 10 or (r.n >= 10 and 5 or 1)\n'
     'end\n\n'
     '-- Le bouton Partager : la derniere balise dressee, au canal de guilde, par\n'
     '-- le mod Partage de balise (lune_balise).\n'
     'function B:lunePartager()\n'
     '\tif type(LuneBalise) == "table" and type(LuneBalise.partagerDerniere) == "function" then\n'
     '\t\tLuneBalise:partagerDerniere()\n'
     '\telse\n'
     '\t\tmod:say(mod:t("lune.noshare"))\n'
     '\tend\n'
     'end\n\n'
     'function B:luneAvance(ouvert)\n'),
    ('\t\t\thardtext="{{win.advanced}}" onclick_l="lua" params_l="Beacon:luneAvance()" />\n',
     '\t\t\thardtext="{{win.advanced}}" onclick_l="lua" params_l="Beacon:luneAvance()" />\n'
     '\t\t<ctrl style="new_element_content" id="lune_partager" posparent="clearall" posref="MR ML" x="8" y="0"\n'
     '\t\t\thardtext="{{win.share}}" onclick_l="lua" params_l="Beacon:lunePartager()" />\n'),
]
TEXTES_HAUTEUR_BALISE = {
    '\t\t["row.lift"] = "Apart",\n': ("Height", "Share", "Share needs the Beacon sharing mod."),
    '\t\t["row.lift"] = "Écart",\n': ("Hauteur", "Partager", "Le partage demande le mod Partage de balise."),
    '\t\t["row.lift"] = "Abstand",\n': ("Höhe", "Teilen", "Zum Teilen fehlt der Mod Partage de balise."),
    '\t\t["row.lift"] = "Separación",\n': ("Altura", "Compartir", "Compartir necesita el mod Partage de balise."),
}


def balises_hauteur(fichiers):
    """beacon.lua et beacon_strings.lua avec le reglage Hauteur : {nom:
    bytes}, vide si une ligne n'y est pas (autre version, ou sans les styles)."""
    lua, txt = "mods/beacon/beacon.lua", "mods/beacon/beacon_strings.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    textes = fichiers.get(txt, b"").decode("utf-8", "surrogateescape")
    if not all(texte.count(a) == 1 for a, _n in HAUTEUR_BALISE):
        return {}
    if not all(textes.count(a) == 1 for a in TEXTES_HAUTEUR_BALISE):
        return {}
    for a, n in HAUTEUR_BALISE:
        texte = texte.replace(a, n)
    for a, (mot, bouton, manque) in TEXTES_HAUTEUR_BALISE.items():
        textes = textes.replace(a, a + f'\t\t["row.hauteur"] = "{mot}",\n'
                                f'\t\t["win.share"] = "{bouton}",\n'
                                f'\t\t["lune.noshare"] = "{manque}",\n')
    return {lua: texte.encode("utf-8", "surrogateescape"), txt: textes.encode("utf-8", "surrogateescape")}

# Bandeau radar (Atys Workshop, compass 0.1.3, verifie en 0.1.4) : son menu s'appelait
# compass_menu, comme celui du radar du jeu (cible, missions, animaux,
# equipe...), qu'il remplacait : au clic droit sur le radar, le joueur avait
# le menu du bandeau (opacite, verrouiller, fermer). Renomme a l'installation.
MENU_COMPASS = ('local MENU = "ui:interface:compass_menu"', '<group type="menu" id="compass_menu" ')
MENU_COMPASS_NEUF = ('local MENU = "ui:interface:compass_strip_menu"', '<group type="menu" id="compass_strip_menu" ')


def compass_menu_propre(fichiers):
    """compass_strip.lua avec son menu a lui : {nom: bytes}, vide si une
    ligne n'y est pas (autre version)."""
    lua = "mods/compass/compass_strip.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    if not all(texte.count(x) == 1 for x in MENU_COMPASS):
        return {}
    for ancien, neuf in zip(MENU_COMPASS, MENU_COMPASS_NEUF):
        texte = texte.replace(ancien, neuf)
    return {lua: texte.encode("utf-8", "surrogateescape")}


def resists_clic_droit(fichiers):
    """resists.lua avec le clic droit : {nom: bytes}, vide si la ligne n'y est pas."""
    lua = "mods/resists/resists.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    if texte.count(TETE_RESISTS) != 1:
        return {}
    texte = texte.replace(TETE_RESISTS, CLIC_RESISTS)
    if texte.count(CADRE_RESISTS) == 1:
        texte = texte.replace(CADRE_RESISTS, CADRE_RESISTS_NEUF)
    if texte.count(CONTENEUR_RESISTS) == 1:
        texte = texte.replace(CONTENEUR_RESISTS, SANS_CADRE_RESISTS)
    if texte.count(DEBUT_TOOLTIP_RESISTS) == 1 and all(texte.count(a) == 1 for a in BULLES_RESISTS):
        texte = texte.replace(DEBUT_TOOLTIP_RESISTS, UC_RESISTS + DEBUT_TOOLTIP_RESISTS)
        for a, n in BULLES_RESISTS.items():
            texte = texte.replace(a, n)
    if texte.count(DEBUT_PREFIXE_RESISTS) == 1 and texte.count(FIN_PREFIXE_RESISTS) == 1 \
            and texte.index(DEBUT_PREFIXE_RESISTS) < texte.index(FIN_PREFIXE_RESISTS):
        texte = texte.replace(DEBUT_PREFIXE_RESISTS, TABLE_BOSS_RESISTS + DEBUT_PREFIXE_RESISTS)
        texte = texte.replace(FIN_PREFIXE_RESISTS, FIN_PREFIXE_RESISTS_NEUF)
    resultat = {lua: texte.encode("utf-8", "surrogateescape")}
    for nom, paires in NOM_RESISTS.items():
        autre = fichiers.get(nom)
        if not isinstance(autre, bytes):
            continue
        autre = autre.decode("utf-8", "surrogateescape")
        for a, n in paires:
            if autre.count(a) == 1:
                autre = autre.replace(a, n)
        resultat[nom] = autre.encode("utf-8", "surrogateescape")
    return resultat


# Marche 0.1.0 (et 0.2.1, memes lignes) : sa colonne de filtres (206 px) est faite pour l'anglais. En
# francais, « Vendeurs en ligne seulement » deborde de son cadre, et le
# dernier chiffre de 999 999 999 (prix maximum) est coupe : texte plus court,
# et le champ du prix maximum pris 12 px plus large sur celui du minimum.
# 09/11 (Nizyros, Ludo) : la vente n'admettait que les qualites 150 a 250 ;
# desormais de 10 a 270 (le maximum des MP) : les objets du sac proposes
# (Inv.MIN_QUALITY), le controle avant envoi (verbe list), les bornes du
# filtre de recherche, et les phrases qui les citent, en 4 langues.
FILTRES_MARCHE = {
    "mods/market/market_inv.lua": [
        ("Inv.MIN_QUALITY = 150", "Inv.MIN_QUALITY = 10")],
    "mods/market/market.lua": [
        ('if tonumber(q) < 150 or tonumber(q) > 250 then return nil, "quality" end',
         'if tonumber(q) < 10 or tonumber(q) > 270 then return nil, "quality" end')],
    "mods/market/market_ui.lua": [
        ("U.QUALITY_LO, U.QUALITY_HI = 150, 250", "U.QUALITY_LO, U.QUALITY_HI = 10, 270")],
    "mods/market/market_strings.lua": [
        ('["check.online"] = "Vendeurs en ligne seulement",', '["check.online"] = "Vendeurs connectés",'),
        ('["list.empty_tab"] = "Nothing of quality 150 or higher in here.",',
         '["list.empty_tab"] = "Nothing of quality 10 or higher in here.",'),
        ('["err.quality"] = "Only items of quality 150 to 250 can be listed.",',
         '["err.quality"] = "Only items of quality 10 to 270 can be listed.",'),
        ('["list.only"] = "Only items of quality 150 or higher are shown.",',
         '["list.only"] = "Only items of quality 10 or higher are shown.",'),
        ('["list.nothing"] = "Nothing here can be listed: only items of quality 150 or higher are offered.",',
         '["list.nothing"] = "Nothing here can be listed: only items of quality 10 or higher are offered.",'),
        ('["list.not_eligible"] = "That item cannot be listed here: it needs quality 150 or higher, in your bag, a mount or your apartment.",',
         '["list.not_eligible"] = "That item cannot be listed here: it needs quality 10 or higher, in your bag, a mount or your apartment.",'),
        ('["list.empty_tab"] = "Rien de qualité 150 ou plus ici.",',
         '["list.empty_tab"] = "Rien de qualité 10 ou plus ici.",'),
        ('["err.quality"] = "Seuls les objets de qualité 150 à 250 peuvent être mis en vente.",',
         '["err.quality"] = "Seuls les objets de qualité 10 à 270 peuvent être mis en vente.",'),
        ('["list.only"] = "Seuls les objets de qualité 150 ou plus sont affichés.",',
         '["list.only"] = "Seuls les objets de qualité 10 ou plus sont affichés.",'),
        ('["list.nothing"] = "Rien ici ne peut être mis en vente : seuls les objets de qualité 150 ou plus sont proposés.",',
         '["list.nothing"] = "Rien ici ne peut être mis en vente : seuls les objets de qualité 10 ou plus sont proposés.",'),
        ('["list.not_eligible"] = "Cet objet ne peut pas être mis en vente : qualité 150 ou plus, dans votre sac, une monture ou votre appartement.",',
         '["list.not_eligible"] = "Cet objet ne peut pas être mis en vente : qualité 10 ou plus, dans votre sac, une monture ou votre appartement.",'),
        ('["list.empty_tab"] = "Hier ist nichts ab Qualität 150.",',
         '["list.empty_tab"] = "Hier ist nichts ab Qualität 10.",'),
        ('["err.quality"] = "Nur Gegenstände der Qualität 150 bis 250 können angeboten werden.",',
         '["err.quality"] = "Nur Gegenstände der Qualität 10 bis 270 können angeboten werden.",'),
        ('["list.only"] = "Nur Gegenstände ab Qualität 150 werden gezeigt.",',
         '["list.only"] = "Nur Gegenstände ab Qualität 10 werden gezeigt.",'),
        ('["list.nothing"] = "Hier kann nichts angeboten werden: nur Gegenstände ab Qualität 150 werden gezeigt.",',
         '["list.nothing"] = "Hier kann nichts angeboten werden: nur Gegenstände ab Qualität 10 werden gezeigt.",'),
        ('["list.not_eligible"] = "Dieser Gegenstand kann nicht angeboten werden: Qualität 150 oder mehr, in Beutel, Reittier oder Wohnung.",',
         '["list.not_eligible"] = "Dieser Gegenstand kann nicht angeboten werden: Qualität 10 oder mehr, in Beutel, Reittier oder Wohnung.",'),
        ('["list.empty_tab"] = "Aquí no hay nada de calidad 150 o más.",',
         '["list.empty_tab"] = "Aquí no hay nada de calidad 10 o más.",'),
        ('["err.quality"] = "Solo se pueden anunciar objetos de calidad 150 a 250.",',
         '["err.quality"] = "Solo se pueden anunciar objetos de calidad 10 a 270.",'),
        ('["list.only"] = "Solo se muestran objetos de calidad 150 o más.",',
         '["list.only"] = "Solo se muestran objetos de calidad 10 o más.",'),
        ('["list.nothing"] = "Aquí no hay nada que anunciar: solo se ofrecen objetos de calidad 150 o más.",',
         '["list.nothing"] = "Aquí no hay nada que anunciar: solo se ofrecen objetos de calidad 10 o más.",'),
        ('["list.not_eligible"] = "Ese objeto no se puede anunciar: calidad 150 o más, en tu bolsa, una montura o tu apartamento.",',
         '["list.not_eligible"] = "Ese objeto no se puede anunciar: calidad 10 o más, en tu bolsa, una montura o tu apartamento.",'),
    ],
    "mods/market/market_win.lua": [
        ('add(X.edit(p .. "_pmin", 12, -396, 84,', 'add(X.edit(p .. "_pmin", 12, -396, 76,'),
        ('add(X.text(p .. "_pto", 102, -401,', 'add(X.text(p .. "_pto", 94, -401,'),
        ('add(X.edit(p .. "_pmax", 124, -396, 84,', 'add(X.edit(p .. "_pmax", 112, -396, 96,')],
}


# Le nom d'un mod d'Atys Workshop tel que le joueur le voit (/mods, Menu de la
# Lune) : module -> (fichier, ancienne ligne, nouvelle ligne). Demande de Ludo
# du 27/11 : Zig Recall s'appelle Zig Rappel.
RENOMMAGES_ATYS = {
    "zigrecall": ("mods/zigrecall/zigrecall_mod.lua",
                  'name        = "Zig Recall",', 'name        = "Zig Rappel",'),
}


def mod_renomme(fichiers, module):
    """Le manifeste du mod avec son nouveau nom (RENOMMAGES_ATYS) : {nom: bytes},
    vide si la ligne n'y est pas (autre version du mod)."""
    nom, ancien, neuf = RENOMMAGES_ATYS[module]
    texte = fichiers.get(nom, b"").decode("utf-8", "surrogateescape")
    if texte.count(ancien) != 1:
        return {}
    return {nom: texte.replace(ancien, neuf).encode("utf-8", "surrogateescape")}


# Zig Rappel (28/11, Ludo : « le zig ne reste que quelques secondes dehors ») :
# 1. le rangement a 85 m prenait la place POS du Zig, encore l'ancienne (loin)
#    juste apres sa sortie : il etait range tout de suite. Range seulement s'il
#    a ete vu pres du joueur, puis loin sur deux releves de suite.
# 2. le changement de region etait la carte affichee qui change : Map View la
#    fait basculer seul (ville / region). Il faut maintenant aussi un saut de
#    la position du joueur (portail, teleportation) a 5 s pres.
ZIG_TICK = ('\tlocal portalOn = ZR.triggerOn("portal")\n'
            '\tif changed and portalOn then why = "portal"\n')
ZIG_TICK_NEUF = ('\tlocal portalOn = ZR.triggerOn("portal")\n'
                 '\t-- PadUI de la Lune : a region change is the map changing AND the player jumping (a portal, a\n'
                 '\t-- teleport), within 5 s ; the shown map also changes by itself (Map View, city / region).\n'
                 '\tif changed then self.mapAt = now end\n'
                 '\tif jump then self.jumpAt = now end\n'
                 '\tlocal region = (changed or jump) and now ~= nil and self.mapAt ~= nil and self.jumpAt ~= nil\n'
                 '\t\tand math.abs(self.mapAt - self.jumpAt) <= 50\n'
                 '\tif region and portalOn then why = "portal"\n')
ZIG_LOIN = ('\t\tif z.out and not z.inBag then\n'
            '\t\t\tlocal d = ZR.zigDistance(n)\n'
            '\t\t\tlocal last = self.awaySent[n]\n'
            '\t\t\tif d ~= nil and d > AWAY and (last == nil or now < last or now - last >= AWAY_COOLDOWN) then\n'
            '\t\t\t\tif ZR.order("enter_bag", n) then\n'
            '\t\t\t\t\tself.awaySent[n] = now\n'
            '\t\t\t\t\tmod:say(mod:t("say.away", n, math.floor(d + 0.5)))\n'
            '\t\t\t\tend\n'
            '\t\t\tend\n'
            '\t\tend\n')
ZIG_LOIN_NEUF = ('\t\t-- PadUI de la Lune : tucked at the FIRST check past AWAY, once it was seen near the player (just out\n'
                 '\t\t-- of the bag, its POS can still be the old place, far away). Waiting for a second check let it\n'
                 '\t\t-- pass 100 m on a mount, where the server refuses the order. "Tucked" is said once it is in the\n'
                 '\t\t-- bag ; still out AWAY_COOLDOWN ticks later, the order was refused.\n'
                 '\t\tself.awayNear = self.awayNear or {}\n'
                 '\t\tself.awayWait = self.awayWait or {}\n'
                 '\t\tself.awayDist = self.awayDist or {}\n'
                 '\t\tif z.out and not z.inBag then\n'
                 '\t\t\tlocal d = ZR.zigDistance(n)\n'
                 '\t\t\tif d ~= nil and d <= AWAY then self.awayNear[n] = true end\n'
                 '\t\t\tlocal sent = self.awayWait[n]\n'
                 '\t\t\tif sent ~= nil then\n'
                 '\t\t\t\tif now < sent or now - sent >= AWAY_COOLDOWN then\n'
                 '\t\t\t\t\tself.awayWait[n] = nil\n'
                 '\t\t\t\t\tself.awayNear[n] = nil\n'
                 '\t\t\t\t\tmod:say(mod:t("say.awayfail", n, math.floor((d or self.awayDist[n] or 0) + 0.5)))\n'
                 '\t\t\t\tend\n'
                 '\t\t\telseif d ~= nil and d > AWAY and self.awayNear[n] then\n'
                 '\t\t\t\tif ZR.order("enter_bag", n) then\n'
                 '\t\t\t\t\tself.awaySent[n] = now\n'
                 '\t\t\t\t\tself.awayWait[n] = now\n'
                 '\t\t\t\t\tself.awayDist[n] = d\n'
                 '\t\t\t\tend\n'
                 '\t\t\tend\n'
                 '\t\telse\n'
                 '\t\t\tif self.awayWait[n] ~= nil and z.inBag then\n'
                 '\t\t\t\tmod:say(mod:t("say.away", n, math.floor(self.awayDist[n] + 0.5)))\n'
                 '\t\t\tend\n'
                 '\t\t\tself.awayWait[n] = nil\n'
                 '\t\t\tself.awayNear[n] = nil\n'
                 '\t\tend\n')
# 4. (29/11) the order left at 101-103 m (log of Ludo, on a mount) : refused by the
#    server past 100 m. Closer and more often : 70 m, every 3 ticks (0.3 s), and
#    the message only once the Zig is really in the bag (strings added below).
ZIG_CONST = ('local AWAY = 85           -- metres: a Zig further than this is tucked (the server\'s limit is 100)\n'
             'local AWAY_EVERY = 10     -- ticks between distance checks\n')
ZIG_CONST_NEUF = ('-- PadUI de la Lune : 70 m every 3 ticks (85 m every 10 let a mounted player pass 100 m).\n'
                  'local AWAY = 70           -- metres: a Zig further than this is tucked (the server\'s limit is 100)\n'
                  'local AWAY_EVERY = 3      -- ticks between distance checks\n'
                  'mod:strings {\n'
                  '\ten = { ["say.awayfail"] = "Zig %d is %d m away: too far, the game refused to tuck it into the bag." },\n'
                  '\tfr = { ["say.awayfail"] = "Le Zig %d est à %d m : trop loin, le jeu a refusé de le ranger dans le sac." },\n'
                  '\tde = { ["say.awayfail"] = "Zig %d ist %d m entfernt: zu weit, das Spiel hat das Einpacken abgelehnt." },\n'
                  '\tes = { ["say.awayfail"] = "El Zig %d está a %d m: demasiado lejos, el juego no lo ha guardado en la bolsa." },\n'
                  '}\n')
# 3. (28/11, releve en jeu : « distances Zig 1 17275 m » a 95 m) la place POS
#    est sur 64 bits (x et y en mm), getDbProp n'en rend que 32 (le y) :
#    le Zig etait cru au point x = 0, a 17 km. getDbProp64 rend tout.
ZIG_POS = '\tlocal ok, v = pcall(getDbProp, BEAST .. (ZIG_FIRST + n - 1) .. ":POS")\n'
ZIG_POS_NEUF = ('\t-- PadUI de la Lune : POS is 64 bits (x and y in mm) ; getDbProp gives only 32 of them.\n'
                '\tlocal ok, v = pcall(getDbProp64 or getDbProp, BEAST .. (ZIG_FIRST + n - 1) .. ":POS")\n'
                '\tif ok and type(v) == "string" then v = math.tointeger(v) or tonumber(v) end\n')
# Last change : an install without it is redone.
ZIG_MARQUE = "PadUI de la Lune : 70 m every 3 ticks"


def zig_retouches(fichiers):
    """zigrecall.lua avec les deux corrections : {nom: bytes}, vide si une
    des lignes n'y est pas (autre version du mod)."""
    nom = "mods/zigrecall/zigrecall.lua"
    texte = fichiers.get(nom, b"").decode("utf-8", "surrogateescape")
    if (texte.count(ZIG_TICK) != 1 or texte.count(ZIG_LOIN) != 1 or texte.count(ZIG_POS) != 1
            or texte.count(ZIG_CONST) != 1):
        return {}
    texte = (texte.replace(ZIG_TICK, ZIG_TICK_NEUF).replace(ZIG_LOIN, ZIG_LOIN_NEUF)
             .replace(ZIG_POS, ZIG_POS_NEUF).replace(ZIG_CONST, ZIG_CONST_NEUF))
    return {nom: texte.encode("utf-8", "surrogateescape")}


def marche_filtres(fichiers):
    """Les fichiers du Marche retouches (FILTRES_MARCHE) : {nom: bytes}. Une
    paire absente (autre version du mod) est laissee telle quelle."""
    resultat = {}
    for nom, paires in FILTRES_MARCHE.items():
        texte = fichiers.get(nom)
        if not isinstance(texte, bytes):
            continue
        texte = texte.decode("utf-8", "surrogateescape")
        for a, n in paires:
            if texte.count(a) == 1:
                texte = texte.replace(a, n)
        resultat[nom] = texte.encode("utf-8", "surrogateescape")
    return resultat


# Les infobulles de Tracker et de Map Pins, posees en Lua : memes accents
# casses que Resistances (texte lu comme du Latin-1). Elles passent par
# LuneBulle, ajoutee en tete du fichier : un ucstring rempli depuis l'UTF-8.
LUNE_BULLE = ("-- PadUI de la Lune : texte UTF-8 vers ucstring, pour les infobulles (accents).\n"
              "function LuneBulle(text)\n"
              "\tlocal ok, u = pcall(function() local v = ucstring(); v:fromUtf8(tostring(text or \"\")); return v end)\n"
              "\tif ok and u then return u end\n"
              "\treturn text\n"
              "end\n\n")
_T = 'win:find("%s").tooltip = '
BULLES_ATYS = {
    "mods/tracker/tracker.lua": [
        (_T % "dbar_ltip" + 'mod:t("icon_now", now)', _T % "dbar_ltip" + 'LuneBulle(mod:t("icon_now", now))'),
        (_T % "dbar_rtip" + 'mod:t("icon_next", nextName)', _T % "dbar_rtip" + 'LuneBulle(mod:t("icon_next", nextName))'),
        (_T % "dbar_tip" + 'mod:t("daynight_tip", isDay and mod:t("day") or mod:t("night"),\n'
         '\t\tmath.floor(hour), math.floor((hour % 1) * 60)) .. ". "\n'
         '\t\t.. mod:tf(isDay and "daybar.night" or "daybar.day", { m = tostring(left // 60), s = string.format("%02d", left % 60) })\n',
         _T % "dbar_tip" + 'LuneBulle(mod:t("daynight_tip", isDay and mod:t("day") or mod:t("night"),\n'
         '\t\tmath.floor(hour), math.floor((hour % 1) * 60)) .. ". "\n'
         '\t\t.. mod:tf(isDay and "daybar.night" or "daybar.day", { m = tostring(left // 60), s = string.format("%02d", left % 60) }))\n'),
        (_T % "season_ltip" + 'mod:t("icon_now", seasonName(current))', _T % "season_ltip" + 'LuneBulle(mod:t("icon_now", seasonName(current)))'),
        (_T % "season_rtip" + 'mod:t("icon_next", seasonName(following))', _T % "season_rtip" + 'LuneBulle(mod:t("icon_next", seasonName(following)))'),
        (_T % "season_tip" + "text\n", _T % "season_tip" + "LuneBulle(text)\n"),
        (_T % "info_tip" + 'mod:t("fade_tip") .. " " .. mod:t("fade_tip_seasons")',
         _T % "info_tip" + 'LuneBulle(mod:t("fade_tip") .. " " .. mod:t("fade_tip_seasons"))'),
        ('row1:find("gtip" .. c).tooltip = g.group', 'row1:find("gtip" .. c).tooltip = LuneBulle(g.group)'),
        ('row1:find("gtip" .. c).tooltip = self:groupTip(g)',
         'row1:find("gtip" .. c).tooltip = LuneBulle(self:groupTip(g))'),
        (_T % "wbar_ltip" + 'mod:t("icon_now", weatherName(current.category))',
         _T % "wbar_ltip" + 'LuneBulle(mod:t("icon_now", weatherName(current.category)))'),
        (_T % "wbar_rtip" + 'mod:t("icon_next", weatherName(following.category))',
         _T % "wbar_rtip" + 'LuneBulle(mod:t("icon_next", weatherName(following.category)))'),
    ],
}


def bulles_atys(fichiers):
    """Tracker et Map Pins avec leurs infobulles accentuées : {nom: bytes}.
    Une version dont une ligne a changé reste telle quelle (rien n'est posé)."""
    poses = {}
    for nom, lignes in BULLES_ATYS.items():
        if nom not in fichiers:
            continue
        texte = fichiers[nom].decode("utf-8", "surrogateescape")
        # Une version du mod peut changer ou retirer une de ces lignes :
        # chaque ligne trouvee est corrigee, les autres sautees.
        trouvees = [(a, n) for a, n in lignes if texte.count(a) == 1]
        if not trouvees:
            continue
        for a, n in trouvees:
            texte = texte.replace(a, n)
        poses[nom] = (LUNE_BULLE + texte).encode("utf-8", "surrogateescape")
    return poses


def epingles_reduites(dossier, fichiers):
    """Les petites épingles de Map Pins et son mappins.lua qui les prend :
    {nom: bytes}. Une version de Map Pins dont la ligne a changé reste telle
    quelle (rien n'est posé)."""
    lua = "mods/mappins/mappins.lua"
    texte = fichiers.get(lua, b"").decode("utf-8", "surrogateescape")
    # Map Pins 0.9.1 reduit lui-meme ses epingles (pinTexture, planche
    # mappins_pins.png) : nos copies 24 x 24 ne servent plus. On garde la
    # case Reperes et l'icone ; on saute seulement les epingles.
    propres = "pinTexture(" in texte
    if not propres and texte.count(TRACE_EPINGLE) != 1:
        return {}
    source = os.path.join(dossier, "fichiers", "atys", "mappins")
    images = [] if propres else sorted(n for n in os.listdir(source) if n.startswith("lune_pin_") and n.endswith(".tga"))
    if not propres:
        table = "".join(f'\t["{n[len("lune_pin_"):]}"] = "{n}",\n' for n in images)
        texte = texte.replace("function MapPins:draw()",
                              "-- Ajout de l'installateur PadUI : les epingles de la carte en 24 x 24.\n"
                              "local LUNE_PIN = {\n" + table + "}\n\nfunction MapPins:draw()", 1)
        texte = texte.replace(TRACE_EPINGLE, TRACE_EPINGLE.replace("p[4],", "LUNE_PIN[p[4]] or p[4],"))
    # La case Reperes du haut de la carte (map.xml, module mappins) suit
    # l'etat reel a chaque reconstruction : connexion, clic, fenetre /pins.
    if texte.count(DEBUT_REBUILD) == 1:
        texte = texte.replace(DEBUT_REBUILD, DEBUT_REBUILD + SYNCHRO_CASE_CARTE)
    # Filtre les mobs au butin Choix (destructeurs, demolisseurs, ravageurs, egorgeurs).
    # Demande de Ludo du 13/11 : les rois (p[3] == 7) et nommes (p[3] == 8) avec butin 3
    # ne doivent pas apparaitre sur la carte.
    if texte.count(LIGNE_CATEGORY) == 1:
        texte = texte.replace(LIGNE_CATEGORY, LIGNE_CATEGORY + FILTRE_MOBS_CHOIX)
    reduites = {lua: texte.encode("utf-8", "surrogateescape")}
    # Son icone dans le menu des mods : une punaise verte (lune_punaise.tga).
    manifeste = "mods/mappins/mappins_mod.lua"
    texte_m = fichiers.get(manifeste, b"").decode("utf-8", "surrogateescape")
    if texte_m.count(ICONE_MAPPINS) == 1:
        reduites[manifeste] = texte_m.replace(ICONE_MAPPINS, 'icon = "lune_punaise.tga"').encode("utf-8", "surrogateescape")
        with open(os.path.join(source, "lune_punaise.tga"), "rb") as f:
            reduites["mods/mappins/lune_punaise.tga"] = f.read()
    for n in images:
        with open(os.path.join(source, n), "rb") as f:
            reduites[f"mods/mappins/{n}"] = f.read()
    return reduites


# MapHook (fichier commun a Map Pins et Prospector, la copie chargee la premiere
# sert) : pas de redessin de la carte quand elle est fermee (18/11, mesure
# /perf : MapHook.redraw jusqu'a 63 ms d'un bloc). Le jeu rappelle
# game:onLoadMap a chaque ouverture de la carte (CGroupMap::loadMap) et la
# decharge a la fermeture : un redessin carte fermee ne servait a rien.
MAPHOOK_FICHIERS = {"mappins": "mods/mappins/mappins_maphook.lua",
                    "prospector": "mods/prospector/prospector_maphook.lua"}
MAPHOOK_REDRAW = ('function MapHook.redraw()\n'
                  '\tif game ~= nil and game.currentMap ~= nil and type(game.onLoadMap) == "function" then\n')
MAPHOOK_REDRAW_NEUF = ('function MapHook.redraw()\n'
                       '\t-- Ajout de l\'installateur PadUI (18/11) : carte fermee, rien a redessiner ; le\n'
                       '\t-- jeu rappelle game:onLoadMap a chaque ouverture (CGroupMap::loadMap).\n'
                       '\tlocal okCarte, carte = pcall(getUI, "ui:interface:map")\n'
                       '\tif okCarte and carte ~= nil and carte.active == false then return end\n'
                       '\tif game ~= nil and game.currentMap ~= nil and type(game.onLoadMap) == "function" then\n')


def carte_fermee_sans_redessin(fichiers, module):
    """Le MapHook du mod avec le redessin coupe carte fermee : {nom: bytes},
    vide si le fichier ou la fonction n'y sont pas tels qu'attendus."""
    nom = MAPHOOK_FICHIERS[module]
    texte = fichiers.get(nom)
    if not isinstance(texte, bytes):
        return {}
    texte = texte.decode("utf-8", "surrogateescape")
    if texte.count(MAPHOOK_REDRAW) != 1:
        return {}
    return {nom: texte.replace(MAPHOOK_REDRAW, MAPHOOK_REDRAW_NEUF).encode("utf-8", "surrogateescape")}


def mod_atys_a_jour(profil, module):
    """Vrai si le mod d'Atys Workshop est déjà dans le profil, dans la version
    de son archive (MODS_ATYS) ; pour Map Pins, avec ses petites épingles."""
    ident, archive = MODS_ATYS[module]
    version = re.search(r"-([0-9][0-9.]*)\.zip$", archive)
    manifeste = os.path.join(dossier_user(profil), "mods", ident, f"{ident}_mod.lua")
    try:
        with open(manifeste, encoding="utf-8", errors="replace") as f:
            installe = re.search(r'version\s*=\s*"([^"]*)"', f.read())
        if module == "mappins":
            with open(os.path.join(dossier_user(profil), "mods", ident, "mappins.lua"),
                      encoding="utf-8", errors="replace") as f:
                texte = f.read()
                if ("LUNE_PIN[p[4]]" not in texte and "pinTexture(" not in texte) or "lune_pins" not in texte or FILTRE_MOBS_CHOIX.strip() not in texte:
                    return False
            with open(manifeste, encoding="utf-8", errors="replace") as f:
                if "lune_punaise" not in f.read():
                    return False
        # Map Pins 0.15.0 ecrit ses infobulles dans le XML de sa fenetre : les
        # accents y passent, plus rien a corriger chez lui.
        if module == "tracker":
            with open(os.path.join(dossier_user(profil), "mods", ident, f"{ident}.lua"),
                      encoding="utf-8", errors="replace") as f:
                if "function LuneBulle(" not in f.read():
                    return False
        if module == "beacon":
            with open(os.path.join(dossier_user(profil), "mods", ident, "beacon.lua"),
                      encoding="utf-8", errors="replace") as f:
                lu = f.read()
                if "PadUIRepete()" not in lu or "luneAvance" not in lu or "luneSaisie" not in lu:
                    return False
        if module == "xpbar":
            with open(os.path.join(dossier_user(profil), "mods", ident, "xpbar.lua"),
                      encoding="utf-8", errors="replace") as f:
                lu = f.read()
                if "local SLACK_H = 20 " not in lu or 'id="xp_close"' not in lu or "self.luneW" not in lu:
                    return False
        if module == "compass":
            with open(os.path.join(dossier_user(profil), "mods", ident, "compass_strip.lua"),
                      encoding="utf-8", errors="replace") as f:
                if MENU_COMPASS_NEUF[0] not in f.read():
                    return False
        if module == "zigrecall":
            with open(os.path.join(dossier_user(profil), "mods", ident, "zigrecall.lua"),
                      encoding="utf-8", errors="replace") as f:
                if ZIG_MARQUE not in f.read():
                    return False
        if module in RENOMMAGES_ATYS:
            nom, _ancien, neuf = RENOMMAGES_ATYS[module]
            with open(os.path.join(dossier_user(profil), nom), encoding="utf-8", errors="replace") as f:
                if neuf not in f.read():
                    return False
        if module == "market":
            with open(os.path.join(dossier_user(profil), "mods", ident, "market_win.lua"),
                      encoding="utf-8", errors="replace") as f:
                if FILTRES_MARCHE["mods/market/market_win.lua"][2][1] not in f.read():
                    return False
            # 09/11 : et les qualites de 10 a 270 (sinon le Marche est refait)
            with open(os.path.join(dossier_user(profil), "mods", ident, "market_inv.lua"),
                      encoding="utf-8", errors="replace") as f:
                if FILTRES_MARCHE["mods/market/market_inv.lua"][0][1] not in f.read():
                    return False
        if module == "resists":
            with open(os.path.join(dossier_user(profil), "mods", ident, "resists.lua"),
                      encoding="utf-8", errors="replace") as f:
                texte = f.read()
                if (CLIC_RESISTS not in texte or CADRE_RESISTS_NEUF not in texte or SANS_CADRE_RESISTS not in texte
                        or UC_RESISTS not in texte or 'id="lune_fond"' in texte):
                    return False
            with open(os.path.join(dossier_user(profil), "mods", ident, "resists_strings.lua"),
                      encoding="utf-8", errors="replace") as f:
                if "Infos monstre" in f.read():
                    return False
        if module in MAPHOOK_FICHIERS:
            with open(os.path.join(dossier_user(profil), MAPHOOK_FICHIERS[module]),
                      encoding="utf-8", errors="replace") as f:
                if "carte fermee, rien a redessiner" not in f.read():
                    return False
    except OSError:
        return False
    return bool(version and installe and installe.group(1) == version.group(1))


def fichiers_mods(dossier, profil, modules, releve=None):
    """Pour nos modules qui sont des mods (MODS_LUNE) : le relevé de Forage de
    la Lune, la liste du Mod Loader et, si le joueur ne l'a pas encore, le Mod
    Loader lui-même : {nom: contenu}."""
    mods = [MODS_LUNE[m] for m in MODS_LUNE if m in modules] \
        + [ident for m, ident in MODS_LUNE_JOINTS.items() if m in modules]
    atys = [m for m in MODS_ATYS if m in modules]
    if not (mods or atys):
        return {}
    if not profil:
        raise Erreur("Choisis d'abord le dossier du jeu.")
    user = dossier_user(profil)
    fichiers = {}
    # Dans la liste : nos mods, et ceux d'Atys Workshop que le Mod Loader ne
    # connait pas (CONNUS_MODLOADER) ; les decoches en sortent.
    listes = mods + [MODS_ATYS[m][0] for m in atys if MODS_ATYS[m][0] not in CONNUS_MODLOADER]
    if listes:
        retires = [ident for m, ident in list(MODS_LUNE.items()) + list(MODS_LUNE_JOINTS.items())
                   if m not in modules] + [
            ident for m, (ident, _a) in MODS_ATYS.items() if m not in modules and ident not in CONNUS_MODLOADER]
        fichiers["mods/modloader_list.lua"] = liste_modloader(user, listes, retires)
    for module in atys:
        # Deja la, dans la meme version : rien a telecharger ni a reecrire.
        if mod_atys_a_jour(profil, module):
            continue
        fichiers.update(telecharger_mod_atys(module, dossier))
        if module == "mappins":
            fichiers.update(epingles_reduites(dossier, fichiers))
        if module in MAPHOOK_FICHIERS:
            fichiers.update(carte_fermee_sans_redessin(fichiers, module))
        if module == "resists":
            fichiers.update(resists_clic_droit(fichiers))
        if module == "xpbar":
            fichiers.update(xpbar_etirable(fichiers))
        if module == "compass":
            fichiers.update(compass_menu_propre(fichiers))
        if module == "beacon":
            fichiers.update(balises_maintien(fichiers))
            fichiers.update(balises_simples(fichiers))
            fichiers.update(balises_hauteur(fichiers))
        # Map Pins 0.15.0 ecrit ses infobulles dans le XML de sa fenetre : les
        # accents y passent, plus rien a corriger chez lui.
        if module == "tracker":
            fichiers.update(bulles_atys(fichiers))
        if module == "market":
            fichiers.update(marche_filtres(fichiers))
        if module in RENOMMAGES_ATYS:
            fichiers.update(mod_renomme(fichiers, module))
        if module == "zigrecall":
            fichiers.update(zig_retouches(fichiers))
    if MOD_CRAFT in mods:
        fichiers.update(donnees_craft(profil, dossier))
    if MOD_FORAGE in mods:
        fichiers[f"mods/{MOD_FORAGE}/{MOD_FORAGE}_data.lua"] = donnees_forage(releve or _charge(dossier, "releve.json"))
    # Absent ou trop ancien (avant VERSION_MODLOADER) : le Mod Loader d'aujourd'hui.
    if not modloader_a_jour(profil):
        fichiers.update(telecharger_modloader())
    return fichiers


# ---------------------------------------------------------------- ce qui est installe

# La fiche que l'installateur laisse dans le dossier user : ce qu'il y a mis.
# A la prochaine ouverture, les cases reprennent cet etat.
FICHE = "padui-installateur.json"


def fiche(modules, fenetres, refonte, code=0):
    """code : le versionCode de l'installateur qui installe ; a la prochaine
    ouverture, les modules ajoutes depuis (champ "ajoute") sont montres
    comme nouveaux."""
    return json.dumps({"modules": sorted(modules), "fenetres": sorted(fenetres), "refonte": bool(refonte),
                       "code": int(code)}, ensure_ascii=False, indent=1) + "\n"


def code_paquet(paquet):
    """Le versionCode de cet installateur (paquet/construction.json), 0 sans lui."""
    try:
        with open(os.path.join(paquet["dossier"], "construction.json"), encoding="utf-8") as f:
            return int(json.load(f).get("versionCode", 0))
    except (OSError, ValueError, TypeError, KeyError):
        return 0


def nouveaux(paquet, profil):
    """Les modules ajoutes depuis la derniere installation dans ce profil :
    ceux dont la date d'ajout ("ajoute", AAAAMMJJHHMM) depasse le code de
    l'installateur qui l'a faite. Une fiche d'avant ce code compte pour 0 :
    tout module date est alors nouveau. Sans fiche, rien."""
    if not profil:
        return set()
    try:
        with open(os.path.join(dossier_user(profil), FICHE), encoding="utf-8") as f:
            code = int(json.load(f).get("code", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return set()
    return {m["id"] for m in paquet["modules"] if int(m.get("ajoute", 0)) > code}


def mis_a_jour(paquet, profil):
    """Les modules mis a jour depuis la derniere installation dans ce profil
    (date "maj", AAAAMMJJHHMM, plus recente que la fiche), sans ceux qui y
    sont nouveaux. Sans fiche, rien."""
    if not profil:
        return set()
    try:
        with open(os.path.join(dossier_user(profil), FICHE), encoding="utf-8") as f:
            code = int(json.load(f).get("code", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return set()
    return {m["id"] for m in paquet["modules"] if int(m.get("maj", 0)) > code} - nouveaux(paquet, profil)


def _lignes_ajoutees(bloc):
    """Les lignes non vides que le bloc ajoute (absentes de l'ancien texte)."""
    anciennes = set(bloc["ancien"].split("\n"))
    return [l for l in bloc["nouveau"].split("\n") if l.strip() and l not in anciennes]


def etat_installe(paquet, profil):
    """Ce qui est installé dans ce profil : (modules, fenêtres, refonte), ou
    None si PadUI n'y est pas. La fiche d'abord ; sans elle (installation
    d'avant la fiche), on regarde les fichiers."""
    if not profil:
        return None
    user = dossier_user(profil)
    try:
        with open(os.path.join(user, FICHE), encoding="utf-8") as f:
            lu = json.load(f)
        # Les textures : d'apres leur propre fiche (leur telechargement a pu
        # echouer apres celle-ci).
        modules = set(lu.get("modules", [])) - {"textures"}
        if fiche_textures(profil) is not None:
            modules.add("textures")
        return modules, set(lu.get("fenetres", [])), bool(lu.get("refonte", True))
    except (OSError, ValueError, AttributeError):
        pass
    if not os.path.isfile(os.path.join(user, "padui_core.lua")):
        return None
    textes = {}

    # L'aspect du jeu (aspect_du_jeu) retouche cadres, couches et fonds : on
    # compare sans eux.
    def neutre(s):
        s = re.sub(r'\s+options="[^"]*"', "", s)
        s = re.sub(r'\s+render_layer="-?\d+"', "", s)
        # Et etirables : les bornes de taille des fenetres.
        s = re.sub(r'\s+(?:resizer|pop_min_w|pop_max_w|pop_min_h|pop_max_h|min_w|max_w|min_h|max_h)="[^"]*"', "", s)
        return re.sub(r'\s+active="false"(\s*/>)', r"\1", s)

    def contient(nom, morceau):
        if nom not in textes:
            textes[nom] = neutre(_lire(os.path.join(user, nom))) if os.path.isfile(os.path.join(user, nom)) else None
        return textes[nom] is not None and neutre(morceau) in textes[nom]

    # Les lignes d'Environs que la patrouille (patrouille_environs) reecrit
    # ne sont plus telles quelles : on ne les cherche pas.
    def retouchee(nom, b, ligne):
        if nom == "padui_mobs.lua":
            apres = set(patrouille_texte(b["nouveau"]).splitlines())
        elif nom == "interaction.xml":
            apres = set(masque_texte_xml(b["nouveau"]).splitlines())
        elif nom == "map.xml":
            # La case "Mes drapeaux" de la carte (carte_tout_afficher).
            texte = b["nouveau"]
            for a, n in MAP_MES_DRAPEAUX:
                texte = texte.replace(a, n)
            apres = set(texte.splitlines())
        else:
            return False
        return ligne.strip("\n") not in apres and ligne.strip("\n") in b["nouveau"].splitlines()

    def present(nom):
        return os.path.isfile(os.path.join(user, nom))
    fenetres = {c["id"] for c in fenetres_padui.COMPOSANTS if all(present(n) for n in c["lua"])}
    # Sans la refonte, l'installateur retire player.xml (le jeu reprend le sien).
    refonte = present("player.xml")
    modules = set()
    for m in paquet["modules"]:
        if m.get("obligatoire"):
            continue
        if m["id"] in MODS_LUNE:
            ident = MODS_LUNE[m["id"]]
            ok = present(f"mods/{ident}/{ident}_mod.lua")
        elif m["id"] in MODS_ATYS:
            ident = MODS_ATYS[m["id"]][0]
            ok = present(f"mods/{ident}/{ident}_mod.lua")
        elif m["id"] == "cartes":
            ok = present("elke_cartes_LICENSE.txt")
        elif m["id"] == "textures":
            ok = present(FICHE_TEXTURES)
        elif m["blocs"]:
            # Seulement les lignes que le module ajoute : celles d'a cote
            # peuvent manquer (une fenetre decochee retire sa ligne voisine).
            # Sauf celles qu'un bloc suivant du meme module retouche (les boutons
            # d'annonce d'Environs, dans la ligne de sa fenetre) : elles ne sont
            # plus telles quelles.
            ok = all(contient(nom, ligne) or retouchee(nom, b, ligne)
                     for nom, blocs in m["blocs"].items() for k, b in enumerate(blocs)
                     for ligne in _lignes_ajoutees(b)
                     # (ou dont il remplace la ligne entiere, seule ou avec
                     # d'autres : la fleche d'Environs, 01/11)
                     if not any(s["ancien"] in ligne or ligne in s["ancien"].split("\n")
                                for s in blocs[k + 1:]))
        else:
            ok = bool(m["fichiers"]) and all(present(n) for n in m["fichiers"])
        if ok:
            modules.add(m["id"])
    return modules, fenetres, refonte


def retraits(paquet, profil, modules):
    """Les fichiers des modules décochés encore présents dans le profil : {nom:
    None}, à retirer (sauvegardés avant, comme le reste). Les modules qui
    modifient PadUI n'en ont pas besoin : leurs fichiers sont refaits sans eux."""
    if not profil:
        return {}
    user = dossier_user(profil)
    r = {}

    def retirer(nom):
        if os.path.isfile(os.path.join(user, nom)):
            r[nom] = None

    def retirer_dossier(ident):
        dossier = os.path.join(user, "mods", ident)
        if os.path.isdir(dossier):
            for nom in os.listdir(dossier):
                retirer(f"mods/{ident}/{nom}")
    for module, ident in list(MODS_LUNE.items()) + list(MODS_LUNE_JOINTS.items()):
        if module not in modules:
            retirer_dossier(ident)
    for module, (ident, _adresse) in MODS_ATYS.items():
        if module not in modules:
            retirer_dossier(ident)
    # Le craft d'Atys Workshop, remplace par lune_craft : jamais les deux (le
    # Mod Loader chargerait les deux, et ils ont les memes fenetres).
    retirer_dossier("craft")
    # Le menu de Chris (mod "menu") : depuis le Mod Loader 1.3.0, sa barre fait
    # partie du Mod Loader (modloader_menu.lua). L'ancien ferait doublon.
    retirer_dossier("menu")
    # La barre du Mod Loader et sa boutique (BARRE_MODLOADER) : retirees des
    # qu'un mod est coche, car le Mod Loader est alors le notre, sans elles.
    if any(m in modules for m in list(MODS_LUNE) + list(MODS_ATYS)):
        for nom in BARRE_MODLOADER:
            retirer(nom)
    par_id = {m["id"]: m for m in paquet["modules"]}
    if "carte" not in modules:
        for nom in par_id.get("carte", {}).get("fichiers", []) + ["padui_sources_data.lua"]:
            retirer(nom)
    if "curseur" not in modules:
        retirer("padui_player_pos.tga")
    # Les fichiers poses par un module decoche (les fleches de la cible...).
    for m in paquet["modules"]:
        if m["id"] not in modules and not m.get("obligatoire"):
            for nom in m.get("fichiers", []):
                if not nom.startswith("mods/"):
                    retirer(nom)
    # Les cartes d'Elke : seulement si c'est bien nous qui les avons mises.
    # anciens : les PNG d'avant les DDS (18/11) ; avec les deux dans user/, le
    # jeu pourrait encore prendre le PNG, lent a ouvrir. Retires aussi quand la
    # case reste cochee.
    infos_cartes = par_id.get("cartes", {}).get("telecharger", {})
    if os.path.isfile(os.path.join(user, "elke_cartes_LICENSE.txt")):
        if "cartes" not in modules:
            for f in infos_cartes.get("fichiers", []):
                retirer(f["nom"])
        for nom in infos_cartes.get("anciens", []):
            retirer(nom)
    # Nos mods decoches sortent aussi de la liste du Mod Loader, et ceux
    # d'Atys Workshop qui y sont (CONNUS_MODLOADER).
    liste = os.path.join(user, "mods", "modloader_list.lua")
    hors_liste = [m for m, (ident, _a) in MODS_ATYS.items() if ident not in CONNUS_MODLOADER]
    if os.path.isfile(liste) and not any(m in modules for m in list(MODS_LUNE) + hors_liste):
        r["mods/modloader_list.lua"] = liste_modloader(user, (), list(MODS_LUNE.values())
                                                       + list(MODS_LUNE_JOINTS.values()) + [
            MODS_ATYS[m][0] for m in hors_liste])
    return r


def telecharger_donnees(mdp, adresse=URL_DONNEES):
    """Le dernier relevé de xiom.be/forage et les drapeaux partagés par Xiom :
    (releve, drapeaux). mdp est le mot de passe de la page xiom.be/padui."""
    requete = urllib.request.Request(adresse, data=json.dumps({"mdp": mdp}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=30, context=_contexte_tls()) as r:
            donnees = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise Erreur("Code refusé : entre ton code personnel.")
        raise Erreur(f"xiom.be ne donne pas les drapeaux : HTTP {e.code}")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Erreur(f"xiom.be injoignable : {e}")
    releve, drapeaux = donnees.get("releve"), donnees.get("drapeaux")
    if not isinstance(releve, dict) or not isinstance(releve.get("cases"), dict) \
            or not isinstance(drapeaux, list):
        raise Erreur("Les données reçues de xiom.be sont illisibles.")
    return releve, drapeaux


def modloader_present(profil):
    """Vrai si le Mod Loader d'Atys Workshop est dans ce profil."""
    return bool(profil) and os.path.isfile(os.path.join(dossier_user(profil), "modloader.lua"))


def modloader_a_jour(profil):
    """Vrai si le Mod Loader du profil est en VERSION_MODLOADER (1.12.0) ou
    plus, deja sans sa barre (MARQUE_BARRE) ; avant la 1.0.0, pas de
    ModLoader.VERSION."""
    if not modloader_present(profil):
        return False
    user = dossier_user(profil)
    with open(os.path.join(user, "modloader.lua"), "rb") as f:
        code = f.read()
    if MARQUE_BARRE not in code:
        return False
    version = re.search(r'ModLoader\.VERSION\s*=\s*"([0-9.]+)"', code.decode("utf-8", "replace"))
    if not version:
        return False
    try:
        installee = tuple(int(n) for n in version.group(1).split("."))
    except ValueError:
        return False
    return installee >= VERSION_MODLOADER and all(
        os.path.isfile(os.path.join(user, n)) for n in FICHIERS_MODLOADER)


def deja_installe(profil):
    """Vrai si la carte ou Forage de la Lune est deja dans ce profil : la mise
    a jour des drapeaux seule a alors de quoi travailler."""
    if not profil:
        return False
    user = dossier_user(profil)
    return os.path.isfile(os.path.join(user, "padui_mobmap.lua")) \
        or os.path.isfile(os.path.join(user, "mods", MOD_FORAGE, f"{MOD_FORAGE}_mod.lua"))


def mettre_a_jour_drapeaux(paquet, profil, perso, mdp, adresse=URL_DONNEES):
    """Retrie les drapeaux du joueur avec le dernier relevé et les derniers
    drapeaux partagés, sans toucher au reste du PadUI. Rend (date du relevé,
    drapeaux de forage, de nommés/rois)."""
    user = dossier_user(profil)
    carte = os.path.isfile(os.path.join(user, "padui_mobmap.lua"))
    # Le mod Forage de la Lune prend le meme releve.
    mod = os.path.isfile(os.path.join(user, "mods", MOD_FORAGE, f"{MOD_FORAGE}_mod.lua"))
    if not (carte or mod):
        raise Erreur("Ni « Carte : sources et nommés » ni « Forage de la Lune » ne sont installés : "
                     "installe-les d'abord.")
    if carte and not perso:
        raise Erreur("Choisis le personnage dont les drapeaux sont à trier.")
    if not mdp:
        raise Erreur("Entre ton code personnel.")
    releve, partages = telecharger_donnees(mdp, adresse)
    forage = mobs = None
    if carte:
        drapeaux = os.path.join(profil, "save", f"landmarks_{perso}.xml")
        texte, forage, mobs = donnees_carte(paquet["dossier"], drapeaux, perso, releve, partages,
                                            spots_zyroom(paquet["dossier"]))
        with open(os.path.join(user, "padui_sources_data.lua"), "w", encoding="utf-8") as f:
            f.write(texte)
    if mod:
        with open(os.path.join(user, "mods", MOD_FORAGE, f"{MOD_FORAGE}_data.lua"), "w", encoding="utf-8") as f:
            f.write(donnees_forage(releve))
    return releve.get("_releve_le", "?"), forage, mobs


# ---------------------------------------------------------------- installation

def verifier_sauvegarde(profil, dossier_sauvegarde):
    """Lève Erreur si le dossier de sauvegarde manque ou tombe dans le dossier
    user du jeu. Appelée aussi avant le téléchargement des cartes, pour ne pas
    télécharger pour rien."""
    if not dossier_sauvegarde:
        raise Erreur("Choisis d'abord le dossier où sauvegarder les fichiers du jeu.")
    if os.path.abspath(dossier_sauvegarde).startswith(os.path.abspath(dossier_user(profil)) + os.sep):
        raise Erreur("La sauvegarde ne peut pas être dans le dossier user de Ryzom.")


def installer(fichiers, profil, dossier_sauvegarde, journal=print):
    """Sauvegarde puis installe. Rend le dossier de la sauvegarde.

    La sauvegarde contient une copie de chaque fichier du dossier user qui va
    être remplacé, et un manifeste qui liste aussi les fichiers qui n'existaient
    pas : la restauration les supprimera.
    """
    user = dossier_user(profil)
    verifier_sauvegarde(profil, dossier_sauvegarde)
    os.makedirs(user, exist_ok=True)
    horodatage = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    cible = os.path.join(dossier_sauvegarde, f"padui-sauvegarde_{os.path.basename(profil.rstrip(os.sep))}_{horodatage}")
    os.makedirs(cible)
    sauves, absents = [], []
    for nom in sorted(fichiers):
        chemin = os.path.join(user, nom)
        if fichiers[nom] is None and not os.path.isfile(chemin):
            continue  # a retirer, et deja absent
        if os.path.isfile(chemin):
            # Les fichiers d'un mod sont dans des sous-dossiers (mods/<id>/).
            os.makedirs(os.path.dirname(os.path.join(cible, nom)), exist_ok=True)
            shutil.copy2(chemin, os.path.join(cible, nom))
            sauves.append(nom)
        else:
            absents.append(nom)
    with open(os.path.join(cible, MANIFESTE), "w", encoding="utf-8") as f:
        json.dump({"profil": profil, "user": user, "date": horodatage,
                   "sauves": sauves, "absents": absents}, f, ensure_ascii=False, indent=1)
    journal(f"Sauvegarde : {len(sauves)} fichiers copiés dans {cible}")
    # Le Mod Loader range les donnees gardees des mods dans mods/saved/.
    if "modloader.lua" in fichiers:
        os.makedirs(os.path.join(user, "mods", "saved"), exist_ok=True)
    retires = 0
    for nom, contenu in sorted(fichiers.items()):
        if contenu is None:
            # Un fichier de PadUI qui n'a plus lieu d'etre : le jeu reprend le sien.
            if os.path.isfile(os.path.join(user, nom)):
                os.remove(os.path.join(user, nom))
                retires += 1
            continue
        os.makedirs(os.path.dirname(os.path.join(user, nom)), exist_ok=True)
        if isinstance(contenu, str):
            with open(os.path.join(user, nom), "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                f.write(contenu)
        else:
            with open(os.path.join(user, nom), "wb") as f:
                f.write(contenu)
    ecrits = sum(1 for c in fichiers.values() if c is not None)
    journal(f"Installation : {ecrits} fichiers écrits, {retires} retirés, dans {user}")
    return cible


def restaurer(sauvegarde, journal=print):
    """Remet le dossier user tel qu'il était avant l'installation."""
    try:
        with open(os.path.join(sauvegarde, MANIFESTE), encoding="utf-8") as f:
            manifeste = json.load(f)
    except (OSError, ValueError):
        raise Erreur("Ce dossier n'est pas une sauvegarde de l'installateur PadUI.")
    user = manifeste["user"]
    for nom in manifeste["absents"]:
        chemin = os.path.join(user, nom)
        if os.path.isfile(chemin):
            os.remove(chemin)
    for nom in manifeste["sauves"]:
        shutil.copy2(os.path.join(sauvegarde, nom), os.path.join(user, nom))
    journal(f"Restauration : {len(manifeste['sauves'])} fichiers remis, "
            f"{len(manifeste['absents'])} fichiers ajoutés retirés, dans {user}")
