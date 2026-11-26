"""Mise à jour de l'installateur PadUI depuis l'installateur lui-même.

Le mécanisme est celui de ZyRoom-Qt (zyroom/updater.py), éprouvé chez les
joueurs sous Linux comme sous Windows :

- xiom.be/padui/maj.php publie un petit manifeste : le numéro de la dernière
  version (`versionCode`, un entier : il se compare sans piège) et, pour chaque
  système, le nom, la taille et l'empreinte de l'archive ;
- l'archive se télécharge avec le mot de passe de la page padui (la même porte
  que donnees.php), puis son empreinte est vérifiée ;
- l'installation n'est jamais effacée en place : sous Linux elle est renommée
  (`.ancien`) et la nouvelle prend son nom ; sous Windows, qui verrouille le
  dossier d'un programme en cours, la nouvelle attend à côté (`.nouveau`) et
  un petit script la met en place une fois l'installateur fermé ;
- l'ancienne est effacée au lancement suivant.

Lancé depuis les sources, l'installateur n'a pas d'installation à remplacer :
le module se met en sommeil et le bouton n'apparaît jamais.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile

ADRESSE = "https://xiom.be/padui/maj.php"
SUFFIXE_ANCIEN = ".ancien"
SUFFIXE_NOUVEAU = ".nouveau"
SUFFIXES = (SUFFIXE_NOUVEAU, SUFFIXE_ANCIEN)
# Pas de fenetre noire pour le relais sous Windows (et surtout pas
# DETACHED_PROCESS : sans console, son tasklist | find ne marche pas, voir
# zyroom-qt/zyroom/updater.py).
CREATE_NO_WINDOW = 0x08000000

# Le relais est deja parti : la fermeture qui suit "L'installateur va
# redemarrer" ne doit pas en lancer un second (meme .bat, reecrit pendant que
# cmd le lit ligne a ligne).
_relais_lance = False


class ErreurMaj(Exception):
    """Une erreur à montrer telle quelle."""


class MotDePasseRefuse(ErreurMaj):
    """xiom.be refuse le mot de passe : il faut le redemander."""


def empaquete():
    return bool(getattr(sys, "frozen", False))


def systeme():
    return "windows" if os.name == "nt" else "linux"


def dossier_installe():
    """Le dossier de l'installation (celui de l'exécutable), ou "" hors paquet."""
    if not empaquete():
        return ""
    return os.path.dirname(os.path.abspath(sys.executable))


def dossier_canonique(dossier=""):
    """Le dossier d'installation sans nos suffixes, retirés en boucle (sinon
    ils s'empilent : ZyRoom-Qt l'a vécu chez un joueur)."""
    dossier = dossier or dossier_installe()
    encore = True
    while encore and dossier:
        encore = False
        for suffixe in SUFFIXES:
            if dossier.endswith(suffixe):
                dossier = dossier[: -len(suffixe)]
                encore = True
    return dossier


def hors_de_chez_soi():
    """Vrai si l'on tourne depuis un dossier déposé à côté, jamais mis en place."""
    dossier = dossier_installe()
    return bool(dossier) and dossier != dossier_canonique(dossier)


def nettoyer_ancienne():
    """Efface l'installation précédente au lancement, quand plus rien ne la tient."""
    dossier = dossier_canonique()
    if not dossier:
        return
    ancienne = dossier + SUFFIXE_ANCIEN
    # Jamais le dossier d'ou l'on tourne.
    if os.path.isdir(ancienne) and ancienne != dossier_installe():
        shutil.rmtree(ancienne, ignore_errors=True)


def _code_de(dossier):
    """Le numéro de version d'une installation posée dans dossier (0 si illisible)."""
    for paquet in (os.path.join(dossier, "_internal", "paquet"), os.path.join(dossier, "paquet")):
        code = version_locale({"dossier": paquet})
        if code:
            return code
    return 0


def nettoyer_doublons(paquet):
    """Au lancement : efface les copies laissées à côté de l'installation
    (.ancien, .nouveau, et leurs suffixes empilés), celles qu'une mise à jour
    ratée sous Windows laissait derrière elle. Une .nouveau plus récente que
    nous est une mise à jour qui attend : gardée, elle se pose à la fermeture.
    Rend les noms des dossiers effacés."""
    if not empaquete() or hors_de_chez_soi():
        return []
    dossier = dossier_canonique()
    parent, base = os.path.split(dossier)
    moi = version_locale(paquet)
    effaces = []
    try:
        noms = sorted(os.listdir(parent))
    except OSError:
        return []
    for nom in noms:
        reste = nom[len(base):] if nom.startswith(base + ".") else ""
        # Seulement nos suffixes, eventuellement empiles : rien d'autre a cote.
        if not re.fullmatch(r"(?:\.nouveau|\.ancien)+", reste):
            continue
        chemin = os.path.join(parent, nom)
        if not os.path.isdir(chemin) or chemin == dossier_installe():
            continue
        if reste == SUFFIXE_NOUVEAU and _code_de(chemin) > moi:
            continue
        shutil.rmtree(chemin, ignore_errors=True)
        if not os.path.exists(chemin):
            effaces.append(nom)
    return effaces


