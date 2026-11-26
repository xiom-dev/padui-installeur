-- Forage de la Lune : une fenetre (/lune ou le menu des mods) qui montre, pour une
-- zone des Primes, une saison et une meteo, les matieres supremes ou excellentes
-- relevees par la guilde sur xiom.be/forage, en icones d'objets comme
-- l'inventaire. Le releve est dans lune_forage_data.lua, ecrit par l'installateur
-- PadUI. La fenetre suit la mise en page du Harvest Tracker d'Atys Workshop.

local mod = ModLoader:get("lune_forage")

-- Le texte traduit va dans des attributs XML : il est echappe.
local function esc(text)
	return (string.gsub(text, '[&<>"]', { ["&"] = "&amp;", ["<"] = "&lt;", [">"] = "&gt;", ['"'] = "&quot;" }))
end

-- Le releve. Sans fichier, LuneForageData reste nil et la fenetre le dit.
LuneForageData = nil
pcall(ModLoader.runFile, ModLoader, ModLoader.ROOT .. "lune_forage/lune_forage_data.lua")

-- Les boutons du XML appellent du Lua global : l'etat du mod est dans une table
-- globale. pinned : la saison regardee quand ce n'est pas la saison en cours
-- (1-4), nil pour suivre l'horloge.
LuneForage = LuneForage or { view = "supp", pinned = nil, lastUpdate = 0 }

-- Les groupes de matieres, une ligne chacun, dans l'ordre du Harvest Tracker.
local GROUPES = { "Ambre", "Écorce", "Fibre", "Huile", "Résine", "Sève", "Graine", "Carapace", "Bois", "Nœud de bois" }

-- Nom du releve -> numero de fiche de l'objet et groupe. La fiche d'une matiere
-- des Primes est m<numero>dxap<qualite>01 : f pour supreme, e pour excellente.
local MATIERES = {
	Soo = { "0124", 1 }, Pha = { "0102", 1 }, Sha = { "0117", 1 }, Zun = { "0155", 1 }, Beng = { "0015", 1 }, Hash = { "0050", 1 },
	Adriel = { "0497", 2 }, Beckers = { "0014", 2 }, Mitexi = { "0623", 2 }, Oath = { "0630", 2 }, Perfling = { "0101", 2 },
	Anete = { "0006", 3 }, Buo = { "0021", 3 }, Dzao = { "0037", 3 }, Shu = { "0118", 3 },
	Gulatch = { "0049", 4 }, Irin = { "0565", 4 }, Koorin = { "0610", 4 }, Pilan = { "0103", 4 },
	Dung = { "0534", 5 }, Fung = { "0541", 5 }, Glue = { "0046", 5 }, Moon = { "0624", 5 },
	Dante = { "0533", 6 }, Enola = { "0535", 6 }, Redhot = { "0109", 6 }, Silverweed = { "0119", 6 }, Visc = { "0142", 6 },
	Caprice = { "0023", 7 }, Sarina = { "0113", 7 }, Saurona = { "0115", 7 }, Silvio = { "0659", 7 },
	Big = { "0016", 8 }, Cuty = { "0031", 8 }, Horny = { "0053", 8 }, Smart = { "0123", 8 }, Splinter = { "0125", 8 },
	Abhaya = { "0001", 9 }, Eyota = { "0040", 9 }, Kachine = { "0064", 9 }, Motega = { "0093", 9 }, Tama = { "0128", 9 },
	Nita = { "0629", 10 }, Patee = { "0100", 10 }, Scrath = { "0652", 10 }, Tansy = { "0662", 10 }, Yana = { "0679", 10 },
}
local QUALITE = { supp = "f", xl = "e" }

local ROWS, COLS = #GROUPES, 6      -- 6 : le plus de matieres d'un groupe (les ambres)
local ROW_H, SLOT_W = 44, 44
local GRID_TOP, SLOTS_X = -96, 16
local PAD = 8
local BOX_TOP = -92
-- Le cadre de la grille et la fenetre pour n lignes de matieres.
local function cadre(n) return (-GRID_TOP + (n - 1) * ROW_H + 42 + 8) + BOX_TOP end
local function hauteur(n) return -BOX_TOP + cadre(n) + 28 + 16 end
local BOX_H = cadre(ROWS)
local WIN_W = 520
local WIN_H = hauteur(ROWS)
-- Elargir la fenetre range les groupes en colonnes (COL_W de large) : de 1 a
-- COLS_MAX colonnes, la hauteur suit (moins de lignes par colonne).
local COL_W = COLS * SLOT_W + 24
local COLS_MAX = 5
local function largeur(c) return SLOTS_X + (c - 1) * COL_W + (COLS - 1) * SLOT_W + 40 + 16 end
local DB = "UI:TEMP:LUNE_FORAGE:"

