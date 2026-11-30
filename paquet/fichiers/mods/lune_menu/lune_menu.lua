-- Menu de la Lune : une ligne par entree de menu declaree par les mods
-- (manifeste : menu = { icon, command, tooltip ... }, que ModLoader:menuEntries
-- rassemble), avec l'icone et le nom a cote. Un clic lance la commande du mod,
-- ou ouvre et ferme sa fenetre ; la ligne reste allumee tant que la fenetre du
-- mod est ouverte.
--
-- Les noms sont des textes de fenetre (hardtext) : ils gardent leurs accents,
-- contrairement aux infobulles posees par le Lua.

local mod = ModLoader:get("lune_menu")

LuneMenu = LuneMenu or { lastUpdate = 0 }
local M = LuneMenu

local LIGNES = 12               -- le plus d'entrees que la liste peut montrer
local LIGNE_H, ICONE = 32, 28
local LARGEUR = 210              -- largeur de depart
local LARGEUR_MIN, LARGEUR_MAX = 190, 600   -- 190 : le nom le plus long tient
local HAUT = 8                  -- marge sous l'en-tete
-- Nos propres mods : leur nom avec accents (leur infobulle n'en a pas, le jeu
-- les afficherait mal).
-- L'Artisanat de la Lune (repris de celui de Chris), ses recettes epinglees,
-- et la barre d'experience de Chris (xpbar), sans nom francais.
local NOMS = { ["lune_deplacer/move/"] = "Déplacement multiple", ["lune_forage/lune/"] = "Forage de la Lune",
	["lune_craft/craft/"] = "Artisanat de la Lune", ["lune_craft/craft/pins"] = "Recettes épinglées",
	["xpbar/xpbar/"] = "Barre d'expérience", ["beacon/beacon/"] = "Balises", ["players/players/"] = "Joueurs ici",
	["market/market/"] = "Marché", ["lune_usure/usure/"] = "Usure de l'équipement" }
-- Les reglages de PadUI ne sont pas un mod du Mod Loader : leur ligne est
-- ajoutee a la main, en bas de la liste.
local REGLAGES = { id = "padui", window = "padui_settings", icon = "tb_action_config.tga", nom = "Réglages PadUI" }
-- La fenetre des commandes des mods charges (M:commandes) ; la ligne reste
-- allumee tant qu'elle est ouverte.
local COMMANDES = { id = "lune_menu", action = "commandes", window = "lune_commandes", icon = "tb_help.tga",
	nom = "Commandes des mods" }
-- La fenetre des textures du jeu (M:textures).
local TEXTURES = { id = "lune_menu", action = "textures", window = "lune_textures", icon = "tb_system.tga",
	nom = "Textures du jeu" }

-- resizer="true" est obligatoire : sans lui, le client prend la hauteur du
-- groupe content (0) et la fenetre se reduit a son en-tete. Le joueur
-- l'etire en largeur et en hauteur dans les bornes pop_min / pop_max.
local function hauteur(n) return 16 + HAUT + n * LIGNE_H + 20 end

-- La place du menu. Le jeu repere une fenetre depuis le BAS de l'ecran : y
-- est la hauteur de son bord haut au-dessus du bas de l'ecran, et elle
-- grandit vers le bas. Plus haute que y, elle deborderait sous l'ecran : le
-- jeu la remonte alors d'autant (group_container.cpp, updateCoords).
-- La place etait retenue par le Mod Loader et la taille par M:tick, chacune
-- de son cote : remises ensemble au demarrage, elles pouvaient ne pas aller
-- ensemble, et le menu remontait. Elles sont maintenant retenues au meme
-- instant (M:tick), x et y dans un seul reglage, 15 bits chacun, comme le
-- Mod Loader range les siennes. 0 : jamais retenue.
--
-- 14/11/2026 : il ne gardait sa place qu'une fois sur deux. Une trace l'a
-- montre : la fenetre etait aussi retenue par le jeu (savable="true"), dans
-- chacun de ses 6 bureaux virtuels (interface_<perso>.icfg). A la sortie, le
-- jeu passe par les 6 bureaux pour les enregistrer (saveConfig) et pose la
-- fenetre a la place de chacun : les bureaux 1 a 5 n'en avaient qu'une
-- vieille copie, et M:tick, appele au milieu, la retenait (20,428 au lieu de
-- la vraie place). A l'arrivee, le jeu reposait en plus la copie de son
-- bureau 0 par-dessus celle de M:refresh. Le menu n'est donc plus retenu par
-- le jeu (savable="false" : il ne l'ecrit plus dans ses bureaux, et ses
-- vieilles copies disparaissent a la premiere sortie), et M:tick ne retient
-- rien dans la seconde qui suit une ouverture ou une fermeture (M:bouton) :
-- le passage d'un bureau a l'autre ferme puis rouvre la fenetre.
local PLACE_DECALAGE, PLACE_PAS = 16384, 32768
local function borne(v)
	return math.max(1 - PLACE_DECALAGE, math.min(PLACE_DECALAGE - 1, math.floor(v + 0.5)))
