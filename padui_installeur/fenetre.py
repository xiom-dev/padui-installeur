"""La fenêtre de l'installateur PadUI (PySide6, Linux et Windows)."""

import html
import os
import sys
import tempfile
import threading

from PySide6.QtCore import QLibraryInfo, QPointF, QSettings, QLocale, Qt, QTimer, QTranslator
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPalette, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout,
                               QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox,
                               QPlainTextEdit, QProgressDialog, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import composants, miseajour, moteur

COULEURS = {"rouge": "Rouge", "jaune": "Jaune", "cyan": "Cyan", "vert": "Vert", "blanc": "Blanc"}
TAILLES = {"petit": "Petit (comme l'original)", "moyen": "Moyen (×1,5)", "grand": "Grand (×2,3)"}
# Les modules qui n'ont pas de case a eux : ils suivent la case de la fenetre
# PadUI qu'ils modifient, et elle prend leur description (une fenetre Environs
# sans les rois et nommes n'a pas d'interet pour la guilde).
JOINTS = {"environs": "fen_environs"}
# Les modules rassembles sous une seule case : { cle: (nom, modules) }. La
# case se place a celle du premier module de la liste, sa description reprend
# celles des modules. Vide : un sondage de la guilde (27/10) prefere choisir
# mod par mod.
GROUPES = {}
GROUPE_DE = {m: g for g, (_n, membres) in GROUPES.items() for m in membres}
# Sans case : les options de nos fenetres (reglages, une retouche de
# l'interface) viennent avec Forage, Artisanat ou Deplacement.
AUTOMATIQUES = {"reglages": ("forage", "craft", "deplacer", "usure", "zigrecall")}
# Le Menu de la Lune vient avec le premier mod installe.
MENU_LUNE = "menu_lune"
# Les retouches de l'interface de PadUI : toujours installees, sans case
# (demande de Ludo du 27/10). Les zooms seulement avec le style PadUI ; la
# carte seulement avec un personnage (ce sont ses drapeaux qui sont tries).
INTEGRES = ("personnage", "cible", "barre", "curseur", "carte", "actions")
# Les fenetres de PadUI sans case, installees avec le style PadUI.
FENETRES_INTEGREES = ("fen_comparaison",)
# Les cases de l'interface PadUI ; toutes les autres sont des mods.
INTERFACE = ("base", "cartes", "textures")

# Theme sombre aux couleurs de xiom.be (fond, surface, sarcelle, clair, or).
FOND, SURFACE, SARCELLE, CLAIR, OR, TEXTE, FAIBLE = (
    "#10171a", "#172226", "#3f7a68", "#8fbfae", "#e8c15a", "#e2e8e6", "#9aa8a5")
# Les cadres sont des cartes un peu plus claires que le fond.
CARTE, BORD = "#141e21", "#24343a"
# New textures online (11/11/2026): the install button is ringed in yellow,
# brighter than the gold of the module marks, so that it catches the eye.
JAUNE = "#ffd84d"
# Reglage : le dossier du jeu ou installer PadUI au redemarrage qui suit une
# mise a jour de l'installateur (installer_apres_maj).
APRES_MAJ = "installer_apres_maj"
SUFFIXE_TEXTURES = "   ★ nouvelles en ligne"
STYLE = f"""
QWidget {{ color: {TEXTE}; font-size: 9pt; }}
QFrame#entete {{ border-radius: 10px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 {SARCELLE}, stop:1 {CARTE}); }}
QLabel#titre {{ font-size: 12pt; font-weight: bold; color: {TEXTE}; }}
QLabel#soustitre {{ color: {CLAIR}; font-size: 8pt; }}
QGroupBox {{ background: {CARTE}; border: 1px solid {BORD}; border-radius: 10px;
    margin-top: 16px; padding: 4px 8px 4px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 6px; padding: 0 4px; color: {OR};
    font-weight: bold; }}
QLabel#description {{ color: {FAIBLE}; font-size: 8pt; }}
QLabel#section {{ color: {OR}; font-weight: bold; padding-top: 2px; }}
QWidget:disabled, QLabel#description:disabled {{ color: #5d6b68; }}
QGroupBox::title:disabled {{ color: {FAIBLE}; }}
QComboBox, QLineEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {BORD};
    border-radius: 6px; padding: 3px 8px; }}
QComboBox:hover, QLineEdit:focus {{ border-color: {CLAIR}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(FLECHE); width: 10px; height: 6px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {SARCELLE};
    border: 1px solid {BORD}; }}
QPushButton {{ background: {SURFACE}; border: 1px solid {BORD}; border-radius: 6px;
    padding: 4px 12px; min-height: 18px; }}
QPushButton:hover {{ border-color: {CLAIR}; background: #1d2b30; }}
QPushButton:pressed {{ background: {FOND}; }}
QPushButton#principal {{ background: {SARCELLE}; border-color: {SARCELLE}; font-weight: bold;
    padding: 5px 18px; min-width: 180px; }}
QPushButton#principal:hover {{ background: #4b8d79; }}
QPushButton#maj {{ background: {SARCELLE}; border: 2px solid {OR}; font-weight: bold;
    padding: 5px 18px; }}
QPushButton#maj:hover {{ background: #4b8d79; }}
QPushButton#principal[nouvelles="true"] {{ border: 3px solid {JAUNE}; }}
QLabel#nouvelles {{ color: {JAUNE}; font-weight: bold; }}
QCheckBox {{ spacing: 8px; font-weight: bold; }}
QCheckBox:disabled {{ color: {FAIBLE}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {CLAIR}; border-radius: 4px;
    background: {SURFACE}; }}
QCheckBox::indicator:checked {{ background: {SARCELLE}; border-color: {CLAIR};
    image: url(:/qt-project.org/styles/commonstyle/images/standardbutton-apply-16.png); }}
QCheckBox::indicator:disabled {{ border-color: {FAIBLE}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {SARCELLE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QProgressBar {{ background: {SURFACE}; border: 1px solid {BORD}; border-radius: 6px;
    text-align: center; min-height: 18px; }}
QProgressBar::chunk {{ background: {SARCELLE}; border-radius: 6px; }}
QToolTip {{ background: {SURFACE}; color: {TEXTE}; border: 1px solid {SARCELLE}; }}
"""


def theme(app):
    """Style Fusion et palette sombre : les cases a cocher, listes et boites
    de dialogue suivent, quel que soit le theme du systeme."""
    app.setStyle("Fusion")
    palette = QPalette()
    for role, couleur in ((QPalette.Window, FOND), (QPalette.Base, SURFACE),
                          (QPalette.AlternateBase, FOND), (QPalette.Button, SURFACE),
                          (QPalette.Text, TEXTE), (QPalette.WindowText, TEXTE),
                          (QPalette.ButtonText, TEXTE), (QPalette.Highlight, SARCELLE),
                          (QPalette.HighlightedText, TEXTE), (QPalette.ToolTipBase, SURFACE),
                          (QPalette.ToolTipText, TEXTE), (QPalette.PlaceholderText, FAIBLE),
                          (QPalette.Link, CLAIR)):
        palette.setColor(role, QColor(couleur))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(FAIBLE))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(FAIBLE))
    app.setPalette(palette)
    app.setStyleSheet(STYLE.replace("FLECHE", fleche().replace(os.sep, "/")))


