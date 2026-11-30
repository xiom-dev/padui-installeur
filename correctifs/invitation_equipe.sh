#!/bin/bash
# Essai (23/11) : "Invitation equipe" au clic droit d'un message du chat et
# dans le menu de l'en-tete d'un message prive. Applique a user/ ce que fera
# la prochaine version de PadUI (moteur.INVITER_LUA, CHAT_EQUIPE,
# AMI_MP_XML_NEUF, AMI_MP_OUVERTURE).
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/invitation_equipe.sh          essai
#   bash /home/ludo/jeu/ryzom/padui/installeur/correctifs/invitation_equipe.sh annuler  retour
set -eu
U=/home/ludo/.local/share/Ryzom/0/user
I=/home/ludo/jeu/ryzom/padui/installeur
AVANT=$I/correctifs/avant-invitation-equipe

if pgrep -x 'ryzom_client|ryzom_client.vr' >/dev/null; then
    echo "Ryzom est ouvert : ferme le jeu puis relance ce script."
    exit 1
fi

if [ "${1:-}" = "annuler" ]; then
    [ -d "$AVANT" ] || { echo "Pas de copie d'avant : rien a annuler."; exit 1; }
    cp "$AVANT/interaction.xml" "$AVANT/padui_settings.lua" "$U/"
    echo "interaction.xml et padui_settings.lua remis comme avant l'essai."
    exit 0
fi

# Copie d'avant : une seule fois (un 2e lancement ne l'ecrase pas). On repart
# toujours d'elle : la 1re version de l'essai (23/11 15h03) faisait planter le jeu.
if [ ! -d "$AVANT" ]; then
    mkdir "$AVANT"
    cp "$U/interaction.xml" "$U/padui_settings.lua" "$AVANT/"
fi
cp "$AVANT/interaction.xml" "$AVANT/padui_settings.lua" "$U/"

cd "$I"
python3 - "$U" <<'EOF'
import sys
sys.path.insert(0, ".")
from padui_installeur import moteur
user = sys.argv[1]
ligne_mp = '    <action id="padui_equipe" name="uimGcmInvit" handler="lua" params="PadUIMP:inviter()" />\n'
lua_neuf = moteur.AMI_MP_LUA[1]
lua_ancien = lua_neuf[:-len(moteur.INVITER_LUA)]
xml_neuf = moteur.AMI_MP_XML_NEUF
xml_ancien = xml_neuf.replace(ligne_mp, "")
travaux = {
    "padui_settings.lua": [(lua_ancien, lua_neuf)],
    "interaction.xml": [(xml_ancien, xml_neuf), moteur.CHAT_EQUIPE, moteur.AMI_MP_OUVERTURE],
}
for nom, paires in travaux.items():
    chemin = f"{user}/{nom}"
    texte = open(chemin, encoding="utf-8", errors="surrogateescape", newline="").read()
    for ancien, neuf in paires:
        if texte.count(neuf) == 1:
            continue                      # deja fait
        if texte.count(ancien) != 1:
            sys.exit(f"{nom} inattendu : rien touche ({ancien[:50]!r})")
        texte = texte.replace(ancien, neuf)
    open(chemin, "w", encoding="utf-8", errors="surrogateescape", newline="").write(texte)
    print(f"{nom} : fait")
EOF
echo "Lance Ryzom : clic droit sur un message d'un joueur dans le chat, puis Invitation equipe."
echo "Pour revenir : ajoute annuler."