end
local function emballer(x, y)
	return (borne(x) + PLACE_DECALAGE) * PLACE_PAS + borne(y) + PLACE_DECALAGE
end
local function deballer(v)
	return v // PLACE_PAS - PLACE_DECALAGE, v % PLACE_PAS - PLACE_DECALAGE
end

local function windowXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	add(string.format([[
<group type="container" id="lune_menu_main" x="20" y="-300" w="%d" h="%d" posref="TL TL"
	title="Menu de la Lune" global_color="true" header_color="UI:SAVE:WIN:COLORS:INV"
	movable="true" resizer="true" openable="false" opened="true" active="true" savable="false"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d"
	on_active="lua" on_active_params="LuneMenu:bouton()" on_deactive="lua" on_deactive_params="LuneMenu:bouton()">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">
		<group id="molette" type="group_wheel" posref="TL TL" x="0" y="0" sizeref="w" w="0" h="%d"
			on_wheel_up="lua" on_wheel_up_params="LuneMenu:scroll(-1)"
			on_wheel_down="lua" on_wheel_down_params="LuneMenu:scroll(1)" />]],
		LARGEUR, hauteur(1), LARGEUR_MIN, LARGEUR_MAX, hauteur(1), hauteur(LIGNES), HAUT + LIGNE_H))
	for i = 1, LIGNES do
		local y = -HAUT - (i - 1) * LIGNE_H
		add(string.format([[
		<view type="bitmap" id="fond%d" posref="TL TL" x="6" y="%d" sizeref="w" w="-12" h="%d" scale="true" texture="blank.tga"
			global_color="false" color="110 235 225 45" active="false" />
		<view type="bitmap" id="icone%d" posref="TL TL" x="10" y="%d" w="%d" h="%d" scale="true" texture="blank.tga"
			global_color="false" active="false" />
		<view type="text" id="nom%d" posref="TL TL" x="%d" y="%d" fontsize="11" shadow="true"
			global_color="false" color="245 235 210 255" hardtext="" active="false" />
		<ctrl type="button" id="clic%d" button_type="push_button" posref="TL TL" x="6" y="%d" sizeref="w" w="-12" h="%d"
			scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0"
			col_over="255 255 255 30" col_pushed="255 255 255 50" global_color_normal="false"
			onclick_l="lua" params_l="LuneMenu:click(%d)" active="false" />]],
			i, y, LIGNE_H - 2,
			i, y - 1, ICONE, ICONE,
			i, 10 + ICONE + 8, y - 8,
			i, y, LIGNE_H - 2, i))
	end
	add([[
	</group>
</group>
<tree node="lune_menu_main" />]])
	return table.concat(x, "\n")
end

mod:addUI(windowXml())

-- La fenetre des commandes : une ligne par commande des mods charges, la
-- commande a gauche (en or), son aide a droite. Un clic ecrit la commande dans
-- la saisie du tchat principal, sans l'envoyer : il reste a la completer.
-- Meme cadre que le Menu de la Lune ; la roulette fait defiler la liste.
local CMD_LIGNES, CMD_H, CMD_L, CMD_HAUT = 30, 20, 900, 6
local function cmdHauteur(n) return 16 + CMD_HAUT + n * CMD_H + 16 end