def fleche():
    """La fleche claire des listes deroulantes. Qt n'en a qu'une noire,
    invisible sur le fond sombre : on la dessine dans le dossier temporaire."""
    chemin = os.path.join(tempfile.gettempdir(), "padui-installeur-fleche.png")
    image = QPixmap(20, 12)
    image.fill(Qt.transparent)
    peintre = QPainter(image)
    peintre.setRenderHint(QPainter.Antialiasing)
    peintre.setPen(Qt.NoPen)
    peintre.setBrush(QColor(CLAIR))
    peintre.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(20, 0), QPointF(10, 12)]))
    peintre.end()
    image.save(chemin)
    return chemin


def depart(dossier):
    """Le dossier ou ouvrir un selecteur : celui donne s'il existe, sinon le
    dossier personnel. Sans dossier de depart, Qt reprend le dernier qu'il a
    garde, et ce souvenir s'abimait ("file:file:file:/...", un dossier qui
    n'existe plus) : le selecteur de GNOME refusait alors de s'ouvrir."""
    if dossier and os.path.isdir(dossier):
        return os.path.abspath(dossier)
    return os.path.expanduser("~")


def icone_oeil(barre):
    """Un oeil clair, barre ou non, dessine ici : les icones du theme du
    bureau manquent sous Windows et dans le paquet."""
    image = QPixmap(32, 32)
    image.fill(Qt.transparent)
    peintre = QPainter(image)
    peintre.setRenderHint(QPainter.Antialiasing)
    peintre.setPen(QPen(QColor(CLAIR), 2.4))
    contour = QPainterPath()
    contour.moveTo(3, 16)
    contour.quadTo(16, 3, 29, 16)
    contour.quadTo(16, 29, 3, 16)
    peintre.drawPath(contour)
    peintre.setBrush(QColor(CLAIR))
    peintre.drawEllipse(QPointF(16, 16), 4.5, 4.5)
    if barre:
        peintre.drawLine(QPointF(6, 27), QPointF(26, 5))
    peintre.end()
    return QIcon(image)


def ajouter_oeil(champ):
    """Un oeil au bout d'un champ de mot de passe : un clic montre ou cache."""
    action = QAction(icone_oeil(False), "Afficher le mot de passe", champ)

    def basculer():
        cache = champ.echoMode() == QLineEdit.Password
        champ.setEchoMode(QLineEdit.Normal if cache else QLineEdit.Password)
        action.setIcon(icone_oeil(cache))
        action.setToolTip("Cacher le mot de passe" if cache else "Afficher le mot de passe")
    action.triggered.connect(basculer)
    champ.addAction(action, QLineEdit.TrailingPosition)
    return action


# La fenetre "A propos" : auteur, contact et licences.
APROPOS = """
<h3 style="color:{or_}">PadUI {version}</h3>
<p>Édition de la guilde <b>La Lune Éternelle</b> : modifications et installateur par
<b>Xiom</b>.</p>
<p><b>Licences</b></p>
<ul>
<li><b>PadUI</b> 0.8.10 (<a style="color:{clair}" href="https://github.com/wdcyvk8v26-debug/PadUI-Public">PadUI-Public</a>)
et ses modifications : reprennent des fichiers d'interface du client Ryzom
(<a style="color:{clair}" href="https://github.com/ryzom/ryzomcore">RyzomCore</a>),
sous licence <a style="color:{clair}" href="https://www.gnu.org/licenses/agpl-3.0.html">GNU AGPL v3</a>.</li>
<li><b>Cartes détaillées</b> : Elke (planetmaker), licence
<a style="color:{clair}" href="https://creativecommons.org/licenses/by-sa/4.0/">CC-BY-SA 4.0</a>.</li>
<li><b>Qt / PySide6</b> : licence <a style="color:{clair}" href="https://www.gnu.org/licenses/lgpl-3.0.html">GNU LGPL v3</a>.</li>
</ul>
<p>Ryzom est une marque de Winch Gate Property Limited. Cet installateur n'est pas un produit officiel.</p>
"""


