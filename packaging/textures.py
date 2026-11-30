#!/usr/bin/env python3
"""Prepare les paquets de textures HD pour xiom.be/padui/textures/.

    python3 packaging/textures.py

Lit les textures faites par ~/jeu/ryzom/ryzom-textures-hd (hd.py, creatif.py) la
ou elles sont rangees, quel que soit le choix du menu Lune, et ecrit dans
site-domaine/padui/textures/ :
  - hd-NNN.tar.xz      les HD PURES (x2 par l'IA, rien d'autre), environ
                       100 Mo chacun ;
  - creatif-NNN.tar.xz tout ce qui change l'aspect du jeu : les creatives,
                       les HD retouchees a la main (retouches/), les
                       feuillages peints du grand arbre, les sols a motif,
                       et les decors neufs (~/jeu/ryzom/ryzom-decors : formes,
                       textures, collisions et fichiers de zone) ;
  - event-NNN.tar.xz   les HD que remplace un event en cours (rangees chez
                       Ludo dans event-de-cote/) : l'installateur les garde
                       de cote tant que l'event dure, puis les met en jeu ;
  - textures.json      la liste lue par l'installateur ;
  - .htaccess          qui laisse lire ces fichiers en direct (le dossier
                       padui/ l'interdit pour les .xz et les .json).
Un paquet dont les textures n'ont pas change n'est pas refait (meme nom,
meme empreinte) : l'installateur ne le retelecharge pas.

Allegement (06/11/2026, pour jouer a deux fenetres sur une petite carte) :
chaque texture passe, au moment de faire les paquets, par les regles de
textures-hd/piste2.py (sols, grands decors et objets, events, Hall of Fame,
bannieres et ciel a la taille d'origine ; creatures et personnages en HD)
puis par la compression sans perte de textures-hd/compresser_dxt1.py. Une HD
ramenee a l'origine n'est plus envoyee : le jeu prend la sienne. Les
textures rangees chez Ludo ne sont pas touchees ; les versions allegees
sont ecrites dans textures-hd/paquets-allegees/.

HD pures et creatives (16/11/2026, pour Winch Gate) : les deux sortes de
paquets sont les deux dossiers a leur donner, hd-* pour la HD seule,
creatif-* pour ce qui s'affiche en plus avec « HD + creatif ». Une HD
retouchee ou peinte part dans creatif-* ; sa HD pure (textures-hd/hd-pures/,
faite par hd_pures.py, ou sols-hd-avant/ pour les sols) part dans hd-*.
"""
import concurrent.futures
import hashlib
import json
import os
import struct
import sys
import tarfile
import time

TEXTURES = os.path.expanduser("~/jeu/ryzom/ryzom-textures-hd")
USER = os.path.expanduser("~/.local/share/Ryzom/0/user")
DATA = os.path.expanduser("~/.local/share/Ryzom/ryzom_live/data")
SORTIE = os.path.expanduser("~/jeu/ryzom/xiom-dev/site-domaine/padui/textures")
# Ou hd.py et creatif.py rangent les textures selon le choix du menu Lune.
CREATIF = os.path.join(TEXTURES, "creatif-sauvegarde")      # HD des creatives posees
CREATIF_COTE = os.path.join(TEXTURES, "creatif-desactivees")  # creatives, choix HD
COTE = os.path.join(TEXTURES, "desactivees")                 # HD, choix Origine
EVENT = os.path.join(TEXTURES, "event-de-cote")              # HD cachees par un event
# Les HD retouchees a la main (le motif sous la queue des mobs, 01/11) : avec
# les creatives depuis le 16/11 (avant, elles remplacaient la HD).
RETOUCHES = os.path.join(TEXTURES, "retouches")
# Les HD pures des textures retouchees ou peintes (textures-hd/hd_pures.py) :
# dans le paquet HD a la place de la version modifiee.
PURES = os.path.join(TEXTURES, "hd-pures")
# Les HD des sols sans le motif peint (28/10) : meme role pour les sols.
SOLS_PURS = os.path.join(TEXTURES, "sols-hd-avant")
# Les regles de l'allegement sont celles des outils de textures-hd (les memes
# que dans le jeu de Ludo).
sys.path.insert(0, TEXTURES)
import compresser_dxt1  # noqa: E402
import piste2  # noqa: E402
ALLEGEES = os.path.join(TEXTURES, "paquets-allegees")
# A changer quand les regles changent (piste2.cible, la compression) : chaque
# texture est alors refaite au lieu d'etre reprise de paquets-allegees/.
REGLES = "1"
# Environ 250 Mo de textures par paquet, soit pres de 100 Mo une fois compresse.
TAILLE_PAQUET = 250 * 1024 * 1024
HTACCESS = """# Les paquets de textures HD et leur liste, lus en direct par l'installateur
# PadUI (le dossier padui/ interdit les .xz et les .json). Apache sait
# reprendre un telechargement interrompu (Range).
<FilesMatch "\\.(xz|json)$">
    Require all granted
</FilesMatch>
<IfModule mod_autoindex.c>
    Options -Indexes
</IfModule>
"""