def version_locale(paquet):
    """Le numéro de cette version (paquet/construction.json, écrit à la construction)."""
    try:
        with open(os.path.join(paquet["dossier"], "construction.json"), encoding="utf-8") as f:
            return int(json.load(f).get("versionCode", 0))
    except (OSError, ValueError, TypeError):
        return 0


def verifier(paquet, contexte=None, adresse=ADRESSE, timeout=15):
    """Le manifeste si une version plus récente existe pour ce système, sinon None.

    Une panne de réseau ne casse rien : sans réponse, on se tait."""
    if not empaquete() and adresse == ADRESSE:
        return None
    try:
        with urllib.request.urlopen(adresse, timeout=timeout, context=contexte) as r:
            manifeste = json.loads(r.read(64_000).decode("utf-8"))
        code = int(manifeste.get("versionCode", 0))
        archive = manifeste["archives"][systeme()]
        if not archive.get("nom") or not archive.get("sha256"):
            return None
    except Exception:                                   # noqa: BLE001
        return None
    return manifeste if code > version_locale(paquet) else None


def telecharger(manifeste, mdp, contexte=None, adresse=ADRESSE, avancement=None, timeout=60):
    """L'archive de ce système, dans un fichier temporaire vérifié : son chemin."""
    archive = manifeste["archives"][systeme()]
    requete = urllib.request.Request(
        adresse, data=json.dumps({"mdp": mdp, "systeme": systeme()}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    empreinte = hashlib.sha256()
    suffixe = ".zip" if archive["nom"].endswith(".zip") else ".tar.xz"
    fichier = tempfile.NamedTemporaryFile(suffix=suffixe, delete=False)
    try:
        try:
            with urllib.request.urlopen(requete, timeout=timeout, context=contexte) as r:
                total = int(r.headers.get("Content-Length") or archive.get("taille") or 0)
                recu = 0
                while True:
                    bloc = r.read(256 * 1024)
                    if not bloc:
                        break
                    fichier.write(bloc)
                    empreinte.update(bloc)
                    recu += len(bloc)
                    if avancement and avancement(recu, total) is False:
                        raise ErreurMaj("Téléchargement annulé.")
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise MotDePasseRefuse("Code refusé : entre ton code personnel.")
            raise ErreurMaj(f"xiom.be ne donne pas la mise à jour : HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            raise ErreurMaj(f"xiom.be injoignable : {e}")
    except BaseException:
        fichier.close()
        os.unlink(fichier.name)
        raise
    fichier.close()
    if empreinte.hexdigest() != archive["sha256"]:
        os.unlink(fichier.name)
        raise ErreurMaj("La mise à jour est arrivée abîmée (empreinte différente) : réessaie.")
    return fichier.name


def _extraire(archive, dossier):
    """Extrait l'archive. tar garde droits et liens ; le filtre "data" refuse
    tout chemin qui sortirait du dossier."""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for membre in z.infolist():
                cible = os.path.realpath(os.path.join(dossier, membre.filename))
                if not cible.startswith(os.path.realpath(dossier) + os.sep):
                    raise ErreurMaj("Archive invalide.")
            z.extractall(dossier)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dossier, filter="data")


def _racine(dossier):
    """Le dossier unique de l'archive (PadUI-Installateur/), sinon le dossier lui-même."""
    contenu = [n for n in os.listdir(dossier) if not n.startswith(".")]
    if len(contenu) == 1 and os.path.isdir(os.path.join(dossier, contenu[0])):
        return os.path.join(dossier, contenu[0])
    return dossier


def installer(archive):
    """Met la nouvelle version à la place de l'ancienne. Rend un message.

    Sous Linux elle est en place tout de suite ; sous Windows elle attend à
    côté que l'installateur se ferme (voir relancer)."""
    cible = dossier_installe()
    if not cible:
        raise ErreurMaj("Aucune installation à remplacer.")
    if os.name == "nt" and hors_de_chez_soi():
        raise ErreurMaj("Une mise à jour précédente n'est pas finie : ferme et relance l'installateur.")
    extraction = tempfile.mkdtemp(prefix="padui-installateur-maj-")
    ancienne = cible + SUFFIXE_ANCIEN
    try:
        try:
            _extraire(archive, extraction)
        except (OSError, zipfile.BadZipFile, tarfile.TarError) as e:
            raise ErreurMaj(f"Archive illisible : {e}")
        neuve = _racine(extraction)
        binaire = os.path.join(neuve, os.path.basename(sys.executable))
        if not os.path.isfile(binaire):
            raise ErreurMaj("L'archive ne contient pas l'installateur attendu.")
        if os.name != "nt" and not os.access(binaire, os.X_OK):
            os.chmod(binaire, 0o755)
        if os.name == "nt":
            attente = dossier_canonique(cible) + SUFFIXE_NOUVEAU
            if os.path.isdir(attente):
                shutil.rmtree(attente, ignore_errors=True)
            shutil.move(neuve, attente)
            return "Mise à jour prête : elle se met en place au redémarrage de l'installateur."
        if os.path.isdir(ancienne):
            shutil.rmtree(ancienne, ignore_errors=True)
        # Renommer, jamais effacer : le dossier d'ou l'on tourne continue
        # d'exister sous son nouveau nom.
        os.rename(cible, ancienne)
        try:
            shutil.move(neuve, cible)
        except OSError as e:
            os.rename(ancienne, cible)
            raise ErreurMaj(f"Installation impossible : {e}")
    finally:
        shutil.rmtree(extraction, ignore_errors=True)
        try:
            os.unlink(archive)
        except OSError:
            pass
    return "Mise à jour installée."


def maj_en_attente():
    dossier = dossier_canonique()
    return bool(dossier) and os.path.isdir(dossier + SUFFIXE_NOUVEAU)


def _relais_windows(relancer_apres=True):
    """Un script qui attend la fin de l'installateur, permute les dossiers et
    le relance. Chemins passés par l'environnement (un prénom accentué dans le
    chemin cassait la version écrite en toutes lettres chez ZyRoom-Qt).

    Il tourne depuis le dossier temporaire : lancé depuis celui de
    l'installateur (son dossier de travail hérité), il le tiendrait ouvert et
    Windows refuserait de le renommer."""
    global _relais_lance
    if _relais_lance:
        return True
    cible = dossier_canonique()
    attente = dossier_installe() if hors_de_chez_soi() else cible + SUFFIXE_NOUVEAU
    env = dict(os.environ)
    env.update({"PU_CIBLE": cible, "PU_ANCIENNE": cible + SUFFIXE_ANCIEN, "PU_ATTENTE": attente,
                "PU_EXE": os.path.join(cible, os.path.basename(sys.executable)),
                "PU_SECOURS": os.path.abspath(sys.executable), "PU_PID": str(os.getpid()),
                "PU_RELANCER": "1" if relancer_apres else "0"})
    script = os.path.join(tempfile.gettempdir(), "padui-installateur-maj.bat")
    contenu = """@echo off
setlocal
cd /d "%TEMP%"
for /l %%i in (1,1,30) do (
    tasklist /fi "PID eq %PU_PID%" 2>nul | find "%PU_PID%" >nul || goto :libre
    ping -n 2 127.0.0.1 >nul
)
:libre
if exist "%PU_ANCIENNE%" rmdir /s /q "%PU_ANCIENNE%"
if not exist "%PU_CIBLE%" goto :poser
move "%PU_CIBLE%" "%PU_ANCIENNE%" >nul 2>&1
if errorlevel 1 goto :echec
:poser
move "%PU_ATTENTE%" "%PU_CIBLE%" >nul 2>&1
if errorlevel 1 (
    if exist "%PU_ANCIENNE%" move "%PU_ANCIENNE%" "%PU_CIBLE%" >nul 2>&1
    goto :echec
)
for /d %%d in ("%PU_CIBLE%.nouveau*") do rmdir /s /q "%%d"
if not "%PU_RELANCER%"=="1" goto :fin
start "" "%PU_EXE%"
goto :fin
:echec
if not "%PU_RELANCER%"=="1" goto :fin
if exist "%PU_EXE%" (
    start "" "%PU_EXE%"
) else (
    if exist "%PU_SECOURS%" start "" "%PU_SECOURS%"
)
:fin
del "%~f0"
"""
    try:
        with open(script, "w", encoding="ascii", newline="\r\n") as f:
            f.write(contenu)
        subprocess.Popen(["cmd", "/c", script], close_fds=True, env=env,
                         cwd=tempfile.gettempdir(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        _relais_lance = True
        return True
    except Exception:                                   # noqa: BLE001
        return False


def poser_a_la_fermeture():
    """Windows : met en place la mise à jour qui attend quand l'installateur se ferme."""
    if os.name != "nt" or not empaquete():
        return False
    if not (maj_en_attente() or hors_de_chez_soi()):
        return False
    return _relais_windows(relancer_apres=False)


def relancer():
    """Relance l'installateur tout neuf. Rend vrai si c'est parti."""
    if not empaquete():
        return False
    if os.name == "nt" and (maj_en_attente() or hors_de_chez_soi()):
        return _relais_windows()
    try:
        # Detache de nous : sinon le bureau le ferme avec la fenetre qui part.
        subprocess.Popen([os.path.join(dossier_canonique(), os.path.basename(sys.executable))],
                         close_fds=True, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:                                   # noqa: BLE001
        return False
