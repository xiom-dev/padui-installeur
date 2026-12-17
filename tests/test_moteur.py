"""Tests du moteur : rien ne touche au vrai dossier de Ryzom."""

import functools
import http.server
import io
import itertools
import json
import hashlib
import os
import re
import struct
import shutil
import tarfile
import threading
import sys
import tempfile
import unittest
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from padui_installeur import composants, moteur  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402

MODIFIE = os.path.expanduser("~/.local/share/Ryzom/0/user")
PROFIL = os.path.expanduser("~/.local/share/Ryzom/0")


def lire_octets(chemin):
    with open(chemin, "rb") as f:
        return f.read()


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def modloader_installe(user, version="1.12.0"):
    """Un Mod Loader de cette version dans user, deja sans sa barre."""
    with open(os.path.join(user, "modloader.lua"), "wb") as f:
        f.write(f'ModLoader.VERSION = "{version}"\n'.encode() + moteur.MARQUE_BARRE)
    for n in moteur.FICHIERS_MODLOADER[1:]:
        open(os.path.join(user, n), "w").close()


class TestPolice(unittest.TestCase):
    def test_taille_texte(self):
        texte = '<a fontsize="10" /><b fontsize="7" fontsize_coef="true" /><c fontsize="#fontsize" />'
        self.assertEqual(moteur.taille_texte(texte, 0), texte)
        self.assertEqual(moteur.taille_texte(texte, 2),
                         '<a fontsize="12" /><b fontsize="9" fontsize_coef="true" /><c fontsize="#fontsize" />')
        # En plus petit : jamais sous 8, et un texte deja plus petit ne grandit pas.
        self.assertEqual(moteur.taille_texte('<a fontsize="8" /><b fontsize="7" /><c fontsize="12" />', -1),
                         '<a fontsize="8" /><b fontsize="7" /><c fontsize="11" />')
        with self.assertRaises(moteur.Erreur):
            moteur.taille_texte(texte, 5)


