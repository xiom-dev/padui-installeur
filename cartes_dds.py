#!/usr/bin/env python3
"""Les cartes d'Elke en DDS DXT1 avec mipmaps pour xiom.be/padui/cartes/mipmaps/.

    ~/jeu/ryzom/ryzom-textures-hd/.venv/bin/python ~/jeu/ryzom/padui/installeur/cartes_dds.py

18/11 : PNG -> DDS DXT1. En PNG, le jeu decodait l'image, l'agrandissait a
la puissance de 2 (8192 x 8192 RGBA pour tryker : 256 Mo) et calculait ses
mipmaps au processeur, a chaque ouverture de la carte (ryzom-core
group_map.cpp loadMap, texture_file.cpp). DXT1 et non DXT5 : aucune carte
n'a de transparence ; celle que regle le joueur vient de la fenetre.

19/11 : sans mipmaps, une carte reduite saute des pixels et les bords de
region (lignes jaunes d'un pixel) deviennent des pointilles. Ajouter les
mipmaps ne suffisait pas : le jeu agrandit toute carte qui n'est pas en
puissance de 2 et l'agrandissement les jette. Chaque carte est donc
agrandie ici (Lanczos) a la puissance de 2, puis reduite niveau par niveau
avec la regle de NeL ((w + 1) / 2, bitmap.cpp readDDS). La carte se cale sur
la taille du fichier : positions et drapeaux inchanges. Tryker : 45 Mo dans
la carte graphique (34 sans mipmaps, ~340 en PNG).

Source : les PNG du site (256 couleurs, ceux des joueurs depuis la 1.2),
PAS les originaux d'Elke de ~/jeu/ryzom/map ryzom (elke), plus anciens.

Le Pillow du systeme (11.1) n'ecrit pas le DXT : lancer avec le venv des
textures HD (Pillow 13). construire.py ne fait que relire les .dds produits.
Une carte deja faite depuis la meme source n'est pas refaite.
"""
import io
import os
import struct
import sys

from PIL import Image

SITE_CARTES = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/cartes")
# Depuis le 19/11 : cartes a la puissance de 2 avec mipmaps, dans un sous-dossier.
# Les DDS sans mipmaps restent dans cartes/ : l'installateur 1.3.17 verifie
# leur empreinte et les telecharge encore.
SITE_MIPMAPS = os.path.join(SITE_CARTES, "mipmaps")
# Nom de la carte du jeu -> PNG du site.
SOURCES = {
    "almati_map.dds": "almati_map.png",
    "fyros_map.dds": "fyros_map.png",
    "kitiniere_map.dds": "kitiniere_map.png",
    "matis_map.dds": "matis_map.png",
    "newbieland_map.dds": "newbieland_map.png",
    "pr_bagne_map.dds": "pr_bagne_map.png",
    "pr_route_gouffre_map.dds": "pr_route_gouffre_map.png",
    "pr_source_map.dds": "pr_source_map.png",
    "pr_terre_map.dds": "pr_terre_map.png",
    "silan_map.dds": "silan_map.png",
    "tryker_map.dds": "tryker_map.png",
    "zorai_map.dds": "zorai_map.png",
}


def puissance2(n):
    p = 1
    while p < n:
        p *= 2
    return p


