"""Le niveau de la region sur les pactes de teleportation (packaging/
niveaux_pactes.py, bloc PadUITpNiveaux de construire.py)."""
import json
import os
import sys
import unittest

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(ICI, "packaging"))
import construire  # noqa: E402
import injecter  # noqa: E402
import niveaux_pactes as N  # noqa: E402

try:
    from lupa import luajit21 as lua
except ImportError:
    lua = None


class TestNiveauxPactes(unittest.TestCase):
    def test_niveaux_des_villes(self):
        # D'apres les contours du jeu (lmconts.packed), pas d'apres le nom
        self.assertEqual(N.NIVEAUX["Dyron"], 200)
        self.assertEqual(N.NIVEAUX["Thesos"], 200)
        self.assertEqual({N.NIVEAUX[v] for v in ("Pyr", "Fairhaven", "Yrkanis", "Zora", "HoiCho")}, {50})

    def test_zones_des_pactes(self):
        script = ("fyros = {\n tp_f_pyr = 1000,\n tp_f_thescorchedcorridor = 6000\n},\n"
                  "zorai = {\n tp_kami_hoi_cho = 1000,\n},\n matis = { tp_karavan_avalae = 1000 }")
        self.assertEqual(N.zones_des_pactes(script),
                         [("kami", "pyr"), ("karavan", "pyr"), ("kami", "thescorchedcorridor"),
                          ("karavan", "thescorchedcorridor"), ("kami", "hoi_cho"), ("karavan", "avalae")])

    @unittest.skipUnless(os.path.isfile(os.path.join(N.DATA, "gamedev.bnp")), "jeu absent")
    def test_table_suit_le_jeu(self):
        # Une mise a jour du jeu qui change les pactes : relancer
        # packaging/niveaux_pactes.py et recopier sa table dans construire.py
        self.assertEqual(N.niveaux_pactes(), construire.NIVEAUX_PACTES)

    def test_dans_le_paquet(self):
        with open(os.path.join(ICI, "paquet", "modules.json"), encoding="utf-8") as f:
            d = json.load(f)
        texte = injecter.appliquer(d)["padui_items.lua"]
        self.assertIn("function Q:start()\n pcall(PadUITpNiveauxBrancher)\n local window=getUI(ROOT)\n", texte)
        self.assertEqual(texte.count("function PadUITpNiveauxBrancher()"), 1)
        # Module base: everyone gets it
        base = next(m for m in d["modules"] if m["id"] == "base")
        self.assertTrue(any("PadUITpNiveaux" in b["nouveau"] for b in base["blocs"]["padui_items.lua"]))

    @unittest.skipIf(lua is None, "lupa absent")
    def test_lua(self):
        L = lua.LuaRuntime()
        # What tp_interface.lua does with web_item (artefact:webInv, shortened)
        L.execute("""artefact = {web_item = "quantity:q0;#Q;#O;img1:tp_#I.tga"}
            function artefact:webInv(item, eco, quantity, id)
              return string.gsub(self.web_item, "#Q", "q0:x;q1:1;o0:p;")
            end""")
        L.execute(construire.tp_niveaux_lua())
        L.execute("PadUITpNiveauxBrancher(); PadUITpNiveauxBrancher()")
        rendu = L.eval("function(nom) return (artefact:webInv({name = nom}, 'fyros', 1, 7)) end")
        self.assertEqual(rendu("tp_kami_pyr"), "quantity:q0;q0:x;q1:1;o0:p;ql0:5;ql1:0;;#O;img1:tp_#I.tga")
        self.assertIn("ql0:2;ql1:5;ql2:0;", rendu("tp_karavan_thescorchedcorridor"))
        self.assertEqual(rendu("tp_kami_almati"), "quantity:q0;q0:x;q1:1;o0:p;;#O;img1:tp_#I.tga")
        # The model is left as it was
        self.assertEqual(L.eval("artefact.web_item"), "quantity:q0;#Q;#O;img1:tp_#I.tga")


if __name__ == "__main__":
    unittest.main()