class Fenetre(QWidget):
    def __init__(self, paquet):
        super().__init__()
        self.paquet = paquet
        self.setWindowTitle(f"Installateur PadUI {paquet['version']}")
        racine = QVBoxLayout(self)
        # Compacte : la fenetre doit tenir sur un ecran 1080 a l'echelle 1,25
        # (Xft.dpi 120), barre des taches comprise.
        racine.setContentsMargins(8, 8, 8, 8)
        racine.setSpacing(4)

        # --- Bandeau d'en-tete
        entete = QFrame()
        entete.setObjectName("entete")
        # Le titre a gauche, le bouton Actualiser a droite, sur le bandeau.
        ligne_entete = QHBoxLayout(entete)
        ligne_entete.setContentsMargins(12, 4, 12, 4)
        bandeau = QVBoxLayout()
        bandeau.setSpacing(0)
        bandeau.setSpacing(2)
        titre = QLabel(f"PadUI {paquet['version']}")
        titre.setObjectName("titre")
        soustitre = QLabel("Installateur de l'interface PadUI pour Ryzom, édition de la guilde La Lune Éternelle")
        soustitre.setObjectName("soustitre")
        bandeau.addWidget(titre)
        bandeau.addWidget(soustitre)
        ligne_entete.addLayout(bandeau, 1)
        # Redemande a xiom.be s'il y a une nouvelle version, sans relancer.
        self.actualiser = QPushButton("Actualiser")
        self.actualiser.setToolTip("Vérifier s'il y a une nouvelle version de l'installateur")
        self.actualiser.clicked.connect(self._verifier_maj)
        self.actualiser.clicked.connect(self._verifier_textures)
        ligne_entete.addWidget(self.actualiser, 0, Qt.AlignVCenter)
        racine.addWidget(entete)

        # --- Mise a jour de l'installateur lui-meme (miseajour.py) : un bandeau
        # qui n'apparait que si xiom.be annonce une version plus recente.
        # Entoure d'or et pas plus large que son texte : il ne se confond pas
        # avec le bandeau du titre.
        self.bandeau_maj = QPushButton("")
        self.bandeau_maj.setObjectName("maj")
        self.bandeau_maj.setVisible(False)
        self.bandeau_maj.clicked.connect(self._mettre_a_jour_installateur)
        racine.addWidget(self.bandeau_maj, 0, Qt.AlignHCenter)
        self.manifeste = None
        self._verifier_maj()

        # --- Nouveautes : ce que chaque version corrige ou ajoute (cle
        # "nouveautes" de modules.json, la plus recente en tete). Cinq lignes
        # visibles, les plus anciennes en faisant defiler.
        if paquet.get("nouveautes"):
            nouveautes = QGroupBox("Nouveautés")
            cadre = QVBoxLayout(nouveautes)
            defilant = QScrollArea()
            defilant.setWidgetResizable(True)
            defilant.setFrameShape(QFrame.NoFrame)
            defilant.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            liste = QWidget()
            colonne = QVBoxLayout(liste)
            colonne.setContentsMargins(0, 0, 8, 0)
            colonne.setSpacing(2)
            for n in paquet["nouveautes"]:
                texte = QLabel(f'<b style="color:{OR}">{html.escape(n["version"])}</b>'
                               f' <span style="color:{FAIBLE}">{html.escape(n.get("date", ""))}</span>'
                               f' — {html.escape(n["texte"])}')
                texte.setWordWrap(True)
                colonne.addWidget(texte)
            colonne.addStretch(1)
            defilant.setWidget(liste)
            defilant.setFixedHeight(texte.fontMetrics().lineSpacing() * 5 + 6)
            # Un cran de molette (3 pas) = une ligne : par defaut, pres de 4.
            defilant.verticalScrollBar().setSingleStep(max(1, texte.fontMetrics().lineSpacing() // 3))
            cadre.addWidget(defilant)
            racine.addWidget(nouveautes)

        # --- Où installer
        jeu = QGroupBox("Ryzom")
        forme = QFormLayout(jeu)
        forme.setVerticalSpacing(4)
        forme.setContentsMargins(4, 4, 4, 4)
        ligne = QHBoxLayout()
        self.profil = QComboBox()
        self.profil.setMinimumWidth(420)
        for libelle, dossier in moteur.profils():
            self.profil.addItem(libelle, dossier)
        self.profil.currentIndexChanged.connect(self._profil_choisi)
        parcourir = QPushButton("Parcourir…")
        parcourir.clicked.connect(self._choisir_profil)
        ligne.addWidget(self.profil, 1)
        ligne.addWidget(parcourir)
        forme.addRow("Dossier du jeu :", ligne)
        self.perso = QComboBox()
        forme.addRow("Personnage :", self.perso)
        # La sauvegarde des fichiers du jeu, avant installation : une ligne ici
        # plutot qu'un cadre de plus.
        self.ligne_sauve = QWidget()
        ligne = QHBoxLayout(self.ligne_sauve)
        ligne.setContentsMargins(0, 0, 0, 0)
        # Le dossier choisi la derniere fois revient a chaque ouverture.
        self.sauvegarde = QLineEdit(QSettings("La Lune Eternelle", "PadUI-Installateur").value("sauvegarde", ""))
        self.sauvegarde.setPlaceholderText("Dossier où copier les fichiers remplacés (obligatoire)")
        choisir = QPushButton("Choisir…")
        choisir.clicked.connect(self._choisir_sauvegarde)
        ligne.addWidget(self.sauvegarde, 1)
        ligne.addWidget(choisir)
        forme.addRow("Sauvegarde :", self.ligne_sauve)
        # Parcourir et Choisir, l'un sous l'autre : la meme largeur.
        largeur = max(parcourir.sizeHint().width(), choisir.sizeHint().width())
        parcourir.setFixedWidth(largeur)
        choisir.setFixedWidth(largeur)
        racine.addWidget(jeu)

        # --- Modules : dans une zone qui defile, pour que la fenetre garde une
        # taille raisonnable quel que soit le nombre de modules.
        boite = QGroupBox("Modules à installer")
        cadre = QVBoxLayout(boite)
        defilant = QScrollArea()
        defilant.setWidgetResizable(True)
        defilant.setFrameShape(QFrame.NoFrame)
        defilant.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Hauteur souple : la liste prend la place qui reste, la fenetre tient
        # dans l'ecran (main() la borne a la hauteur utile).
        defilant.setMinimumHeight(90)
        liste = QWidget()
        colonne = QVBoxLayout(liste)
        colonne.setContentsMargins(0, 0, 8, 0)
        # Cases serrees : plus de modules visibles sans faire defiler.
        colonne.setSpacing(1)
        defilant.setWidget(liste)
        cadre.addWidget(defilant)
        self.cases, self.textes, self.noms = {}, {}, {}
        # Chaque case a un numero, dans l'ordre de la liste : plus simple pour
        # expliquer aux joueurs quoi cocher.
        numero = [0]

        def ajouter(nom, description):
            numero[0] += 1
            case = QCheckBox(f"{numero[0]}. {nom}")
            case.setChecked(True)
            case.setToolTip(description)
            texte = QLabel(description)
            texte.setWordWrap(True)
            # Une ligne au moins ; le retour a la ligne donne la hauteur des autres.
            texte.setMinimumHeight(texte.fontMetrics().lineSpacing())
            texte.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            texte.setContentsMargins(22, 0, 0, 2)
            texte.setObjectName("description")
            colonne.addWidget(case)
            colonne.addWidget(texte)
            return case

        def section(titre):
            etiquette = QLabel(titre)
            etiquette.setObjectName("section")
            colonne.addWidget(etiquette)

        # Les fenetres de PadUI, a la carte (composants.py), et sa refonte des
        # fenetres du jeu, en bloc.
        # Deux parties (demande de Ludo du 27/10) : l'interface PadUI (style,
        # fenetres, correctifs, curseur, cartes detaillees), puis les mods du
        # Mod Loader, les notres et ceux d'Atys Workshop ensemble.
        section("Interface PadUI")
        self.refonte = ajouter("Style PadUI des fenêtres",
                               "Chat, carte, inventaire, fenêtres Joueur et Cible, boussole et barre "
                               "d'actions redessinés par PadUI. Décochée : l'interface d'origine du jeu, "
                               "avec seulement les fenêtres PadUI cochées ci-dessous et ses réglages.")
        self.refonte.toggled.connect(self._mode)
        colonne.addWidget(self._choix_police())
        self.fenetres = {}
        textes_joints = {JOINTS[m["id"]]: m["texte"] for m in paquet["modules"] if m["id"] in JOINTS}
        for c in composants.COMPOSANTS:
            if c["id"] in FENETRES_INTEGREES:
                continue
            texte = textes_joints.get(c["id"], c["texte"]) \
                + ("" if c["sans_refonte"] else " Demande le style PadUI des fenêtres.")
            self.fenetres[c["id"]] = ajouter(c["nom"], texte)
            self.fenetres[c["id"]].toggled.connect(self._mode)
        par_id = {m["id"]: m for m in paquet["modules"]}
        interface = [m for m in paquet["modules"] if m["id"] in INTERFACE]
        mods = [m for m in paquet["modules"] if m["id"] not in INTERFACE]
        # Les cases : une par module, sauf les groupes (une case partagee par
        # leurs modules : self.cases[membre] est la case du groupe).
        self.uniques = {}
        for m in interface + [None] + mods:
            if m is None:
                section("Mods")
                continue
            if m["id"] in JOINTS or m["id"] in AUTOMATIQUES or m["id"] in INTEGRES or m["id"] == MENU_LUNE:
                continue
            if m.get("obligatoire"):
                # PadUI lui-meme : pas de case (toujours installe), a sa place
                # le choix du curseur de la carte.
                etiquette = QLabel("Curseur du joueur sur la carte :")
                etiquette.setContentsMargins(4, 4, 0, 0)
                colonne.addWidget(etiquette)
                colonne.addWidget(self._choix_curseur(paquet))
                continue
            groupe = GROUPE_DE.get(m["id"])
            if groupe and groupe in self.uniques:
                self.cases[m["id"]] = self.uniques[groupe]
                continue
            if groupe:
                nom, membres = GROUPES[groupe]
                texte = "\n".join(f"• {par_id[i]['nom']} : {par_id[i]['texte']}" for i in membres if i in par_id)
            else:
                nom, membres, texte = m["nom"], (m["id"],), m["texte"]
            case = ajouter(nom, texte)
            if m["id"] == "textures":
                colonne.addWidget(self._choix_textures())
            cle = groupe or m["id"]
            self.uniques[cle] = case
            self.cases[m["id"]] = case
            self.textes[cle] = texte
            # Le nom avec son numero (la case le reprend quand elle change).
            self.noms[cle] = case.text()
        racine.addWidget(boite, 1)
        self.boites = (boite, self.ligne_sauve)

        # --- Mise a jour des drapeaux seule : le dernier releve de
        # xiom.be/forage et les drapeaux du moment, sans reinstaller.
        self.maj = QCheckBox("Seulement récupérer les nouveaux drapeaux (forage, rois, nommés)")
        self.aide_maj = ("Télécharge le dernier relevé de xiom.be/forage et les derniers drapeaux "
                         "partagés par Xiom, puis retrie les drapeaux du personnage, sans toucher "
                         "au reste du PadUI ni demander de sauvegarde.")
        self.maj.setToolTip(self.aide_maj)
        self.maj.toggled.connect(self._mode)
        # Le releve et les drapeaux sont derriere le mot de passe de la page
        # padui : retenu sur cet ordinateur une fois accepte.
        self.mdp = QLineEdit(QSettings("La Lune Eternelle", "PadUI-Installateur").value("mdp", ""))
        self.mdp.setEchoMode(QLineEdit.Password)
        ajouter_oeil(self.mdp)
        self.mdp.setPlaceholderText("Ton code personnel")
        ligne = QHBoxLayout()
        ligne.addWidget(self.maj)
        ligne.addWidget(self.mdp, 1)
        racine.addLayout(ligne)
        explication = QLabel("À cocher quand de nouveaux drapeaux ont été déposés par les dev "
                             "sur xiom.be/padui/deposer.php.")
        explication.setObjectName("description")
        explication.setWordWrap(True)
        explication.setContentsMargins(22, 0, 0, 0)
        racine.addWidget(explication)

        # --- Actions
        ligne = QHBoxLayout()
        restaurer = QPushButton("Restaurer une sauvegarde…")
        restaurer.clicked.connect(self._restaurer)
        self.bouton = QPushButton("Sauvegarder puis installer")
        self.bouton.setDefault(True)
        self.bouton.setObjectName("principal")
        self.bouton.clicked.connect(self._installer)
        apropos = QPushButton("À propos…")
        apropos.clicked.connect(self._apropos)
        # New textures online: a yellow line next to the button, and the
        # button ringed in yellow (_verifier_textures)
        self.note_textures = QLabel("")
        self.note_textures.setObjectName("nouvelles")
        self.note_textures.setVisible(False)
        self._textures_en_ligne = []
        self._demande_textures = 0
        ligne.addWidget(restaurer)
        ligne.addWidget(apropos)
        ligne.addStretch(1)
        ligne.addWidget(self.note_textures)
        ligne.addWidget(self.bouton)
        racine.addLayout(ligne)
        # Le journal : trois lignes visibles, le reste defile.
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setFixedHeight(self.journal.fontMetrics().lineSpacing() * 2 + 10)
        racine.addWidget(self.journal)

        self._profil_choisi()
        self._apercu()
        self._mode()
        if not self.profil.count():
            self._ecrire("Aucun dossier du jeu trouvé : choisis-le avec « Parcourir… ».")

    # ------------------------------------------------------------ actions

    def _ecrire(self, texte):
        self.journal.appendPlainText(texte)

    def _profil_choisi(self, *_):
        """Un dossier du jeu choisi : les cases prennent l'état de ce qui y est
        installé. Première installation : tout coché. Déjà installé : seulement
        ce qui y est, les nouveautés restent décochées."""
        if not hasattr(self, "bouton"):
            return
        etat = moteur.etat_installe(self.paquet, self.profil.currentData())
        if etat is None:
            self.refonte.setChecked(True)
            for case in list(self.fenetres.values()) + list(self.cases.values()):
                case.setChecked(True)
            # Sauf les textures : 1 Go a telecharger, seulement si on le veut.
            if "textures" in self.cases:
                self.cases["textures"].setChecked(False)
            # No textures here: a mark left by another game folder goes
            self._verifier_textures()
        else:
            modules, fenetres, refonte = etat
            self.refonte.setChecked(refonte)
            for ident, case in self.fenetres.items():
                case.setChecked(ident in fenetres)
            # Un groupe est coche si l'un de ses modules est installe.
            obligatoires = {m["id"] for m in self.paquet["modules"] if m.get("obligatoire")}
            for cle, case in self.uniques.items():
                if cle not in obligatoires:
                    membres = GROUPES[cle][1] if cle in GROUPES else (cle,)
                    case.setChecked(any(i in modules for i in membres))
            self._ecrire("Cases cochées d'après ce qui est déjà installé dans ce dossier du jeu.")
            self._textures_du_profil()
        # Les modules ajoutes depuis la derniere installation : en or, NOUVEAU.
        nouveaux = moteur.nouveaux(self.paquet, self.profil.currentData()) if etat is not None else set()
        # Les modules mis a jour depuis : "★ màj" en or, sans gras (une case Qt
        # n'a qu'une couleur de texte : toute la ligne prend l'or).
        majs = moteur.mis_a_jour(self.paquet, self.profil.currentData()) if etat is not None else set()
        # Un groupe prend la marque de l'un de ses modules.
        nouveaux = {GROUPE_DE.get(i, i) for i in nouveaux}
        majs = {GROUPE_DE.get(i, i) for i in majs} - nouveaux
        for ident, case in self.uniques.items():
            neuf = ident in nouveaux
            case.setText(self.noms[ident] + ("   ★ NOUVEAU" if neuf else ("   ★ màj" if ident in majs else "")))
            case.setStyleSheet(f"QCheckBox {{ color: {OR}; font-weight: bold; }}" if neuf
                               else (f"QCheckBox {{ color: {OR}; }}" if ident in majs else ""))
        if nouveaux & set(self.uniques):
            self._ecrire("Nouveau depuis ta dernière installation : "
                         + ", ".join(self.noms[i] for i in self.uniques if i in nouveaux) + ".")
        if majs & set(self.uniques):
            self._ecrire("Mis à jour depuis ta dernière installation : "
                         + ", ".join(self.noms[i] for i in self.uniques if i in majs) + ".")
        self._profil_change()

    def _textures_du_profil(self):
        """La liste des textures : le jeu installe dans ce profil, ou celui
        choisi depuis dans le jeu (Menu de la Lune), a appliquer."""
        if "textures" not in self.cases or not hasattr(self, "jeu_textures"):
            return
        profil = self.profil.currentData()
        # Un event du jeu a commence ou fini depuis : ses textures de cote ou en jeu.
        if profil:
            moteur.synchroniser_event(profil, self._ecrire)
        fiche = moteur.fiche_textures(profil) if profil else None
        if fiche and fiche.get("jeu") in moteur.JEUX_TEXTURES:
            self.jeu_textures.setCurrentIndex(self.jeu_textures.findData(fiche["jeu"]))
        choix = moteur.choix_textures_a_appliquer(profil)
        if choix:
            jeu = {1: "origine", 2: "hd", 3: "creatif"}[choix]
            self.cases["textures"].setChecked(True)
            self.jeu_textures.setCurrentIndex(self.jeu_textures.findData(jeu))
            self._ecrire(f"Textures choisies dans le jeu : {moteur.JEUX_TEXTURES[jeu]}. "
                         "Clique « Sauvegarder puis installer » pour les mettre en place.")
        self._verifier_textures()

    def _verifier_textures(self, *_):
        """Demande à xiom.be, sans bloquer la fenêtre, si des textures plus
        récentes que celles de ce dossier du jeu sont en ligne (11/11/2026).
        Hors ligne ou site muet : rien n'est signalé."""
        if not hasattr(self, "note_textures") or "textures" not in self.cases:
            return
        profil = self.profil.currentData()
        adresse = next((m.get("textures") for m in self.paquet["modules"] if m["id"] == "textures"), None)
        if not profil or not adresse or moteur.fiche_textures(profil) is None:
            self._marquer_textures([])
            return
        self._demande_textures += 1
        demande = self._demande_textures
        resultat = {}

        def chercher():
            try:
                resultat["p"] = moteur.textures_nouvelles(moteur.manifeste_textures(adresse), profil)
            except (moteur.Erreur, OSError, KeyError, TypeError, ValueError):
                resultat["p"] = None
        fil = threading.Thread(target=chercher, daemon=True)
        fil.start()

        def attendre():
            if fil.is_alive():
                return
            minuterie.stop()
            # Another game folder chosen meanwhile: its own request answers
            if demande != self._demande_textures or profil != self.profil.currentData():
                return
            paquets = resultat.get("p")
            if paquets is None:
                return
            self._marquer_textures(paquets)
            if paquets:
                mo = sum(p["taille"] for p in paquets) / 1e6
                self._ecrire(f"Nouvelles textures en ligne : {len(paquets)} paquet(s), {mo:.0f} Mo à "
                             "télécharger. Clique « Sauvegarder puis installer » pour les mettre en place.")
        minuterie = QTimer(self)
        minuterie.timeout.connect(attendre)
        minuterie.start(300)

    def _marquer_textures(self, paquets):
        """« Nouvelles textures » en jaune à côté du bouton, le bouton entouré
        de jaune et la case des textures cochée, quand `paquets` (en ligne,
        plus récents que ceux du dossier du jeu) n'est pas vide. Pas en
        « Récupérer les drapeaux » : ce bouton-là ne pose pas les textures."""
        self._textures_en_ligne = paquets
        nouvelles = bool(paquets) and not self.maj.isChecked()
        self.bouton.setProperty("nouvelles", nouvelles)
        self.bouton.style().unpolish(self.bouton)
        self.bouton.style().polish(self.bouton)
        mo = sum(p["taille"] for p in paquets) / 1e6
        self.note_textures.setText(f"★ Nouvelles textures ({mo:.0f} Mo)")
        self.note_textures.setToolTip("De nouvelles textures sont en ligne sur xiom.be : clique "
                                      "« Sauvegarder puis installer » pour les télécharger et les "
                                      "mettre en place. Les autres réglages ne changent pas.")
        self.note_textures.setVisible(nouvelles)
        case = self.cases["textures"]
        texte = case.text().replace(SUFFIXE_TEXTURES, "")
        case.setText(texte + (SUFFIXE_TEXTURES if nouvelles else ""))
        if nouvelles:
            case.setChecked(True)
            case.setStyleSheet(f"QCheckBox {{ color: {JAUNE}; font-weight: bold; }}")
        elif case.styleSheet() == f"QCheckBox {{ color: {JAUNE}; font-weight: bold; }}":
            case.setStyleSheet("")

    def _profil_change(self, *_):
        self.perso.clear()
        dossier = self.profil.currentData()
        for p in moteur.personnages(dossier) if dossier else []:
            self.perso.addItem(p, p)
        self._mode()

    def _mode(self, *_):
        # Appelee aussi pendant la construction de la fenetre, avant le bouton.
        if not hasattr(self, "bouton"):
            return
        # Premiere installation (ni la carte ni Forage de la Lune dans ce
        # profil) : rien a mettre a jour, la case est grisee.
        installe = moteur.deja_installe(self.profil.currentData())
        if not installe and self.maj.isChecked():
            self.maj.setChecked(False)
        self.maj.setEnabled(installe)
        self.maj.setToolTip(self.aide_maj if installe else
                            "Première installation : installe d'abord PadUI, la récupération des drapeaux "
                            "viendra ensuite.")
        maj = self.maj.isChecked()
        for b in self.boites:
            b.setEnabled(not maj)
        self.bouton.setText("Récupérer les drapeaux" if maj else "Sauvegarder puis installer")
        if hasattr(self, "note_textures"):
            self._marquer_textures(self._textures_en_ligne)
        self.mdp.setVisible(maj)
        self.perso.setEnabled(True)
        self._dependances()

    def _dependances(self):
        """Sans la refonte, les fenêtres et les modules qui la demandent sont
        décochés et grisés ; un module qui modifie une fenêtre décochée aussi."""
        refonte = self.refonte.isChecked()
        for c in composants.COMPOSANTS:
            if c["id"] in FENETRES_INTEGREES:
                continue
            case = self.fenetres[c["id"]]
            possible = refonte or c["sans_refonte"]
            if not possible:
                case.setChecked(False)
            case.setEnabled(possible)
        # Une case de groupe reste possible tant que l'un de ses modules l'est.
        possibles = {}
        for m in self.paquet["modules"]:
            if (m.get("obligatoire") or m["id"] == "forage" or m["id"] in JOINTS or m["id"] in AUTOMATIQUES
                    or m["id"] in INTEGRES or m["id"] == MENU_LUNE):
                continue
            cle = GROUPE_DE.get(m["id"], m["id"])
            possibles[cle] = possibles.get(cle, False) or self._possible(m)
        for cle, possible in possibles.items():
            case = self.uniques[cle]
            if not possible:
                case.setChecked(False)
            case.setEnabled(possible)

    def _possible(self, m):
        """Le module peut-il s'installer avec la refonte et les fenêtres cochées ?"""
        return (self.refonte.isChecked() or not m.get("refonte")) \
            and all(self.fenetres[f].isChecked() for f in m.get("fenetres", []))

    def _choix(self):
        """(modules, fenêtres, refonte) cochés."""
        par_id = {m["id"]: m for m in self.paquet["modules"]}
        modules = [i for i, c in self.cases.items() if c.isChecked() and self._possible(par_id[i])]
        for i in INTEGRES:
            if i in par_id and self._possible(par_id[i]) and (i != "carte" or self.perso.currentData()):
                modules.append(i)
        for auto, avec in AUTOMATIQUES.items():
            if auto in par_id and (avec is None or any(i in modules for i in avec)):
                modules.append(auto)
        if MENU_LUNE in par_id and any(i in moteur.MODS_LUNE or i in moteur.MODS_ATYS for i in modules):
            modules.append(MENU_LUNE)
        fenetres = [i for i, c in self.fenetres.items() if c.isChecked()]
        if self.refonte.isChecked():
            fenetres += [c["id"] for c in composants.COMPOSANTS if c["id"] in FENETRES_INTEGREES]
        return (modules + [i for i, f in JOINTS.items() if self.fenetres[f].isChecked()],
                fenetres, self.refonte.isChecked())

    def _choisir_profil(self):
        dossier = QFileDialog.getExistingDirectory(
            self, "Dossier du jeu Ryzom (celui qui contient user et save)",
            depart(self.profil.currentData()))
        if dossier:
            if os.path.basename(dossier) == "user":
                dossier = os.path.dirname(dossier)
            self.profil.addItem(dossier, dossier)
            self.profil.setCurrentIndex(self.profil.count() - 1)

    def _choisir_sauvegarde(self):
        dossier = QFileDialog.getExistingDirectory(self, "Où sauvegarder les fichiers du jeu ?",
                                                   depart(self.sauvegarde.text().strip()))
        if dossier:
            self.sauvegarde.setText(dossier)
            QSettings("La Lune Eternelle", "PadUI-Installateur").setValue("sauvegarde", dossier)

    def _choix_police(self):
        """La taille du texte de l'interface, sous la case du style PadUI ;
        retenue sur cet ordinateur."""
        boite = QWidget()
        ligne = QHBoxLayout(boite)
        ligne.setContentsMargins(24, 0, 0, 6)
        self.police = QComboBox()
        for valeur, nom in moteur.POLICES.items():
            self.police.addItem(nom, valeur)
        reglages = QSettings("La Lune Eternelle", "PadUI-Installateur")
        try:
            gardee = int(reglages.value("police", 0))
        except (TypeError, ValueError):
            gardee = 0
        self.police.setCurrentIndex(max(0, self.police.findData(gardee)))
        self.police.currentIndexChanged.connect(
            lambda *_: reglages.setValue("police", self.police.currentData()))
        self.police.setToolTip("Ajoute ou retire des points à la taille de tous les textes de l'interface "
                               "installée. Pour changer, réinstalle puis relance le jeu.")
        ligne.addWidget(QLabel("Taille du texte :"))
        ligne.addWidget(self.police)
        ligne.addStretch(1)
        return boite

    def _choix_textures(self):
        """HD seules, HD + creatif, ou Origine (les HD gardees de cote), sous
        la case des textures ; retenu sur cet ordinateur."""
        boite = QWidget()
        ligne = QHBoxLayout(boite)
        ligne.setContentsMargins(24, 0, 0, 6)
        self.jeu_textures = QComboBox()
        for valeur, nom in moteur.JEUX_TEXTURES.items():
            self.jeu_textures.addItem(nom, valeur)
        reglages = QSettings("La Lune Eternelle", "PadUI-Installateur")
        self.jeu_textures.setCurrentIndex(max(0, self.jeu_textures.findData(reglages.value("textures", "hd"))))
        self.jeu_textures.currentIndexChanged.connect(
            lambda *_: reglages.setValue("textures", self.jeu_textures.currentData()))
        self.jeu_textures.setToolTip("HD : les textures du jeu deux fois plus fines. HD + créatif : en plus, "
                                     "des plantes, sols et bâtiments repeints par une IA. Origine : les textures "
                                     "du jeu, les HD gardées de côté pour y revenir sans retélécharger. "
                                     "Aussi au choix dans le jeu : Menu de la Lune, Textures du jeu.")
        ligne.addWidget(QLabel("Textures :"))
        ligne.addWidget(self.jeu_textures)
        ligne.addStretch(1)
        return boite

    def _choix_curseur(self, paquet):
        """La couleur et la taille du curseur de la carte."""
        boite = QWidget()
        ligne = QHBoxLayout(boite)
        ligne.setContentsMargins(24, 0, 0, 6)
        self.couleur = QComboBox()
        for c in paquet["curseur"]["couleurs"]:
            self.couleur.addItem(COULEURS.get(c, c), c)
        self.taille = QComboBox()
        for t in paquet["curseur"]["tailles"]:
            self.taille.addItem(TAILLES.get(t, t), t)
        # Le dernier choix est retenu sur cet ordinateur, comme la taille du
        # texte : une mise a jour remettait le curseur par defaut.
        defaut = paquet["curseur"]["defaut"]
        reglages = QSettings("La Lune Eternelle", "PadUI-Installateur")
        couleur = self.couleur.findData(reglages.value("curseur_couleur", defaut[0]))
        taille = self.taille.findData(reglages.value("curseur_taille", defaut[1]))
        self.couleur.setCurrentIndex(couleur if couleur >= 0 else self.couleur.findData(defaut[0]))
        self.taille.setCurrentIndex(taille if taille >= 0 else self.taille.findData(defaut[1]))
        self.couleur.currentIndexChanged.connect(self._apercu)
        self.taille.currentIndexChanged.connect(self._apercu)
        self.couleur.currentIndexChanged.connect(
            lambda *_: reglages.setValue("curseur_couleur", self.couleur.currentData()))
        self.taille.currentIndexChanged.connect(
            lambda *_: reglages.setValue("curseur_taille", self.taille.currentData()))
        self.image = QLabel()
        self.image.setFixedSize(32, 32)
        self.image.setScaledContents(True)
        self.image.setStyleSheet("background: #5a7850; border: 1px solid #333; border-radius: 6px;")
        ligne.addWidget(QLabel("Couleur :"))
        ligne.addWidget(self.couleur)
        ligne.addWidget(QLabel("Taille :"))
        ligne.addWidget(self.taille)
        ligne.addStretch(1)
        ligne.addWidget(self.image)
        return boite

    def _apercu(self, *_):
        actif = True
        for w in (self.couleur, self.taille):
            w.setEnabled(actif)
        image = os.path.join(self.paquet["dossier"], "curseurs",
                             f"{self.couleur.currentData()}_{self.taille.currentData()}.png")
        self.image.setPixmap(QPixmap(image) if actif else QPixmap())

    def _installer(self):
        profil = self.profil.currentData()
        if not profil:
            QMessageBox.warning(self, "Installateur PadUI", "Choisis d'abord le dossier du jeu.")
            return
        if moteur.ryzom_lance():
            QMessageBox.warning(self, "Installateur PadUI",
                                "Ryzom est lancé : ferme-le d'abord, sinon il réécrira ses fichiers en quittant.")
            return
        if self.maj.isChecked():
            return self._mettre_a_jour(profil)
        # Les deux dossiers sont verifies avant tout telechargement.
        try:
            moteur.verifier_sauvegarde(profil, self.sauvegarde.text().strip())
        except moteur.Erreur as e:
            QMessageBox.warning(self, "Installateur PadUI", str(e))
            return
        # Un dossier tape a la main est garde aussi.
        QSettings("La Lune Eternelle", "PadUI-Installateur").setValue("sauvegarde", self.sauvegarde.text().strip())
        modules, fenetres, refonte = self._choix()
        # Les cartes se telechargent : une fenetre de progression, qu'on peut
        # annuler. Le telechargement se fait par morceaux et laisse la main a
        # Qt entre deux, la fenetre reste donc vivante.
        attente = None
        if "cartes" in modules:
            attente = QProgressDialog("Téléchargement des cartes…", "Annuler", 0, 1000, self)
            attente.setWindowTitle("Installateur PadUI")
            attente.setWindowModality(Qt.WindowModal)
            attente.setMinimumDuration(0)

        def progression(nom, recus, total):
            attente.setLabelText(f"Téléchargement des cartes : {nom}\n"
                                 f"{recus / 1e6:.0f} / {total / 1e6:.0f} Mo")
            attente.setValue(int(1000 * recus / max(1, total)))
            QApplication.processEvents()
            return not attente.wasCanceled()

        try:
            fichiers = moteur.fabriquer(self.paquet, modules,
                                        [self.couleur.currentData(), self.taille.currentData()],
                                        profil, self.perso.currentData(), progression,
                                        fenetres=fenetres, refonte=refonte,
                                        police=self.police.currentData())
            if attente:
                attente.close()
            sauvegarde = moteur.installer(fichiers, profil, self.sauvegarde.text().strip(), self._ecrire)
        except (moteur.Erreur, OSError) as e:
            if attente:
                attente.close()
            self._ecrire(f"Erreur : {e}")
            QMessageBox.critical(self, "Installateur PadUI", str(e))
            return
        # La case de mise a jour devient possible.
        self._mode()
        # Les textures, apres PadUI : leur propre chemin (gros paquets sur
        # disque, sans sauvegarde : elles ne remplacent aucun fichier du jeu).
        try:
            if "textures" in modules:
                self._installer_textures(profil)
            elif moteur.fiche_textures(profil) is not None:
                moteur.retirer_textures(profil, self._ecrire)
            # Le choix fait dans le jeu est pris en compte : il ne sera pas
            # repropose.
            moteur.noter_choix_textures(profil)
        except (moteur.Erreur, OSError) as e:
            self._ecrire(f"Erreur : {e}")
            QMessageBox.critical(self, "Installateur PadUI", f"PadUI est installé, mais pas les textures :\n\n{e}")
            return
        self._verifier_textures()
        QMessageBox.information(self, "Installateur PadUI",
                                f"PadUI est installé. Relance Ryzom.\n\nLes fichiers d'avant sont dans :\n{sauvegarde}")

    def _installer_textures(self, profil):
        attente = QProgressDialog("Textures HD…", "Annuler", 0, 1000, self)
        attente.setWindowTitle("Installateur PadUI")
        attente.setWindowModality(Qt.WindowModal)
        attente.setMinimumDuration(0)

        def progression(texte, fait, total):
            attente.setLabelText(texte)
            attente.setValue(int(1000 * fait / max(1, total)))
            QApplication.processEvents()
            return not attente.wasCanceled()
        try:
            par_id = {m["id"]: m for m in self.paquet["modules"]}
            moteur.installer_textures(par_id["textures"], profil, self.jeu_textures.currentData(),
                                      progression, self._ecrire)
        finally:
            attente.close()

    def _mettre_a_jour(self, profil):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            date, forage, mobs = moteur.mettre_a_jour_drapeaux(self.paquet, profil, self.perso.currentData(),
                                                               self.mdp.text().strip())
        except (moteur.Erreur, OSError) as e:
            QApplication.restoreOverrideCursor()
            self._ecrire(f"Erreur : {e}")
            QMessageBox.critical(self, "Installateur PadUI", str(e))
            return
        QApplication.restoreOverrideCursor()
        QSettings("La Lune Eternelle", "PadUI-Installateur").setValue("mdp", self.mdp.text().strip())
        # forage est None quand seul le mod Forage de la Lune est installe.
        detail = (f"{forage} drapeaux de forage, {mobs} de rois et nommés."
                  if forage is not None else "Forage de la Lune à jour.")
        self._ecrire(f"Mis à jour avec le relevé du {date} : {detail}")
        QMessageBox.information(self, "Installateur PadUI",
                                f"Mis à jour avec le relevé du {date}.\n{detail}\n\nRelance Ryzom.")

    def _verifier_maj(self):
        """Demande à xiom.be, sans bloquer la fenêtre, s'il y a plus récent."""
        resultat = {}
        # Une seule verification a la fois : le bouton attend la reponse.
        self.actualiser.setEnabled(False)

        def chercher():
            resultat["m"] = miseajour.verifier(self.paquet, moteur._contexte_tls())
        fil = threading.Thread(target=chercher, daemon=True)
        fil.start()

        def attendre():
            if fil.is_alive():
                return
            minuterie.stop()
            self.actualiser.setEnabled(True)
            self.manifeste = resultat.get("m")
            if self.manifeste:
                self.bandeau_maj.setText("Nouvelle version : cliquer pour mettre à jour")
                self.bandeau_maj.setVisible(True)
        minuterie = QTimer(self)
        minuterie.timeout.connect(attendre)
        minuterie.start(300)

    def _demander_mdp(self, message=""):
        """Le mot de passe, demandé au joueur ; vide s'il annule. Une petite
        fenêtre à nous plutôt que QInputDialog : elle a l'oeil."""
        boite = QDialog(self)
        boite.setWindowTitle("Mise à jour de l'installateur")
        colonne = QVBoxLayout(boite)
        texte = QLabel((message + "\n\n" if message else "")
                       + "Ton code personnel :")
        texte.setWordWrap(True)
        champ = QLineEdit()
        champ.setEchoMode(QLineEdit.Password)
        ajouter_oeil(champ)
        boutons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        boutons.accepted.connect(boite.accept)
        boutons.rejected.connect(boite.reject)
        for w in (texte, champ, boutons):
            colonne.addWidget(w)
        boite.setMinimumWidth(420)
        return champ.text().strip() if boite.exec() == QDialog.Accepted else ""

    def _mettre_a_jour_installateur(self, mdp=""):
        # Ajout (23/11, Ludo) : la mise a jour enchaine l'installation de PadUI
        # (redemarrage puis « Sauvegarder puis installer » tout seul, voir
        # installer_apres_maj). Ryzom doit donc etre ferme avant de telecharger,
        # pas apres.
        if moteur.ryzom_lance():
            QMessageBox.warning(self, "Installateur PadUI",
                                "Ryzom est lancé : ferme-le d'abord. La mise à jour installe PadUI juste après.")
            return
        # Le mot de passe garde sur cet ordinateur d'abord ; s'il est refuse
        # (un ancien), on le redemande au lieu de s'arreter sur l'erreur.
        mdp = mdp or self.mdp.text().strip() or self._demander_mdp()
        if not mdp:
            return
        attente = QProgressDialog("Téléchargement de la mise à jour…", "Annuler", 0, 1000, self)
        attente.setWindowTitle("Installateur PadUI")
        attente.setWindowModality(Qt.WindowModal)
        attente.setMinimumDuration(0)

        def avancement(recus, total):
            attente.setLabelText(f"Téléchargement de la mise à jour\n{recus / 1e6:.0f} / {total / 1e6:.0f} Mo")
            attente.setValue(int(1000 * recus / max(1, total)))
            QApplication.processEvents()
            return not attente.wasCanceled()
        try:
            archive = miseajour.telecharger(self.manifeste, mdp, moteur._contexte_tls(), avancement=avancement)
            attente.setLabelText("Installation de la mise à jour…")
            QApplication.processEvents()
            message = miseajour.installer(archive)
        except miseajour.MotDePasseRefuse as e:
            attente.close()
            nouveau = self._demander_mdp(str(e))
            if nouveau:
                self._mettre_a_jour_installateur(nouveau)
            return
        except (miseajour.ErreurMaj, OSError) as e:
            attente.close()
            self._ecrire(f"Erreur : {e}")
            QMessageBox.critical(self, "Installateur PadUI", str(e))
            return
        attente.close()
        reglages = QSettings("La Lune Eternelle", "PadUI-Installateur")
        reglages.setValue("mdp", mdp)
        self.mdp.setText(mdp)
        # Le dossier du jeu a installer au redemarrage (installer_apres_maj).
        profil = self.profil.currentData()
        if profil:
            reglages.setValue(APRES_MAJ, profil)
            reglages.sync()
        QMessageBox.information(self, "Installateur PadUI", message + (
            "\n\nL'installateur va redémarrer puis installer PadUI." if profil
            else "\n\nL'installateur va redémarrer."))
        if miseajour.relancer():
            self.garder_place()
            QApplication.quit()
        else:
            reglages.remove(APRES_MAJ)

    def installer_apres_maj(self):
        """Juste après une mise à jour de l'installateur (23/11) : « Sauvegarder
        puis installer » tout seul, dans le dossier du jeu d'avant, avec les
        cases cochées d'après ce qui y est installé. Une seule fois : la note
        est effacée avant, même si l'installation échoue."""
        reglages = QSettings("La Lune Eternelle", "PadUI-Installateur")
        profil = reglages.value(APRES_MAJ, "")
        if not profil:
            return
        reglages.remove(APRES_MAJ)
        reglages.sync()
        i = self.profil.findData(profil)
        if i < 0:
            self.profil.addItem(profil, profil)
            i = self.profil.count() - 1
        self.profil.setCurrentIndex(i)
        if self.maj.isChecked():
            self.maj.setChecked(False)
        self._ecrire("Installateur mis à jour : installation de PadUI.")
        self._installer()

    def garder_place(self):
        """La place et la taille de la fenêtre, écran compris : la prochaine
        ouverture la remet là (main)."""
        QSettings("La Lune Eternelle", "PadUI-Installateur").setValue("geometrie", self.saveGeometry())

    def closeEvent(self, evenement):
        self.garder_place()
        # Windows : la mise a jour qui attend se met en place a la fermeture.
        miseajour.poser_a_la_fermeture()
        super().closeEvent(evenement)

    def _apropos(self):
        QMessageBox.about(self, "À propos de l'installateur PadUI", APROPOS.format(
            version=self.paquet["version"], clair=CLAIR, or_=OR))

    def _restaurer(self):
        dossier = QFileDialog.getExistingDirectory(self, "Sauvegarde à restaurer (padui-sauvegarde_…)",
                                                   depart(self.sauvegarde.text().strip()))
        if not dossier:
            return
        if moteur.ryzom_lance():
            QMessageBox.warning(self, "Installateur PadUI", "Ryzom est lancé : ferme-le d'abord.")
            return
        try:
            moteur.restaurer(dossier, self._ecrire)
        except (moteur.Erreur, OSError) as e:
            QMessageBox.critical(self, "Installateur PadUI", str(e))
            return
        QMessageBox.information(self, "Installateur PadUI", "Les fichiers d'avant sont remis.")


def verifier():
    """--verifie : fabrique tous les modules dans un dossier jetable, sans
    fenetre. Sert a controler un executable (sous Wine, dans une CI)."""
    import tempfile
    paquet = moteur.charger_paquet()
    # Sans la carte (elle demande un personnage), ni les cartes (elles se
    # telechargent : la verification doit marcher sans reseau), ni le forage
    # (il demande le Mod Loader dans le profil).
    ids = [m["id"] for m in paquet["modules"]
           if not m.get("obligatoire") and m["id"] not in ("carte", "cartes")
           and m["id"] not in moteur.MODS_ATYS and m["id"] not in moteur.MODS_LUNE]
    fichiers = moteur.fabriquer(paquet, ids, paquet["curseur"]["defaut"])
    # Et sans la refonte : les fenetres qui se greffent sur l'interface d'origine.
    sans = moteur.fabriquer(paquet, [m["id"] for m in paquet["modules"] if m["id"] in ids and
                                     not m.get("refonte")], None,
                            fenetres=[c["id"] for c in composants.COMPOSANTS if c["sans_refonte"]], refonte=False)
    with tempfile.TemporaryDirectory() as tmp:
        for i, lot in enumerate((fichiers, sans)):
            profil = os.path.join(tmp, str(i))
            sauvegarde = moteur.installer(lot, profil, os.path.join(tmp, f"sauve{i}"), journal=lambda m: None)
            moteur.restaurer(sauvegarde, journal=lambda m: None)
    print(f"PadUI {paquet['version']} : {len(paquet['modules'])} modules, "
          f"{len(fichiers)} fichiers fabriques avec la refonte, {len(sans)} sans, installes puis restaures. OK")
    return 0


def main():
    if "--verifie" in sys.argv:
        return verifier()
    # Sous Linux, le selecteur de dossier du bureau (GNOME, KDE) par le
    # portail, plutot que celui de Qt, en anglais et date.
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")
        # Sous Wayland, une fenetre ne choisit pas sa place : GNOME la pose ou
        # il veut. Par XWayland (xcb), la place demandee est respectee -- la
        # fenetre s'ouvre au milieu de l'ecran. Sans X, Wayland quand meme.
        if os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")
    app = QApplication(sys.argv)
    # Les textes propres a Qt (OK, Annuler, Oui, Non...) en francais.
    traduction = QTranslator(app)
    if traduction.load(QLocale(QLocale.French), "qtbase", "_",
                       QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(traduction)
    theme(app)
    try:
        paquet = moteur.charger_paquet()
    except (OSError, ValueError) as e:
        QMessageBox.critical(None, "Installateur PadUI", f"Paquet introuvable : {e}")
        return 1
    # Range dans le dossier user du jeu, l'installateur masque PadUI.
    jeu = moteur.dans_le_jeu()
    if jeu:
        QMessageBox.critical(None, "Installateur PadUI",
                             "L'installateur est rangé dans le dossier du jeu :\n"
                             f"{jeu}\n\n"
                             "Ryzom lit tout ce qui s'y trouve et charge alors les copies de "
                             "l'installateur à la place de PadUI.\n\n"
                             "Ferme Ryzom, déplace le dossier de l'installateur ailleurs "
                             "(Bureau, Documents…), puis relance-le.")
        return 1
    # Les copies laissees a cote (.ancien, .nouveau ratees), que plus rien ne tient.
    miseajour.nettoyer_doublons(paquet)
    fenetre = Fenetre(paquet)
    # La ou elle etait a la derniere fermeture, sur le meme ecran (Qt la
    # ramene dans l'ecran si celui-ci a disparu ou change de taille).
    gardee = QSettings("La Lune Eternelle", "PadUI-Installateur").value("geometrie")
    if not (gardee and fenetre.restoreGeometry(gardee)):
        # Premiere ouverture : au milieu de l'ecran principal, sans deborder de
        # sa partie utile ; la barre de titre (environ 40 px) en plus de la
        # fenetre doit y tenir.
        ecran = app.primaryScreen().availableGeometry()
        fenetre.resize(760, min(fenetre.sizeHint().height(), int(ecran.height() * 0.75)))
        cadre = fenetre.frameGeometry()
        cadre.moveCenter(ecran.center())
        fenetre.move(max(ecran.left(), cadre.left()), max(ecran.top(), cadre.top()))
    fenetre.show()
    # Apres une mise a jour de l'installateur : l'installation suit seule.
    QTimer.singleShot(300, fenetre.installer_apres_maj)
    return app.exec()