def sources():
    """({nom: chemin} des HD, {nom: chemin} des creatives, {nom: chemin} des
    HD d'event, [noms ecartes])."""
    with open(os.path.join(TEXTURES, "etat.json"), encoding="utf-8") as f:
        etat = json.load(f)
    faites = sorted(n for n, e in etat.items() if e.get("statut") == "fait")
    sauvees = set(os.listdir(CREATIF)) if os.path.isdir(CREATIF) else set()
    cote = set(os.listdir(CREATIF_COTE)) if os.path.isdir(CREATIF_COTE) else set()
    event = set(os.listdir(EVENT)) if os.path.isdir(EVENT) else set()
    hd, creatif, hd_event, ecartees = {}, {}, {}, []
    for nom in faites:
        # Une HD que remplace un event en cours : envoyee a part (jeu
        # "event", que les installateurs d'avant la 1.2.12 ignorent : ils la
        # poseraient dans user/, ou elle cacherait le decor de l'event).
        if nom in event:
            hd_event[nom] = os.path.join(EVENT, nom)
            continue
        if nom in sauvees:
            # Choix HD + creatif : la creative est dans le jeu, sa HD a cote.
            hd[nom], creatif[nom] = os.path.join(CREATIF, nom), os.path.join(USER, nom)
            continue
        for dossier in (USER, COTE):
            if os.path.isfile(os.path.join(dossier, nom)):
                hd[nom] = os.path.join(dossier, nom)
                break
        else:
            ecartees.append(nom)
            continue
        if nom in cote:
            # Choix HD : la creative attend a cote.
            creatif[nom] = os.path.join(CREATIF_COTE, nom)
    # HD retouchee ou peinte : la version modifiee avec les creatives, la HD
    # pure dans le paquet HD (ou d'event). Sans HD pure : refus, le paquet HD
    # ne doit rien contenir de modifie.
    retouches = {n for n in os.listdir(RETOUCHES) if n.endswith(".dds")} if os.path.isdir(RETOUCHES) else set()
    pures = set(os.listdir(PURES)) if os.path.isdir(PURES) else set()
    sols = set(os.listdir(SOLS_PURS)) if os.path.isdir(SOLS_PURS) else set()
    sans_pure = []
    for fichiers in (hd, hd_event):
        for nom in sorted(fichiers.keys() & (retouches | pures | sols)):
            if nom in creatif:
                sys.exit(f"{nom} : creative ET HD modifiee, refus")
            if nom in retouches:
                modifiee = os.path.join(RETOUCHES, nom)
            else:
                modifiee = fichiers[nom]
            if nom in pures:
                pure = os.path.join(PURES, nom)
            elif nom in sols and nom not in retouches:
                pure = os.path.join(SOLS_PURS, nom)
            else:
                sans_pure.append(nom)
                continue
            creatif[nom], fichiers[nom] = modifiee, pure
    if sans_pure:
        sys.exit(f"{len(sans_pure)} HD retouchees sans leur HD pure ({', '.join(sans_pure[:5])}"
                 + (" ..." if len(sans_pure) > 5 else "") + ").\nLance d'abord :\n"
                 f"cd {TEXTURES} && .venv/bin/python hd_pures.py")
    # Les arbres de Sketchfab (~/jeu/ryzom/ryzom-decors, 02/11) : avec les creatives,
    # pour qui choisit HD + creatif.
    for nom, chemin in arbres().items():
        if nom in hd or nom in creatif:
            sys.exit(f"{nom} : nom deja pris par une texture, refus")
        creatif[nom] = chemin
    # La corde des fanions tryker (textures-hd/corde.py, 05/11) : les 8
    # TR_Drapeaux*.shape renvoyes a tr-cord7.dds, avec son credit (CC-BY).
    for nom, chemin in corde().items():
        if nom in hd or nom in creatif:
            sys.exit(f"{nom} : nom deja pris par une texture, refus")
        creatif[nom] = chemin
    return hd, creatif, hd_event, ecartees