def niveaux(largeur, hauteur):
    """Tailles des mipmaps, avec la regle de NeL (bitmap.cpp readDDS :
    (w + 1) / 2 a chaque niveau, jusqu'a 1 x 1)."""
    tailles = [(largeur, hauteur)]
    while tailles[-1] != (1, 1):
        w, h = tailles[-1]
        tailles.append(((w + 1) // 2, (h + 1) // 2))
    return tailles


def taille_dxt1(w, h):
    """Octets d'un niveau DXT1 : blocs de 4 x 4, au moins un (bitmap.cpp)."""
    return max(4, (w + 3) & ~3) * max(4, (h + 3) & ~3) // 2


def entete(largeur, hauteur, nb_niveaux):
    """En-tete DDS DXT1 avec mipmaps : drapeaux des cartes du jeu (0xa1007,
    nombre de mipmaps compris), caps COMPLEX | TEXTURE | MIPMAP."""
    h = bytearray(128)
    h[0:4] = b"DDS "
    struct.pack_into("<7I", h, 4, 124, 0xA1007, hauteur, largeur, taille_dxt1(largeur, hauteur), 0, nb_niveaux)
    struct.pack_into("<2I4s", h, 76, 32, 0x4, b"DXT1")
    struct.pack_into("<I", h, 108, 0x401008)
    return bytes(h)


def dxt1(image):
    """Un niveau en DXT1 (Pillow 13). Les petits niveaux (2 x 2, 1 x 1) sont
    completes a 4 x 4 en repetant leurs bords, comme un bloc DXT1 entier."""
    w, h = image.size
    W, H = max(4, (w + 3) & ~3), max(4, (h + 3) & ~3)
    if (W, H) != (w, h):
        complet = Image.new("RGB", (W, H))
        for y in range(0, H, h):
            for x in range(0, W, w):
                complet.paste(image, (x, y))
        image = complet
    tampon = io.BytesIO()
    image.save(tampon, format="DDS", pixel_format="DXT1")
    d = tampon.getvalue()
    if d[84:88] != b"DXT1":
        sys.exit("Pillow n'a pas compresse en DXT1 : lancer avec ~/jeu/ryzom/ryzom-textures-hd/.venv/bin/python")
    corps = d[128:128 + taille_dxt1(W, H)]
    if len(corps) != taille_dxt1(w, h):
        sys.exit(f"niveau {w}x{h} : taille DXT1 inattendue ({len(corps)} octets)")
    return corps


def convertir(source, cible):
    """La carte agrandie a la puissance de 2 (le jeu le faisait au chargement,
    group_map.cpp + texture_file.cpp, en jetant les mipmaps) puis tous ses
    niveaux. La carte se cale sur la taille du fichier : positions inchangees."""
    image = Image.open(source).convert("RGBA")
    if image.getchannel("A").getextrema()[0] < 255:
        sys.exit(f"{source} : pixels transparents, la carte du jeu serait trouee")
    image = image.convert("RGB")
    w, h = image.size
    W, H = puissance2(w), puissance2(h)
    if (W, H) != (w, h):
        image = image.resize((W, H), Image.LANCZOS)
    tailles = niveaux(W, H)
    morceaux = []
    for i, (lw, lh) in enumerate(tailles):
        if i:
            image = image.resize((lw, lh), Image.BOX)
        morceaux.append(dxt1(image))
    temporaire = cible + ".part"
    with open(temporaire, "wb") as f:
        f.write(entete(W, H, len(tailles)))
        for m in morceaux:
            f.write(m)
    os.replace(temporaire, cible)
    return (w, h), (W, H), len(tailles)


def verifier(cible):
    """Relit le fichier comme NeL : en-tete, nombre de niveaux, taille totale."""
    with open(cible, "rb") as f:
        d = f.read()
    hauteur, largeur = struct.unpack_from("<II", d, 12)
    nb = struct.unpack_from("<I", d, 28)[0]
    attendu = sum(taille_dxt1(w, h) for w, h in niveaux(largeur, hauteur))
    if d[84:88] != b"DXT1" or nb != len(niveaux(largeur, hauteur)) or len(d) - 128 != attendu:
        sys.exit(f"{cible} : fichier incoherent ({nb} niveaux, {len(d) - 128} octets au lieu de {attendu})")


def main():
    os.makedirs(SITE_MIPMAPS, exist_ok=True)
    for nom, original in SOURCES.items():
        source = os.path.join(SITE_CARTES, original)
        cible = os.path.join(SITE_MIPMAPS, nom)
        if os.path.isfile(cible) and os.path.getmtime(cible) >= os.path.getmtime(source):
            verifier(cible)
            print(f"{nom} : deja fait")
            continue
        (w, h), (W, H), nb = convertir(source, cible)
        verifier(cible)
        print(f"{nom} : {w}x{h} -> {W}x{H}, {nb} niveaux, {os.path.getsize(cible) / 1e6:.1f} Mo", flush=True)


if __name__ == "__main__":
    main()
