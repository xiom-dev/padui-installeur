# -*- mode: python ; coding: utf-8 -*-
"""Recette PyInstaller de l'installateur PadUI, commune a Linux et Windows.

Se lance depuis la racine du projet :

    pyinstaller packaging/padui-installeur.spec

En dossier et non en fichier unique, comme ZyRoom-Qt : le dossier demarre
aussitot, un fichier unique devrait decompresser Qt a chaque lancement. Le
paquet de PadUI (paquet/) est range a cote, sous _internal/paquet, la ou
moteur._trouver_paquet le cherche (sys._MEIPASS).
"""
import os

RACINE = os.path.abspath(os.getcwd())

# Les modules Qt dont l'installateur ne se sert pas (widgets seulement).
sans = [
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2", "PySide6.Qt3DCore", "PySide6.Qt3DRender",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPositioning",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSerialPort",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtNetwork", "PySide6.QtSvg", "PySide6.QtPdf",
    "tkinter", "matplotlib", "numpy", "PIL",
]

# Comme ZyRoom-Qt : sans cette liste, le plugin de theme GTK3 de Qt emporte
# toute la pile GTK3 sous Linux. Sous Windows, ces fichiers n'existent pas.
gtk3 = ("libqgtk3", "libgtk-3", "libgdk-3", "libgdk_pixbuf-2.0", "libatk-1.0",
        "libatk-bridge-2.0", "libcairo", "libpango", "libepoxy", "libpixman-1")


def sans_gtk3(entrees):
    return [e for e in entrees
            if not any(e[0].replace(os.sep, "/").rsplit("/", 1)[-1].startswith(m) for m in gtk3)]


analyse = Analysis(
    [os.path.join(RACINE, "run.py")],
    pathex=[RACINE],
    datas=[(os.path.join(RACINE, "paquet"), "paquet")],
    excludes=sans,
)
analyse.binaries = sans_gtk3(analyse.binaries)
analyse.datas = sans_gtk3(analyse.datas)

# Ce que Qt emporte sans que l'installateur s'en serve : le rendu OpenGL
# logiciel de Windows (20 Mo) et son compilateur de shaders, le PDF, le
# reseau de Qt (le telechargement passe par urllib), les traductions de Qt
# sauf le francais (boutons OK/Annuler, dialogues) et les formats d'image
# autres que PNG. QtSvg reste : sous GNOME Wayland, le plugin "adwaita" qui
# dessine la barre de titre en a besoin, sans lui la fenetre n'en a pas.
inutiles = ("opengl32sw", "d3dcompiler", "Qt6Pdf", "libQt6Pdf", "Qt6Network", "libQt6Network",
            "Qt6Quick", "libQt6Quick", "Qt6Qml", "libQt6Qml",
            "Qt6OpenGL", "libQt6OpenGL", "Qt6VirtualKeyboard", "libQt6VirtualKeyboard")
formats_gardes = ("qico", "qpng")


def allege(entrees):
    gardees = []
    for e in entrees:
        chemin = e[0].replace(os.sep, "/")
        base = chemin.rsplit("/", 1)[-1]
        if any(base.startswith(m) for m in inutiles):
            continue
        if "/translations/" in "/" + chemin and base not in ("qtbase_fr.qm", "qt_fr.qm"):
            continue
        if "/imageformats/" in "/" + chemin and not any(f in base for f in formats_gardes):
            continue
        gardees.append(e)
    return gardees


analyse.binaries = allege(analyse.binaries)
analyse.datas = allege(analyse.datas)
pyz = PYZ(analyse.pure)
exe = EXE(pyz, analyse.scripts, [], exclude_binaries=True, name="PadUI-Installateur",
          console=False, upx=False)
COLLECT(exe, analyse.binaries, analyse.datas, name="PadUI-Installateur", upx=False)
