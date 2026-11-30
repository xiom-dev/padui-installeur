-- Usure de l'equipement : l'equipement porte, range comme l'onglet Equipement
-- de l'inventaire (bijoux a gauche, armure a droite, les mains en bas), sans
-- l'apercu 3D, et le % d'usure en blanc, en gras, au milieu de chaque icone.
--
-- La fenetre s'etire et les icones grandissent avec elle. La case d'objet du
-- jeu ne dessine qu'en 40 px : le mod dessine donc l'icone lui-meme, en
-- images a l'echelle, avec les memes couches que le jeu (fond, image, masque
-- de couleur des armures, dessus, dessus 2 : CDBCtrlSheet::setupItem et
-- updateArmourColor du client). Les couches de chaque fiche d'equipement
-- viennent de lune_usure_icones.lua (fabrique depuis les donnees du jeu par
-- ~/jeu/ryzom/padui/dev/icones_usure.py). Rien d'autre n'est dessine : ni
-- cadenas, ni etoiles, ni icones de bonus, ni qualite.
--
-- L'usure (Hp/HpMax) vient de getItemInfo sur la case de l'onglet Equipement
-- de l'inventaire (essai du 26/11/2026 : le client la tient a jour seul, sans
-- infobulle). Toutes les 2 s, seulement quand la fenetre est ouverte.
-- Ajout (30/11, Ludo) : au survol d'une icone, une bulle avec les chiffres
-- du jeu (Hp/HpMax, ex. 17/484) : un bouton transparent sur chaque case,
-- comme les bulles des saisons de lune_forage.

local mod = ModLoader:get("lune_usure")

local function esc(text)
	return (string.gsub(text, '[&<>"]', { ["&"] = "&amp;", ["<"] = "&lt;", [">"] = "&gt;", ['"'] = "&quot;" }))
end

LuneUsure = LuneUsure or {}
local U = LuneUsure

local EQUIP = "ui:interface:inventory:content:equip:"
local TICK = "@UI:VARIABLES:CURRENT_SERVER_TICK"
local WIN_W, WIN_H = 280, 360            -- default size (icons of 40 px)
local MIN_W, MIN_H, MAX_W, MAX_H = 200, 260, 1400, 1600
-- The % in four sizes (Lua cannot change a text size): the one that fits the icon.
-- 26/11, Ludo: a bit bigger.
local POLICES = { 14, 18, 24, 30 }
-- Armour colours: the defines armour_color_0..7 of the game interface.
local PALETTE = { [0] = "233 22 0 255", "220 140 50 255", "170 250 0 255", "0 215 120 255",
	"50 100 255 255", "170 55 110 255", "250 250 250 255", "80 80 120 255" }

-- id, case de l'inventaire, colonne (0..4), ligne (0..3 ; 4 = les mains),
-- image de la case vide.
local CASES = {
	{ "headdress", "jewelry:headdress", 0, 1, "W_PA_diadem.tga" },
	{ "neck", "jewelry:neck", 0, 2, "W_PA_pendant.tga" },
	{ "earing_l", "jewelry:earing_l", 1, 0, "W_PA_earring.tga" },
	{ "bracelet_l", "jewelry:bracelet_l", 1, 1, "W_PA_bracelet.tga" },
	{ "ring_l", "jewelry:ring_l", 1, 2, "W_PA_ring.tga" },
	{ "anklet_l", "jewelry:anklet_l", 1, 3, "W_PA_anklet.tga" },
	{ "earing_r", "jewelry:earing_r", 2, 0, "W_PA_earring.tga" },
	{ "bracelet_r", "jewelry:bracelet_r", 2, 1, "W_PA_bracelet.tga" },
	{ "ring_r", "jewelry:ring_r", 2, 2, "W_PA_ring.tga" },
	{ "anklet_r", "jewelry:anklet_r", 2, 3, "W_PA_anklet.tga" },
	{ "head", "armors:head", 3, 0, "W_AR_helmet.tga" },
	{ "chest", "armors:chest", 3, 1, "W_AR_gilet.tga" },
	{ "legs", "armors:legs", 3, 2, "W_AR_pantabotte.tga" },
	{ "feet", "armors:feet", 3, 3, "W_AR_botte.tga" },
	{ "arms", "armors:arms", 4, 1, "W_AR_armpad.tga" },
	{ "hands", "armors:hands", 4, 2, "W_AR_hand.tga" },
	-- the right hand first: a two-handed weapon shows only there
	{ "handr", "handr", "r", 4, "hand_right.tga" },
	{ "handl", "handl", "l", 4, "hand_left.tga" },
}
-- The icon layers, drawn in this order (the last on top).
local COUCHES = { "fond", "image", "masque", "dessus", "dessus2" }