local function commandesXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	add(string.format([[
<group type="container" id="lune_commandes" x="240" y="-300" w="%d" h="%d" posref="TL TL"
	title="Commandes des mods" global_color="true" header_color="UI:SAVE:WIN:COLORS:INV"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="320" pop_max_w="1200" pop_min_h="%d" pop_max_h="%d">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">
		<group id="molette" type="group_wheel" posref="TL TL" x="0" y="0" sizeref="w" w="0" h="%d"
			on_wheel_up="lua" on_wheel_up_params="LuneMenu:scrollCmd(-1)"
			on_wheel_down="lua" on_wheel_down_params="LuneMenu:scrollCmd(1)" />]],
		CMD_L, cmdHauteur(12), cmdHauteur(3), cmdHauteur(CMD_LIGNES), CMD_HAUT + 12 * CMD_H))
	for i = 1, CMD_LIGNES do
		local y = -CMD_HAUT - (i - 1) * CMD_H
		add(string.format([[
		<view type="text" id="cmd%d" posref="TL TL" x="10" y="%d" fontsize="11" shadow="true"
			global_color="false" color="232 193 90 255" hardtext="" active="false" />
		<view type="text" id="aide%d" posref="TL TL" x="130" y="%d" fontsize="10" shadow="true" multi_line="true"
			line_maxw="%d" global_color="false" color="245 235 210 255" hardtext="" active="false" />
		<ctrl type="button" id="cmdclic%d" button_type="push_button" posref="TL TL" x="6" y="%d" sizeref="w" w="-12" h="%d"
			scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0"
			col_over="255 255 255 30" col_pushed="255 255 255 50" global_color_normal="false"
			onclick_l="lua" params_l="LuneMenu:ecrireCmd(%d)" active="false" />]],
			i, y - 3, i, y - 4, CMD_L - 145, i, y, CMD_H - 2, i))
	end
	add([[
	</group>
</group>
<tree node="lune_commandes" />]])
	return table.concat(x, "\n")
end

mod:addUI(commandesXml())