class TestMoteur(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paquet = moteur.charger_paquet()
        cls.ids = [m["id"] for m in cls.paquet["modules"] if not m.get("obligatoire")]

    def test_injecteur_redonne_le_paquet(self):
        # injecter.py recalcule les blocs de construire.blocs_retours : sur le
        # paquet tel qu'il est, il doit tourner sans erreur et redonner les
        # memes fichiers. Sinon construire.py et modules.json divergent (une
        # retouche faite d'un seul cote).
        import injecter
        avant = injecter.appliquer(self.paquet)
        apres = injecter.appliquer(injecter.injecter(json.loads(json.dumps(self.paquet))))
        self.assertEqual([n for n in avant if avant[n] != apres.get(n)], [])

    @unittest.skipUnless(os.environ.get("PADUI_JEU_COMPLET"),
                         "le jeu de Ludo n'a pas tous les modules (il choisit les siens) : "
                         "PADUI_JEU_COMPLET=1 apres une installation complete")
    def test_tous_les_modules_redonnent_les_fichiers_testes_en_jeu(self):
        # Tous les modules sur le PadUI d'origine = les fichiers de Ludo.
        # Telecharges (cartes, barre d'actions) : testes a part ; l'Artisanat
        # aussi (ses donnees font 1,4 Mo).
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        # Les fenetres de PadUI que Ludo a vraiment installees (il peut en avoir
        # decoche) : celles dont le Lua est dans son dossier user.
        fenetres = [c["id"] for c in composants.COMPOSANTS
                    if all(os.path.isfile(os.path.join(MODIFIE, n)) for n in c["lua"])]
        fichiers = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom", fenetres=fenetres)
        for nom, contenu in fichiers.items():
            if contenu is None:
                self.assertFalse(os.path.isfile(os.path.join(MODIFIE, nom)), nom)
                continue
            if nom in ("padui_player_pos.tga", "padui_sources_data.lua") or nom.startswith(("elke_cartes_", "mods/")):
                continue
            with open(os.path.join(MODIFIE, nom), "rb") as f:
                attendu = f.read()
            obtenu = contenu if isinstance(contenu, bytes) else contenu.encode("utf-8", "surrogateescape")
            if nom == "padui_core.lua":
                # Le numero de l'installateur change a chaque version : hors comparaison.
                obtenu, attendu = (re.sub(rb'P\.version = "[^"]*"', b"", x) for x in (obtenu, attendu))
            self.assertEqual(obtenu, attendu, nom)

    def test_chaque_combinaison_de_modules_s_applique(self):
        # Les cartes et la barre d'actions se telechargent : testees a part ;
        # l'Artisanat aussi (ses 1,4 Mo de donnees, relus a chaque combinaison).
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        # Le Mod Loader du profil peut etre trop ancien : un faux, sans reseau
        # (son telechargement a son propre test), sinon chaque combinaison
        # le reprendrait sur Internet.
        vrai = moteur.telecharger_modloader
        moteur.telecharger_modloader = lambda: {n: b"-- faux" for n in moteur.FICHIERS_MODLOADER}
        try:
            for n in range(len(ids) + 1):
                for choix in itertools.combinations(ids, n):
                    moteur.fabriquer(self.paquet, list(choix), None, PROFIL, "xiom")
        finally:
            moteur.telecharger_modloader = vrai

    def test_cartes_telechargees_et_verifiees(self):
        # Un serveur local sert site-domaine/padui/cartes, a la place de xiom.be.
        dossier = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/cartes/mipmaps")
        gestion = functools.partial(http.server.SimpleHTTPRequestHandler, directory=dossier)
        gestion.log_message = lambda *a: None
        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestion)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        try:
            paquet = dict(self.paquet, modules=[dict(m) for m in self.paquet["modules"]])
            cartes = next(m for m in paquet["modules"] if m["id"] == "cartes")
            cartes["telecharger"] = dict(cartes["telecharger"],
                                         adresse=f"http://127.0.0.1:{serveur.server_port}/")
            vus = []
            fichiers = moteur.fabriquer(paquet, ["cartes"], progression=lambda n, r, t: vus.append(r))
            self.assertIn("tryker_map.dds", fichiers)
            self.assertNotIn("tryker_map.png", fichiers)
            self.assertIn("elke_cartes_LICENSE.txt", fichiers)
            # DDS DXT1 en puissance de 2 avec mipmaps (cartes_dds.py, 19/11) :
            # 8192 x 8192, 14 niveaux, caps COMPLEX | TEXTURE | MIPMAP.
            dds = fichiers["tryker_map.dds"]
            self.assertEqual(dds[:4], b"DDS ")
            self.assertEqual(dds[84:88], b"DXT1")
            self.assertEqual(struct.unpack_from("<III", dds, 8), (0xA1007, 8192, 8192))
            self.assertEqual(struct.unpack_from("<I", dds, 28)[0], 14)
            self.assertEqual(struct.unpack_from("<I", dds, 108)[0], 0x401008)
            self.assertEqual(vus[-1], sum(f["taille"] for f in cartes["telecharger"]["fichiers"]))
            # Une empreinte fausse : le fichier est refuse.
            cartes["telecharger"] = dict(cartes["telecharger"], fichiers=[
                dict(cartes["telecharger"]["fichiers"][0], sha256="0" * 64)])
            with self.assertRaises(moteur.Erreur):
                moteur.fabriquer(paquet, ["cartes"])
        finally:
            serveur.shutdown()

    def test_textures_doublon_de_casse(self):
        # 18/11 (Naoloute, Windows) : l'ancienne liste avait 75_CM.ig et
        # 75_cm.ig, la nouvelle seulement 75_CM.ig. Sous Windows c'est le meme
        # fichier (simule ici par un lien physique) : le nettoyage ne doit pas
        # effacer le fichier garde ; deux vrais fichiers (Linux) : l'ancien part.
        def paquet_xz(dossier, nom, contenus):
            tampon = io.BytesIO()
            with tarfile.open(fileobj=tampon, mode="w:xz") as tar:
                for n, c in contenus.items():
                    info = tarfile.TarInfo(n)
                    info.size = len(c)
                    tar.addfile(info, io.BytesIO(c))
            with open(os.path.join(dossier, nom), "wb") as f:
                f.write(tampon.getvalue())
            return {"nom": nom, "noms": sorted(contenus), "octets": sum(map(len, contenus.values())),
                    "taille": len(tampon.getvalue()), "sha256": hashlib.sha256(tampon.getvalue()).hexdigest()}

        for windows in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                site, profil, temp = (os.path.join(tmp, n) for n in ("site", "profil", "temp"))
                user = os.path.join(profil, "user")
                for d in (site, user):
                    os.makedirs(d)
                jeux = {"hd": [paquet_xz(site, "hd-001.tar.xz", {"a.dds": b"a-hd"})],
                        "creatif": [paquet_xz(site, "creatif-001.tar.xz", {"75_CM.ig": b"zone-fusionnee"})]}
                with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                    json.dump({"version": "2", "jeux": jeux}, f)
                # L'installation d'avant : HD + creatif, les deux noms dans la fiche.
                with open(os.path.join(user, "75_CM.ig"), "wb") as f:
                    f.write(b"ancienne-zone")
                if windows:
                    os.link(os.path.join(user, "75_CM.ig"), os.path.join(user, "75_cm.ig"))
                else:
                    with open(os.path.join(user, "75_cm.ig"), "wb") as f:
                        f.write(b"zone-du-18")
                with open(os.path.join(user, moteur.FICHE_TEXTURES), "w", encoding="utf-8") as f:
                    json.dump({"jeu": "creatif", "version": "1", "rangement": 1, "paquets": {},
                               "fichiers": [], "creatives": ["75_CM.ig", "75_cm.ig"]}, f)
                gestion = functools.partial(http.server.SimpleHTTPRequestHandler, directory=site)
                gestion.log_message = lambda *a: None
                serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestion)
                threading.Thread(target=serveur.serve_forever, daemon=True).start()
                avant = (moteur.TEMP_TEXTURES, moteur.ryzom_lance, os.remove)
                moteur.TEMP_TEXTURES, moteur.ryzom_lance = temp, lambda: False
                if windows:
                    # Windows : effacer un nom efface le fichier, donc tous ses noms.
                    vrai_remove = os.remove

                    def remove_windows(chemin):
                        dossier, nom = os.path.split(chemin)
                        for autre in os.listdir(dossier):
                            if autre.lower() == nom.lower():
                                vrai_remove(os.path.join(dossier, autre))
                    os.remove = remove_windows
                try:
                    moteur.installer_textures({"id": "textures", "textures": f"http://127.0.0.1:{serveur.server_port}/"},
                                              profil, "creatif", None, lambda m: None)
                finally:
                    moteur.TEMP_TEXTURES, moteur.ryzom_lance, os.remove = avant
                    serveur.shutdown()
                self.assertEqual(lire_octets(os.path.join(user, "75_CM.ig")), b"zone-fusionnee", windows)
                if not windows:
                    self.assertFalse(os.path.isfile(os.path.join(user, "75_cm.ig")))

    def test_textures_hd(self):
        # Un faux site (paquets .tar.xz et textures.json) servi en local, avec
        # la reprise (Range) d'Apache ; un faux dossier du jeu.
        class Reprise(http.server.SimpleHTTPRequestHandler):
            ranges = []
            paquets = []

            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.endswith(".tar.xz"):
                    Reprise.paquets.append(self.path)
                debut = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
                chemin = self.translate_path(self.path)
                if not debut or not os.path.isfile(chemin):
                    return super().do_GET()
                Reprise.ranges.append(self.path)
                donnees = lire_octets(chemin)[int(debut.group(1)):]
                self.send_response(206)
                self.send_header("Content-Length", str(len(donnees)))
                self.end_headers()
                self.wfile.write(donnees)

        def paquet_xz(dossier, nom, contenus):
            tampon = io.BytesIO()
            with tarfile.open(fileobj=tampon, mode="w:xz") as tar:
                for n, c in contenus.items():
                    info = tarfile.TarInfo(n)
                    info.size = len(c)
                    tar.addfile(info, io.BytesIO(c))
            with open(os.path.join(dossier, nom), "wb") as f:
                f.write(tampon.getvalue())
            return {"nom": nom, "noms": sorted(contenus), "octets": sum(map(len, contenus.values())),
                    "taille": len(tampon.getvalue()), "sha256": hashlib.sha256(tampon.getvalue()).hexdigest()}

        with tempfile.TemporaryDirectory() as tmp:
            site, profil, temp = (os.path.join(tmp, n) for n in ("site", "profil", "temp"))
            for d in (site, os.path.join(profil, "user")):
                os.makedirs(d)
            hd1 = {"a.dds": os.urandom(3_000_000), "b.dds": b"b-hd"}
            jeux = {"hd": [paquet_xz(site, "hd-001.tar.xz", hd1),
                           paquet_xz(site, "hd-002.tar.xz", {"c.dds": b"c-hd"})],
                    "creatif": [paquet_xz(site, "creatif-001.tar.xz", {"b.dds": b"b-creatif"})]}
            with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                json.dump({"version": "1", "jeux": jeux}, f)
            gestion = functools.partial(Reprise, directory=site)
            serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestion)
            threading.Thread(target=serveur.serve_forever, daemon=True).start()
            module = {"id": "textures", "textures": f"http://127.0.0.1:{serveur.server_port}/"}
            user = os.path.join(profil, "user")
            avant = (moteur.TEMP_TEXTURES, moteur.ryzom_lance)
            moteur.TEMP_TEXTURES, moteur.ryzom_lance = temp, lambda: False
            try:
                silence = lambda m: None  # noqa: E731
                # Annule pendant le telechargement : rien n'est decompresse,
                # le debut recu est garde et repris (Range) ensuite.
                with self.assertRaises(moteur.Erreur):
                    moteur.installer_textures(module, profil, "hd", lambda t, f, n: False, silence)
                self.assertFalse(os.path.isfile(os.path.join(user, "a.dds")))
                self.assertTrue(os.path.isfile(os.path.join(temp, "hd-001.tar.xz")))
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.ranges, ["/hd-001.tar.xz"])
                self.assertEqual(lire_octets(os.path.join(user, "a.dds")), hd1["a.dds"])
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-hd")
                self.assertEqual(os.listdir(temp), [])
                self.assertEqual(moteur.fiche_textures(profil)["jeu"], "hd")
                # HD + creatif : seulement le paquet des creatives.
                fiche = moteur.fiche_textures(profil)
                self.assertEqual([p["nom"] for p in moteur.paquets_a_poser(
                    json.load(open(os.path.join(site, "textures.json"))), "creatif", fiche)], ["creatif-001.tar.xz"])
                moteur.installer_textures(module, profil, "creatif", None, silence)
                cote_hd = os.path.join(profil, moteur.RANGEMENT_TEXTURES, "hd")
                cote_cr = os.path.join(profil, moteur.RANGEMENT_TEXTURES, "creatif")
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-creatif")
                # Sa HD est rangee, pas ecrasee.
                self.assertEqual(lire_octets(os.path.join(cote_hd, "b.dds")), b"b-hd")
                # Retour aux HD, puis Origine, puis HD + creatif : par
                # renommages, sans rien retelecharger.
                Reprise.paquets.clear()
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-hd")
                self.assertEqual(lire_octets(os.path.join(cote_cr, "b.dds")), b"b-creatif")
                moteur.installer_textures(module, profil, "origine", None, silence)
                self.assertEqual([n for n in os.listdir(user) if n.endswith(".dds")], [])
                self.assertEqual(sorted(os.listdir(cote_hd)), ["a.dds", "b.dds", "c.dds"])
                self.assertEqual(moteur.fiche_textures(profil)["jeu"], "origine")
                moteur.installer_textures(module, profil, "creatif", None, silence)
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-creatif")
                self.assertEqual(lire_octets(os.path.join(user, "a.dds")), hd1["a.dds"])
                self.assertEqual(sorted(os.listdir(cote_hd)), ["b.dds"])
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.paquets, [])
                self.assertEqual(sorted(os.listdir(cote_hd)), [])
                # Une texture effacee du disque : son paquet, et lui seul, est
                # retelecharge ; tout present, rien.
                os.remove(os.path.join(user, "c.dds"))
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.paquets, ["/hd-002.tar.xz"])
                self.assertEqual(lire_octets(os.path.join(user, "c.dds")), b"c-hd")
                os.remove(os.path.join(cote_cr, "b.dds"))
                Reprise.paquets.clear()
                moteur.installer_textures(module, profil, "creatif", None, silence)
                self.assertEqual(Reprise.paquets, ["/creatif-001.tar.xz"])
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-creatif")
                Reprise.paquets.clear()
                moteur.installer_textures(module, profil, "creatif", None, silence)
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.paquets, [])
                # Une installation d'avant les trois dossiers en HD + creatif :
                # la HD de b.dds avait ete ecrasee. Le paquet qui l'a est
                # repose une fois, la creative est gardee, rangee.
                with open(os.path.join(user, "b.dds"), "wb") as f:
                    f.write(b"b-creatif")
                os.remove(os.path.join(cote_cr, "b.dds"))
                ancienne = json.load(open(os.path.join(site, "textures.json")))
                with open(os.path.join(user, moteur.FICHE_TEXTURES), "w", encoding="utf-8") as f:
                    json.dump({"jeu": "creatif", "paquets": {p["nom"]: p["sha256"] for j in ancienne["jeux"].values()
                                                           for p in j},
                               "fichiers": ["a.dds", "b.dds", "c.dds"]}, f)
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.paquets, ["/hd-001.tar.xz"])
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-hd")
                self.assertEqual(lire_octets(os.path.join(cote_cr, "b.dds")), b"b-creatif")
                # Jeu lance : les paquets recus attendent, rien n'est ecrit.
                os.remove(os.path.join(user, "c.dds"))
                moteur.ryzom_lance = lambda: True
                fiche = moteur.fiche_textures(profil)
                fiche["paquets"]["hd-002.tar.xz"] = "autre"
                with open(os.path.join(user, moteur.FICHE_TEXTURES), "w", encoding="utf-8") as f:
                    json.dump(fiche, f)
                with self.assertRaises(moteur.Erreur):
                    moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertFalse(os.path.isfile(os.path.join(user, "c.dds")))
                self.assertEqual(os.listdir(temp), ["hd-002.tar.xz"])
                moteur.ryzom_lance = lambda: False
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertTrue(os.path.isfile(os.path.join(user, "c.dds")))
                # Un event en cours (1.2.12) : ses HD arrivent par le jeu
                # "event", et ce qu'il remplace (e.dds, et b.dds) part de
                # cote tant que l'event est dans enable_events_bnp.csv.
                manifeste = json.load(open(os.path.join(site, "textures.json")))
                manifeste["jeux"]["event"] = [paquet_xz(site, "event-001.tar.xz", {"e.dds": b"e-hd"})]
                manifeste["events"] = {"_anlor_x.bnp": ["b.dds", "e.dds"], "_atysmas_y.bnp": ["a.dds"]}
                with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                    json.dump(manifeste, f)
                csv = os.path.join(user, "enable_events_bnp.csv")
                with open(csv, "w", encoding="utf-8") as f:
                    f.write("_anlor_x.bnpe,_anlor_x.bnp\n")
                cote_ev = os.path.join(profil, moteur.RANGEMENT_TEXTURES, "event")
                Reprise.paquets.clear()
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(Reprise.paquets, ["/event-001.tar.xz"])
                self.assertEqual(sorted(os.listdir(cote_ev)), ["b.dds", "e.dds"])
                self.assertFalse(os.path.isfile(os.path.join(user, "e.dds")))
                self.assertTrue(os.path.isfile(os.path.join(user, "a.dds")))
                # Reinstaller ou passer en HD + creatif : rien a retelecharger,
                # l'event reste respecte (la creative de b.dds part de cote).
                Reprise.paquets.clear()
                moteur.installer_textures(module, profil, "hd", None, silence)
                moteur.installer_textures(module, profil, "creatif", None, silence)
                self.assertEqual(Reprise.paquets, [])
                self.assertEqual(lire_octets(os.path.join(cote_ev, "b.dds")), b"b-creatif")
                self.assertEqual(lire_octets(os.path.join(cote_hd, "b.dds")), b"b-hd")
                self.assertFalse(os.path.isfile(os.path.join(user, "b.dds")))
                # Event fini (ouverture de l'installateur) : tout revient.
                os.remove(csv)
                self.assertEqual(moteur.synchroniser_event(profil, silence), (0, 2))
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-creatif")
                self.assertEqual(lire_octets(os.path.join(user, "e.dds")), b"e-hd")
                self.assertEqual(os.listdir(cote_ev), [])
                # Jeu lance : rien ne bouge. Un autre event commence ensuite.
                with open(csv, "w", encoding="utf-8") as f:
                    f.write("_atysmas_y.bnpe,_atysmas_y.bnp\n")
                moteur.ryzom_lance = lambda: True
                self.assertEqual(moteur.synchroniser_event(profil, silence), (0, 0))
                moteur.ryzom_lance = lambda: False
                self.assertEqual(moteur.synchroniser_event(profil, silence), (1, 0))
                self.assertEqual(os.listdir(cote_ev), ["a.dds"])
                # Origine : ce qui etait de cote rejoint les HD rangees.
                moteur.installer_textures(module, profil, "origine", None, silence)
                self.assertEqual(os.listdir(cote_ev), [])
                self.assertIn("a.dds", os.listdir(cote_hd))
                self.assertEqual([n for n in os.listdir(user) if n.endswith(".dds")], [])
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(os.listdir(cote_ev), ["a.dds"])
                os.remove(csv)
                # Allegement des paquets (06/11) : la HD de la creative b.dds
                # n'est plus envoyee. Son ancienne HD est effacee, la creative
                # est gardee : depuis HD seule, depuis Origine (HD rangee) et
                # depuis HD + creatif (HD rangee, creative en jeu).
                manifeste = json.load(open(os.path.join(site, "textures.json")))
                ancien_hd1 = manifeste["jeux"]["hd"][0]
                for jeu_avant in ("hd", "origine", "creatif"):
                    manifeste["jeux"]["hd"][0] = ancien_hd1
                    with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                        json.dump(manifeste, f)
                    moteur.installer_textures(module, profil, jeu_avant, None, silence)
                    manifeste["jeux"]["hd"][0] = paquet_xz(site, "hd-001b.tar.xz", {"a.dds": hd1["a.dds"]})
                    with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                        json.dump(manifeste, f)
                    moteur.installer_textures(module, profil, jeu_avant, None, silence)
                    for dossier in (user, cote_hd):
                        self.assertNotEqual(lire_octets(os.path.join(dossier, "b.dds"))
                                            if os.path.isfile(os.path.join(dossier, "b.dds")) else None, b"b-hd",
                                            f"ancienne HD de b.dds restee dans {dossier} (avant : {jeu_avant})")
                    self.assertIn(b"b-creatif", [lire_octets(os.path.join(d, "b.dds")) for d in (user, cote_cr)
                                                 if os.path.isfile(os.path.join(d, "b.dds"))])
                    self.assertEqual(lire_octets(os.path.join(user, "a.dds")), hd1["a.dds"]) \
                        if jeu_avant != "origine" else None
                # Un ancien installateur est passe avant : la fiche ne cite
                # plus b.dds, sa HD perimee est restee rangee. Effacee aussi.
                if os.path.isfile(os.path.join(user, "b.dds")):
                    os.remove(os.path.join(user, "b.dds"))
                os.makedirs(cote_hd, exist_ok=True)
                with open(os.path.join(cote_hd, "b.dds"), "wb") as f:
                    f.write(b"b-hd")
                with open(os.path.join(cote_cr, "b.dds"), "wb") as f:
                    f.write(b"b-creatif")
                self.assertNotIn("b.dds", moteur.fiche_textures(profil)["fichiers"])
                moteur.installer_textures(module, profil, "origine", None, silence)
                self.assertFalse(os.path.isfile(os.path.join(user, "b.dds")))
                self.assertFalse(os.path.isfile(os.path.join(cote_hd, "b.dds")))
                self.assertEqual(lire_octets(os.path.join(cote_cr, "b.dds")), b"b-creatif")
                manifeste["jeux"]["hd"][0] = ancien_hd1
                with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                    json.dump(manifeste, f)
                moteur.installer_textures(module, profil, "hd", None, silence)
                # Une creative sans HD (un arbre Sketchfab, 07/11) : en jeu en
                # HD + creatif seulement ; rangee en HD et en Origine.
                manifeste["jeux"]["creatif"].append(paquet_xz(site, "creatif-002.tar.xz",
                                                              {"arbre.shape": b"arbre-creatif"}))
                with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                    json.dump(manifeste, f)
                arbre_jeu, arbre_cote = os.path.join(user, "arbre.shape"), os.path.join(cote_cr, "arbre.shape")
                for jeu, en_jeu in (("creatif", True), ("hd", False), ("creatif", True), ("origine", False),
                                    ("creatif", True), ("creatif", True), ("hd", False), ("hd", False)):
                    moteur.installer_textures(module, profil, jeu, None, silence)
                    self.assertEqual(os.path.isfile(arbre_jeu), en_jeu, f"arbre.shape en {jeu}")
                    self.assertEqual(lire_octets(arbre_jeu if en_jeu else arbre_cote), b"arbre-creatif", jeu)
                    self.assertFalse(os.path.isfile(arbre_cote) and os.path.isfile(arbre_jeu), jeu)
                # Laissee en jeu par un ancien installateur (fiche deja en HD) :
                # rangee aussi, sans ecraser celle qui attend.
                with open(arbre_jeu, "wb") as f:
                    f.write(b"arbre-creatif")
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertFalse(os.path.isfile(arbre_jeu))
                self.assertEqual(lire_octets(arbre_cote), b"arbre-creatif")
                os.rename(arbre_cote, arbre_jeu)
                moteur.installer_textures(module, profil, "origine", None, silence)
                self.assertFalse(os.path.isfile(arbre_jeu))
                self.assertEqual(lire_octets(arbre_cote), b"arbre-creatif")
                # Rangee comme une HD par un ancien installateur (HD + creatif
                # reinstalle deux fois) : ne revient pas en jeu en HD.
                moteur.installer_textures(module, profil, "creatif", None, silence)
                os.makedirs(cote_hd, exist_ok=True)
                with open(os.path.join(cote_hd, "arbre.shape"), "wb") as f:
                    f.write(b"arbre-vieux")
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertFalse(os.path.isfile(arbre_jeu))
                self.assertFalse(os.path.isfile(os.path.join(cote_hd, "arbre.shape")))
                self.assertEqual(lire_octets(arbre_cote), b"arbre-creatif")
                # La HD de b.dds, en jeu en HD, n'est jamais prise pour une creative.
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertEqual(lire_octets(os.path.join(user, "b.dds")), b"b-hd")
                self.assertEqual(lire_octets(os.path.join(cote_cr, "b.dds")), b"b-creatif")
                manifeste["jeux"]["creatif"].pop()
                with open(os.path.join(site, "textures.json"), "w", encoding="utf-8") as f:
                    json.dump(manifeste, f)
                moteur.installer_textures(module, profil, "hd", None, silence)
                self.assertFalse(os.path.isfile(arbre_jeu) or os.path.isfile(arbre_cote))
                # Decochee : tout part, en jeu comme range, la fiche aussi.
                open(os.path.join(user, "autre.dds"), "wb").close()
                moteur.retirer_textures(profil, silence)
                self.assertEqual(sorted(os.listdir(user)), ["autre.dds"])
                self.assertFalse(os.path.exists(os.path.join(profil, moteur.RANGEMENT_TEXTURES)))
            finally:
                moteur.TEMP_TEXTURES, moteur.ryzom_lance = avant
                serveur.shutdown()

    def test_textures_nouvelles(self):
        # 11/11/2026 : l'installateur signale les paquets en ligne plus
        # recents que ceux poses, pour le jeu en place (HD ou HD + creatif).
        def p(nom, sha, noms=("a.dds",)):
            return {"nom": nom, "sha256": sha, "noms": list(noms), "taille": 1_000_000, "octets": 2}
        manifeste = {"version": "2", "jeux": {"hd": [p("hd-001", "h1"), p("hd-002", "h2-neuf")],
                                              "creatif": [p("creatif-001", "c1-neuf", ("b.dds",)),
                                                          p("creatif-002", "c2", ("c.dds",))]}}

        def fiche(profil, contenu):
            with open(os.path.join(profil, "user", moteur.FICHE_TEXTURES), "w", encoding="utf-8") as f:
                json.dump(contenu, f)

        with tempfile.TemporaryDirectory() as profil:
            os.makedirs(os.path.join(profil, "user"))
            # Sans textures de l'installateur : rien a signaler.
            self.assertEqual(moteur.textures_nouvelles(manifeste, profil), [])
            self.assertEqual(moteur.textures_nouvelles(manifeste, None), [])
            deja = {"hd-001": "h1", "hd-002": "h2", "creatif-002": "c2"}
            # Origine : les HD ne sont pas en jeu, du neuf n'y changerait rien.
            fiche(profil, {"jeu": "origine", "paquets": deja, "rangement": True})
            self.assertEqual(moteur.textures_nouvelles(manifeste, profil), [])
            # HD : le paquet HD dont l'empreinte a change ; une creative deja
            # rangee suit aussi (elle reste a jour), pas celle jamais posee.
            fiche(profil, {"jeu": "hd", "paquets": deja, "rangement": True})
            self.assertEqual([x["nom"] for x in moteur.textures_nouvelles(manifeste, profil)], ["hd-002"])
            # HD + creatif : la creative neuve en plus.
            fiche(profil, {"jeu": "creatif", "paquets": deja, "rangement": True})
            self.assertEqual([x["nom"] for x in moteur.textures_nouvelles(manifeste, profil)],
                             ["hd-002", "creatif-001"])
            # Tout a jour : plus rien. Les fichiers absents du disque ne
            # comptent pas (ce n'est pas une nouveaute).
            fiche(profil, {"jeu": "creatif", "paquets": {"hd-001": "h1", "hd-002": "h2-neuf",
                                                          "creatif-001": "c1-neuf", "creatif-002": "c2"},
                           "rangement": True})
            self.assertEqual(moteur.textures_nouvelles(manifeste, profil), [])

    def test_choix_des_textures_dans_le_jeu(self):
        # Le choix du Menu de la Lune, lu dans interface_<perso>.icfg comme
        # le jeu l'ecrit, applique par l'installateur chez qui a LuneTextures = 2.
        def icfg(chemin, valeurs):
            with open(chemin, "wb") as f:
                for nom, v in valeurs.items():
                    cle = nom.encode()
                    f.write(struct.pack("<I", len(cle)) + cle + struct.pack("<q", v))

        code = 2166136261
        for b in b"lune_menu:textures":
            code = ((code ^ b) * 16777619) & 0xffffffff
        code = (code & 0x7fffffff) or 1
        with tempfile.TemporaryDirectory() as profil:
            os.makedirs(os.path.join(profil, "user"))
            os.makedirs(os.path.join(profil, "save"))
            self.assertEqual(moteur.choix_textures_jeu(profil), 0)
            icfg(os.path.join(profil, "save", "interface_xiom.icfg"),
                 {"UI:SAVE:MODLOADER:K0": 12345, "UI:SAVE:MODLOADER:V0": 7,
                  "UI:SAVE:MODLOADER:K1": code, "UI:SAVE:MODLOADER:V1": 3})
            self.assertEqual(moteur.choix_textures_jeu(profil), 3)
            # Sans LuneTextures = 2 (chez Ludo : 1, son enveloppe applique) : rien.
            self.assertIsNone(moteur.choix_textures_a_appliquer(profil))
            # Pas de client.cfg : on n'en cree pas.
            moteur.marquer_lune_textures(profil)
            self.assertFalse(os.path.exists(os.path.join(profil, "client.cfg")))
            with open(os.path.join(profil, "client.cfg"), "wb") as f:
                f.write(b"RootConfigFilename = \"client_default.cfg\";\r\n")
            moteur.marquer_lune_textures(profil)
            moteur.marquer_lune_textures(profil)
            self.assertEqual(lire_octets(os.path.join(profil, "client.cfg")),
                             b"RootConfigFilename = \"client_default.cfg\";\r\n\r\nLuneTextures = 2;\r\n")
            self.assertEqual(moteur.choix_textures_a_appliquer(profil), 3)
            # Applique : plus repropose, jusqu'a un autre choix dans le jeu.
            moteur.noter_choix_textures(profil)
            self.assertIsNone(moteur.choix_textures_a_appliquer(profil))
            icfg(os.path.join(profil, "save", "interface_xiom.icfg"),
                 {"UI:SAVE:MODLOADER:K1": code, "UI:SAVE:MODLOADER:V1": 1})
            self.assertEqual(moteur.choix_textures_a_appliquer(profil), 1)
            # La valeur 1 de Ludo n'est jamais remplacee.
            with open(os.path.join(profil, "client.cfg"), "w") as f:
                f.write("LuneTextures         = 1;\n")
            moteur.marquer_lune_textures(profil)
            self.assertEqual(moteur.lune_textures_cfg(profil), 1)

    def test_mise_a_jour_des_drapeaux(self):
        # Un faux donnees.php local, a la place de xiom.be : le releve et les
        # drapeaux du paquet contre le bon mot de passe, 403 sinon.
        releve = moteur._charge(self.paquet["dossier"], "releve.json")
        partages = moteur._charge(self.paquet["dossier"], "drapeaux.json")["drapeaux"]

        class Donnees(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                demande = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                bon = demande.get("mdp") == "secret"
                corps = json.dumps({"releve": releve, "drapeaux": partages} if bon else {}).encode()
                self.send_response(200 if bon else 403)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass

        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Donnees)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        adresse = f"http://127.0.0.1:{serveur.server_port}/donnees.php"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                profil = os.path.join(tmp, "0")
                os.makedirs(os.path.join(profil, "user"))
                os.makedirs(os.path.join(profil, "save"))
                shutil.copy(os.path.join(PROFIL, "save", "landmarks_xiom.xml"), os.path.join(profil, "save"))
                # Sans le module carte, rien a mettre a jour.
                with self.assertRaises(moteur.Erreur):
                    moteur.mettre_a_jour_drapeaux(self.paquet, profil, "xiom", "secret", adresse)
                open(os.path.join(profil, "user", "padui_mobmap.lua"), "w").close()
                # Mauvais code : refuse, rien d'ecrit.
                with self.assertRaisesRegex(moteur.Erreur, "Code refusé"):
                    moteur.mettre_a_jour_drapeaux(self.paquet, profil, "xiom", "faux", adresse)
                self.assertEqual(os.listdir(os.path.join(profil, "user")), ["padui_mobmap.lua"])
                date, forage, mobs = moteur.mettre_a_jour_drapeaux(self.paquet, profil, "xiom", "secret", adresse)
                attendu = moteur.donnees_carte(self.paquet["dossier"],
                                               os.path.join(profil, "save", "landmarks_xiom.xml"), "xiom",
                                               partages=partages, spots=moteur.spots_zyroom(self.paquet["dossier"]))
                self.assertEqual((date, forage, mobs), (releve["_releve_le"],) + attendu[1:])
                # Seul padui_sources_data.lua est ecrit.
                self.assertEqual(sorted(os.listdir(os.path.join(profil, "user"))),
                                 ["padui_mobmap.lua", "padui_sources_data.lua"])
                # Avec Forage de la Lune : son releve est reecrit aussi.
                os.makedirs(os.path.join(profil, "user", "mods", "lune_forage"))
                open(os.path.join(profil, "user", "mods", "lune_forage", "lune_forage_mod.lua"), "w").close()
                moteur.mettre_a_jour_drapeaux(self.paquet, profil, "xiom", "secret", adresse)
                self.assertEqual(lire(os.path.join(profil, "user", "mods", "lune_forage", "lune_forage_data.lua")),
                                 moteur.donnees_forage(releve))
                # Le mod seul, sans la carte ni personnage.
                os.remove(os.path.join(profil, "user", "padui_mobmap.lua"))
                self.assertEqual(moteur.mettre_a_jour_drapeaux(self.paquet, profil, "", "secret", adresse),
                                 (releve["_releve_le"], None, None))
                # Site injoignable : erreur claire.
                with self.assertRaises(moteur.Erreur):
                    moteur.mettre_a_jour_drapeaux(self.paquet, profil, "xiom", "secret",
                                                  "http://127.0.0.1:9/donnees.php")
        finally:
            serveur.shutdown()

    def test_drapeaux_partages(self):
        dossier = self.paquet["dossier"]
        partages = moteur._charge(dossier, "drapeaux.json")["drapeaux"]
        self.assertTrue(partages)
        siens = os.path.join(PROFIL, "save", "landmarks_xiom.xml")
        # Chez Xiom, tous ses drapeaux partages sont des doublons des siens.
        seul = moteur.donnees_carte(dossier, siens, "xiom")
        avec = moteur.donnees_carte(dossier, siens, "xiom", partages=partages)
        self.assertEqual(seul[1:], avec[1:])
        self.assertNotIn("s=true", avec[0])
        # Un joueur sans drapeau les recoit tous, marques s=true.
        with tempfile.TemporaryDirectory() as tmp:
            vide = os.path.join(tmp, "landmarks_yamaa.xml")
            with open(vide, "w") as f:
                f.write("<landmarks></landmarks>")
            texte, forage, mobs = moteur.donnees_carte(dossier, vide, "yamaa", partages=partages)
        self.assertEqual(texte.count("s=true"), len(partages))
        self.assertEqual((forage, mobs), seul[1:])

    def test_drapeaux_padui_sur_la_carte(self):
        # Plus de case dans l'installateur : la carte a toujours les drapeaux
        # PadUI (s=true et p=true), et les spots ZyRoom (s=true seul). La case
        # "Drapeaux PadUI" de la carte les montre ou les cache en jeu.
        # "Mes drapeaux" ne montre que les drapeaux du joueur.
        self.assertNotIn("drapeaux_xiom", {m["id"] for m in self.paquet["modules"]})
        with tempfile.TemporaryDirectory() as profil:
            os.makedirs(os.path.join(profil, "save"))
            with open(os.path.join(profil, "save", "landmarks_yamaa.xml"), "w") as f:
                f.write("<landmarks></landmarks>")
            avec = moteur.fabriquer(self.paquet, ["carte"], None, profil, "yamaa")
        partages = moteur._charge(self.paquet["dossier"], "drapeaux.json")["drapeaux"]
        donnees = avec["padui_sources_data.lua"]
        landmarks = [l for l in donnees.splitlines() if l.startswith(" {c=")]
        self.assertEqual(sum("p=true" in l for l in landmarks), len(partages))
        self.assertEqual(sum("s=true" in l for l in landmarks), len(partages) + self.zyroom(donnees))
        self.assertFalse(any("p=true" in l and "(ZyRoom)" in l for l in landmarks))
        # Les sources des Primes venues des drapeaux PadUI : p=true aussi.
        self.assertTrue(any(l.startswith(" {mp=") and "p=true" in l for l in donnees.splitlines()))
        texte = lambda f: f.decode("utf-8") if isinstance(f, bytes) else f  # noqa: E731
        mobmap, sources = texte(avec["padui_mobmap.lua"]), texte(avec["padui_sources.lua"])
        self.assertEqual(mobmap.count("show = l.s and not M:showAll()\n"), 1)
        self.assertNotIn("    show = l.s\n", mobmap)
        self.assertEqual(mobmap.count("function M:togglePadUI()"), 1)
        # (la case Rois, posee ensuite, y ajoute "or rois")
        self.assertEqual(mobmap.count("(not l.p or M:showPadUI()"), 1)
        self.assertEqual(sources.count("not flag.p or"), 1)
        xml = avec["map.xml"]
        self.assertEqual(xml.count('hardtext="Mes drapeaux"'), 1)
        self.assertNotIn('hardtext="Tout afficher"', xml)
        self.assertEqual(xml.count('hardtext="Drapeaux PadUI"'), 1)
        self.assertEqual(xml.count('params_l="PadUIMobMap:togglePadUI()"'), 1)
        self.assertEqual(avec["interaction.xml"].count("UI:SAVE:PADUI:MAP_SANS_PADUI"), 1)
        # Le bandeau grandit de 16 px : la meteo passe sous la colonne des
        # cases (elle debordait dessous), la carte commence a -98.
        self.assertIn('<view type="text" id="weather" x="4" y="-54"', xml)
        self.assertEqual(xml.count("MAP_BANDEAU,0),-98,-2)"), 1)
        self.assertNotIn('y="-82"', xml)
        reglages = texte(avec["padui_settings.lua"])
        self.assertEqual(reglages.count("b.y=(v==1) and -2 or -98"), 1)

    def test_case_rois_sur_la_carte(self):
        # 11/11 (Ludo) : la case "Rois" ne montre que les spots de pop des
        # rois, ceux du joueur et les partages, meme si "Drapeaux PadUI" est
        # decochee ; les sources des Primes sont cachees.
        with tempfile.TemporaryDirectory() as profil:
            os.makedirs(os.path.join(profil, "save"))
            with open(os.path.join(profil, "save", "landmarks_yamaa.xml"), "w") as f:
                f.write("<landmarks></landmarks>")
            avec = moteur.fabriquer(self.paquet, ["carte"], None, profil, "yamaa")
        texte = lambda f: f.decode("utf-8") if isinstance(f, bytes) else f  # noqa: E731
        mobmap, sources = texte(avec["padui_mobmap.lua"]), texte(avec["padui_sources.lua"])
        self.assertEqual(mobmap.count("function M:toggleRois()"), 1)
        self.assertEqual(mobmap.count("    show = l.mob and l.king\n"), 1)
        self.assertEqual(mobmap.count("(not l.p or M:showPadUI() or rois)"), 1)
        self.assertEqual(mobmap.count("key = {}, {tostring(on), tostring(rois)}"), 1)
        self.assertEqual(sources.count("PadUIMobMap:showRois()"), 1)
        xml = texte(avec["map.xml"])
        self.assertEqual(xml.count('params_l="PadUIMobMap:toggleRois()"'), 1)
        self.assertEqual(xml.count('hardtext="Rois"'), 1)
        self.assertEqual(texte(avec["interaction.xml"]).count("UI:SAVE:PADUI:MAP_ROIS"), 1)

    def test_releve_des_rois(self):
        # 11/11 (Ludo) : PadUI note les rois vus, tues, et les Ossements
        # cibles dans UI:SAVE:PADUI:ROIS (lu dans l'icfg par
        # outils/rois-releve.py de xiom-dev).
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        f = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom",
                             fenetres=[c["id"] for c in composants.COMPOSANTS])
        texte = lambda v: v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v  # noqa: E731
        mobmap, mobs, inter = texte(f["padui_mobmap.lua"]), texte(f["padui_mobs.lua"]), texte(f["interaction.xml"])
        self.assertEqual(mobmap.count("function M:releve(name, sorte, x, y)"), 1)
        self.assertEqual(mobmap.count("M:releve('Ossements', 3)"), 1)
        self.assertEqual(mobmap.count("if M:estRoi(victim) then M:releve(victim, 2) end"), 1)
        self.assertEqual(mobs.count("function M:releverRois()"), 1)
        self.assertEqual(mobs.count("pcall(M.releverRois,M)"), 1)
        self.assertEqual(inter.count('entry="UI:SAVE:PADUI:ROIS:$i:'), 13)
        self.assertEqual(inter.count('entry="UI:SAVE:PADUI:ROIS:NEXT"'), 1)

    @staticmethod
    def zyroom(texte):
        # Les spots ZyRoom poses : une ligne chacun dans landmarks.
        return sum(1 for l in texte.splitlines() if l.startswith(" {c=") and "(ZyRoom)" in l)

    def test_spots_zyroom(self):
        dossier = self.paquet["dossier"]
        spots = moteur.spots_zyroom(dossier)
        self.assertEqual(len(spots), sum(len(g["positions"]) for g in moteur._charge(dossier, "gisements.json").values()))
        with tempfile.TemporaryDirectory() as tmp:
            vide = os.path.join(tmp, "landmarks_yamaa.xml")
            with open(vide, "w") as f:
                f.write("<landmarks></landmarks>")
            texte = moteur.donnees_carte(dossier, vide, "yamaa", spots=spots)[0]
            # Sans aucun drapeau : tous les spots.
            self.assertEqual(self.zyroom(texte), len(spots))
            # Un drapeau de la meme matiere a 100 m cache le spot ; d'une autre, non.
            s = spots[0]
            with open(vide, "w") as f:
                f.write('<landmarks><g continent="%s"><l x="%s" y="%s" title="%s XL"/>'
                        '<l x="%s" y="%s" title="maison"/></g></landmarks>'
                        % (s["c"], s["x"] + 100, s["y"], s["title"].split()[0], s["x"], s["y"]))
            texte = moteur.donnees_carte(dossier, vide, "yamaa", spots=spots)[0]
            self.assertEqual(self.zyroom(texte), len(spots) - 1)

    def test_donnees_de_la_carte(self):
        # Comme l'installation reelle : les drapeaux du joueur, ceux partages
        # par Xiom et les spots de ZyRoom.
        dossier = self.paquet["dossier"]
        texte, forage, mobs = moteur.donnees_carte(
            dossier, os.path.join(PROFIL, "save", "landmarks_xiom.xml"), "xiom",
            partages=moteur._charge(dossier, "drapeaux.json")["drapeaux"], spots=moteur.spots_zyroom(dossier))
        # Mêmes comptes que padui_sources_data.lua, écrit dans le jeu par
        # l'installateur avec le même relevé.
        with open(os.path.join(MODIFIE, "padui_sources_data.lua"), encoding="utf-8") as f:
            outil = f.read()
        self.assertEqual(forage, outil.count("{mp="))
        self.assertEqual(mobs, outil.count(",mob="))
        self.assertIn("landmarks={", texte)

    def test_sauvegarde_installation_restauration(self):
        with tempfile.TemporaryDirectory() as tmp:
            profil = os.path.join(tmp, "Ryzom", "0")
            os.makedirs(os.path.join(profil, "user"))
            with open(os.path.join(profil, "user", "map.xml"), "w") as f:
                f.write("carte du joueur")
            with open(os.path.join(profil, "user", "fyros_map.png"), "w") as f:
                f.write("image perso")
            fichiers = moteur.fabriquer(self.paquet, ["cible"], None)
            sauvegarde = moteur.installer(fichiers, profil, os.path.join(tmp, "sauve"), journal=lambda m: None)
            self.assertTrue(os.path.isfile(os.path.join(sauvegarde, "map.xml")))
            self.assertNotEqual(lire(os.path.join(profil, "user", "map.xml")), "carte du joueur")
            moteur.restaurer(sauvegarde, journal=lambda m: None)
            self.assertEqual(sorted(os.listdir(os.path.join(profil, "user"))), ["fyros_map.png", "map.xml"])
            self.assertEqual(lire(os.path.join(profil, "user", "map.xml")), "carte du joueur")

    def test_forage_de_la_lune(self):
        releve = moteur._charge(self.paquet["dossier"], "releve.json")
        texte = moteur.donnees_forage(releve)
        valides = [k for k, v in releve["cases"].items() if (v if isinstance(v, str) else v.get("v")) in "x?-"]
        self.assertEqual(texte.count("{z="), len(valides))
        self.assertIn("releve_le='%s'" % "/".join(reversed(releve["_releve_le"].split("-"))), texte)
        with tempfile.TemporaryDirectory() as tmp:
            profil = os.path.join(tmp, "Ryzom", "0")
            user = os.path.join(profil, "user")
            os.makedirs(os.path.join(user, "mods"))
            # Sans le Mod Loader : pris sur xiom.be, sinon Atys Workshop (ici
            # deux faux dossiers, le premier vide), seulement le chargeur et ses
            # commandes.
            xiom, atys = os.path.join(tmp, "xiom"), os.path.join(tmp, "atys")
            os.makedirs(xiom)
            os.makedirs(atys)
            faux = os.path.join(atys, moteur.ARCHIVE_MODLOADER)
            with zipfile.ZipFile(faux, "w") as z:
                z.writestr("modloader.lua", b"ModLoader = {}\n" + moteur.LIGNE_BARRE)
                z.writestr("commands2.xml", "<interface_config/>")
                for n in ("modloader_strings.lua", "modloader_menu.lua", "modloader_store.lua"):
                    z.writestr(n, "-- " + n)
                z.writestr("mods/tracker/tracker_data_fr.lua", "-- pas pour nous")
                z.writestr("mods/mappins/mappins_data.lua", "-- donnees mappins")
                z.writestr("mods/sheetdb/sheetdb.lua", "-- bibliotheque")
            ancienne = moteur.SOURCES_MODS
            try:
                moteur.SOURCES_MODS = [("file://" + xiom + "/", {}), ("file://" + atys + "/", {})]
                fichiers = moteur.fabriquer(self.paquet, ["forage"], None, profil)
                # Sans sa barre ni sa boutique, et sans le message qui le dirait.
                self.assertEqual(fichiers["modloader.lua"], b"ModLoader = {}\n" + moteur.MARQUE_BARRE)
                self.assertIn("commands2.xml", fichiers)
                for n in moteur.BARRE_MODLOADER:
                    self.assertNotIn(n, fichiers)
                self.assertNotIn("mods/tracker/tracker_data_fr.lua", fichiers)
                moteur.SOURCES_MODS = [("file://" + xiom + "/", {})]
                with self.assertRaisesRegex(moteur.Erreur, "Mod Loader"):
                    moteur.fabriquer(self.paquet, ["forage"], None, profil)
            finally:
                moteur.SOURCES_MODS = ancienne
            modloader_installe(user)
            # La liste du joueur garde ses mods.
            with open(os.path.join(user, "mods", "modloader_list.lua"), "w") as f:
                f.write('ModLoader.installed = { "hello", \'autre\' }\n')
            fichiers = moteur.fabriquer(self.paquet, ["forage"], None, profil)
            self.assertIn('ModLoader.installed = { "hello", "autre", "lune_forage" }',
                          fichiers["mods/modloader_list.lua"])
            for nom in ("lune_forage_mod.lua", "lune_forage_strings.lua", "lune_forage.lua", "lune_forage_data.lua"):
                self.assertIn("mods/lune_forage/" + nom, fichiers)
            sauvegarde = moteur.installer(fichiers, profil, os.path.join(tmp, "sauve"), journal=lambda m: None)
            self.assertEqual(sorted(os.listdir(os.path.join(user, "mods", "lune_forage"))),
                             ["lune_forage.lua", "lune_forage_data.lua", "lune_forage_mod.lua",
                              "lune_forage_strings.lua"])
            # Deplacement multiple coche, Forage decoche : Forage est retire
            # (ses fichiers a None, sorti de la liste), les mods du joueur restent.
            fichiers = moteur.fabriquer(self.paquet, ["deplacer"], None, profil)
            self.assertIn("mods/lune_deplacer/lune_deplacer.lua", fichiers)
            self.assertIsNone(fichiers["mods/lune_forage/lune_forage_data.lua"])
            self.assertIn('"hello", "autre", "lune_deplacer"', fichiers["mods/modloader_list.lua"])
            self.assertNotIn('"lune_forage"', fichiers["mods/modloader_list.lua"])
            # Les deux coches : la liste a les deux.
            fichiers = moteur.fabriquer(self.paquet, ["forage", "deplacer"], None, profil)
            self.assertIn('"lune_forage", "lune_deplacer"', fichiers["mods/modloader_list.lua"])
            # La barre d'actions d'Atys Workshop : prise chez eux (ici un faux
            # zip), seulement ses .lua ; un Mod Loader d'avant 1.0.0 est remplace.
            # Celle-ci est sur xiom.be : c'est elle qui sert.
            with zipfile.ZipFile(os.path.join(xiom, "actionbars-0.1.2.zip"), "w") as z:
                z.writestr("mods/actionbars/actionbars_mod.lua", "ModLoader.register{}")
                z.writestr("mods/actionbars/actionbars.lua", "-- code")
                z.writestr("mods/actionbars/../../evil.lua", "-- non")
            with zipfile.ZipFile(os.path.join(atys, "actionbars-0.1.2.zip"), "w") as z:
                z.writestr("mods/actionbars/actionbars_mod.lua", "-- la copie d'Atys, pas prise")
            with zipfile.ZipFile(os.path.join(atys, moteur.MODS_ATYS["mappins"][1]), "w") as z:
                z.writestr("mods/mappins/mappins_mod.lua", "ModLoader.register{}")
                z.writestr("mods/mappins/mappins_data.lua", "-- donnees mappins")
            anciens = moteur.SOURCES_MODS
            try:
                moteur.SOURCES_MODS = [("file://" + xiom + "/", {}), ("file://" + atys + "/", {})]
                with open(os.path.join(user, "modloader.lua"), "w") as f:
                    f.write("ModLoader = {}  -- avant 1.0.0")
                fichiers = moteur.fabriquer(self.paquet, ["actions"], None, profil)
                self.assertNotIn('"lune_forage"', fichiers["mods/modloader_list.lua"])
                self.assertEqual(sorted(n for n, c in fichiers.items() if n.startswith("mods/") and c is not None
                                        and n != "mods/modloader_list.lua"),
                                 ["mods/actionbars/actionbars.lua", "mods/actionbars/actionbars_mod.lua"])
                # modloader.lua du profil est vide (sans ModLoader.VERSION) : remplace.
                self.assertIn("modloader.lua", fichiers)
                # Un 1.0.0 est remplace par la 1.12.0 ; une 1.12.0 complete reste.
                modloader_installe(user, "1.0.0")
                self.assertIn("modloader.lua", moteur.fabriquer(self.paquet, ["actions"], None, profil))
                # Une 1.12.0 d'avant, encore avec sa barre : refaite sans, et
                # la barre et la boutique sont retirees.
                modloader_installe(user)
                with open(os.path.join(user, "modloader.lua"), "wb") as f:
                    f.write(b'ModLoader.VERSION = "1.12.0"\n' + moteur.LIGNE_BARRE)
                for n in moteur.BARRE_MODLOADER:
                    open(os.path.join(user, n), "w").close()
                refait = moteur.fabriquer(self.paquet, ["actions"], None, profil)
                self.assertEqual(refait["modloader.lua"], b"ModLoader = {}\n" + moteur.MARQUE_BARRE)
                for n in moteur.BARRE_MODLOADER:
                    self.assertIsNone(refait[n])
                for n in moteur.BARRE_MODLOADER:
                    os.remove(os.path.join(user, n))
                modloader_installe(user)
                self.assertNotIn("modloader.lua", moteur.fabriquer(self.paquet, ["actions"], None, profil))
                self.assertEqual(fichiers["mods/actionbars/actionbars_mod.lua"], b"ModLoader.register{}")
                # Map Pins : son code, et ses donnees prises dans l'archive (0.9.1).
                fichiers = moteur.fabriquer(self.paquet, ["mappins"], None, profil)
                self.assertIn("mods/mappins/mappins_mod.lua", fichiers)
                self.assertEqual(fichiers["mods/mappins/mappins_data.lua"], b"-- donnees mappins")
                self.assertNotIn("mods/sheetdb/sheetdb.lua", fichiers)
                # Resistances : inconnu du Mod Loader 1.3.0, il entre dans sa
                # liste (sinon il n'est jamais charge) ; decoche, il en sort.
                with zipfile.ZipFile(os.path.join(xiom, moteur.MODS_ATYS["resists"][1]), "w") as z:
                    z.writestr("mods/resists/resists_mod.lua", "ModLoader.register{}")
                fichiers = moteur.fabriquer(self.paquet, ["resists", "mappins"], None, profil)
                self.assertIn('"resists"', fichiers["mods/modloader_list.lua"])
                self.assertNotIn('"mappins"', fichiers["mods/modloader_list.lua"])
                moteur.installer(fichiers, profil, os.path.join(tmp, "sauve-resists"), journal=lambda m: None)
                fichiers = moteur.fabriquer(self.paquet, ["mappins"], None, profil)
                self.assertNotIn('"resists"', fichiers["mods/modloader_list.lua"])
            finally:
                moteur.SOURCES_MODS = anciens
            # Une deuxieme installation n'ajoute pas lune_forage deux fois.
            self.assertEqual(moteur.liste_modloader(user).count("lune_forage"), 1)
            moteur.restaurer(sauvegarde, journal=lambda m: None)
            self.assertEqual(os.listdir(os.path.join(user, "mods", "lune_forage")), [])
            self.assertEqual(lire(os.path.join(user, "mods", "modloader_list.lua")),
                             'ModLoader.installed = { "hello", \'autre\' }\n')

    def _barre_coherente(self, taskbar):
        # Chaque bouton de la barre des fenetres se place sous un bouton qui existe.
        racine = ET.fromstring(taskbar)
        for groupe in racine.iter("group"):
            boutons = [e for e in groupe.findall("instance") if (e.get("template") or "").startswith("win_button")]
            # Un bouton peut aussi se placer sous un groupe-bouton (PadAuras,
            # repris de PadUI-Public le 06/11).
            ids = {e.get("id") for e in boutons} | {e.get("id") for e in groupe.findall("group")}
            for e in boutons:
                if e.get("posparent"):
                    self.assertIn(e.get("posparent"), ids, e.get("id"))

    def test_fenetres_retirees_avec_la_refonte(self):
        tous = [c["id"] for c in composants.COMPOSANTS]
        for n in range(len(tous) + 1):
            for gardees in itertools.combinations(tous, n):
                fichiers = moteur.fabriquer(self.paquet, [], None, fenetres=list(gardees))
                interaction, taskbar = fichiers["interaction.xml"], fichiers["taskbar.xml"]
                ET.fromstring(interaction)
                self._barre_coherente(taskbar)
                for c in composants.COMPOSANTS:
                    present = c["id"] in gardees
                    for nom in c["lua"]:
                        self.assertEqual(fichiers[nom] is not None, present, nom)
                        self.assertEqual('file="%s"' % nom in interaction, present, nom)
                    for g in c["globaux"]:
                        # Plus aucun appel a une fenetre retiree, sauf dans les reglages.
                        if not present:
                            self.assertNotIn('params="%s:' % g, interaction, g)
        # Toutes cochees : PadUI tel quel, a l'octet, avec les seuls correctifs
        # du module base.
        fichiers = moteur.fabriquer(self.paquet, [], None)
        attendu = lire(os.path.join(self.paquet["dossier"], "origine", "interaction.xml"))
        base = next(m for m in self.paquet["modules"] if m["id"] == "base")
        for bloc in base["blocs"].get("interaction.xml", []):
            attendu = attendu.replace(bloc["ancien"], bloc["nouveau"])
        # Puis l'aspect des fenetres du jeu (cadre et fond), et toutes les
        # fenetres etirables. Enfin la place retenue de la barre rapide.
        attendu = moteur.etirables(moteur.aspect_du_jeu(attendu))
        for nom, ancien, neuf in moteur.VERROU_BARRE + moteur.EXCLURE_EQUIPE:
            if nom == "interaction.xml" and attendu.count(ancien) == 1:
                attendu = attendu.replace(ancien, neuf)
        # L'aide des commandes du chat cachee, les icones de la barre glissables.
        attendu = moteur.GLISSER_CASES.sub(r'\1dragable="true"', attendu.replace(*moteur.AIDE_CHAT))
        # Ajouter aux amis au clic droit sur l'en-tete d'un message prive.
        for tete in moteur.AMI_MP_TETES:
            attendu = attendu.replace(tete + moteur.AMI_MP_MENU[0], tete + moteur.AMI_MP_MENU[1])
        attendu = attendu.replace(moteur.AMI_MP_XML, moteur.AMI_MP_XML_NEUF)
        attendu = attendu.replace(*moteur.AMI_MP_OUVERTURE)
        attendu = attendu.replace(*moteur.CHAT_EQUIPE)
        # La page Fenetres des reglages a sa hauteur, Quitter l'equipe au clic droit.
        attendu = attendu.replace(*moteur.PAGE_FENETRES).replace(*moteur.QUITTER_EQUIPE)
        # PadAuras et l'alerte vie basse (PadUI-Public, 06/11) : leurs morceaux d'interaction.xml.
        _n, ancien, neuf = moteur.AURAS_AUTRES[0]
        attendu = attendu.replace(ancien, neuf)
        for nom, ancien, neuf in moteur.paires_vie_basse(attendu):
            if nom == "interaction.xml":
                attendu = attendu.replace(ancien, neuf)
        # Le curseur Opacite au clic droit d'une carte d'equipe (13/11).
        for ancien, neuf in moteur.EQUIPE_OPACITE_MENU_XML:
            attendu = attendu.replace(ancien, neuf)
        self.assertEqual(fichiers["interaction.xml"], attendu)

    def test_sans_la_refonte(self):
        dossier = self.paquet["dossier"]
        jeu_i = lire(os.path.join(dossier, "jeu", "interaction.xml"))
        jeu_t = lire(os.path.join(dossier, "jeu", "taskbar.xml"))
        possibles = [c["id"] for c in composants.COMPOSANTS if c["sans_refonte"]]
        for n in range(len(possibles) + 1):
            for gardees in itertools.combinations(possibles, n):
                modules = ["environs"] if "fen_environs" in gardees else []
                fichiers = moteur.fabriquer(self.paquet, modules + ["forage"], None, PROFIL,
                                            fenetres=list(gardees), refonte=False)
                interaction, taskbar = fichiers["interaction.xml"], fichiers["taskbar.xml"]
                ET.fromstring(interaction)
                self._barre_coherente(taskbar)
                # Le fichier du jeu est intact jusqu'a la greffe.
                fin = jeu_i.rindex("</interface_config>")
                self.assertEqual(interaction[:fin], jeu_i[:fin])
                self.assertIn('id="padui_settings"', interaction)
                self.assertIn('params="PadUISettings:tick()"', interaction)
                for c in composants.COMPOSANTS:
                    for f in c["fenetres"]:
                        self.assertEqual('id="%s"' % f in interaction, c["id"] in gardees, f)
                # Les fichiers de la refonte reprennent ceux du jeu (retires).
                for nom in ("player.xml", "map.xml", "inventory.xml", "compass.xml", "phrase.xml", "config.xml",
                            "player.lua", "target_distance.lua", "action_timer.lua", "padui_skill.lua"):
                    self.assertIsNone(fichiers[nom], nom)
                for nom in ("info_player.lua", "padui_core.lua", "padui_settings.lua", "padui_style.lua"):
                    self.assertIsNotNone(fichiers[nom], nom)
                self.assertIn("mods/lune_forage/lune_forage.lua", fichiers)
                # PadAuras (06/11, amont) est un groupe-bouton, plus une instance.
                self.assertEqual(taskbar.count("<instance") + taskbar.count('<group id="padui_auras"'),
                                 jeu_t.count("<instance") + 1 + n)
        # Ce qui demande la refonte est refuse sans elle.
        with self.assertRaisesRegex(moteur.Erreur, "style PadUI"):
            moteur.fabriquer(self.paquet, ["personnage"], None, refonte=False, fenetres=[])
        # La carte (pop de sources, rois et nommes) marche sans : son Lua et
        # ses <link> sont greffes, sa legende va sur la carte du jeu.
        fichiers = moteur.fabriquer(self.paquet, ["carte"], None, PROFIL, "xiom", refonte=False, fenetres=[])
        for appel in ("PadUISources:tick()", "PadUIMobMap:tick()", '<lua file="padui_mobmap.lua" />'):
            self.assertIn(appel, fichiers["interaction.xml"])
        with open(os.path.join(self.paquet["dossier"], "jeu", "map.xml"), encoding="utf-8") as f:
            jeu_map = f.read()
        self.assertIn('id="padui_all"', fichiers["map.xml"])
        self.assertTrue(fichiers["map.xml"].startswith(jeu_map[:jeu_map.index('id="weather_tt"')]))
        self.assertNotIn("padui_player_pos.tga", fichiers["map.xml"])
        # Le curseur aussi, seul ou avec la carte : les deux cartes du jeu le
        # prennent.
        for modules in (["curseur"], ["carte", "curseur"]):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom", refonte=False, fenetres=[])
            self.assertEqual(fichiers["map.xml"].count('player_pos_tex="padui_player_pos.tga"'), 2)
            self.assertNotIn('player_pos_tex="player_pos.tga"', fichiers["map.xml"])
            self.assertEqual('id="padui_all"' in fichiers["map.xml"], "carte" in modules)
            self.assertIn("padui_player_pos.tga", fichiers)
        # Les barres epurees aussi : la barre des poches du jeu perd sa barre
        # de titre, le reste de son inventory.xml ne change pas.
        fichiers = moteur.fabriquer(self.paquet, ["barre"], None, refonte=False, fenetres=["fen_objets"])
        with open(os.path.join(self.paquet["dossier"], "jeu", "inventory.xml"), encoding="utf-8") as f:
            jeu_inv = f.read()
        poches = fichiers["inventory.xml"].index('id="inv_hotbar"')
        self.assertEqual(fichiers["inventory.xml"][:poches], jeu_inv[:poches])
        self.assertIn('header_active="false" right_button="false"', fichiers["inventory.xml"])
        self.assertIn("ROW_H=44", fichiers["padui_items.lua"])
        with self.assertRaisesRegex(moteur.Erreur, "style PadUI"):
            moteur.fabriquer(self.paquet, [], None, refonte=False, fenetres=["fen_equipe"])
        with self.assertRaisesRegex(moteur.Erreur, "Environs"):
            moteur.fabriquer(self.paquet, ["environs"], None, fenetres=[])

    def test_installation_sans_la_refonte_puis_restauration(self):
        with tempfile.TemporaryDirectory() as tmp:
            profil = os.path.join(tmp, "Ryzom", "0")
            user = os.path.join(profil, "user")
            # Une installation complete d'abord.
            moteur.installer(moteur.fabriquer(self.paquet, ["cible"], None), profil,
                             os.path.join(tmp, "s1"), journal=lambda m: None)
            # En octets : la cible pose aussi des images (les fleches).
            avant = {n: lire_octets(os.path.join(user, n)) for n in os.listdir(user)}
            self.assertIn("player.xml", avant)
            fichiers = moteur.fabriquer(self.paquet, [], None, fenetres=["fen_environs"], refonte=False)
            sauvegarde = moteur.installer(fichiers, profil, os.path.join(tmp, "s2"), journal=lambda m: None)
            restes = sorted(os.listdir(user))
            self.assertNotIn("player.xml", restes)
            self.assertNotIn("padui_timers.lua", restes)
            self.assertIn("padui_mobs.lua", restes)
            moteur.restaurer(sauvegarde, journal=lambda m: None)
            self.assertEqual({n: lire_octets(os.path.join(user, n)) for n in os.listdir(user)}, avant)

    def test_etat_installe_et_retraits(self):
        with tempfile.TemporaryDirectory() as tmp:
            profil = os.path.join(tmp, "Ryzom", "0")
            user = os.path.join(profil, "user")
            os.makedirs(os.path.join(profil, "save"))
            shutil.copy(os.path.join(PROFIL, "save", "landmarks_xiom.xml"), os.path.join(profil, "save"))
            os.makedirs(user)
            modloader_installe(user)
            # Rien d'installe : None.
            self.assertIsNone(moteur.etat_installe(self.paquet, profil))
            # Une installation : carte, curseur, forage, deplacer, sans les minuteurs.
            choix = ["environs", "carte", "curseur", "forage", "deplacer"]
            fenetres = [c["id"] for c in composants.COMPOSANTS if c["id"] != "fen_minuteurs"]
            fichiers = moteur.fabriquer(self.paquet, choix, ["rouge", "moyen"], profil, "xiom", fenetres=fenetres)
            moteur.installer(fichiers, profil, os.path.join(tmp, "s1"), journal=lambda m: None)
            self.assertEqual(moteur.etat_installe(self.paquet, profil), (set(choix), set(fenetres), True))
            # Sans la fiche, deviné d'apres les fichiers : le meme resultat.
            os.rename(os.path.join(user, moteur.FICHE), os.path.join(tmp, "fiche"))
            self.assertEqual(moteur.etat_installe(self.paquet, profil), (set(choix), set(fenetres), True))
            os.rename(os.path.join(tmp, "fiche"), os.path.join(user, moteur.FICHE))
            # On decoche carte, curseur et forage : leurs fichiers s'en vont, le reste reste.
            choix2 = ["environs", "deplacer"]
            fichiers = moteur.fabriquer(self.paquet, choix2, None, profil, "xiom", fenetres=fenetres)
            sauvegarde = moteur.installer(fichiers, profil, os.path.join(tmp, "s2"), journal=lambda m: None)
            for nom in ("padui_sources.lua", "padui_mobmap.lua", "padui_sources_data.lua", "padui_player_pos.tga",
                        "mods/lune_forage/lune_forage_mod.lua", "mods/lune_forage/lune_forage_data.lua"):
                self.assertFalse(os.path.isfile(os.path.join(user, nom)), nom)
            self.assertTrue(os.path.isfile(os.path.join(user, "mods/lune_deplacer/lune_deplacer_mod.lua")))
            self.assertIn('"lune_deplacer"', lire(os.path.join(user, "mods", "modloader_list.lua")))
            self.assertNotIn('"lune_forage"', lire(os.path.join(user, "mods", "modloader_list.lua")))
            self.assertEqual(moteur.etat_installe(self.paquet, profil), (set(choix2), set(fenetres), True))
            # Et la restauration remet tout.
            moteur.restaurer(sauvegarde, journal=lambda m: None)
            self.assertTrue(os.path.isfile(os.path.join(user, "mods/lune_forage/lune_forage_mod.lua")))
            self.assertEqual(moteur.etat_installe(self.paquet, profil), (set(choix), set(fenetres), True))

    def test_sauvegarde_obligatoire_et_hors_du_dossier_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(moteur.Erreur):
                moteur.installer({}, tmp, "")
            with self.assertRaises(moteur.Erreur):
                moteur.installer({}, tmp, os.path.join(tmp, "user", "sauve"))

    def test_installateur_range_dans_le_dossier_user_du_jeu(self):
        with tempfile.TemporaryDirectory() as tmp:
            jeu = os.path.join(tmp, "ryzom_live")
            paquet = os.path.join(jeu, "user", "PadUI-Installateur.nouveau", "_internal", "paquet")
            os.makedirs(paquet)
            # Un dossier « user » quelconque, sans client.cfg a cote : rien
            self.assertEqual(moteur.dans_le_jeu(paquet), "")
            open(os.path.join(jeu, "client_default.cfg"), "w").close()
            self.assertEqual(moteur.dans_le_jeu(paquet), os.path.join(jeu, "user"))
            self.assertEqual(moteur.dans_le_jeu(os.path.join(tmp, "ailleurs")), "")
        self.assertEqual(moteur.dans_le_jeu(), "")

    def test_fleche_annonce_et_barre_de_16_cases(self):
        f = moteur.fabriquer(self.paquet, ["environs", "cible", "barre"], None)
        ix = f["interaction.xml"]
        ET.fromstring(ix)
        # Environs : G et E sur chacune des 30 lignes, et la table des lieux
        self.assertEqual(ix.count("PadUIMobs:announce("), 60)
        self.assertIn("PadUILieux={", f["padui_mobs.lua"])
        self.assertIn("function M:announce(index,mode)", f["padui_mobs.lua"])
        # Cible : la fleche et ses 16 images
        self.assertIn('id="target_arrow"', ix)
        self.assertIn("D:arrow(px, py, tx, ty, distance)", f["target_distance.lua"])
        self.assertEqual(sorted(n for n in f if n.startswith("padui_fleche_")),
                         [f"padui_fleche_{k:02d}.tga" for k in range(16)])
        # Barre : 32 cases, quatre barres de 8 a la molette ; relais des munitions
        for k in range(1, 33):
            self.assertIn(f'id="item{k}"', ix)
            self.assertIn(f"UI:SAVE:PADUI:ITEMS:{k}:SHEET", ix)
        self.assertIn("Q.count = 32", f["padui_items.lua"])
        self.assertIn('on_wheel_down_params="PadUIQuickbar:turn(1)"', ix)
        self.assertIn("function Q:relay(ref,cache)", f["padui_items.lua"])
        # Cible decochee : les fleches s'en vont
        with tempfile.TemporaryDirectory() as tmp:
            moteur.installer(f, tmp, os.path.join(tmp, "s"), journal=lambda m: None)
            r = moteur.retraits(self.paquet, tmp, ["environs", "barre"])
            self.assertIn("padui_fleche_07.tga", r)

    def test_allegement_pose(self):
        # 18/11 : la derniere retouche (allegement) trouve ses ancres dans ce que
        # fabrique l'installateur : minuteur, langue, inventaire, Environs.
        fichiers = moteur.fabriquer(self.paquet, ["environs"])
        for nom in moteur.ALLEGEMENT:
            self.assertIn(moteur.ALLEGEMENT_MARQUE, fichiers[nom], nom)

    def test_maphook_carte_fermee(self):
        # 18/11 : MapHook.redraw ne redessine plus une carte fermee (Map Pins et
        # Prospector ont la meme copie) ; un texte inattendu n'est pas touche.
        for module, nom in moteur.MAPHOOK_FICHIERS.items():
            texte = ("MapHook = {}\n" + moteur.MAPHOOK_REDRAW + "\t\tpcall(game.onLoadMap, game, game.currentMap)\n\tend\nend\n")
            r = moteur.carte_fermee_sans_redessin({nom: texte.encode()}, module)
            self.assertIn("carte fermee, rien a redessiner", r[nom].decode())
            self.assertEqual(r[nom].decode().count("function MapHook.redraw()"), 1)
            self.assertEqual(moteur.carte_fermee_sans_redessin({nom: b"autre chose"}, module), {})

    def test_cartes_png_retirees(self):
        # 18/11 : les PNG d'Elke d'avant les DDS s'en vont, case cochee ou
        # non ; seulement si c'est nous qui les avons mises (licence d'Elke).
        with tempfile.TemporaryDirectory() as tmp:
            user = moteur.dossier_user(tmp)
            os.makedirs(user)
            with open(os.path.join(user, "tryker_map.png"), "w") as f:
                f.write("ancienne carte")
            self.assertNotIn("tryker_map.png", moteur.retraits(self.paquet, tmp, ["cartes"]))
            with open(os.path.join(user, "elke_cartes_LICENSE.txt"), "w") as f:
                f.write("licence")
            for modules in (["cartes"], []):
                r = moteur.retraits(self.paquet, tmp, modules)
                self.assertIn("tryker_map.png", r)
                self.assertIsNone(r["tryker_map.png"])
            with open(os.path.join(user, "tryker_map.dds"), "w") as f:
                f.write("carte DDS")
            self.assertNotIn("tryker_map.dds", moteur.retraits(self.paquet, tmp, ["cartes"]))
            self.assertIn("tryker_map.dds", moteur.retraits(self.paquet, tmp, []))

    def test_modules_nouveaux_depuis_la_derniere_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = moteur.dossier_user(tmp)
            os.makedirs(user)
            # Sans fiche : rien n'est nouveau (premiere installation, tout coche)
            self.assertEqual(moteur.nouveaux(self.paquet, tmp), set())
            # Une fiche d'avant le code : tout module date est nouveau
            with open(os.path.join(user, moteur.FICHE), "w") as f:
                json.dump({"modules": ["environs"], "fenetres": [], "refonte": True}, f)
            self.assertIn("xpbar", moteur.nouveaux(self.paquet, tmp))
            # Installe depuis : plus rien de nouveau
            with open(os.path.join(user, moteur.FICHE), "w") as f:
                f.write(moteur.fiche(["environs"], [], True, 209912312359))
            self.assertEqual(moteur.nouveaux(self.paquet, tmp), set())

    def test_modules_mis_a_jour_depuis_la_derniere_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = moteur.dossier_user(tmp)
            os.makedirs(user)
            self.assertEqual(moteur.mis_a_jour(self.paquet, tmp), set())
            # Installe juste avant la mise a jour des 3 mods (27/10 17:49)
            with open(os.path.join(user, moteur.FICHE), "w") as f:
                f.write(moteur.fiche(["environs"], [], True, 202610271748))
            # 11/11 : barre et menu_lune (mods dans la barre d'objets) marques aussi
            # 27/11 : xpbar et mapview mis a jour (0.2.2, 0.3.0)
            self.assertEqual(moteur.mis_a_jour(self.paquet, tmp),
                             {"compass", "mappins", "beacon", "resists", "environs", "barre", "menu_lune",
                              "xpbar", "mapview"})
            # Une fiche plus ancienne : un module nouveau n'est pas aussi "màj"
            with open(os.path.join(user, moteur.FICHE), "w") as f:
                f.write(moteur.fiche(["environs"], [], True, 202610251000))
            self.assertNotIn("apartment", moteur.mis_a_jour(self.paquet, tmp))
            self.assertIn("apartment", moteur.nouveaux(self.paquet, tmp))
            # Installe depuis : plus rien
            with open(os.path.join(user, moteur.FICHE), "w") as f:
                f.write(moteur.fiche(["environs"], [], True, 209912312359))
            self.assertEqual(moteur.mis_a_jour(self.paquet, tmp), set())

    def test_artisanat_de_la_lune_remplace_craft(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = moteur.dossier_user(tmp)
            ancien = os.path.join(user, "mods", "craft")
            os.makedirs(ancien)
            os.makedirs(os.path.join(user, "mods", "sheetdb"))
            for n in ("craft_mod.lua", "craft.lua", "craft_data.lua", "craft_data_fr.lua"):
                with open(os.path.join(ancien, n), "w") as f:
                    f.write("-- " + n)
            open(os.path.join(user, "mods", "sheetdb", "sheetdb_mod.lua"), "w").close()
            # Les donnees du craft d'Atys Workshop sont reprises, sans rien telecharger
            fichiers = moteur.donnees_craft(tmp, self.paquet["dossier"])
            self.assertEqual(sorted(fichiers), ["mods/lune_craft/craft_data.lua", "mods/lune_craft/craft_data_fr.lua"])
            self.assertEqual(fichiers["mods/lune_craft/craft_data.lua"], b"-- craft_data.lua")
            # Et le craft d'origine est retire, coche ou non
            for modules in (["craft"], []):
                r = moteur.retraits(self.paquet, tmp, modules)
                self.assertIn("mods/craft/craft_mod.lua", r)
            # Deja la : rien a refaire
            os.makedirs(os.path.join(user, "mods", "lune_craft"))
            open(os.path.join(user, "mods", "lune_craft", "craft_data.lua"), "w").close()
            self.assertEqual(moteur.donnees_craft(tmp, self.paquet["dossier"]), {})
            self.assertIn("lune_craft", moteur.liste_modloader(user, ["lune_craft"]))

    def test_resists_clic_droit(self):
        lua = "x\n" + moteur.TETE_RESISTS + "\ny"
        r = moteur.resists_clic_droit({"mods/resists/resists.lua": lua.encode()})
        self.assertIn(moteur.CLIC_RESISTS.encode(), r["mods/resists/resists.lua"])
        self.assertEqual(moteur.resists_clic_droit({"mods/resists/resists.lua": b"autre"}), {})

    def test_aide_chat_cachee(self):
        # La saisie du chat de PadUI : l'aide des commandes en fond, cachee.
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        self.assertEqual(fichiers["interaction.xml"].count('id="ebh" active="false"'), 1)
        self.assertEqual(fichiers["interaction.xml"].count('id="ebh"'), 1)

    def test_barre_objets_glisser(self):
        # Barre d'objets rapide : les icones se rangent a la souris.
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        cases = re.findall(r'value="UI:TEMP:PADUI:ITEMS:\d+" dragable="(\w+)"', fichiers["interaction.xml"])
        self.assertTrue(cases)
        self.assertEqual(set(cases), {"true"})
        self.assertEqual(fichiers["padui_items.lua"].count("Q:barSlot(sourceId)"), 3)

    def test_ami_message_prive(self):
        # Message prive : Ajouter aux amis au clic droit sur l'en-tete.
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        xml = fichiers["interaction.xml"]
        self.assertEqual(xml.count("PadUIMP:menu('#id')"), 2)
        self.assertEqual(xml.count('id="padui_mp_menu"'), 1)
        self.assertIn("function PadUIMP:ami()", fichiers["padui_settings.lua"])
        # Invitation equipe : menu du message prive et menu d'un message du chat (23/11).
        self.assertEqual(xml.count('params="PadUIMP:inviter()"'), 1)
        self.assertEqual(xml.count('params="PadUIChatInviter()"'), 1)
        self.assertIn("function PadUIChatInviter()", fichiers["padui_settings.lua"])
        self.assertEqual(xml.count("on_open_params=\"if PadUIMP then PadUIMP:connu('#id') end\""), 1)
        # Plantage du 23/11 : jamais de parcours des enfants de ui:interface.
        self.assertNotIn("getGroup(", moteur.INVITER_LUA)

    def test_equipe_une_ligne(self):
        # Equipe compacte : jauges l'une sous l'autre, bouton message prive.
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        lua = fichiers["team_compact.lua"]
        if isinstance(lua, bytes):
            lua = lua.decode("utf-8")
        # Les marques des retouches (le cadre dore en reprend deux apres coup).
        for marque in ('id="tell_button"', "function T:tell(slot)", "T.barW=T.tellX-px(3)-px(8)",
                       "T.cellH,T.gap=px(200),px(39),px(2)", "local y=-cx(13+8*(",
                       "put(v,'tell_button','y',-(4+v.gripS+cx(2)))",
                       "hp_text=8, sap_text=8, sta_text=8", "put(v,'tell_button','active',not m.self)"):
            self.assertEqual(lua.count(marque), 1, marque)
        # La largeur de chaque carte (equipe_etirer) : dans T:geometry et dans T:render.
        self.assertEqual(lua.count("local width=v.barW"), 2)
        self.assertIn("runAH(nil,'enter_tell','player='..m.name)", lua)
        # Geometrie a l'echelle 100 : trois lignes de 8 px collees (y -13, -21, -29)
        # dans la carte de 39 ; le bouton MP sous la poignee (y -4 a -18) :
        # de y -20 a -32, centre sur sa colonne, apres la fin des jauges.
        grip_x = 200 - 14 - 4
        tell_x = grip_x + (14 - 16) // 2
        self.assertLessEqual(29 + 8, 39)
        self.assertLessEqual(4 + 14, 20)
        self.assertLessEqual(20 + 12, 39)
        self.assertLessEqual(tell_x + 16, 200)
        self.assertLessEqual(8 + (tell_x - 3 - 8), tell_x)
        self.assertNotIn("local right=T.cellW-T.tellX", lua)
        # Le chef en haut, puis l'ordre d'arrivee ; le tri 0 s'appelle Arrivee.
        for a, b in moteur.EQUIPE_ORDRE:
            self.assertEqual(lua.count(b), 1)
        # Nouvelle equipe en mode Libre : une colonne, le chef en haut ; la
        # fenetre d'equipe du jeu refermee quand elle s'ouvre d'elle-meme.
        for a, b in moteur.EQUIPE_COLONNE:
            self.assertEqual(lua.count(b), 1, a)
        self.assertNotIn("((v.slot-1)%3)*stepX", lua)
        reglages = fichiers["padui_settings.lua"]
        reglages = reglages.decode("utf-8") if isinstance(reglages, bytes) else reglages
        for libelle in ("sort_name='Arrivée'", "sort_name='Joined'", "sort_name='Beitritt'"):
            self.assertEqual(reglages.count(libelle), 1)
        # Le membre cible : cadre dore et fond dore. La geometrie du cadre est
        # reprise carte par carte par equipe_etirer (v.cellW, cx(...)).
        par_carte = (("T.tellW", "v.tellW"), ("T.cellW", "v.cellW"), ("T.cellH", "v.cellH"), ("px(", "cx("))
        for _a, b in moteur.EQUIPE_SELECTION:
            if lua.count(b) != 1:
                for x, y in par_carte:
                    b = b.replace(x, y)
            self.assertEqual(lua.count(b), 1, b[:60])

    def test_equipe_etirer(self):
        # Cartes d'equipe etirees par le bas (08/11) : la retouche passe apres
        # les trois autres, base seule et avec Environs, et une seconde passe
        # ne change rien (tout ou rien, ancres disparues).
        for modules in ([], ["environs"]):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom")
            lua = fichiers["team_compact.lua"]
            lua = lua.decode("utf-8") if isinstance(lua, bytes) else lua
            # equipe_opacite (13/11) passe apres et reprend deux de ces lignes
            # (declareSaved, liste des actions protegees) : on la defait ici,
            # apres equipe_opacite_menu qui reprend ses mots.
            for liste in (moteur.EQUIPE_OPACITE_MENU, moteur.EQUIPE_OPACITE):
                for a, b in reversed(liste):
                    lua = lua.replace(b, a)
            for _a, b in moteur.EQUIPE_ETIRER:
                self.assertEqual(lua.count(b), 1, b[:60])
            for marque in ('resizer="true" movable="true"', "function T:nativeResize(slot)",
                           "'retry','nativeResize'}) do", "local etire=(v.etirable and not locked)"):
                self.assertEqual(lua.count(marque), 1, marque)
            self.assertNotIn('resizer="false"', lua)
            encore = {"team_compact.lua": lua}
            moteur.equipe_etirer(encore)
            self.assertEqual(encore["team_compact.lua"], lua)
        # Bornes de la carte (200 x 39 a 100 %) : 75 % et 200 %, celles du XML.
        self.assertEqual((round(200 * 0.75), round(39 * 0.75)), (150, 29))
        self.assertEqual((200 * 2, 39 * 2), (400, 78))
        self.assertIn('pop_min_w="150" pop_min_h="29" pop_max_w="400" pop_max_h="78"', lua)

    def test_equipe_opacite(self):
        # Opacite commune des cartes d'equipe (13/11) : apres equipe_etirer,
        # base seule et avec Environs ; une seconde passe ne change rien.
        for modules in ([], ["environs"]):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom")
            lua = fichiers["team_compact.lua"]
            lua = lua.decode("utf-8") if isinstance(lua, bytes) else lua
            # equipe_opacite_menu passe apres et reprend ses mots : defaite ici.
            for a, b in reversed(moteur.EQUIPE_OPACITE_MENU):
                lua = lua.replace(b, a)
            for _a, b in moteur.EQUIPE_OPACITE:
                self.assertEqual(lua.count(b), 1, b[:60])
            for marque in ("function T:changeAlpha(delta)", "'nativeResize','changeAlpha'}) do",
                           "'ZOOM','ZOOM_BASE','ALPHA'}) do leaf", 'w="342" h="204"', "changed(page,'h',420)"):
                self.assertEqual(lua.count(marque), 1, marque)
            self.assertNotIn("button('lock',0,-143", lua)
            encore = {"team_compact.lua": lua}
            moteur.equipe_opacite(encore)
            self.assertEqual(encore["team_compact.lua"], lua)
        # Page Disposition : 32 px de plus, la vie basse (26 px) tient dans 420.
        self.assertLessEqual(356 + 32 + 26, 420)

    def test_equipe_opacite_menu(self):
        # Curseur Opacite au clic droit d'une carte (13/11) : la ligne en bas du
        # menu du membre, apres Quitter l'equipe, non selectionnable, son modele
        # et sa variable ; le menu ne se ferme plus a tout clic ; les textes
        # dans les trois langues ; une seconde passe ne change rien.
        for modules in ([], ["environs"]):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom")
            lua = fichiers["team_compact.lua"]
            lua = lua.decode("utf-8") if isinstance(lua, bytes) else lua
            xml = fichiers["interaction.xml"]
            for _a, b in moteur.EQUIPE_OPACITE_MENU:
                self.assertEqual(lua.count(b), 1, b[:60])
            for _a, b in moteur.EQUIPE_OPACITE_MENU_XML:
                self.assertEqual(xml.count(b), 1, b[:60])
            menu = xml[xml.index('<group type="menu" id="team_compact_menu"'):]
            self.assertIn('exit_click_b="false"', menu[:menu.index(">")])
            menu = menu[:menu.index("</group>")]
            ids = [l.split('id="')[1].split('"')[0] for l in menu.splitlines() if "<action " in l]
            self.assertEqual(ids[-2:], ["quit", "alpha"])
            self.assertIn('selectable="false" usergroup_r="padui_team_alpha"', menu)
            self.assertEqual(xml.count('<template name="padui_team_alpha"'), 1)
            self.assertEqual(xml.count('onscroll="lua" params="RyzomTeamUI:menuAlpha()"'), 1)
            self.assertIn("'changeAlpha','menuAlpha'}) do", lua)
            encore = {"team_compact.lua": lua, "interaction.xml": xml}
            moteur.equipe_opacite_menu(encore)
            self.assertEqual((encore["team_compact.lua"], encore["interaction.xml"]), (lua, xml))

    def test_environs_evenement(self):
        # Boss d'event (08/11) : avec Environs, les trois ajouts une fois chacun,
        # rien de retire (etat_installe cherche les lignes des blocs) ; une
        # seconde passe ne change rien.
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        lua = fichiers["padui_mobs.lua"]
        for a, b in moteur.ENVIRONS_EVENEMENT:
            self.assertEqual(lua.count(b), 1, b[:60])
            self.assertTrue(b.startswith(a) or b.endswith(a))
        self.assertIn("targetLevel>270 and call(isTargetPlayer)==false", lua)
        encore = {"padui_mobs.lua": lua}
        moteur.environs_evenement(encore)
        self.assertEqual(encore["padui_mobs.lua"], lua)

    def test_amont_auras_vie_basse(self):
        # PadUI-Public (06/11) : PadAuras allume/eteint et son bouton de barre
        # des taches ; l'alerte vie basse et sa rangee de reglages. Base seule
        # (case cochee par l'expression d'amont) et avec Environs (S:windowOn).
        for modules in ([], ["environs"]):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom")

            def texte(nom):
                v = fichiers[nom]
                return v.decode("utf-8", "surrogateescape") if isinstance(v, bytes) else v
            for _a, b in moteur.AURAS_AMONT:
                self.assertEqual(texte("padui_auras.lua").count(b), 1, modules)
            self.assertEqual(texte("taskbar.xml").count('params_l="PadUIAuras:menuToggle()"'), 1)
            self.assertNotIn('<instance template="win_button" id="padui_auras"', texte("taskbar.xml"))
            self.assertEqual(texte("interaction.xml").count("UI:SAVE:PADUI:AURAS:ENABLED"), 1)
            self.assertEqual(texte("taskbar.xml").count("UI:SAVE:PADUI:AURAS:ENABLED"), 2)
            self.assertEqual(texte("padui_settings.lua").count("PadUIAuras:toggleEnabled()"), 1)
            self.assertEqual(texte("padui_settings.lua").count("PadUIAuras:isEnabled()"), 1)
            self.assertEqual(texte("padui_settings.lua").count("function H:update(force)"), 1)
            self.assertEqual(texte("padui_settings.lua").count("function S:setLowHPThreshold(value)"), 1)
            self.assertIn('"Mobs","LowHealth"', texte("padui_core.lua"))
            ix = texte("interaction.xml")
            for ident in ("padui_low_hp_overlay", "lowhp_text", "lowhp_toggle", "lowhp_15", "lowhp_25", "lowhp_35"):
                self.assertEqual(ix.count(f'id="{ident}"'), 1, ident)
            self.assertEqual(ix.count('params="PadUILowHealth:update()"'), 1)

    def test_joueur_jauges_lignes(self):
        # Fenetre Joueur : seve et endurance sur une ligne chacune, avec et
        # sans le zoom Personnage.
        for modules, paires in ((["environs"], moteur.JOUEUR_SIMPLE),
                                (["environs", "personnage"], moteur.JOUEUR_ZOOM)):
            fichiers = moteur.fabriquer(self.paquet, modules, None, PROFIL, "xiom")
            for nom, _a, b in paires:
                texte = fichiers[nom]
                if isinstance(texte, bytes):
                    texte = texte.decode("utf-8")
                self.assertEqual(texte.count(b), 1, nom)

    def test_reglages_rien_hors_des_pages(self):
        # Reglages PadUI : un groupe decoupe ses enfants (makeNewClip). Dans
        # chaque page (jamais redimensionnee par le Lua), tout element place
        # en haut a gauche doit tenir dans la hauteur de la page. Toutes les
        # fenetres, tous les modules : la page la plus chargee.
        ids = [m["id"] for m in self.paquet["modules"]
               if not m.get("telecharger") and m["id"] not in ("textures", "carte")]
        fichiers = moteur.fabriquer(self.paquet, ids, None, PROFIL, "xiom")
        racine = ET.fromstring(fichiers["interaction.xml"])
        reglages = next(g for g in racine.iter("group") if g.get("id") == "padui_settings")
        pages = [g for g in reglages.iter("group") if (g.get("id") or "").startswith("page")]
        self.assertTrue(pages)
        for page in pages:
            hauteur = int(page.get("h"))
            for e in page:
                if e.get("posparent") or e.get("sizeref") or e.get("posref", "TL TL") != "TL TL":
                    continue
                try:
                    bas = -int(e.get("y", "0")) + int(e.get("h", "0"))
                except ValueError:
                    continue
                self.assertLessEqual(bas, hauteur, f"{page.get('id')} : {e.get('id')}")

    def test_quitter_equipe(self):
        # Clic droit d'une carte d'equipe : Quitter l'equipe (quit_team du jeu).
        fichiers = moteur.fabriquer(self.paquet, ["environs"], None, PROFIL, "xiom")
        menu = fichiers["interaction.xml"]
        self.assertEqual(menu.count(moteur.QUITTER_EQUIPE[1]), 1)

    def test_marche_filtres(self):
        # Le Marche de xiom.be : ses filtres tiennent dans leur colonne en francais.
        archive = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/mods-atys/"
                                     + moteur.MODS_ATYS["market"][1])
        with zipfile.ZipFile(archive) as z:
            fichiers = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        retouches = moteur.marche_filtres(fichiers)
        for nom, paires in moteur.FILTRES_MARCHE.items():
            texte = retouches[nom].decode("utf-8")
            for ancien, nouveau in paires:
                self.assertEqual(texte.count(nouveau), 1, nouveau)
                self.assertNotIn(ancien, texte)

    def test_compass_menu_propre(self):
        lua = "x\n" + moteur.MENU_COMPASS[0] + "\nmod:addUI('" + moteur.MENU_COMPASS[1] + "/>')\ny"
        r = moteur.compass_menu_propre({"mods/compass/compass_strip.lua": lua.encode()})
        texte = r["mods/compass/compass_strip.lua"].decode()
        self.assertNotIn('"compass_menu"', texte)
        self.assertEqual(texte.count("compass_strip_menu"), 2)
        self.assertEqual(moteur.compass_menu_propre({"mods/compass/compass_strip.lua": b"autre"}), {})

    def test_infobulles_padui_accentuees(self):
        # Chaque infobulle posee en Lua passe par PadUIuc, definie dans padui_core.lua.
        f = {"padui_core.lua": "P = {}\n"}
        for nom, ancien, _ in moteur.BULLES_PADUI:
            f[nom] = f.get(nom, "x\n") + ancien + "\n"
        moteur.infobulles_accents(f)
        self.assertIn("function PadUIuc(text)", f["padui_core.lua"])
        for nom, ancien, neuf in moteur.BULLES_PADUI:
            self.assertIn(neuf, f[nom])

    def test_barre_rapide_verrou_et_place(self):
        # 28/10 (Yzatis) : verrouillee, la barre ne se deverrouillait plus et
        # changeait de place a la connexion. Toutes les lignes de VERROU_BARRE
        # doivent etre posees.
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        fichiers = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom",
                                    fenetres=[c["id"] for c in composants.COMPOSANTS])
        for nom, _, neuf in moteur.VERROU_BARRE:
            self.assertIn(neuf, fichiers[nom], nom)
        self.assertEqual(fichiers["padui_items.lua"].count("function Q:update()"), 1)

    def test_environs_patrouille(self):
        # 29/10 : une ligne PATROUILLE (rouge) quand les 4 Kirostas sont ensemble.
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        fichiers = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom",
                                    fenetres=[c["id"] for c in composants.COMPOSANTS])
        lua = fichiers["padui_mobs.lua"]
        # 18/11 : tels que les laisse ensuite l'allegement (derniere retouche).
        allege = lambda s: moteur.allegement_texte("padui_mobs.lua", s)
        self.assertIn(allege(moteur.GROUPEE_NEUVE), lua)
        self.assertNotIn("PATROUILLE —", lua)
        self.assertNotIn("dmax-dmin<=20", lua)
        for _a, neuf, _n in moteur.PATROUILLE_ENVIRONS:
            self.assertIn(allege(neuf), lua)
        # 12/11 : un groupe jamais vu au complet (meute ordinaire) n'est ni
        # affiche ni cible ; plus de retour de rows tels quels sans patrouille.
        self.assertNotIn("if #lignes==0 then return rows end", lua)
        self.assertEqual(lua.count("function M:listeCiblable()"), 1)
        self.assertIn(" local liste=M:listeCiblable()\n for _,entry in ipairs(liste) do\n", lua)
        self.assertIn("  new=liste[1]\n", lua)
        self.assertNotIn("new=M.rows and M.rows[1]", lua)

    def test_equipe_exclure(self):
        # 28/10 (Nizyros) : la fenetre d'equipe n'avait pas Exclure.
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        fichiers = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom",
                                    fenetres=[c["id"] for c in composants.COMPOSANTS])
        for nom, _, neuf in moteur.EXCLURE_EQUIPE:
            texte = fichiers[nom]
            if isinstance(texte, bytes):
                texte = texte.decode("utf-8", "surrogateescape")
            self.assertIn(neuf, texte, nom)

    def test_infobulles_padui_sans_concatenation_de_ucstring(self):
        # PadUIuc rend un ucstring, que Lua ne sait pas concatener ("no __concat
        # operator defined", 28/10 : la jauge de competence plantait a chaque
        # image). Rien ne doit suivre la parenthese fermante par "..".
        ids = [i for i in self.ids if i not in ("cartes", "craft") and i not in moteur.MODS_ATYS]
        fichiers = moteur.fabriquer(self.paquet, ids, ["rouge", "moyen"], PROFIL, "xiom",
                                    fenetres=[c["id"] for c in composants.COMPOSANTS])
        vus = 0
        for nom, texte in fichiers.items():
            if not isinstance(texte, str) or not nom.endswith(".lua"):
                continue
            for debut in [m.end() for m in re.finditer(r"PadUIuc\(", texte)]:
                i, prof, quote = debut, 1, None
                while prof:
                    c = texte[i]
                    if quote:
                        if c == "\\":
                            i += 1
                        elif c == quote:
                            quote = None
                    elif c in "\"'":
                        quote = c
                    elif c == "(":
                        prof += 1
                    elif c == ")":
                        prof -= 1
                    i += 1
                vus += 1
                self.assertFalse(texte[i:].lstrip().startswith(".."), f"{nom} : {texte[debut - 8:i + 40]!r}")
        self.assertGreater(vus, 10)

    def test_balises_hauteur(self):
        # Sur la vraie archive de Balises (MODS_ATYS) : les trois retouches
        # s'enchainent, et la hauteur remplace Empilage et Ecart.
        archive = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/mods-atys/" + moteur.MODS_ATYS["beacon"][1])
        if not os.path.isfile(archive):
            self.skipTest("archive de Balises absente")
        with zipfile.ZipFile(archive) as z:
            f = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        f.update(moteur.balises_maintien(f))
        f.update(moteur.balises_simples(f))
        h = moteur.balises_hauteur(f)
        self.assertEqual(sorted(h), ["mods/beacon/beacon.lua", "mods/beacon/beacon_strings.lua"])
        lua = h["mods/beacon/beacon.lua"].decode("utf-8")
        self.assertIn('local SIZE_ROWS = { "shape", "texture", "scale", "hauteur" }', lua)
        self.assertIn("local MAX = 200 ", lua)
        # 28/10 : fleches et saisie a la place de la glissiere (trop rapide).
        self.assertIn('id="saisie_hauteur"', lua)
        self.assertIn("function B:luneSaisie()", lua)
        self.assertIn("if row == \"hauteur\" then step = self:lunePas(by) end", lua)
        self.assertNotIn("glisse", lua)
        self.assertIn('["row.hauteur"] = "Hauteur"', h["mods/beacon/beacon_strings.lua"].decode("utf-8"))
        # Sans les styles d'abord : rien n'est pose.
        with zipfile.ZipFile(archive) as z:
            brut = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        self.assertEqual(moteur.balises_hauteur(brut), {})

    def test_bulles_atys(self):
        # Tracker et Map Pins : chaque infobulle passe par LuneBulle ; une autre
        # version (ligne absente) reste telle quelle.
        f = {nom: "\n".join(a for a, _n in lignes).encode() for nom, lignes in moteur.BULLES_ATYS.items()}
        r = moteur.bulles_atys(f)
        for nom, lignes in moteur.BULLES_ATYS.items():
            texte = r[nom].decode()
            self.assertTrue(texte.startswith(moteur.LUNE_BULLE))
            for _a, n in lignes:
                self.assertIn(n, texte)
        self.assertEqual(moteur.bulles_atys({"mods/tracker/tracker.lua": b"autre"}), {})

    def test_fenetres_etirables(self):
        # Largeur et hauteur chiffrees : resizer, bornes ouvertes ; sans
        # hauteur chiffree (taille du contenu) : rien ne change.
        t = ('<group type="container" id="a" w="200" h="60" resizer="false" min_w="200" max_w="200">'
             '<group id="content" w="198" h="54"></group></group><tree node="a" />'
             '<group type="container" id="b" w="10">'
             # Les poches : le jeu prend la hauteur du contenu (child_resize_h) ; intactes.
             '<group type="container" id="c" w="246" h="150" resizer="false">'
             '<group id="content" child_resize_h="true"></group></group><tree node="c" />')
        r = moteur.etirables(t)
        self.assertIn('id="a" w="200" h="60" resizer="true" min_w="200" max_w="2000" pop_min_w="32" '
                      'pop_max_w="2000" pop_min_h="16" pop_max_h="1600">', r)
        self.assertIn('<group type="container" id="b" w="10">', r)
        self.assertIn('<group type="container" id="c" w="246" h="150" resizer="false">', r)

    def test_resists_infobulles_accentuees(self):
        # Les infobulles passent par R.uc (ucstring rempli depuis l'UTF-8).
        lua = (moteur.TETE_RESISTS + "\n" + moteur.DEBUT_TOOLTIP_RESISTS + "end\n"
               + "\n".join(moteur.BULLES_RESISTS) + "\n")
        r = moteur.resists_clic_droit({"mods/resists/resists.lua": lua.encode()})["mods/resists/resists.lua"].decode()
        self.assertIn(moteur.UC_RESISTS + moteur.DEBUT_TOOLTIP_RESISTS, r)
        for neuf in moteur.BULLES_RESISTS.values():
            self.assertIn(neuf, r)

    def test_resists_boss(self):
        # Le Gardien d'Aen (fiche de boss) prend les resistances des Varinx ;
        # la table passe avant la fonction, la recherche avant le prefixe.
        lua = (moteur.TETE_RESISTS + "\n" + moteur.DEBUT_PREFIXE_RESISTS + "\tlocal stem = 'x'\n"
               + moteur.FIN_PREFIXE_RESISTS)
        r = moteur.resists_clic_droit({"mods/resists/resists.lua": lua.encode()})["mods/resists/resists.lua"].decode()
        self.assertIn(moteur.TABLE_BOSS_RESISTS + moteur.DEBUT_PREFIXE_RESISTS, r)
        self.assertIn('boss_mainland_fyros_varinx = "cch",', r)
        self.assertEqual(r.count(moteur.FIN_PREFIXE_RESISTS_NEUF), 1)
        # sans la fonction (autre version du mod) : rien de pose
        r = moteur.resists_clic_droit({"mods/resists/resists.lua": (moteur.TETE_RESISTS + "\n").encode()})
        self.assertNotIn("R.BOSS", r["mods/resists/resists.lua"].decode())

    def test_epingles_reduites_de_map_pins(self):
        # La ligne qui dessine les epingles prend les copies en 24 x 24 ; une
        # autre version de Map Pins reste telle quelle.
        ligne = moteur.TRACE_EPINGLE
        lua = "local RIGHT_CLICK = ''\nfunction MapPins:draw()\n\t" + ligne + "\nend\n"
        r = moteur.epingles_reduites(self.paquet["dossier"], {"mods/mappins/mappins.lua": lua.encode()})
        texte = r.pop("mods/mappins/mappins.lua").decode()
        self.assertIn("LUNE_PIN[p[4]] or p[4]", texte)
        self.assertIn('["mp_amber.tga"] = "lune_pin_mp_amber.tga"', texte)
        self.assertEqual(len(r), 20)
        for nom, image in r.items():
            self.assertTrue(nom.startswith("mods/mappins/lune_pin_"), nom)
            self.assertEqual(image[2], 2)  # TGA non compresse, comme les autres images des mods
        self.assertEqual(moteur.epingles_reduites(self.paquet["dossier"], {"mods/mappins/mappins.lua": b"autre"}), {})

    def test_map_pins_sans_les_mobs_au_butin_choix(self):
        # Les reperes des rois et nommes au butin Choix (destructeurs, demolisseurs,
        # ravageurs, egorgeurs) sont sautes : la ligne posee suit celle de la
        # categorie. Map Pins 0.15.0 reduit lui-meme ses epingles (pinTexture).
        lua = ("local function pinTexture(t) return t end\n"
               "function MapPins:rebuildPlaces()\n"
               "\tfor _, p in ipairs(data.places) do\n"
               + moteur.LIGNE_CATEGORY +
               "\t\tif category ~= nil and on[category] then end\n"
               "\tend\nend\n")
        r = moteur.epingles_reduites(self.paquet["dossier"], {"mods/mappins/mappins.lua": lua.encode()})
        texte = r["mods/mappins/mappins.lua"].decode()
        self.assertIn(moteur.LIGNE_CATEGORY + moteur.FILTRE_MOBS_CHOIX, texte)
        self.assertEqual(texte.count(moteur.FILTRE_MOBS_CHOIX), 1)
        # Une autre version, sans cette ligne : rien de pose.
        autre = lua.replace(moteur.LIGNE_CATEGORY, "\t\tlocal kind = p[3]\n")
        r = moteur.epingles_reduites(self.paquet["dossier"], {"mods/mappins/mappins.lua": autre.encode()})
        self.assertNotIn("p[7] == 3", r["mods/mappins/mappins.lua"].decode())

    def test_pas_de_telechargement_pour_ce_qui_est_deja_la(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = moteur.dossier_user(tmp)
            os.makedirs(os.path.join(user, "mods", "mapview"))
            contenu = b"carte"
            with open(os.path.join(user, "a_map.png"), "wb") as f:
                f.write(contenu)
            empreinte = hashlib.sha256(contenu).hexdigest()
            self.assertTrue(moteur.deja_la(tmp, "a_map.png", len(contenu), empreinte))
            self.assertFalse(moteur.deja_la(tmp, "a_map.png", len(contenu), "0" * 64))
            self.assertFalse(moteur.deja_la(tmp, "b_map.png", len(contenu), empreinte))
            # Tout est la : aucun telechargement, aucune adresse appelee.
            module = {"telecharger": {"adresse": "http://adresse.invalide/",
                                      "fichiers": [{"nom": "a_map.png", "taille": len(contenu), "sha256": empreinte}]}}
            self.assertEqual(moteur.telecharger(module, None, tmp), {})
            # Un mod d'Atys : a jour seulement dans la version de son archive.
            ident, archive = moteur.MODS_ATYS["mapview"]
            version = archive[len(ident) + 1:-len(".zip")]
            manifeste = os.path.join(user, "mods", "mapview", "mapview_mod.lua")
            self.assertFalse(moteur.mod_atys_a_jour(tmp, "mapview"))
            with open(manifeste, "w") as f:
                f.write('version = "%s"' % version)
            self.assertTrue(moteur.mod_atys_a_jour(tmp, "mapview"))
            with open(manifeste, "w") as f:
                f.write('version = "0.0.1"')
            self.assertFalse(moteur.mod_atys_a_jour(tmp, "mapview"))

    def test_map_pins_deja_la_sans_le_filtre_est_repose(self):
        # Un Map Pins pose avant le 14/11 n'a pas la ligne des mobs au butin
        # Choix : il n'est pas a jour, l'installateur le repose.
        with tempfile.TemporaryDirectory() as tmp:
            dossier = os.path.join(moteur.dossier_user(tmp), "mods", "mappins")
            os.makedirs(dossier)
            ident, archive = moteur.MODS_ATYS["mappins"]
            version = archive[len(ident) + 1:-len(".zip")]
            with open(os.path.join(dossier, "mappins_mod.lua"), "w") as f:
                f.write('version = "%s"\nicon = "lune_punaise.tga"\n' % version)
            avant = ("pinTexture(x)\nlocal lunePins = getUI(\"lune_pins\")\n"
                     + moteur.LIGNE_CATEGORY)
            with open(os.path.join(dossier, "mappins.lua"), "w") as f:
                f.write(avant)
            self.assertFalse(moteur.mod_atys_a_jour(tmp, "mappins"))
            with open(os.path.join(dossier, "mappins.lua"), "w") as f:
                f.write(avant + moteur.FILTRE_MOBS_CHOIX)
            # 18/11 : et le MapHook qui ne redessine pas une carte fermee.
            maphook = os.path.join(moteur.dossier_user(tmp), moteur.MAPHOOK_FICHIERS["mappins"])
            with open(maphook, "w") as f:
                f.write(moteur.MAPHOOK_REDRAW)
            self.assertFalse(moteur.mod_atys_a_jour(tmp, "mappins"))
            with open(maphook, "w") as f:
                f.write(moteur.MAPHOOK_REDRAW_NEUF)
            self.assertTrue(moteur.mod_atys_a_jour(tmp, "mappins"))


class TestProfils(unittest.TestCase):
    """Les dossiers de jeu proposes sous Windows (cas de Naoloute, 13/11) :
    un profil AppData (Ryztart) ne doit pas cacher l'installation Steam."""

    def _windows(self, tmp):
        from unittest import mock
        env = {"APPDATA": os.path.join(tmp, "Roaming"), "LOCALAPPDATA": os.path.join(tmp, "Local"),
               "ProgramFiles(x86)": os.path.join(tmp, "PF86"), "ProgramFiles": os.path.join(tmp, "PF")}
        return mock.patch.object(moteur.sys, "platform", "win32"), mock.patch.dict(os.environ, env)

    def _profil_appdata(self, tmp):
        profil = os.path.join(tmp, "Roaming", "Ryzom", "0")
        os.makedirs(os.path.join(profil, "save"))
        open(os.path.join(profil, "client.cfg"), "w").close()
        return profil

    def _steam(self, tmp):
        steam = os.path.join(tmp, "PF86", "Steam", "steamapps", "common", "Ryzom")
        os.makedirs(os.path.join(steam, "user"))
        open(os.path.join(steam, "client_default.cfg"), "w").close()
        return steam

    def test_appdata_et_steam(self):
        with tempfile.TemporaryDirectory() as tmp:
            profil, steam = self._profil_appdata(tmp), self._steam(tmp)
            plateforme, env = self._windows(tmp)
            with plateforme, env:
                dossiers = [d for _l, d in moteur.profils()]
                libelles = [l for l, _d in moteur.profils()]
            self.assertEqual(dossiers, [profil, steam])
            self.assertTrue(libelles[1].startswith("Ryzom (Steam) — "))

    def test_steam_seul(self):
        with tempfile.TemporaryDirectory() as tmp:
            steam = self._steam(tmp)
            plateforme, env = self._windows(tmp)
            with plateforme, env:
                self.assertEqual([d for _l, d in moteur.profils()], [steam])

    def test_appdata_seul(self):
        with tempfile.TemporaryDirectory() as tmp:
            profil = self._profil_appdata(tmp)
            plateforme, env = self._windows(tmp)
            with plateforme, env:
                self.assertEqual([d for _l, d in moteur.profils()], [profil])

    def test_racine_appdata_avec_user_ignoree(self):
        # Un dossier user a la racine AppData\Ryzom, a cote des profils, n'est
        # pas une installation Steam : seul le profil est propose.
        with tempfile.TemporaryDirectory() as tmp:
            profil = self._profil_appdata(tmp)
            os.makedirs(os.path.join(tmp, "Roaming", "Ryzom", "user"))
            plateforme, env = self._windows(tmp)
            with plateforme, env:
                self.assertEqual([d for _l, d in moteur.profils()], [profil])

    @staticmethod
    def _bibliotheque(tmp, *chemins):
        """Un Steam dans tmp/PF86/Steam dont libraryfolders.vdf liste chemins."""
        steam = os.path.join(tmp, "PF86", "Steam")
        os.makedirs(os.path.join(steam, "steamapps"))
        lignes = "".join(f'\t"{i + 1}"\n\t{{\n\t\t"path"\t\t"{c}"\n\t\t"label"\t\t""\n\t}}\n'
                         for i, c in enumerate(chemins))
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
            f.write(f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{steam}"\n\t}}\n{lignes}}}\n')
        return steam

    @staticmethod
    def _ryzom_dans(biblio):
        ryzom = os.path.join(biblio, "steamapps", "common", "Ryzom")
        os.makedirs(os.path.join(ryzom, "user"))
        return ryzom

    def test_bibliotheque_sur_un_autre_disque(self):
        # Steam dans Program Files, Ryzom dans une autre bibliotheque (D:\SteamLibrary).
        with tempfile.TemporaryDirectory() as tmp:
            autre = os.path.join(tmp, "D", "SteamLibrary")
            self._bibliotheque(tmp, autre)
            ryzom = self._ryzom_dans(autre)
            profil = self._profil_appdata(tmp)
            plateforme, env = self._windows(tmp)
            with plateforme, env:
                self.assertEqual([d for _l, d in moteur.profils()], [profil, ryzom])

    def test_chemins_windows_du_vdf(self):
        # Les \ sont doubles dans le fichier de Steam.
        with tempfile.TemporaryDirectory() as tmp:
            steam = self._bibliotheque(tmp, "D:\\\\SteamLibrary", "E:\\\\Jeux\\\\Steam")
            self.assertEqual(moteur.bibliotheques_steam(steam)[2:],
                             [os.path.normpath("D:\\SteamLibrary"), os.path.normpath("E:\\Jeux\\Steam")])

    def test_steam_du_registre(self):
        # Steam installe ailleurs que dans Program Files, retrouve par le registre.
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            steam = os.path.join(tmp, "G", "Steam")
            ryzom = self._ryzom_dans(steam)
            plateforme, env = self._windows(tmp)
            with plateforme, env, mock.patch.object(moteur, "_steam_registre", return_value=[steam]):
                self.assertEqual([d for _l, d in moteur.profils()], [ryzom])

    def test_steam_linux_sans_doublon(self):
        # ~/.steam/root est un lien vers debian-installation : un seul Ryzom ;
        # celui du Steam en Flatpak est trouve aussi.
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            debian = os.path.join(tmp, "debian-installation")
            flatpak = os.path.join(tmp, "flatpak", "Steam")
            ryzom = self._ryzom_dans(debian)
            ryzom_flatpak = self._ryzom_dans(flatpak)
            racine = os.path.join(tmp, "root")
            os.symlink(debian, racine)
            steams = (os.path.join(tmp, "absent"), racine, debian, flatpak)
            with mock.patch.object(moteur.sys, "platform", "linux"), \
                    mock.patch.object(moteur, "STEAM_LINUX", steams):
                trouves = moteur.ryzom_steam()
            self.assertEqual(len(trouves), 2)
            self.assertTrue(os.path.samefile(trouves[0], ryzom))
            self.assertEqual(trouves[1], ryzom_flatpak)


if __name__ == "__main__":
    unittest.main()