CORDE = os.path.join(TEXTURES, "corde-tryker")


def corde():
    """{nom: chemin} de la corde des fanions : modeles, texture, credit."""
    if not os.path.isdir(CORDE):
        return {}
    trouves = {n: os.path.join(CORDE, n) for n in os.listdir(CORDE) if n.endswith((".shape", ".dds"))}
    credit = os.path.join(CORDE, "CREDITS-corde.txt")
    if trouves and os.path.isfile(credit):
        trouves["lune_corde_credits.txt"] = credit
    return trouves


ARBRES = os.path.expanduser("~/jeu/ryzom/ryzom-decors")
# Essais restes dans ~/jeu/ryzom/ryzom-decors, a ne pas envoyer : les variantes de
# diagnostic (lh_, li_) et le premier essai sur le parasol (lg_s2_big_tree).
ARBRES_ESSAIS = ("lh_", "li_", "lg_s2_big_tree.", "lu_gn_x_f.", "lu_gn_x_l.")


def arbres():
    """{nom: chemin} des arbres neufs et de ce qui les fait pousser : leurs
    .shape, textures (.dds) et collisions (.pacs_prim), la liste des
    collisions du client, les fichiers de zone (.ig) qui les placent, et
    leurs credits (CC-BY). Aussi les fiches de vegetation (.vegetset)
    retouchees (epis des Primes)."""
    if not os.path.isdir(ARBRES):
        return {}
    import glob
    motifs = ("sortie/nouveaux/*.shape", "sortie/nouveaux/*.pacs_prim",
              "sortie/nouveaux/landscape_col_prim_pacs_list.txt", "nouveaux/*.dds", "sortie/zones/*.ig",
              # Zone Lua files placing the new barrels (zones_tonneaux.py, 03/11).
              "sortie/lua/*.lua",
              # Fiches de vegetation des Primes : epis verts (epis_vegetset.py, 12/11).
              "sortie/nouveaux/*.vegetset",
              # Planches communes des vues de loin (coarse mesh) avec les cases
              # du sapin neuf (sapin_loin.py, 12/11).
              "sortie/nouveaux/nel_coarse_mesh_*.dds")
    trouves = {}
    for motif in motifs:
        for chemin in glob.glob(os.path.join(ARBRES, motif)):
            nom = os.path.basename(chemin)
            if not nom.startswith(ARBRES_ESSAIS) and not nom.endswith(".tmp"):
                trouves[nom] = chemin
    credits = os.path.join(ARBRES, "sortie", "nouveaux", "CREDITS.txt")
    if os.path.isfile(credits):
        trouves["lune_arbres_credits.txt"] = credits
    return trouves


def essais_poses(sources):
    """Les textures d'essai qui trainent dans user/ (grilles de pastilles,
    motifs pas retenus : tout .dds des dossiers essai-*/ sauf les
    sauvegardes .hd.dds) : [nom]. Le 01/11, 452 grilles sont parties dans
    les paquets parce que user/ en etait plein."""
    essais = {}
    for dossier in os.listdir(TEXTURES):
        chemin = os.path.join(TEXTURES, dossier)
        if dossier.startswith("essai") and os.path.isdir(chemin):
            for racine, _d, noms in os.walk(chemin):
                for n in noms:
                    if n.endswith(".dds") and not n.endswith(".hd.dds"):
                        f = os.path.join(racine, n)
                        essais.setdefault(os.path.getsize(f), set()).add(f)
    empreintes = {}

    def de(f):
        if f not in empreintes:
            empreintes[f] = empreinte(f)
        return empreintes[f]
    trouves = []
    for nom, chemin in sources.items():
        if chemin.startswith((RETOUCHES + os.sep, PURES + os.sep, SOLS_PURS + os.sep)):
            continue
        candidats = essais.get(os.path.getsize(chemin), ())
        if candidats and de(chemin) in {de(f) for f in candidats}:
            trouves.append(nom)
    return sorted(trouves)


