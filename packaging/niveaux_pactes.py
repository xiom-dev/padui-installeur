"""Le niveau de la region de chaque pacte de teleportation (11/11/2026,
demande de Ludo, d'apres la carte des niveaux de jorgensen).

    python3 packaging/niveaux_pactes.py [dossier data du jeu]

Ecrit la table NIVEAUX_PACTES a recopier dans construire.py, qui en fait le
bloc PadUITpNiveaux de padui_items.lua (module base, pour tous).

Ou s'affichent les teleporteurs : pas dans des cases d'objets, mais dans la
fenetre des pactes de l'artefact kami / karavan, que le script du jeu
tp_interface.lua (gamedev.bnp) ecrit en HTML : une case par pacte, modele
webig_inv_item_artefact (tp_interface.xml). Ce modele a trois chiffres de
qualite en bas a droite (ql0..ql2) que le script laisse vides : PadUI y met le
niveau. Le script nomme un pacte d'apres sa fiche, tp_<camp>_<zone> ; la table
est rangee par zone (kami et karavan ont la meme destination).

Erreur du 11/11 a ne pas refaire : une copie de sitem.packed_sheets et de
l'atlas des icones dans user/ (IconOver2 = image du niveau). Le jeu chargeait
bien les deux, mais cette fenetre ne passe pas par les fiches : rien ne
s'affichait. Les cases d'objets du sac ne montrent jamais un pacte.

D'ou vient le niveau d'une zone : la fiche tp_<camp>_<zone>.sitem
(sheet_id.bin) donne son texte d'icone (IconText, uiitPyr...), dont NIVEAUX
donne le niveau de la region.
"""
import os
import re
import struct
import sys

DATA = os.path.expanduser("~/.local/share/Ryzom/ryzom_live/data")
FICHE = "sitem.packed_sheets"
ICONES = (b"tp_kami.tga", b"tp_caravane.tga")
CAMPS = ("kami", "karavan")

# Niveau de la region de chaque destination (cle IconText des fiches, sans
# "uiit"), d'apres la carte des niveaux des regions d'Atys (jorgensen,
# ~/Telechargements/UcZchEF.png). Les villes : leur region d'apres les
# contours du jeu lui-meme (data/lmconts.packed) ; Dyron et Thesos ne sont
# PAS dans les Dunes Imperiales. Hors carte, sans chiffre : Silan (Ranger
# Camp, Shattered Ruins, Shining Lake), Almati, et les 25 sans nom
# (entrainement, goo).
NIVEAUX = {
    # Desert
    "Pyr": 50,                       # Dunes Imperiales
    "Dyron": 200,                    # Dunes de l'Exil
    "Thesos": 200,                   # Dunes Sauvages
    "DunesOfExil": 200, "FraharTowers": 150, "OflovaksOasis": 100, "OutlawCanyon": 200,
    "SawdustMines": 150, "ScorchedCorridor": 250, "SavageDunes": 200,
    # Lacs
    "Fairhaven": 50, "Avendale": 50, "Crystabell": 50, "Windermeer": 50,   # Lac de la Liberte
    "BountyBeaches": 200, "DewDrops": 100, "EnchantedIsle": 200, "Fount": 150,
    "LagoonsOfLoria": 250, "RestingWater": 150, "WindsOfMuse": 100,
    # Foret
    "Yrkanis": 50, "Avalae": 50, "Davae": 50, "Natae": 50,                 # Jardin Majestueux
    "FleetingGarden": 100, "GroveOfConfusion": 250, "HereticsHovel": 200, "HiddenSource": 200,
    "KnollOfDissent": 150, "UpperBog": 200,
    # Jungle
    "Zora": 50, "HoiCho": 50, "JenLai": 50, "MinCho": 50,                  # Cites de l'Intuition
    "GroveOfUmbra": 200, "HavenOfPurity": 150, "KnotOfDementia": 200, "MaidenGrove": 100,
    "Void": 250,
    # Racines Primordiales
    "AbyssOfIchor": 200, "ElusiveForest": 200, "ForbiddenDepths": 250, "GateOfObscurity": 150,
    "LandOfContinuity": 250, "Nexus": 200, "SunkenCity": 250, "TrenchOfTrials": 200,
    "UnderSpring": 250, "WindyGate": 150,
}