-- La jauge de saison en haut a droite : [saison] [barre] [saison suivante].
local BAR_W = 128
local ICON, GAP, GPAD = 16, 4, 8
local GAUGE_W = ICON + GAP + BAR_W + GAP + ICON + 2 * GPAD
local GAUGE_H = ICON + 2 * GPAD
local GAUGE_TOP = -10
local SEASON_ICONS = { "r2ed_spring.tga", "r2ed_summer.tga", "r2ed_fall.tga", "r2ed_winter.tga" }
local INFO_ICON = "tb_help2.tga"

-- Les deux listes deroulantes sous les onglets : la zone et la meteo.
local COMBO_H = 20
local LABEL_COLOR = "255 255 255 192"
local DD_Y = -38
local SELECTORS = {
	{ id = "zone", x = 8, w = 160, chars = 22 },
	{ id = "meteo", x = 176, w = 140, chars = 19 },
}

-- Le texte pour une infobulle : le client lit comme du Latin-1 un texte Lua
-- pose dans .tooltip (accents en double caractere). Il passe donc par un
-- ucstring rempli depuis l'UTF-8, accents compris ; le texte brut en secours.
local function bulle(texte)
	local ok, u = pcall(function() local v = ucstring(); v:fromUtf8(texte); return v end)
	if ok and u then return u end
	return texte
end

-- Le texte coupe a `chars` caracteres (UTF-8), termine par "..." s'il l'a ete.
local function fitText(text, chars)
	if utf8.len(text) == nil or utf8.len(text) <= chars then return text end
	return text:sub(1, utf8.offset(text, chars - 2) - 1) .. "..."
end

-- Les neuf images d'un cadre sombre, comme les sections de la fenetre d'artisanat.
local function boxPieces(prefix)
	local function piece(name, texture, attrs)
		return string.format('\t\t\t<view type="bitmap" id="%s%s" texture="%s" %s inherit_gc_alpha="true" />', prefix, name, texture, attrs)
	end
	return table.concat({
		piece("bg", "W_box_blank.tga", 'posref="MM MM" sizeref="hw" w="-8" h="-8" scale="true"'),
		piece("tl", "W_box_top_left.tga", 'posref="TL TL"'),
		piece("tr", "W_box_top_right.tga", 'posref="TR TR"'),
		piece("br", "W_box_bot_right.tga", 'posref="BR BR"'),
		piece("bl", "W_box_bot_left.tga", 'posref="BL BL"'),
		piece("t", "W_box_top.tga", 'posref="TM TM" sizeref="w" w="-8" h="4" scale="true"'),
		piece("b", "W_box_bot.tga", 'posref="BM BM" sizeref="w" w="-8" h="4" scale="true"'),
		piece("l", "W_box_left.tga", 'posref="ML ML" sizeref="h" h="-8" w="4" scale="true"'),
		piece("r", "W_box_right.tga", 'posref="MR MR" sizeref="h" h="-8" w="4" scale="true"'),
	}, "\n")
end

-- Un bouton transparent, pour porter une infobulle ou ouvrir une liste.
local function clearButton(id, attrs, w, h, over, action)
	local col = over and "255 255 255 30" or "0 0 0 0"
	return string.format([[
		<ctrl type="button" id="%s" button_type="push_button" %s w="%d" h="%d" scale="true"
			tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga" color="0 0 0 0"
			col_over="%s" col_pushed="%s" global_color_normal="false" tooltip=""%s />]],
		id, attrs, w, h, col, col, action and string.format(' onclick_l="lua" params_l="%s"', action) or "")
end