def originaux():
    """{nom en minuscules: (archive, cote en pixels)} des textures DDS du jeu,
    la premiere archive qui la contient (comme piste2.originaux). Seul
    l'en-tete de chaque texture est lu."""
    r = {}
    for archive in sorted(os.listdir(DATA)):
        if not archive.endswith(".bnp"):
            continue
        try:
            with open(os.path.join(DATA, archive), "rb") as f:
                f.seek(-4, 2)
                f.seek(int.from_bytes(f.read(4), "little"))
                index = []
                for _ in range(int.from_bytes(f.read(4), "little")):
                    nom = f.read(f.read(1)[0]).decode("latin1")
                    taille, pos = struct.unpack("<II", f.read(8))
                    index.append((nom.lower(), pos, taille))
                for k, pos, taille in index:
                    if k.endswith(".dds") and k not in r and taille >= 128:
                        f.seek(pos)
                        entete = f.read(20)
                        if entete[:4] == b"DDS ":
                            r[k] = (archive, max(struct.unpack_from("<II", entete, 12)))
        except (OSError, struct.error, IndexError):
            pass
    return r


def alleger(jeu, nom, source, origine):
    """Une texture passee par la piste 2 puis par la compression sans perte.
    origine : (archive, cote) de l'originale du jeu, ou None (texture neuve).
    Rend (resultat, octets avant, octets apres) ; resultat : "origine" (HD
    ramenee a l'originale : pas envoyee), "source" (inchangee) ou
    "allegee" (ecrite dans paquets-allegees/<jeu>/)."""
    with open(source, "rb") as f:
        avant = f.read()
    o = avant
    if origine:
        archive, cote = origine
        c = piste2.cible(nom.lower(), archive, cote)
        if c is not None:
            # Comme dans piste2.py : une creative ou un sol (motif peint dans
            # la HD) garde son image, reduite ; une HD redevient l'originale.
            if c == "origine" and not (jeu == "creatif" or "_tiles" in archive):
                return "origine", len(avant), 0
            reduite = piste2.reduire(o, cote if c == "origine" else c)
            if reduite is not None:
                o = reduite
    b = compresser_dxt1.blocs_dxt5(o)
    if b is not None and compresser_dxt1.alpha_plein(b, o):
        neuf = compresser_dxt1.vers_dxt1(o, b)
        if compresser_dxt1.identiques(o, neuf):
            o = neuf
    if o == avant:
        return "source", len(avant), len(avant)
    dossier = os.path.join(ALLEGEES, jeu)
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, nom + ".part"), "wb") as f:
        f.write(o)
    os.replace(os.path.join(dossier, nom + ".part"), os.path.join(dossier, nom))
    return "allegee", len(avant), len(o)