local function windowXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	-- resizer="true" is required: without it the client takes the height of
	-- the content group (0) and the window shrinks to its header (26/11).
	add(string.format([[
<group type="container" id="lune_usure_main" x="420" y="-160" w="%d" h="%d" posref="TL TL"
	title="" global_color="true" header_color="UI:SAVE:WIN:COLORS:INV"
	movable="true" resizer="true" openable="true" opened="true" active="false" savable="true"
	on_open="lua" on_open_params="LuneUsure:ouvrir()"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d"
	on_resize="lua" on_resize_params="LuneUsure:disposer()">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<view type="text" id="titre" posref="TL TL" x="22" y="-7" fontsize="13" shadow="true"
		global_color="false" color="150 210 255 255" hardtext="{{title}}" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">
		<view type="text" id="t_bijoux" posref="TL TM" x="0" y="0" fontsize="11" shadow="true"
			global_color="false" color="255 200 80 255" hardtext="{{jewels}}" />
		<view type="text" id="t_armure" posref="TL TM" x="0" y="0" fontsize="11" shadow="true"
			global_color="false" color="255 200 80 255" hardtext="{{armor}}" />
		<view type="text" id="t_mains" posref="TL TM" x="0" y="0" fontsize="11" shadow="true"
			global_color="false" color="255 200 80 255" hardtext="{{hands}}" />]],
		WIN_W, WIN_H, MIN_W, MAX_W, MIN_H, MAX_H))
	for _, c in ipairs(CASES) do
		add(string.format([[
		<view type="bitmap" id="bg_%s" posref="TL TL" x="0" y="0" w="40" h="40" scale="true" texture="w_slot_item.tga" global_color="false" />]], c[1]))
		for _, k in ipairs(COUCHES) do
			add(string.format([[
		<view type="bitmap" id="%s_%s" posref="TL TL" x="0" y="0" w="40" h="40" scale="true" texture="blank.tga" global_color="false" active="false" />]],
				k, c[1]))
		end
		for i, taille in ipairs(POLICES) do
			add(string.format([[
		<view type="text" id="p%d_%s" posparent="bg_%s" posref="MM MM" x="0" y="0" fontsize="%d" fontweight="bold" multi_line="false"
			shadow="true" shadow_outline="true" global_color="false" color="255 255 255 255" hardtext="" active="false" />]],
				i, c[1], c[1], taille))
		end
		add(string.format([[
		<ctrl type="button" id="tip_%s" button_type="push_button" posref="TL TL" x="0" y="0" w="40" h="40" scale="true"
			tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0"
			col_over="0 0 0 0" col_pushed="0 0 0 0" global_color_normal="false" tooltip="" />]], c[1]))
	end
	add([[
	</group>
</group>
<tree node="lune_usure_main" />]])
	return (string.gsub(table.concat(x, "\n"), "{{([%w_.]+)}}", function(key) return esc(mod:t(key)) end))
end

mod:addUI(windowXml())

-- A tooltip text as the game wants it (ucstring from UTF-8).
local function bulle(texte)
	local ok, u = pcall(function() local v = ucstring(); v:fromUtf8(texte); return v end)
	if ok and u then return u end
	return texte
end

local function lireDb(chemin)
	local ok, v = pcall(getDbProp, chemin)
	return ok and tonumber(v) or 0
end

function U:window()
	return getUI("ui:interface:lune_usure_main")
end