local function windowXml()
	local x = {}
	local function add(s) table.insert(x, s) end

	-- Le fond des menus du jeu (CM_M.tga) est translucide dans l'image meme
	-- (alpha 179). Un cadre de menu ne trouve que les images des planches du
	-- jeu (getTextureIdFromName), pas un .tga pose a cote : on prend deux gris
	-- pleins de la planche, grey_10 (presque noir) pour le bord, grey_30 dedans.
	add([[<options name="lune_forage_menu_back">
	<param name="tx_tl" value="grey_10.tga" /><param name="tx_t" value="grey_10.tga" />
	<param name="tx_tr" value="grey_10.tga" /><param name="tx_l" value="grey_10.tga" />
	<param name="tx_blank" value="grey_30.tga" /><param name="tx_r" value="grey_10.tga" />
	<param name="tx_bl" value="grey_10.tga" /><param name="tx_b" value="grey_10.tga" />
	<param name="tx_br" value="grey_10.tga" />
</options>]])
	for _, c in ipairs(SELECTORS) do
		add(string.format('<group type="menu" id="lune_forage_%s_menu" options="lune_forage_menu_back" case_mode="0" global_color="false" />', c.id))
	end
	for r = 1, ROWS do
		for c = 1, COLS do
			add(string.format('<variable entry="%sR%dC%d:SHEET" type="sint32" value="0" />', DB, r, c))
		end
	end

	add(string.format([[
<group type="container" id="lune_forage_main" x="320" y="-140" w="%d" h="%d" posref="TL TL"
	title="{{title}}" global_color="true" header_color="UI:SAVE:WIN:COLORS:COM"
	movable="true" resizer="true" openable="false" opened="true" active="false" savable="true"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d"
	on_resize="lua" on_resize_params="LuneForage:disposer()">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">
		<group id="pane0" posref="TL TL" w="0" h="0" />
		<group id="pane1" posref="TL TL" w="0" h="0" />
		<group type="tab" id="tabs" child_resize_w="true" h="24" posref="TL TL" x="8" y="-4">
			<ctrl style="tab_button_new" id="tab0" x="0" posref="TL TL" group="ui:interface:lune_forage_main:content:pane0"
				hardtext="{{tab.supremes}}" onclick_l="lua" params_l="LuneForage:setView('supp')" />
			<ctrl style="tab_button_new" id="tab1" posparent="tab0" group="ui:interface:lune_forage_main:content:pane1"
				hardtext="{{tab.excellents}}" onclick_l="lua" params_l="LuneForage:setView('xl')" />
		</group>]], WIN_W, WIN_H, WIN_W, largeur(COLS_MAX), hauteur(1), WIN_H))

	-- La jauge de saison : un cadre en haut a droite, la saison en cours a gauche,
	-- la suivante a droite, la barre entre les deux. Une vue n'a pas d'infobulle :
	-- un bouton transparent la porte.
	add(string.format([[
		<group id="gauge_box" posref="TR TR" x="-%d" y="%d" w="%d" h="%d">
%s
		</group>]], PAD, GAUGE_TOP, GAUGE_W, GAUGE_H, boxPieces("gg_")))
	add(clearButton("season_rtip", string.format('posref="TR TR" x="-%d" y="%d"', PAD + GPAD, GAUGE_TOP - GPAD), ICON, ICON))
	add(string.format([[
		<view type="bitmap" id="season_frame" posparent="season_rtip" posref="ML MR" x="-%d" y="0" w="%d" h="6"
			scale="true" texture="w_slot_jauge_1_mini.tga" global_color="false" />
		<view type="bitmap" id="season_fill" posparent="season_frame" posref="ML ML" x="2" y="0" w="0" h="2"
			scale="true" texture="w_jauge_fill_mini.tga" color="255 200 80 255" global_color="false" active="false" />]],
		GAP, BAR_W))
	add(clearButton("season_ltip", string.format('posparent="season_frame" posref="ML MR" x="-%d" y="0"', GAP), ICON, ICON))
	add(string.format([[
		<view type="bitmap" id="season_r" posparent="season_rtip" posref="MM MM" w="%d" h="%d" scale="true"
			texture="blank.tga" global_color="false" active="false" />
		<view type="bitmap" id="season_l" posparent="season_ltip" posref="MM MM" w="%d" h="%d" scale="true"
			texture="blank.tga" global_color="false" active="false" />]], ICON, ICON, ICON, ICON))
	add(clearButton("season_tip", 'posparent="season_frame" posref="MM MM"', BAR_W + 4, 16))

	-- Les listes : un fond sombre, le choix, une fleche, et un bouton transparent
	-- par-dessus qui ouvre la liste en menu. Pas de combo_box : liee a la base de
	-- donnees, elle fait planter le client.
	for _, c in ipairs(SELECTORS) do
		add(string.format([[
		<view type="bitmap" id="%s_back" texture="W_box_blank.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" inherit_gc_alpha="true" />
		<view type="text" id="%s_label" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="%s" hardtext="" />
		<view type="bitmap" id="%s_arrow" texture="W_arrow_down_2.tga" posref="TL TL" x="%d" y="%d"
			scale="true" w="8" h="8" global_color="false" />]],
			c.id, c.x, DD_Y, c.w, COMBO_H,
			c.id, c.x + 5, DD_Y - 4, LABEL_COLOR,
			c.id, c.x + c.w - 13, DD_Y - 6))
		add(clearButton(c.id .. "_open", string.format('posref="TL TL" x="%d" y="%d"', c.x, DD_Y), c.w, COMBO_H, true,
			string.format("LuneForage:openMenu('%s')", c.id)))
	end

	add(string.format([[
		<view type="text" id="season" posref="TL TL" x="8" y="%d" fontsize="12" shadow="true"
			global_color="false" color="255 200 80 255" hardtext="" />
		<view type="bitmap" id="info_icon" texture="%s" posparent="season" posref="MR ML" x="6" y="0" w="16" h="16"
			scale="true" global_color="false" />]], -74, INFO_ICON))
	add(clearButton("info_tip", 'posparent="info_icon" posref="MM MM"', 20, 20))
	add(string.format([[
		<ctrl style="new_element_content" id="season_next" posref="TR TR" x="-8" y="%d"
			hardtext="{{next}}" onclick_l="lua" params_l="LuneForage:shiftSeason(1)" />
		<ctrl style="new_element_content" id="season_prev" posparent="season_next" posref="ML MR" x="-6" y="0"
			hardtext="{{prev}}" onclick_l="lua" params_l="LuneForage:shiftSeason(-1)" />]], -70))

	add(string.format([[
		<group id="grid_box" posref="TL TL" x="%d" y="%d" sizeref="w" w="-%d" h="%d">
%s
		</group>
		<view type="text" id="empty" posref="TL TL" x="16" y="%d" fontsize="12" shadow="true"
			global_color="false" color="255 255 255 160" hardtext="{{empty}}" active="false" />]],
		PAD, BOX_TOP, 2 * PAD, BOX_H, boxPieces("gb_"), GRID_TOP - 4))

	-- Une ligne par groupe de matieres ; chaque case reprend la case de boutique
	-- du jeu : fond w_slot_item et controle de fiche dont l'objet vient de
	-- <db>:SHEET. Le voile assombrit une matiere a confirmer.
	for r = 1, ROWS do
		add(string.format('\t\t<group id="row%d" posref="TL TL" x="0" y="%d" w="%d" h="%d">', r, GRID_TOP - (r - 1) * ROW_H, COL_W, ROW_H))
		for c = 1, COLS do
			local sx = SLOTS_X + (c - 1) * SLOT_W
			add(string.format([[
			<view type="bitmap" id="bg%d" posref="ML ML" x="%d" y="0" w="40" h="40" scale="true" texture="w_slot_item.tga" global_color="false" />
			<ctrl type="sheet" id="slot%d" posref="ML ML" x="%d" y="0" value="%sR%dC%d" onclick_r="open_help_auto" use_quality="false" use_quantity="false" />
			<view type="bitmap" id="fade%d" posref="ML ML" x="%d" y="0" w="40" h="40" scale="true" texture="blank.tga"
				global_color="false" color="0 0 0 170" render_layer="4" active="false" />]],
				c, sx, c, sx, DB, r, c, c, sx))
		end
		add('\t\t</group>')
	end
	add([[
	</group>
</group>
<tree node="lune_forage_main" />]])
	return (string.gsub(table.concat(x, "\n"), "{{([%w_.]+)}}", function(key) return esc(mod:t(key)) end))