def alleger_tout(jeux):
    """Passe chaque texture DDS de jeux ({jeu: {nom: chemin}}) par alleger(),
    en parallele, et rend les memes dictionnaires avec le chemin de la
    version allegee, sans les HD ramenees a l'originale. Une texture dont la
    source n'a pas change (taille, date) depuis la fois d'avant est reprise
    sans refaire le calcul (index.json de paquets-allegees/)."""
    os.makedirs(ALLEGEES, exist_ok=True)
    chemin_index = os.path.join(ALLEGEES, "index.json")
    try:
        with open(chemin_index, encoding="utf-8") as f:
            ancien = json.load(f)
    except (OSError, ValueError):
        ancien = {}
    orig = originaux()
    index, a_faire = {}, []
    for jeu, fichiers in jeux.items():
        for nom, source in fichiers.items():
            if not nom.lower().endswith(".dds"):
                continue
            st = os.stat(source)
            cle = f"{jeu}/{nom}"
            signe = [source, st.st_size, st.st_mtime_ns, REGLES]
            vu = ancien.get(cle)
            if (vu and vu[:4] == signe
                    and (vu[4] != "allegee" or os.path.isfile(os.path.join(ALLEGEES, jeu, nom)))):
                index[cle] = vu
            else:
                a_faire.append((jeu, nom, source, orig.get(nom.lower()), signe))
    if a_faire:
        print(f"Allègement de {len(a_faire)} textures (piste 2 et compression)...", flush=True)
        with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
            resultats = pool.map(alleger, *zip(*[t[:4] for t in a_faire]), chunksize=16)
            for (jeu, nom, _s, _o, signe), (res, avant, apres) in zip(a_faire, resultats):
                index[f"{jeu}/{nom}"] = signe + [res, avant, apres]
    with open(chemin_index + ".part", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    os.replace(chemin_index + ".part", chemin_index)
    # Les versions allegees qui ne servent plus (texture retiree, inchangee
    # ou ramenee a l'originale depuis).
    for jeu in os.listdir(ALLEGEES):
        dossier = os.path.join(ALLEGEES, jeu)
        if os.path.isdir(dossier):
            for nom in os.listdir(dossier):
                if index.get(f"{jeu}/{nom}", [None] * 5)[4] != "allegee":
                    os.remove(os.path.join(dossier, nom))
    sortie, compte = {}, {"origine": [0, 0, 0], "allegee": [0, 0, 0], "source": [0, 0, 0]}
    for jeu, fichiers in jeux.items():
        sortie[jeu] = {}
        for nom, source in fichiers.items():
            vu = index.get(f"{jeu}/{nom}")
            if vu is None:
                sortie[jeu][nom] = source
                continue
            res, avant, apres = vu[4:7]
            compte[res][0] += 1
            compte[res][1] += avant
            compte[res][2] += apres
            if res == "allegee":
                sortie[jeu][nom] = os.path.join(ALLEGEES, jeu, nom)
            elif res == "source":
                sortie[jeu][nom] = source
    avant = sum(c[1] for c in compte.values())
    apres = sum(c[2] for c in compte.values())
    print(f"Allègement : {compte['origine'][0]} HD laissées à l'originale du jeu (pas envoyées), "
          f"{compte['allegee'][0]} réduites ou compressées, {compte['source'][0]} inchangées ; "
          f"{avant / 2**20:.0f} Mo → {apres / 2**20:.0f} Mo", flush=True)
    return sortie


def bnp_noms(chemin):
    """Les noms des fichiers d'une archive .bnp/.bnpe du jeu (index a la fin)."""
    with open(chemin, "rb") as f:
        f.seek(-4, 2)
        f.seek(int.from_bytes(f.read(4), "little"))
        noms = []
        for _ in range(int.from_bytes(f.read(4), "little")):
            noms.append(f.read(f.read(1)[0]).decode("latin1"))
            f.read(8)
    return noms


def evenements(noms):
    """{archive d'event: [textures HD qu'elle remplace]}, pour toutes les
    archives d'event du jeu (_anlor_..., _atysmas_...), actives ou non. La
    cle est le nom en .bnp ; enable_events_bnp.csv les cite en .bnpe."""
    r = {}
    for archive in sorted(os.listdir(DATA)):
        if archive.startswith("_") and archive.endswith((".bnp", ".bnpe")):
            remplacees = sorted(set(bnp_noms(os.path.join(DATA, archive))) & noms)
            if remplacees:
                r[archive.removesuffix("e")] = remplacees
    return r


def empreinte(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def decouper(fichiers):
    """Les noms tries, en groupes d'environ TAILLE_PAQUET octets."""
    groupes, groupe, taille = [], [], 0
    for nom in sorted(fichiers, key=str.lower):
        t = os.path.getsize(fichiers[nom])
        if groupe and taille + t > TAILLE_PAQUET:
            groupes.append(groupe)
            groupe, taille = [], 0
        groupe.append(nom)
        taille += t
    if groupe:
        groupes.append(groupe)
    return groupes


def fabriquer(nom_paquet, membres):
    """Ecrit un paquet .tar.xz reproductible (dates et proprietaires fixes)."""
    chemin = os.path.join(SORTIE, nom_paquet)
    with tarfile.open(chemin + ".part", "w:xz", preset=6, format=tarfile.PAX_FORMAT) as tar:
        for nom, source in membres:
            info = tarfile.TarInfo(nom)
            info.size, info.mtime, info.mode = os.path.getsize(source), 0, 0o644
            with open(source, "rb") as f:
                tar.addfile(info, f)
    os.replace(chemin + ".part", chemin)
    return nom_paquet


def main():
    debut = time.time()
    os.makedirs(SORTIE, exist_ok=True)
    hd, creatif, hd_event, ecartees = sources()
    print(f"{len(hd)} HD, {len(creatif)} créatives, {len(hd_event)} HD d'event en cours, "
          f"{len(ecartees)} écartées (fichier absent)", flush=True)
    pures = sum(1 for f in list(hd.values()) + list(hd_event.values()) if f.startswith((PURES + os.sep, SOLS_PURS + os.sep)))
    print(f"{pures} HD retouchées ou peintes : leur HD pure dans le paquet HD, la version modifiée "
          "avec les créatives", flush=True)
    essais = essais_poses({**hd, **hd_event})
    if essais:
        print(f"ARRÊT : {len(essais)} textures d'essai dans user/ (grilles, motifs d'essai), "
              f"elles partiraient chez les joueurs : {', '.join(essais[:10])}"
              + (" ..." if len(essais) > 10 else "")
              + "\nRemets les vraies HD dans user/, jeu fermé, puis relance.", flush=True)
        return 1
    # Deux noms qui ne different que par la casse (18/11, Naoloute sous
    # Windows : 75_CM.ig et 75_cm.ig, « fichier introuvable ») : un seul
    # fichier sous Windows, le second ecrase ou emporte le premier. Le jeu
    # lui-meme a de tels doublons (MA_portail_matis2.dds de matis_maps et
    # ma_portail_matis2.dds d'objects, deux textures differentes) : leurs HD
    # ne partent pas, le jeu garde les siennes. Une creative en double est
    # une erreur a corriger a la source : arret.
    par_casse = {}
    for jeu, fichiers in (("hd", hd), ("creatif", creatif), ("event", hd_event)):
        for nom in fichiers:
            par_casse.setdefault(nom.lower(), set()).add((jeu, nom))
    doubles = {k: v for k, v in par_casse.items() if len({n for _j, n in v}) > 1}
    if any(j == "creatif" for v in doubles.values() for j, _n in v):
        print("ARRÊT : fichiers créatifs dont le nom ne diffère que par la casse (un seul fichier sous Windows) : "
              + "; ".join(" / ".join(sorted(n for _j, n in v)) for v in doubles.values()), flush=True)
        return 1
    for v in doubles.values():
        for jeu, nom in v:
            {"hd": hd, "event": hd_event}[jeu].pop(nom, None)
        print("Écartées (même nom à la casse près, le jeu garde les siennes) : "
              + ", ".join(sorted(n for _j, n in v)), flush=True)
    allegees = alleger_tout({"hd": hd, "creatif": creatif, "event": hd_event})
    hd, creatif, hd_event = allegees["hd"], allegees["creatif"], allegees["event"]
    try:
        with open(os.path.join(SORTIE, "textures.json"), encoding="utf-8") as f:
            ancien = {p["nom"]: p for ps in json.load(f)["jeux"].values() for p in ps}
    except (OSError, ValueError, KeyError):
        ancien = {}
    jeux, a_faire = {}, []
    for jeu, fichiers in (("hd", hd), ("creatif", creatif), ("event", hd_event)):
        jeux[jeu] = []
        for i, groupe in enumerate(decouper(fichiers), 1):
            nom_paquet = f"{jeu}-{i:03d}.tar.xz"
            # Le contenu du paquet : ses noms et l'empreinte de chaque texture.
            h = hashlib.sha256()
            for nom in groupe:
                h.update(f"{nom}\0{empreinte(fichiers[nom])}\n".encode())
            p = {"nom": nom_paquet, "contenu": h.hexdigest(), "noms": groupe,
                 "octets": sum(os.path.getsize(fichiers[n]) for n in groupe)}
            jeux[jeu].append(p)
            vieux = ancien.get(nom_paquet)
            if not (vieux and vieux.get("contenu") == p["contenu"] and os.path.isfile(os.path.join(SORTIE, nom_paquet))):
                a_faire.append((nom_paquet, [(n, fichiers[n]) for n in groupe]))
    print(f"{sum(len(j) for j in jeux.values())} paquets, {len(a_faire)} à refaire", flush=True)
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
        for fait in pool.map(fabriquer, *zip(*a_faire)) if a_faire else ():
            print(f"  {fait}", flush=True)
    for ps in jeux.values():
        for p in ps:
            chemin = os.path.join(SORTIE, p["nom"])
            p["taille"], p["sha256"] = os.path.getsize(chemin), empreinte(chemin)
    # Les paquets d'une version precedente qui n'ont plus lieu d'etre.
    gardes = {p["nom"] for ps in jeux.values() for p in ps}
    for nom in os.listdir(SORTIE):
        if nom.endswith(".tar.xz") and nom not in gardes:
            os.remove(os.path.join(SORTIE, nom))
            print(f"  retiré : {nom}", flush=True)
    with open(os.path.join(SORTIE, "textures.json"), "w", encoding="utf-8") as f:
        json.dump({"version": time.strftime("%Y%m%d%H%M"), "jeux": jeux,
                   "events": evenements(set(hd) | set(hd_event))}, f, ensure_ascii=False)
    with open(os.path.join(SORTIE, ".htaccess"), "w", encoding="utf-8") as f:
        f.write(HTACCESS)
    total = sum(p["taille"] for ps in jeux.values() for p in ps)
    print(f"Prêt dans {SORTIE} : {total / 1e9:.2f} Go à déposer, en {time.time() - debut:.0f} s")


if __name__ == "__main__":
    sys.exit(main())
