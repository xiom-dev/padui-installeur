"""Tests de la mise à jour de l'installateur : un faux maj.php local, une
fausse installation empaquetée dans un dossier jetable."""

import hashlib
import http.server
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from padui_installeur import miseajour  # noqa: E402


def archive_tar(contenu_exe):
    """Une archive tar.xz comme celles de packaging : PadUI-Installateur/..."""
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w:xz") as t:
        for nom, donnees, mode in (("PadUI-Installateur/PadUI-Installateur", contenu_exe, 0o755),
                                   ("PadUI-Installateur/_internal/nouveau.txt", b"neuf", 0o644)):
            info = tarfile.TarInfo(nom)
            info.size, info.mode = len(donnees), mode
            t.addfile(info, io.BytesIO(donnees))
    return tampon.getvalue()


class TestMiseAJour(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.archive = archive_tar(b"#!/bin/sh\necho neuf\n")
        self.manifeste = {"versionCode": 202610220000, "versionName": "neuve",
                          "archives": {"linux": {"nom": "a.tar.xz", "taille": len(self.archive),
                                                 "sha256": hashlib.sha256(self.archive).hexdigest()},
                                       "windows": {"nom": "a.zip", "taille": 1, "sha256": "0"}}}
        test = self

        class Maj(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._envoyer(200, json.dumps(test.manifeste).encode())

            def do_POST(self):
                demande = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if demande.get("mdp") != "secret":
                    return self._envoyer(403, b"{}")
                self._envoyer(200, test.archive)

            def _envoyer(self, code, corps):
                self.send_response(code)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass
        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Maj)
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.serveur.server_port}/maj.php"
        # Une installation empaquetee : .../PadUI-Installateur/PadUI-Installateur
        self.installe = os.path.join(self.tmp.name, "PadUI-Installateur")
        os.makedirs(os.path.join(self.installe, "_internal", "paquet"))
        with open(os.path.join(self.installe, "PadUI-Installateur"), "w") as f:
            f.write("ancien")
        self.paquet = {"dossier": os.path.join(self.installe, "_internal", "paquet")}
        with open(os.path.join(self.paquet["dossier"], "construction.json"), "w") as f:
            json.dump({"versionCode": 202610210000}, f)
        self.gel = mock.patch.multiple(sys, frozen=True, create=True,
                                       executable=os.path.join(self.installe, "PadUI-Installateur"))
        self.gel.start()

    def tearDown(self):
        self.gel.stop()
        self.serveur.shutdown()
        self.serveur.server_close()
        self.tmp.cleanup()

    @unittest.skipIf(os.name == "nt", "le chemin Linux")
    def test_verifier_telecharger_installer(self):
        self.assertEqual(miseajour.verifier(self.paquet, adresse=self.adresse)["versionName"], "neuve")
        # Pas plus recent : rien.
        self.manifeste["versionCode"] = 202610210000
        self.assertIsNone(miseajour.verifier(self.paquet, adresse=self.adresse))
        self.manifeste["versionCode"] = 202610220000
        # Mauvais mot de passe.
        with self.assertRaises(miseajour.MotDePasseRefuse):
            miseajour.telecharger(self.manifeste, "faux", adresse=self.adresse)
        # Archive abimee : refusee.
        abime = json.loads(json.dumps(self.manifeste))
        abime["archives"]["linux"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(miseajour.ErreurMaj, "abîmée"):
            miseajour.telecharger(abime, "secret", adresse=self.adresse)
        vus = []
        archive = miseajour.telecharger(self.manifeste, "secret", adresse=self.adresse,
                                        avancement=lambda r, t: vus.append(r))
        self.assertEqual(vus[-1], len(self.archive))
        self.assertEqual(miseajour.installer(archive), "Mise à jour installée.")
        exe = os.path.join(self.installe, "PadUI-Installateur")
        with open(exe) as f:
            self.assertIn("neuf", f.read())
        self.assertTrue(os.access(exe, os.X_OK))
        self.assertTrue(os.path.isfile(os.path.join(self.installe, "_internal", "nouveau.txt")))
        # L'ancienne est mise de cote, puis effacee au lancement suivant.
        self.assertTrue(os.path.isdir(self.installe + ".ancien"))
        miseajour.nettoyer_ancienne()
        self.assertFalse(os.path.isdir(self.installe + ".ancien"))

    def _copie(self, suffixe, code):
        """Une copie de l'installation a cote d'elle, avec son numero de version."""
        dossier = os.path.join(self.installe + suffixe, "_internal", "paquet")
        os.makedirs(dossier)
        with open(os.path.join(dossier, "construction.json"), "w") as f:
            json.dump({"versionCode": code}, f)
        return self.installe + suffixe

    def test_doublons_effaces_au_lancement(self):
        ancien = self._copie(".ancien", 202610200000)
        rate = self._copie(".nouveau", 202610200000)
        empile = self._copie(".nouveau.nouveau", 202610200000)
        autre = os.path.join(self.tmp.name, "PadUI-Installateur-perso")
        os.makedirs(autre)
        effaces = miseajour.nettoyer_doublons(self.paquet)
        self.assertEqual(sorted(effaces), ["PadUI-Installateur.ancien", "PadUI-Installateur.nouveau",
                                           "PadUI-Installateur.nouveau.nouveau"])
        for d in (ancien, rate, empile):
            self.assertFalse(os.path.isdir(d))
        # Rien d'autre n'est touche, ni l'installation elle-meme.
        self.assertTrue(os.path.isdir(autre))
        self.assertTrue(os.path.isdir(self.installe))

    def test_mise_a_jour_en_attente_gardee(self):
        attente = self._copie(".nouveau", 202610300000)
        self.assertEqual(miseajour.nettoyer_doublons(self.paquet), [])
        self.assertTrue(os.path.isdir(attente))

    def test_hors_paquet_rien(self):
        with mock.patch.object(sys, "frozen", False):
            self.assertIsNone(miseajour.verifier(self.paquet))
            self.assertEqual(miseajour.dossier_installe(), "")


if __name__ == "__main__":
    unittest.main()