end

mod:addUI(windowXml())

---------------------------------------------------------------------------------------------------
-- Saison, d'apres l'horloge d'Atys (meme calcul que le Harvest Tracker) : une
-- saison dure 90 jours d'Atys, un jour d'Atys 72 minutes reelles, et le numero de
-- jour de getRyzomTime() commence au printemps.

local ATYS_DAY_SECONDS = 24 * 3 * 60
local SEASON_DAYS = 90
local SEASON_SECONDS = SEASON_DAYS * ATYS_DAY_SECONDS

function LuneForage:calendar()
	local ok, day, hour = pcall(getRyzomTime)
	if not ok or type(day) ~= "number" or type(hour) ~= "number" then return nil end
	if day ~= day or hour ~= hour or hour < 0 or hour > 24 then return nil end
	local counted = day + hour / 24
	return math.floor(counted / SEASON_DAYS) % 4 + 1, counted % SEASON_DAYS
end

function LuneForage:currentSeason()
	return (self:calendar())
end

function LuneForage:viewedSeason()
	local current = self:currentSeason() or 1
	if self.pinned == current then self.pinned = nil end
	return self.pinned or current, current
end

local function realNow()
	return math.floor(nltime.getLocalTime() / 1000)
end

-- Secondes reelles avant la prochaine saison, fixees une fois contre l'horloge
-- reelle (l'horloge d'Atys avance par pas de 3 s).
function LuneForage:secondsLeft()
	local season, into = self:calendar()
	if season == nil then
		self.endTime = nil
		return nil
	end
	local estimate = realNow() + (SEASON_DAYS - into) * ATYS_DAY_SECONDS
	if self.endTime == nil or math.abs(self.endTime - estimate) > 30 then self.endTime = math.floor(estimate) end
	return math.max(0, self.endTime - realNow())