-- Places every element for the window size: the icon size S is the largest
-- that fits, columns and rows follow (gap S/5, S/2 between jewels and armour).
function U:disposer()
	local win = self:window()
	if win == nil then return end
	local W, H = win.w, win.h
	-- height: 34 above the first row, 4 rows, the hands title (18) and row,
	-- and the bottom border of the window (26/11: 64 cut the hands off).
	local S = math.floor(math.min((W - 24) / 6.3, (H - 84) / 5.8))
	if S < 24 then S = 24 end
	local g = math.floor(S / 5)
	local col = {}
	col[0] = 12
	col[1] = col[0] + S + g
	col[2] = col[1] + S + g
	col[3] = col[2] + S + g + math.floor(S / 2)
	col[4] = col[3] + S + g
	col.l = math.floor((col[1] + col[2]) / 2)
	col.r = math.floor((col[3] + col[4]) / 2)
	local function ligne(r) return -34 - r * (S + g) end
	local mainsTitre = ligne(4) + 2
	local mainsY = mainsTitre - 18
	local police = 1
	if S >= 50 then police = 2 end
	if S >= 70 then police = 3 end
	if S >= 95 then police = 4 end
	self.police = police
	local function placer(id, x, y, w, h)
		local v = win:find(id)
		if v then
			v.x, v.y = x, y
			if w then v.w, v.h = w, h end
		end
	end
	placer("t_bijoux", math.floor((col[1] + col[2] + S) / 2), -18)
	placer("t_armure", math.floor((col[3] + col[4] + S) / 2), -18)
	placer("t_mains", math.floor(W / 2), mainsTitre)
	for _, c in ipairs(CASES) do
		local x = col[c[3]]
		local y = c[4] == 4 and mainsY or ligne(c[4])
		placer("bg_" .. c[1], x, y, S, S)
		for _, k in ipairs(COUCHES) do placer(k .. "_" .. c[1], x, y, S, S) end
		placer("tip_" .. c[1], x, y, S, S)
		for i = 1, #POLICES do
			local t = win:find("p" .. i .. "_" .. c[1])
			if t then t.active = (i == police) and (t.hardtext ~= "") end
		end
	end
	pcall(win.invalidateCoords, win)
	self.lw, self.lh = W, H
end

-- One layer: its texture and colour, or hidden.
local function couche(win, id, texture, couleur)
	local v = win:find(id)
	if v == nil then return end
	if texture == nil or texture == "" then
		if v.active then v.active = false end
		return
	end
	if v.texture ~= texture then v.texture = texture end
	couleur = (couleur == nil or couleur == "") and "255 255 255 255" or couleur
	if v.color ~= couleur then v.color = couleur end
	if not v.active then v.active = true end
end

-- The icon of one case, for an item sheet (0 = empty case).
function U:icone(win, c, fiche, chemin)
	local id = c[1]
	self.vues = self.vues or {}
	local cle = fiche .. "/" .. lireDb(chemin .. ":USER_COLOR")
	if self.vues[id] == cle then return end
	self.vues[id] = cle
	local f = fiche ~= 0 and LuneUsureIcones and LuneUsureIcones.s[fiche] or nil
	local d = f and LuneUsureIcones.c[f[1]] or nil
	if d == nil then
		-- empty case (or unknown item): the game's empty-slot picture, dimmed
		couche(win, "fond_" .. id, nil)
		couche(win, "image_" .. id, c[5], fiche == 0 and "255 255 255 110" or nil)
		couche(win, "masque_" .. id, nil)
		couche(win, "dessus_" .. id, nil)
		couche(win, "dessus2_" .. id, nil)
		return
	end
	-- d: back, main, over, over2, mask, then their colours (back, main, over, over2)
	-- 26/11, Ludo: no stars (pw_light/medium/heavy: the armour weight marks).
	local dessus = d[3]
	if string.find(dessus, "^pw_") then dessus = "" end
	couche(win, "fond_" .. id, d[1], d[6])
	couche(win, "image_" .. id, d[2], d[7])
	local teinte = f[2]
	if teinte == -1 then teinte = lireDb(chemin .. ":USER_COLOR") end
	if f[2] ~= -2 and teinte >= 0 and teinte <= 7 then
		-- armour: the mask in the armour colour, the "over" drawn as over2
		couche(win, "masque_" .. id, d[5], PALETTE[teinte])
		couche(win, "dessus_" .. id, nil)
		couche(win, "dessus2_" .. id, dessus ~= "" and dessus or d[4], d[8])
	else
		couche(win, "masque_" .. id, nil)
		couche(win, "dessus_" .. id, dessus, d[8])
		couche(win, "dessus2_" .. id, d[4], d[9])
	end