def bnp(chemin, noms=None):
    """Des fichiers d'une archive .bnp : {nom: octets} (index en fin de
    fichier : nom sur 1 octet de longueur, taille, position)."""
    with open(chemin, "rb") as f:
        d = f.read()
    p = struct.unpack_from("<I", d, len(d) - 4)[0]
    out = {}
    (n,) = struct.unpack_from("<I", d, p)
    p += 4
    for _ in range(n):
        lg = d[p]
        nom = d[p + 1:p + 1 + lg].decode("latin-1")
        p += 1 + lg
        taille, pos = struct.unpack_from("<II", d, p)
        p += 8
        if noms is None or nom in noms:
            out[nom] = d[pos:pos + taille]
    return out


def _chaine(d, p):
    n = struct.unpack_from("<I", d, p)[0]
    return d[p + 4:p + 4 + n], p + 4 + n


def teleporteurs(d):
    """Les fiches de teleporteurs de sitem.packed_sheets : [(position de
    l'IconMain, cle IconText sans "uiit")]. Lues comme CItemSheet::serial :
    IconMain (tp_kami / tp_caravane), IconBack, IconOver, IconOver2, quatre
    couleurs, IconText."""
    out = []
    for m in re.finditer(rb"tp_[a-z_]+\.tga", d):
        p0 = m.start() - 4
        if m.group() not in ICONES or p0 < 0 or struct.unpack_from("<I", d, p0)[0] != len(m.group()):
            continue
        try:
            _main, p = _chaine(d, p0)
            back, p = _chaine(d, p)
            _over, p = _chaine(d, p)
            _over2, p = _chaine(d, p)
            texte, _ = _chaine(d, p + 16)
        except struct.error:
            continue
        if back.endswith(b".tga") and texte.startswith(b"uiit"):
            out.append((p0, texte[4:].decode("ascii", "replace")))
    return out


def ids_des_fiches(sheet_id):
    """sheet_id.bin : {nom de fiche: id} (nombre, puis id, longueur, nom)."""
    n = struct.unpack_from("<I", sheet_id, 0)[0]
    p, out = 4, {}
    for _ in range(n):
        i, lg = struct.unpack_from("<II", sheet_id, p)
        p += 8
        out[sheet_id[p:p + lg].decode("latin-1")] = i
        p += lg
    return out


def zones_des_pactes(lua):
    """Les zones des pactes de tp_interface.lua : tp_f_<zone> (les deux camps)
    et tp_kami_<zone> / tp_karavan_<zone> (un seul) -> [(camp, zone)]."""
    out = []
    for cle in re.findall(r"\b(tp_(?:f|kami|karavan)_\w+)\s*=\s*\d", lua):
        camp, zone = re.match(r"tp_(f|kami|karavan)_(\w+)", cle).groups()
        out += [(c, zone) for c in (CAMPS if camp == "f" else (camp,))]
    return out


def niveaux_pactes(data=DATA):
    """{zone: niveau} des pactes de la fenetre de l'artefact. Leve
    ValueError si kami et karavan d'une zone ne vont pas au meme niveau."""
    ids = ids_des_fiches(bnp(os.path.join(data, "leveldesign.bnp"), {"sheet_id.bin"})["sheet_id.bin"])
    lua = bnp(os.path.join(data, "gamedev.bnp"), {"tp_interface.lua"})["tp_interface.lua"].decode("utf-8")
    with open(os.path.join(data, FICHE), "rb") as f:
        d = f.read()
    tps = teleporteurs(d)
    out = {}
    for camp, zone in zones_des_pactes(lua):
        i = ids.get(f"tp_{camp}_{zone}.sitem")
        if i is None:
            continue
        cle = None
        # The packed entry starts with its sheet id, a few hundred bytes
        # before the icon strings
        for m in re.finditer(re.escape(struct.pack("<I", i)), d):
            cle = next((c for p0, c in tps if 0 < p0 - m.start() < 400), None)
            if cle:
                break
        niveau = NIVEAUX.get(cle)
        if niveau is None:
            continue
        if out.setdefault(zone, niveau) != niveau:
            raise ValueError(f"{zone} : kami et karavan a des niveaux differents")
    return dict(sorted(out.items()))


def main():
    niveaux = niveaux_pactes(sys.argv[1] if len(sys.argv) > 1 else DATA)
    print("NIVEAUX_PACTES = {")
    lignes, ligne = [], "   "
    for zone, niveau in niveaux.items():
        morceau = f' "{zone}": {niveau},'
        if len(ligne) + len(morceau) > 110:
            lignes.append(ligne)
            ligne = "   "
        ligne += morceau
    lignes.append(ligne)
    print("\n".join(lignes))
    print("}")
    print(f"# {len(niveaux)} zones", file=sys.stderr)


if __name__ == "__main__":
    main()