end

function LuneForage:updateGauge(win)
	local current = self:currentSeason()
	local left = self:secondsLeft()
	for _, part in ipairs({ "season_l", "season_r" }) do win:find(part).active = current ~= nil end
	if current then
		local following = current % 4 + 1
		win:find("season_l").texture = SEASON_ICONS[current]
		win:find("season_r").texture = SEASON_ICONS[following]
		win:find("season_ltip").tooltip = bulle(mod:t("icon_now", mod:t("season." .. current)))
		win:find("season_rtip").tooltip = bulle(mod:t("icon_next", mod:t("season." .. following)))
	end
	local fill = win:find("season_fill")
	local width = left and math.floor((BAR_W - 4) * (SEASON_SECONDS - left) / SEASON_SECONDS) or 0
	fill.active = width > 0
	fill.w = width
	local text
	if left == nil then
		text = mod:t("countdown.unknown")
	else
		text = mod:tf(left >= 86400 and "countdown.days" or "countdown.hours", {
			d = tostring(left // 86400), h = tostring(left % 86400 // 3600),
			m = string.format("%02d", left % 3600 // 60), s = string.format("%02d", left % 60) })
	end
	win:find("season_tip").tooltip = bulle(text)
end

---------------------------------------------------------------------------------------------------
-- Contenu

function LuneForage:window()
	return getUI("ui:interface:lune_forage_main")
end

function LuneForage:zones()
	return LuneForageData and LuneForageData.zones or {}
end

-- La zone choisie (1..n) et la meteo (0 toutes, 1-4 de la meilleure a la pire),
-- gardees entre les connexions par le Mod Loader.
function LuneForage:zone()
	local z = mod:setting("zone")
	if z < 1 or z > #self:zones() then z = 1 end
	return z
end

-- Le choix de meteo : 0 toutes, 1-4 de la meilleure a la pire, 5 la meteo
-- actuelle (celle du lieu ou se trouve le joueur).
local ACTUELLE = 5
-- L'ordre des lignes de la liste : toutes, actuelle, puis les quatre meteos.
local MENU_METEO = { 0, ACTUELLE, 1, 2, 3, 4 }

function LuneForage:meteoChoice()
	local m = mod:setting("meteo")
	if m < 0 or m > ACTUELLE then m = 0 end
	return m
end

-- La meteo du moment, 1-4, ou nil si le client ne la donne pas. Seuils du jeu,
-- comme padui_sources.lua et l'ecran Meteo de ZyRoom.
function LuneForage:currentMeteo()
	local ok, value = pcall(getWeatherValue)
	if not ok then return nil end
	value = tonumber(value)
	if value == nil or value ~= value then return nil end
	if value <= 0.1666 then return 1 end
	if value < 0.5 then return 2 end
	if value <= 0.8333 then return 3 end
	return 4
end

-- La meteo qui filtre l'affichage : 0 pour toutes (aussi quand la meteo
-- actuelle est inconnue).
function LuneForage:meteo()
	local m = self:meteoChoice()
	if m == ACTUELLE then return self:currentMeteo() or 0 end
	return m
end

-- Les matieres a montrer, par groupe : { [groupe] = { { nom, douteux } } }.
-- Une matiere est montree si une case du releve la dit vue ("x") ou a confirmer
-- ("?") dans cette zone, cette saison, cette qualite et la meteo choisie ;
-- assombrie si aucune ne la dit vue. "-" (vue absente) ne montre rien.
function LuneForage:materials(season)
	local zone, meteo = self:zone(), self:meteo()
	local etat = {}
	for _, e in ipairs(LuneForageData.sorties) do
		if e.z == zone and e.s == season and e.t == self.view and (meteo == 0 or e.w == meteo)
				and (e.v == "x" or e.v == "?") and MATIERES[e.m] then
			if e.v == "x" then etat[e.m] = "x" elseif etat[e.m] == nil then etat[e.m] = "?" end
		end
	end
	local groups = {}
	for nom, v in pairs(etat) do
		local g = MATIERES[nom][2]
		groups[g] = groups[g] or {}
		table.insert(groups[g], { nom = nom, douteux = v == "?" })
	end
	for _, list in pairs(groups) do
		table.sort(list, function(a, b) return a.nom < b.nom end)
	end
	return groups
end

function LuneForage:optionLines(which, label)
	if which == "zone" then return self:zones(), self:zone() end
	local lines, at = {}, 1
	local choice = self:meteoChoice()
	for i, m in ipairs(MENU_METEO) do
		table.insert(lines, mod:t("meteo." .. m))
		if m == choice then at = i end
	end
	-- Sur la liste fermee, la meteo actuelle dit laquelle c'est.
	if label and choice == ACTUELLE then
		local now = self:currentMeteo()
		lines[at] = mod:t("meteo.now", now and mod:t("meteo.name." .. now) or mod:t("meteo.unknown"))
	end
	return lines, at
end

function LuneForage:openMenu(which)
	local menu = getUI("ui:interface:lune_forage_" .. which .. "_menu")
	if menu == nil then
		mod:say(mod:t("no_menu"))
		return
	end
	local lines = self:optionLines(which)
	local ok = pcall(function()
		local root = menu:getRootMenu()
		root:reset()
		for i, line in ipairs(lines) do
			local text = line
			if type(getUCtf8) == "function" then
				local okc, wrapped = pcall(getUCtf8, line)
				if okc and wrapped ~= nil then text = wrapped end
			end
			root:addLine(text, "lua", string.format("LuneForage:pick('%s', %d)", which, i), "lune_forage_" .. which .. i)
		end
		if #lines == 0 then root:addLine("-", "lua", "", "lune_forage_" .. which .. "_empty") end
	end)
	if not ok then
		mod:say(mod:t("no_menu"))
		return
	end
	pcall(launchContextMenuInGame, "ui:interface:lune_forage_" .. which .. "_menu")
end

function LuneForage:pick(which, index)
	if which == "zone" then
		if index >= 1 and index <= #self:zones() then mod:setSetting("zone", index) end
	elseif MENU_METEO[index] then
		mod:setSetting("meteo", MENU_METEO[index])
	end
	self:render()
end

function LuneForage:render()
	local win = self:window()
	if win == nil then return end
	if not win.opened then win.opened = true end
	self:updateGauge(win)
	local season = self:viewedSeason()
	local title = mod:t("season." .. season)
	win:find("season").hardtext = self.pinned == nil and mod:t("season_current", title) or title

	local data = LuneForageData
	for _, c in ipairs(SELECTORS) do
		local lines, at = self:optionLines(c.id, true)
		win:find(c.id .. "_label").hardtext = fitText(lines[at] or "", c.chars)
	end
	if data == nil or data.sorties == nil then
		win:find("info_tip").tooltip = bulle(mod:t("no_data"))
		win:find("empty").hardtext = mod:t("no_data")
		win:find("empty").active = true
		for r = 1, ROWS do win:find("row" .. r).active = false end
		self.renderedKey = nil
		self:disposer(0)
		return
	end
	win:find("info_tip").tooltip = bulle(mod:t("info_tip", data.releve_le or "?"))
	win:find("empty").hardtext = mod:t("empty")

	-- Les groupes vides ne prennent pas de ligne : les lignes remontent.
	local groups = self:materials(season)
	local r = 0
	for g = 1, #GROUPES do
		local list = groups[g]
		if list then
			r = r + 1
			local row = win:find("row" .. r)
			row.active = true
			for c = 1, COLS do
				local m = list[c]
				row:find("bg" .. c).active = m ~= nil
				row:find("slot" .. c).active = m ~= nil
				row:find("fade" .. c).active = m ~= nil and m.douteux
				local sheet = m and getSheetId("m" .. MATIERES[m.nom][1] .. "dxap" .. QUALITE[self.view] .. "01.sitem") or 0
				setDbProp(string.format("%sR%dC%d:SHEET", DB, r, c), sheet)
			end
		end
	end
	win:find("empty").active = r == 0
	for i = r + 1, ROWS do
		win:find("row" .. i).active = false
		for c = 1, COLS do setDbProp(string.format("%sR%dC%d:SHEET", DB, i, c), 0) end
	end
	self.renderedKey = self:key(season)
	self:disposer(r)
end

-- Range les n lignes affichees en colonnes, autant que la largeur en permet,
-- de haut en bas puis de gauche a droite ; le cadre et la fenetre prennent la
-- hauteur de la plus longue colonne. Sans n : le dernier rendu (redimensionnement).
function LuneForage:disposer(n)
	local win = self:window()
	if win == nil then return end
	n = n or self.lignes or ROWS
	self.lignes = n
	local w = tonumber(win.w) or WIN_W
	local cols = 1
	while cols < COLS_MAX and largeur(cols + 1) <= w do cols = cols + 1 end
	local parCol = math.max(1, math.ceil(n / cols))
	for i = 1, n do
		local row = win:find("row" .. i)
		local x, y = math.floor((i - 1) / parCol) * COL_W, GRID_TOP - ((i - 1) % parCol) * ROW_H
		if row.x ~= x or row.y ~= y then
			row.x, row.y = x, y
			row:invalidateCoords()
		end
	end
	local box = win:find("grid_box")
	if box.h ~= cadre(parCol) then
		box.h = cadre(parCol)
		box:invalidateCoords()
	end
	if tonumber(win.h) ~= hauteur(parCol) then win.h = hauteur(parCol) end
	self.wVue = tonumber(win.w)
end

-- Ce dont depend le contenu : la vue, la saison et la meteo du moment.
function LuneForage:key(season)
	return self.view .. "/" .. season .. "/" .. tostring(self:meteoChoice() == ACTUELLE and self:currentMeteo())
end

---------------------------------------------------------------------------------------------------
-- Boutons et commande

function LuneForage:setView(view)
	self.view = view
	self:render()
end

function LuneForage:shiftSeason(delta)
	local shown, current = self:viewedSeason()
	local wanted = ((shown - 1 + delta) % 4) + 1
	self.pinned = wanted ~= current and wanted or nil
	self:render()
end

-- Chaque seconde tant que la fenetre est ouverte : la jauge, et tout le contenu
-- quand la saison ou la meteo du moment a change.
function LuneForage:tick()
	local now = nltime.getLocalTime()
	if now - self.lastUpdate < 1000 then return end
	self.lastUpdate = now
	local win = self:window()
	if win == nil then return end
	self:updateGauge(win)
	if self:key((self:viewedSeason())) ~= self.renderedKey then self:render() end
	-- Largeur changee sans on_resize (position restauree, ecran plus petit...).
	if tonumber(win.w) ~= self.wVue then self:disposer() end
end

function LuneForage:toggle()
	local win = self:window()
	win.active = not win.active
	if win.active then self:render() end
end

mod:onCommand("lune", function()
	LuneForage:toggle()
end)

mod:onStart(function()
	setOnDraw(LuneForage:window(), "LuneForage:tick()")
	LuneForage:render()
end)