-- Textures du jeu : Origine, HD, HD + creatif. Le Lua ne peut pas toucher
-- aux fichiers, et le jeu charge ses textures au demarrage : le choix est
-- seulement retenu, dans le reglage "textures" du Mod Loader (une variable
-- UI:SAVE non declaree n'est pas enregistree par le jeu) ; au lancement
-- suivant, l'enveloppe du jeu (hd.py textures) le lit dans
-- interface_<perso>.icfg et range les fichiers. 0 = jamais choisi : rien ne change.
-- Chez les joueurs (LuneTextures = 2, pose par l'installateur PadUI), c'est
-- l'installateur qui lit le choix et range les fichiers, a sa prochaine
-- ouverture.
local TEX_CHOIX = {
	{ nom = "Origine", aide = "les textures du jeu, sans retouche" },
	{ nom = "HD", aide = "agrandies par l'IA, fidèles à l'original" },
	{ nom = "HD + créatif", aide = "motifs des sols et flore repeinte" },
}
local TEX_H, TEX_L = 40, 300
local function texHauteur() return 16 + 8 + #TEX_CHOIX * TEX_H + 40 end

local function texturesXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	add(string.format([[
<group type="container" id="lune_textures" x="240" y="-300" w="%d" h="%d" posref="TL TL"
	title="Textures du jeu" global_color="true" header_color="UI:SAVE:WIN:COLORS:INV"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="260" pop_max_w="600" pop_min_h="%d" pop_max_h="%d">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">]],
		TEX_L, texHauteur(), texHauteur(), texHauteur() + 100))
	for i, c in ipairs(TEX_CHOIX) do
		local y = -8 - (i - 1) * TEX_H
		add(string.format([[
		<view type="bitmap" id="fond%d" posref="TL TL" x="6" y="%d" sizeref="w" w="-12" h="%d" scale="true" texture="blank.tga"
			global_color="false" color="110 235 225 45" active="false" />
		<view type="text" id="fleche%d" posref="TL TL" x="12" y="%d" fontsize="14" shadow="true"
			global_color="false" color="60 220 70 255" hardtext="" />
		<view type="text" id="nom%d" posref="TL TL" x="36" y="%d" fontsize="12" shadow="true"
			global_color="false" color="245 235 210 255" hardtext="%s" />
		<view type="text" id="aide%d" posref="TL TL" x="36" y="%d" fontsize="10" shadow="true"
			global_color="false" color="200 200 190 255" hardtext="%s" />
		<ctrl type="button" id="clic%d" button_type="push_button" posref="TL TL" x="6" y="%d" sizeref="w" w="-12" h="%d"
			scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0"
			col_over="255 255 255 30" col_pushed="255 255 255 50" global_color_normal="false"
			onclick_l="lua" params_l="LuneMenu:choisirTextures(%d)" />]],
			i, y, TEX_H - 2,
			i, y - 11,
			i, y - 5, c.nom,
			i, y - 22, c.aide,
			i, y, TEX_H - 2, i))
	end
	add(string.format([[
		<view type="text" id="note" posref="TL TL" x="14" y="%d" fontsize="10" shadow="true"
			global_color="false" color="232 193 90 255" hardtext="Pris en compte au prochain lancement du jeu." />
	</group>
</group>
<tree node="lune_textures" />]], -8 - #TEX_CHOIX * TEX_H - 10))
	return table.concat(x, "\n")
end

mod:addUI(texturesXml())

-- La ligne allumee, avec sa fleche verte : le choix retenu.
function M:remplirTextures()
	local win = getUI("ui:interface:lune_textures")
	if win == nil then return end
	local v = tonumber(mod:setting("textures")) or 0
	for i = 1, #TEX_CHOIX do
		win:find("fond" .. i).active = (i == v)
		-- Texte pose en Lua, comme les noms du menu : une vue texte cachee
		-- puis montree n'apparaissait pas.
		win:find("fleche" .. i).hardtext = (i == v) and ">>" or ""
	end
end

function M:choisirTextures(i)
	pcall(mod.setSetting, mod, "textures", i)
	self:remplirTextures()
end

-- Ouvre ou ferme la fenetre des textures (la ligne du menu).
function M:textures()
	local win = getUI("ui:interface:lune_textures")
	if win == nil then return end
	win.active = not win.active
	if win.active then
		if not win.opened then win.opened = true end
		self:remplirTextures()
		-- Qui applique le choix : l'enveloppe du jeu (1) ou l'installateur (2).
		local ok, v = pcall(getClientCfgVar, "LuneTextures")
		win:find("note").hardtext = (ok and tonumber(v) == 2)
			and "Appliqué à la prochaine ouverture de l'installateur."
			or "Pris en compte au prochain lancement du jeu."
	end
	self:updatePushed()
end

function M:window()
	return getUI("ui:interface:lune_menu_main")
end

-- Le bouton "Menu de la Lune" du bloc Atelier (panneau Fenetres, pose par
-- l'installateur) reste enfonce tant que la fenetre est ouverte.
function M:bouton()
	local win = self:window()
	-- L'heure de la bascule : M:tick ne retient rien juste apres (voir PLACE).
	self.bascule = nltime.getLocalTime()
	setDbProp("UI:VARIABLES:ISACTIVE:LUNE_MENU", (win and win.active) and 1 or 0)
end

function M:nom(entree)
	return entree.nom or NOMS[entree.id .. "/" .. tostring(entree.command) .. "/" .. (entree.args or "")]
		or entree.tooltip or entree.id
end

-- Combien de lignes tiennent dans la hauteur de la fenetre.
function M:visibles(win)
	return math.max(1, math.min(LIGNES, math.floor((win.h - hauteur(0)) / LIGNE_H)))
end

-- Les lignes de la liste, a partir de la premiere montree (M.first) : quand la
-- fenetre est trop basse pour toutes, la roulette fait defiler la liste.
function M:fill()
	local win = self:window()
	if win == nil or self.entries == nil then return end
	local vis = self:visibles(win)
	self.first = math.max(0, math.min(self.first or 0, #self.entries - vis))
	self.shown = vis
	for i = 1, LIGNES do
		local e = self.entries[i + self.first]
		local la = i <= vis and e ~= nil
		win:find("icone" .. i).active = la
		win:find("nom" .. i).active = la
		win:find("clic" .. i).active = la
		if la then
			win:find("icone" .. i).texture = e.icon
			win:find("nom" .. i).hardtext = self:nom(e)
		end
	end
	-- La roulette couvre les lignes montrees.
	local molette = win:find("molette")
	if molette then molette.h = HAUT + vis * LIGNE_H end
	self:updatePushed()
end

-- L'aide des commandes en francais (les manifestes des mods d'Atys Workshop
-- l'ont en anglais, et les notres sans accents). Une commande absente d'ici
-- garde l'aide de son manifeste.
local AIDES = {
	actionbars = "Vide, copie ou colle la page affichée de la barre d'actions ; debug liste les cases et ce qui est copié",
	apartment = "Garde l'onglet de l'appartement dans ta fenêtre d'inventaire, même loin de chez toi (on ou off) ; debug affiche ce que fait l'onglet",
	beacon = "Ouvre la fenêtre Balises ; here en dresse une là où tu te tiens, ou les retire toutes ; target en dresse une sur la cible de la boussole ; les autres choisissent l'aspect de la balise",
	compass = "Montre ou cache le bandeau radar ; mode bascule la boussole du jeu entre ton personnage et la caméra (Maj+F7) ; centre remet le bandeau au milieu de l'écran ; debug affiche ce qui est lu",
	craft = "Ouvre ou ferme la fenêtre Artisanat ; text choisit le plan à travailler ; pins montre les recettes épinglées",
	move = "Ouvre ou ferme la fenêtre Déplacement multiple",
	lune = "Ouvre ou ferme la fenêtre Forage de la Lune",
	menulune = "Ouvre ou ferme le Menu de la Lune",
	pins = "Ouvre ou ferme la fenêtre de filtre de Map Pins ; on/off coche ou décoche tous les filtres ; debug affiche les compteurs ; tickets liste les tickets de téléportation du sac et leurs autels",
	prospector = "Ouvre ou ferme la fenêtre Prospector ; gauges, forecast et storms ses trois petites fenêtres ; season la saison ; alerts règle les alertes de changement de saison, sapalerts celles des orages de sève et des supernodes ; rings liste les matériaux cerclés, rings clear les décercle tous",
	players = "Montre ou cache la fenêtre Joueurs ici ; refresh interroge le serveur tout de suite ; every règle les secondes entre deux mises à jour (10 à 120) ; hide on|off retire ou garde les réponses de /who dans le tchat ; debug affiche ce qui a été trouvé",
	market = "Montre ou cache la fenêtre Marché ; sync se resynchronise avec le site tout de suite ; debug affiche l'état ; probe montre ce que contiennent les cases du sac, sans rien envoyer ; 3d compare l'aperçu 3D à la fenêtre d'information du jeu ; chat liste les fenêtres de tell surveillées pour les lignes [Market]",
	mapview = "Garde le zoom de la carte quand la carte change (on ou off) ; debug affiche ce que le jeu propose",
	resists = "Allume ou éteint la fenêtre Résistances (elle s'affiche seule quand ta cible résiste à quelque chose) ; debug affiche ce qui est lu",
	sheet = "Cherche la fiche derrière un nom (objet, créature ou lieu), ou l'état de l'index sans rien d'autre",
	tracker = "Ouvre ou ferme la fenêtre Suivi des récoltes ; gauges ouvre la fenêtre des jauges ; weather affiche la météo ; alerts règle les alertes de changement de saison",
	winmemory = "Garde la fenêtre Missions ouverte ou fermée comme tu l'as laissée (on ou off) ; debug affiche ce qui est retenu",
	zigs = "Montre tes trois Zigs et si le rappel automatique est actif ; in les range tous dans le sac, out les fait sortir ; auto on|off range tout seul (quand tu quittes, utilises un pacte ou la page d'un téléporteur, changes de région, entres dans ton appartement ou le hall de guilde) ; when <quit|teleport|portal|room|guild|away> on|off règle chacun de ces cas (away, coupé de base : range un Zig dès qu'il est à plus de 85 m)",
	xpbar = "Montre ou cache la barre d'expérience ; un nom ou un code de compétence épingle cette compétence, auto suit la dernière qui a gagné de l'expérience ; debug affiche ce qui est lu",
}

-- Les commandes de chaque mod charge, tirees de son manifeste (usage et
-- aide) a chaque ouverture : toujours a jour, sans liste a tenir.
function M:listeCmd()
	local liste = {}
	for _, id in ipairs(ModLoader.order or {}) do
		local m = ModLoader.mods and ModLoader.mods[id]
		local cmds = m and m.manifest and m.manifest.commands
		if cmds and not (ModLoader.disabled or {})[id] then
			for _, c in ipairs(cmds) do
				local usage = c.usage or ("/" .. tostring(c.name))
				local args = string.match(usage, "^/%S+%s+(.*)$")
				table.insert(liste, { name = tostring(c.name),
					aide = (args and (args .. "  ") or "") .. (AIDES[tostring(c.name)] or c.help or "") })
			end
		end
	end
	table.insert(liste, { name = "mods", aide = "la liste des mods chargés" })
	return liste
end

function M:cmdWindow() return getUI("ui:interface:lune_commandes") end

-- Ouvre ou ferme la fenetre des commandes (la ligne du menu).
function M:commandes()
	local win = self:cmdWindow()
	if win == nil then return end
	win.active = not win.active
	if win.active then
		if not win.opened then win.opened = true end
		self.cmds, self.cmdFirst = self:listeCmd(), 0
		self:fillCmd()
	end
	self:updatePushed()
end

-- L'aide passe a la ligne (multi_line) dans la largeur de la fenetre : 2
-- lignes, 3 si on la retrecit... Chaque commande prend la hauteur de son
-- texte. Le jeu ne dit pas en Lua combien de lignes un texte a pris : on
-- l'estime d'apres sa longueur (caracteres, pas octets) et la largeur.
local TEXTE_H, CAR_W = 15, 6.5     -- secours : une ligne de fontsize 10 ; largeur moyenne d'un caractere
local function caracteres(texte) return select(2, string.gsub(texte, "[^\128-\191]", "")) end

function M:hauteurCmd(c, largeur)
	local n = math.max(1, math.ceil(caracteres(c.aide) * CAR_W / largeur))
	return math.max(CMD_H, 6 + n * TEXTE_H)
end

function M:fillCmd()
	local win = self:cmdWindow()
	if win == nil or self.cmds == nil then return end
	local largeur = math.max(60, win.w - 145)
	local place = win.h - cmdHauteur(0)
	self.cmdFirst = math.max(0, math.min(self.cmdFirst or 0, #self.cmds - 1))
	self.cmdW, self.cmdHt = win.w, win.h
	local y, vis = -CMD_HAUT, 0
	for i = 1, CMD_LIGNES do
		local c = self.cmds[i + self.cmdFirst]
		local cmd, aide, clic = win:find("cmd" .. i), win:find("aide" .. i), win:find("cmdclic" .. i)
		local h
		if c then
			cmd.hardtext = "/" .. c.name
			aide.hardtext = c.aide
			pcall(aide.setLineMaxW, aide, largeur)
			-- La hauteur reelle du texte une fois coupe en lignes (l'estimer au
			-- nombre de caracteres la sous-estimait : les lignes se chevauchaient).
			local ok, reelle = pcall(function() aide:updateCoords(); return aide.h end)
			h = (ok and tonumber(reelle) and reelle > 0) and math.max(CMD_H, reelle + 8) or self:hauteurCmd(c, largeur)
		end
		-- La premiere ligne toujours ; les suivantes tant qu'elles tiennent.
		local la = c ~= nil and (vis == 0 or (-CMD_HAUT - y) + h <= place)
		if la then vis = i end
		cmd.active = la
		aide.active = la
		clic.active = la
		if la then
			cmd.y, aide.y, clic.y, clic.h = y - 3, y - 4, y, h - 2
			y = y - h
		end
	end
	self.cmdShown = vis
	local molette = win:find("molette")
	if molette then molette.h = -y end
end

function M:scrollCmd(delta)
	self.cmdFirst = (self.cmdFirst or 0) + delta
	self:fillCmd()
end

-- La saisie du tchat principal : celle de PadUI (ebh) ou celle du jeu (eb).
local SAISIES = { "ui:interface:main_chat:content:ebw:ebh", "ui:interface:main_chat:content:ebw:eb" }

function M:ecrireCmd(i)
	local c = self.cmds and self.cmds[i + (self.cmdFirst or 0)]
	if c == nil then return end
	for _, chemin in ipairs(SAISIES) do
		local eb = getUI(chemin)
		if eb then
			eb.input_string = "/" .. c.name .. " "
			pcall(eb.setFocusOnText, eb)
			return
		end
	end
end

function M:scroll(delta)
	self.first = (self.first or 0) + delta
	self:fill()
end

-- La cle de tri d'un nom : en minuscules, sans accents (en UTF-8, « E »
-- accentue passerait apres le z).
local ACCENTS = { ["à"] = "a", ["â"] = "a", ["ä"] = "a", ["ç"] = "c", ["é"] = "e", ["è"] = "e", ["ê"] = "e",
	["ë"] = "e", ["É"] = "e", ["È"] = "e", ["î"] = "i", ["ï"] = "i", ["ô"] = "o", ["ö"] = "o", ["ù"] = "u",
	["û"] = "u", ["ü"] = "u" }
local function cleTri(nom)
	local s = tostring(nom or "")
	for accent, lettre in pairs(ACCENTS) do s = s:gsub(accent, lettre) end
	return s:lower()
end

-- Les lignes du menu, dans leur ordre : celles des mods qui tournent, les
-- commandes, les textures, puis les Reglages PadUI. Aussi pour la barre
-- rapide de PadUI (11/11/2026 : une case peut y porter un mod).
function M:lignes()
	-- Copie : la liste du Mod Loader ne doit pas recevoir notre ligne.
	local lignes = {}
	for _, e in ipairs(ModLoader:menuEntries()) do table.insert(lignes, e) end
	table.insert(lignes, COMMANDES)
	-- Seulement la ou les textures retouchees sont installees : l'enveloppe
	-- du jeu pose alors LuneTextures = 1 dans client.cfg, l'installateur
	-- PadUI LuneTextures = 2.
	local ok, v = pcall(getClientCfgVar, "LuneTextures")
	if ok and (tonumber(v) == 1 or tonumber(v) == 2) then table.insert(lignes, TEXTURES) end
	-- Par ordre alphabetique du nom affiche, les Reglages PadUI tout en bas.
	local cles = {}
	for _, e in ipairs(lignes) do cles[e] = cleTri(self:nom(e)) end
	table.sort(lignes, function(x, y) return cles[x] < cles[y] end)
	if getUI("ui:interface:" .. REGLAGES.window) then table.insert(lignes, REGLAGES) end
	return lignes
end

-- Remplit les lignes avec les entrees des mods qui tournent.
function M:refresh()
	local win = self:window()
	if win == nil then return end
	if not win.opened then win.opened = true end
	self.entries = self:lignes()
	local n = math.min(#self.entries, LIGNES)
	-- La taille et la place choisies par le joueur, retenues ensemble d'une
	-- connexion a l'autre (reglages du Mod Loader, M:tick) ; sans taille
	-- retenue, la fenetre grandit pour montrer toutes les entrees tant
	-- qu'elle a sa hauteur de depart (une ligne). La roulette montre le reste.
	-- La place passe apres celle que le Mod Loader a remise (retenue a part,
	-- elle pouvait ne pas aller avec la taille).
	local h, w, p = mod:setting("hauteur"), mod:setting("largeur"), mod:setting("place")
	if p > 0 then win.x, win.y = deballer(p) end
	if h <= 0 and win.h <= hauteur(1) then h = hauteur(math.max(1, n)) end
	-- Le menu doit tenir sous son bord haut, sinon le jeu le remonte : la
	-- place gagne, la hauteur se reduit a ce qui tient. Arrive seulement
	-- avec une taille et une place qui ne vont pas ensemble (celles retenues
	-- avant cette correction). y <= 0 : aucune place retenue, rien a garder.
	if h > 0 and win.y > 0 and h > win.y then h = math.max(hauteur(1), math.floor(win.y)) end
	if h > 0 then win.h = h end
	if w > 0 then win.w = w end
	pcall(win.invalidateCoords, win)
	self.taille = true
	self:fill()
end

-- La ligne d'un mod reste allumee tant que sa fenetre est ouverte.
function M:updatePushed()
	local win = self:window()
	if win == nil or self.entries == nil then return end
	for i = 1, LIGNES do
		local e = (i <= (self.shown or LIGNES)) and self.entries[i + (self.first or 0)] or nil
		local cible = e and e.window and getUI("ui:interface:" .. e.window)
		win:find("fond" .. i).active = cible ~= nil and cible.active == true
	end
end

-- Ce que fait un clic sur une ligne (aussi depuis la barre rapide de PadUI).
function M:lancer(e)
	if e.action then
		self[e.action](self)
	elseif e.command then
		ModLoader:command(e.id, e.command, e.args or "")
	else
		local cible = e.window and getUI("ui:interface:" .. e.window)
		if cible then cible.active = not cible.active end
	end
end

-- La fenetre d'une ligne est ouverte (sa ligne est allumee).
function M:ouverte(e)
	local cible = e and e.window and getUI("ui:interface:" .. e.window)
	return cible ~= nil and cible.active == true
end

function M:click(i)
	local e = self.entries and self.entries[i + (self.first or 0)]
	if e == nil then return end
	self:lancer(e)
	self:updatePushed()
end

-- Deux fois par seconde quand la liste est affichee : les fenetres des mods
-- s'ouvrent et se ferment aussi par leurs commandes et leurs croix.
function M:tick()
	local now = nltime.getLocalTime()
	if now - self.lastUpdate < 500 then return end
	self.lastUpdate = now
	-- La fenetre a change de hauteur : autant de lignes que la place le permet.
	local win = self:window()
	-- Une taille ou une place changee a la main est retenue (pas avant
	-- M:refresh, qui pose celles retenues : la fenetre n'a encore que celles
	-- de depart). Les trois au meme instant, apres le recalage du jeu (le
	-- dessin suit le calcul des coordonnees) : elles vont ensemble.
	if win and self.taille and not (self.bascule and now - self.bascule < 1000) then
		local h, w = math.floor(win.h), math.floor(win.w)
		if h ~= mod:setting("hauteur") then pcall(mod.setSetting, mod, "hauteur", h) end
		if w ~= mod:setting("largeur") then pcall(mod.setSetting, mod, "largeur", w) end
		local p = emballer(win.x, win.y)
		if p ~= mod:setting("place") then pcall(mod.setSetting, mod, "place", p) end
	end
	if win and self.entries and self:visibles(win) ~= self.shown then self:fill() return end
	-- Pareil pour la fenetre des commandes, en hauteur et en largeur.
	local cw = self:cmdWindow()
	if cw and cw.active and self.cmds and (cw.h ~= self.cmdHt or cw.w ~= self.cmdW) then
		self:fillCmd()
	end
	self:updatePushed()
end

function M:toggle()
	local win = self:window()
	win.active = not win.active
	if win.active then self:refresh() end
end

mod:onCommand("menulune", function()
	LuneMenu:toggle()
end)

mod:onStart(function()
	setOnDraw(LuneMenu:window(), "LuneMenu:tick()")
end)

-- Une fois tous les mods lances : leurs entrees de menu sont connues.
mod:onReady(function()
	LuneMenu:refresh()
	LuneMenu:bouton()
end)