end

-- Each case: the item picture and its %.
function U:update()
	local win = self:window()
	if win == nil then return end
	local droite = ""
	local police = self.police or 1
	for _, c in ipairs(CASES) do
		local eq = getUI(EQUIP .. c[2])
		local chemin = eq and tostring(eq.sheet or "") or ""
		local fiche = chemin ~= "" and lireDb(chemin .. ":SHEET") or 0
		if c[1] == "handl" and chemin == droite then fiche = 0 end
		if c[1] == "handr" then droite = chemin end
		pcall(self.icone, self, win, c, fiche, chemin)
		local texte, chiffres = "", ""
		if fiche ~= 0 then
			local ok, info = pcall(function() return eq:getItemInfo() end)
			local hp = ok and type(info) == "table" and tonumber(info.Hp) or 0
			local max = ok and type(info) == "table" and tonumber(info.HpMax) or 0
			if max > 0 then
				texte = math.floor(hp * 100 / max + 0.5) .. "%"
				chiffres = math.floor(hp) .. "/" .. math.floor(max)
			end
		end
		self.bulles = self.bulles or {}
		if self.bulles[c[1]] ~= chiffres then
			local tip = win:find("tip_" .. c[1])
			if tip and pcall(function() tip.tooltip = bulle(chiffres) end) then self.bulles[c[1]] = chiffres end
		end
		for i = 1, #POLICES do
			local t = win:find("p" .. i .. "_" .. c[1])
			if t then
				if t.hardtext ~= texte then t.hardtext = texte end
				local voulu = (i == police) and texte ~= ""
				if t.active ~= voulu then t.active = voulu end
			end
		end
	end
end

function U:ouvrir()
	pcall(self.disposer, self)
	pcall(self.update, self)
end

function U:tick()
	self.ticks = (self.ticks or 0) + 1
	if self.ticks % 20 ~= 0 then return end
	local win = self:window()
	if win and win.active then
		-- 26/11: the game restores the saved size without on_resize; the
		-- layout made for another size cut the hands off. Laid out again.
		if win.w ~= self.lw or win.h ~= self.lh then
			pcall(self.disposer, self)
			self:retenirTaille()
		end
		pcall(self.update, self)
	end
end

-- 28/11 (Ludo: the size was lost from one login to the next): the Mod
-- Loader keeps the place of a mod window, not its size. The size goes in the
-- mod settings (largeur, hauteur; 0 = never set) and is put back at start.
function U:retenirTaille()
	local win = self:window()
	if win == nil then return end
	local w, h = math.floor(tonumber(win.w) or 0), math.floor(tonumber(win.h) or 0)
	if w < MIN_W or h < MIN_H then return end
	if w ~= mod:setting("largeur") then mod:setSetting("largeur", w) end
	if h ~= mod:setting("hauteur") then mod:setSetting("hauteur", h) end
end

function U:remettreTaille()
	local win = self:window()
	if win == nil then return end
	local w, h = tonumber(mod:setting("largeur")) or 0, tonumber(mod:setting("hauteur")) or 0
	if w <= 0 or h <= 0 then return end
	win.w = math.max(MIN_W, math.min(MAX_W, w))
	win.h = math.max(MIN_H, math.min(MAX_H, h))
end

function U:toggle()
	local win = self:window()
	if win == nil then return end
	win.active = not win.active
	if win.active then self:ouvrir() end
end

mod:onCommand("usure", function()
	LuneUsure:toggle()
end)

mod:onStart(function()
	local win = LuneUsure:window()
	if win == nil then return end
	pcall(LuneUsure.remettreTaille, LuneUsure)
	pcall(LuneUsure.disposer, LuneUsure)
	pcall(removeOnDbChange, win, TICK)
	addOnDbChange(win, TICK, "LuneUsure:tick()")
end)
