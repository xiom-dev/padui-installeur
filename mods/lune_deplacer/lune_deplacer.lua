-- Deplacement multiple : une fenetre (/move) qui montre les objets d'un
-- inventaire ; on clique ceux a deplacer, on choisit la destination, et le
-- bouton Deplacer les envoie un par un.
--
-- Chaque deplacement est celui du glisser-deposer du jeu : l'action
-- swap_item, appelee sur une case vide de la destination avec la case de
-- l'objet en source. Une pile ouvre la fenetre "combien ?" du jeu, deja
-- remplie avec la pile entiere : on la valide par sa propre procedure
-- (stack_dialog_ok), comme le bouton OK. Un objet part apres la confirmation
-- du precedent (sa case source a change). Vers le hall de guilde, par lots
-- (depuis le 27/11/2026, voir stepHall) : le hall seul confirme un depot (le
-- jeu vide la case du sac d'une pile sans attendre le serveur).
--
-- Le hall a plusieurs coffres : le troisieme choix (Coffre) dit lequel. C'est
-- le coffre affiche par la fenetre du jeu (le meme reglage).

local mod = ModLoader:get("lune_deplacer")

local function esc(text)
	return (string.gsub(text, '[&<>"]', { ["&"] = "&amp;", ["<"] = "&lt;", [">"] = "&gt;", ['"'] = "&quot;" }))
end

LuneDeplacer = LuneDeplacer or {}
local D = LuneDeplacer
D.from, D.to = D.from or 1, D.to or 2
D.selected = D.selected or {}

-- Les inventaires : ou trouver la liste de leurs cases dans l'interface (la
-- premiere qui existe : fenetre Inventaire a onglets, sinon fenetre a part).
local LISTE = ":iil:bag_list"
local INVENTAIRES = {
	{ key = "inv.bag", listes = { "ui:interface:inventory:content:bag", "ui:interface:inv_bag:content" } },
	{ key = "inv.room", listes = { "ui:interface:inventory:content:room", "ui:interface:inv_room:content" } },
	{ key = "inv.guild", guild = true,
	  listes = { "ui:interface:inventory:content:guild", "ui:interface:inv_guild:content" } },
}
for i = 0, 6 do
	table.insert(INVENTAIRES, { key = "inv.pa" .. (i + 1),
		listes = { "ui:interface:inventory:content:pa" .. i, "ui:interface:inv_pa" .. i .. ":content" } })
end
local COFFRE_JEU = "UI:SAVE:GUILD_INVENTORY_CHEST_A"
local COFFRES_MAX = 20          -- SERVER:GUILD:CHEST:0 a 19
local MAX_CASES = 2000          -- garde-fou : un inventaire en a au plus 1000
local ATTENTE_MAX = 40          -- ticks serveur (environ 4 s) sans reponse : on arrete
local ESSAIS_MAX = 3           -- envois d'un meme objet avant d'arreter (hall : voir step)
-- Vers le hall (depuis le 27/11/2026) : LOT_HALL depots envoyes d'un coup, puis
-- on attend que le hall ne bouge plus pendant CALME ticks.
local LOT_HALL = 10
local CALME = 5

local SLOT = 44
-- La fenetre s'etire en largeur et en hauteur : de COLS_MIN a COLS_MAX
-- colonnes, de ROWS_MIN a ROWS_MAX lignes de cases (toutes construites, Lua
-- n'allume que celles qui tiennent).
local COLS_MIN, COLS_MAX, COLS = 8, 16, 12
local ROWS_MIN, ROWS_MAX, ROWS = 3, 12, 9
local function largeur(c) return 16 + c * SLOT + 8 end
local WIN_W = largeur(COLS)
local GRID_TOP = -96
-- Hauteur de la fenetre pour r lignes : l'en-tete (16), le haut de la grille,
-- les lignes, puis le bas (une ligne de texte, le bouton Deplacer, et les 12 px
-- que la bordure cache).
local HAUT, BAS = 16 - GRID_TOP, 88
local function hauteur(r) return HAUT + r * SLOT + BAS end
local WIN_H = hauteur(ROWS)
local VIDE = "UI:TEMP:LUNE_DEPLACER:VIDE"
local COMBO_H, DD_Y = 20, -8
local SELECTORS = {
	{ id = "from", label = "from", x = 8, w = 118, chars = 14 },
	{ id = "to", label = "to", x = 132, w = 118, chars = 14 },
	-- Seulement quand le hall de guilde est la source ou la destination.
	{ id = "chest", label = "chest", x = 256, w = 112, chars = 13 },
}

local function fitText(text, chars)
	if utf8.len(text) == nil or utf8.len(text) <= chars then return text end
	return text:sub(1, utf8.offset(text, chars - 2) - 1) .. "..."
end

local function nom(inv)
	if inv.n then return mod:t(inv.key, inv.n) end
	return mod:t(inv.key)
end

---------------------------------------------------------------------------------------------------
-- Fenetre

local function windowXml()
	local x = {}
	local function add(s) table.insert(x, s) end
	-- Le fond des menus du jeu (CM_M.tga) est translucide dans l'image meme
	-- (alpha 179). Un cadre de menu ne trouve que les images des planches du
	-- jeu (getTextureIdFromName), pas un .tga pose a cote : on prend deux gris
	-- pleins de la planche, grey_10 (presque noir) pour le bord, grey_30 dedans.
	add([[<options name="lune_deplacer_menu_back">
	<param name="tx_tl" value="grey_10.tga" /><param name="tx_t" value="grey_10.tga" />
	<param name="tx_tr" value="grey_10.tga" /><param name="tx_l" value="grey_10.tga" />
	<param name="tx_blank" value="grey_30.tga" /><param name="tx_r" value="grey_10.tga" />
	<param name="tx_bl" value="grey_10.tga" /><param name="tx_b" value="grey_10.tga" />
	<param name="tx_br" value="grey_10.tga" />
</options>]])
	for _, c in ipairs(SELECTORS) do
		add(string.format('<group type="menu" id="lune_deplacer_%s_menu" options="lune_deplacer_menu_back" case_mode="0" global_color="false" />', c.id))
	end
	for _, leaf in ipairs({ "SHEET", "QUALITY", "QUANTITY" }) do
		add(string.format('<variable entry="%s:%s" type="sint32" value="0" />', VIDE, leaf))
	end
	add(string.format([[
<group type="container" id="lune_deplacer_main" x="360" y="-160" w="%d" h="%d" posref="TL TL"
	title="" global_color="true" header_color="UI:SAVE:WIN:COLORS:INV"
	movable="true" resizer="true" openable="true" opened="true" active="false" savable="true"
	on_open="lua" on_open_params="LuneDeplacer:render()"
	pop_min_w="%d" pop_max_w="%d" pop_min_h="%d" pop_max_h="%d" on_resize="lua" on_resize_params="LuneDeplacer:redimensionner()">
	<group id="header_closed" x="0" y="0" w="0" h="16" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="16" posref="TL TL"
		group_onclick_r="active_menu" group_params_r="menu=ui:interface:base_menu_with_color" />
	<!-- Titre a nous : celui du conteneur reprend a chaque image la couleur du
	     bandeau. Pose sur la fenetre et non dans header_opened, qui le coupait
	     (16 px de haut). Position et taille = layer0 du jeu (x 8, y -7, 13). -->
	<view type="text" id="titre" posref="TL TL" x="8" y="-7" fontsize="13" shadow="true"
		global_color="false" color="150 210 255 255" hardtext="{{title}}" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL">]], WIN_W, WIN_H, largeur(COLS_MIN), largeur(COLS_MAX),
		hauteur(ROWS_MIN), hauteur(ROWS_MAX)))

	-- Les deux listes : De, Vers. Un fond, le choix, une fleche, et un bouton
	-- transparent qui ouvre la liste en menu (pas de combo_box : liee a la
	-- base, elle fait planter le client).
	for _, c in ipairs(SELECTORS) do
		add(string.format([[
		<view type="text" id="%s_title" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="255 200 80 255" hardtext="{{%s}}" />
		<view type="bitmap" id="%s_back" texture="W_box_blank.tga" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" inherit_gc_alpha="true" />
		<view type="text" id="%s_label" posref="TL TL" x="%d" y="%d" fontsize="10" shadow="true"
			global_color="false" color="255 255 255 192" hardtext="" />
		<view type="bitmap" id="%s_arrow" texture="W_arrow_down_2.tga" posref="TL TL" x="%d" y="%d"
			scale="true" w="8" h="8" global_color="false" />
		<ctrl type="button" id="%s_open" button_type="push_button" posref="TL TL" x="%d" y="%d"
			w="%d" h="%d" scale="true" tx_normal="blank.tga" tx_pushed="blank.tga" tx_over="blank.tga"
			color="0 0 0 0" col_over="255 255 255 30" col_pushed="255 255 255 30"
			global_color_normal="false" onclick_l="lua" params_l="LuneDeplacer:openMenu('%s')" tooltip="" />]],
			c.id, c.x, DD_Y, c.label,
			c.id, c.x, DD_Y - 14, c.w, COMBO_H,
			c.id, c.x + 5, DD_Y - 18,
			c.id, c.x + c.w - 13, DD_Y - 20,
			c.id, c.x, DD_Y - 14, c.w, COMBO_H, c.id))
	end

	-- Tout, Aucun et le nombre d'objets ; a droite, les pages.
	add(string.format([[
		<ctrl style="new_element_content" id="all" posref="TL TL" x="8" y="%d"
			hardtext="{{all}}" onclick_l="lua" params_l="LuneDeplacer:selectAll(true)" />
		<ctrl style="new_element_content" id="none" posparent="all" posref="MR ML" x="6" y="0"
			hardtext="{{none}}" onclick_l="lua" params_l="LuneDeplacer:selectAll(false)" />
		<view type="text" id="count" posparent="none" posref="MR ML" x="10" y="0" fontsize="10" shadow="true"
			global_color="false" color="255 255 255 192" hardtext="" />
		<ctrl style="new_element_content" id="next" posref="TR TR" x="-8" y="%d"
			hardtext="{{next}}" onclick_l="lua" params_l="LuneDeplacer:shiftPage(1)" />
		<view type="text" id="page" posparent="next" posref="ML MR" x="-8" y="0" fontsize="10" shadow="true"
			global_color="false" color="255 255 255 192" hardtext="" />
		<ctrl style="new_element_content" id="prev" posparent="page" posref="ML MR" x="-8" y="0"
			hardtext="{{prev}}" onclick_l="lua" params_l="LuneDeplacer:shiftPage(-1)" />]], -62, -62))

	-- La grille : la case de boutique du jeu (fond w_slot_item et controle de
	-- fiche). Lua pointe la fiche sur l'objet de l'inventaire (sa propriete
	-- sheet, comme la barre d'objets de PadUI) ; le voile marque la selection.
	for r = 1, ROWS_MAX do
		for c = 1, COLS_MAX do
			local n = (r - 1) * COLS_MAX + c
			local sx, sy = 12 + (c - 1) * SLOT, GRID_TOP - (r - 1) * SLOT
			add(string.format([[
		<view type="bitmap" id="bg%d" posref="TL TL" x="%d" y="%d" w="40" h="40" scale="true" texture="w_slot_item.tga" global_color="false" active="false" />
		<ctrl type="sheet" id="slot%d" posref="TL TL" x="%d" y="%d" value="%s" onclick_l="lua" params_l="LuneDeplacer:click(%d)" onclick_r="open_help_auto"
			tooltip_parent="ctrl" tooltip_posref="BM TM" tooltip_posref_alt="TM BM" active="false" />
		<view type="bitmap" id="sel%d" posref="TL TL" x="%d" y="%d" w="40" h="40" scale="true" texture="blank.tga"
			global_color="false" color="110 235 225 110" render_layer="4" active="false" />]],
				n, sx, sy, n, sx, sy, VIDE, n, n, sx, sy))
		end
	end
	add(string.format([[
		<view type="text" id="status" posref="BL BL" x="10" y="40" fontsize="10" shadow="true" multi_line="false"
			line_maxw="%d" global_color="false" color="255 255 255 192" hardtext="" />
		<ctrl style="new_element_content" id="move" posref="BR BR" x="-8" y="14"
			hardtext="" onclick_l="lua" params_l="LuneDeplacer:start()" />
	</group>
	<!-- La molette sur la grille : une ligne par cran (comme les listes du jeu).
	     Lua ne fait que repointer les cases visibles, sans relire l'inventaire.
	     Posee sur la fenetre et non dans le contenu : les cases d'objets du
	     contenu passeraient avant elle. Sous l'en-tete de 16 px. -->
	<group id="molette" type="group_wheel" posref="TL TL" x="12" y="%d" w="352" h="264"
		on_wheel_up="lua" on_wheel_up_params="LuneDeplacer:defiler(-1)"
		on_wheel_down="lua" on_wheel_down_params="LuneDeplacer:defiler(1)" />
</group>
<tree node="lune_deplacer_main" />]], WIN_W - 20, GRID_TOP - 16))
	return (string.gsub(table.concat(x, "\n"), "{{([%w_.]+)}}", function(key) return esc(mod:t(key)) end))
end

mod:addUI(windowXml())

---------------------------------------------------------------------------------------------------
-- Inventaires

function D:window()
	return getUI("ui:interface:lune_deplacer_main")
end

-- La liste des cases d'un inventaire (son chemin), ou nil.
function D:liste(index)
	for _, chemin in ipairs(INVENTAIRES[index].listes) do
		if getUI(chemin .. LISTE) ~= nil then return chemin .. LISTE end
	end
	return nil
end

-- Les cases d'un inventaire : { { id = chemin de la case, db = sa branche } }.
function D:cases(index)
	local liste = self:liste(index)
	local cases = {}
	if liste == nil then return cases end
	for i = 0, MAX_CASES - 1 do
		local id = liste .. ":list:sheet" .. i
		local ctrl = getUI(id)
		if ctrl == nil then break end
		local db = ctrl.sheet
		if type(db) == "string" and db ~= "" then table.insert(cases, { id = id, db = db }) end
	end
	return cases
end

local function fiche(db)
	return tonumber(getDbProp(db .. ":SHEET")) or 0
end

-- Le tri, par groupes dans cet ordre : amplis, armes, munitions, cristaux de
-- seve, potions et oeufs, armures, boucliers, bijoux, puis le reste. Les
-- pieces d'une armure (meme peuple, meme poids) et celles d'une parure (meme
-- peuple) se suivent dans l'ordre du corps, la plus haute qualite d'abord ;
-- leur couleur ne compte pas. Les fiches du jeu se lisent ainsi : ic + peuple
-- + a + poids (l, m, h) + piece pour une armure, ic + peuple + j + piece pour
-- un bijou, ic + peuple + m2ms pour un ampli, avec _2 ou _3 pour les variantes.
local PIECES_ARMURE = { h = 1, v = 2, s = 3, g = 4, p = 5, b = 6 }
local PIECES_BIJOU = { d = 1, e = 2, p = 3, b = 4, r = 5, a = 6 }
local GROUPES = { AMMO = 3, ITEM_SAP_RECHARGE = 4, CRYSTALLIZED_SPELL = 4, CONSUMABLE = 5, FOOD = 5,
	ARMOR = 6, SHIELD = 7, JEWELRY = 8 }
local familles = {}

local function famille(id)
	if familles[id] == nil then
		local ok, f = pcall(function() return getSheetFamily(getSheetName(id)) end)
		familles[id] = ok and tostring(f):upper() or ""
	end
	return familles[id]
end

local function cleDeTri(case)
	local id = fiche(case.db)
	local ok, nomFiche = pcall(getSheetName, id)
	nomFiche = ok and type(nomFiche) == "string" and nomFiche:gsub("%.sitem$", "") or tostring(id)
	local qualite = string.format("%04d", 9999 - (tonumber(getDbProp(case.db .. ":QUALITY")) or 0))
	local f = famille(id)
	local groupe = GROUPES[f] or 9
	if f == "MELEE_WEAPON" or f == "RANGE_WEAPON" then groupe = nomFiche:match("^ic%a+m2ms") and 1 or 2 end
	local peuple, poids, piece, variante = nomFiche:match("^ic(%a)a([lmh])(%a)(.*)$")
	if peuple and PIECES_ARMURE[piece] then
		return table.concat({ groupe, peuple .. poids .. variante, qualite, PIECES_ARMURE[piece] }, "|")
	end
	local bPeuple, bPiece, bVariante = nomFiche:match("^ic(%a)j(%a)(.*)$")
	if bPeuple and PIECES_BIJOU[bPiece] then
		return table.concat({ groupe, bPeuple .. bVariante, qualite, PIECES_BIJOU[bPiece] }, "|")
	end
	return table.concat({ groupe, nomFiche, qualite }, "|")
end

-- Le hall de guilde est-il la source ou la destination ?
function D:avecHall()
	return INVENTAIRES[self.from].guild or INVENTAIRES[self.to].guild
end

-- Les coffres du hall : { { index = 0.., nom = "..." } }, dans l'ordre du jeu.
function D:coffres()
	local liste = {}
	for i = 0, COFFRES_MAX - 1 do
		local ok, id = pcall(getDbProp, "SERVER:GUILD:CHEST:" .. i .. ":NAME")
		id = ok and tonumber(id) or 0
		if id > 0 then
			local nomCoffre = mod:t("chest_n", i + 1)
			pcall(function()
				if isSrvStringAvailable(id) then
					local texte = getSrvString(id):toUtf8():gsub("%s+$", "")
					if texte ~= "" then nomCoffre = texte end
				end
			end)
			table.insert(liste, { index = i, nom = nomCoffre })
		end
	end
	return liste
end

-- Le coffre affiche par le jeu (255 : aucun encore choisi, donc le premier).
function D:coffreJeu()
	local ok, v = pcall(getDbProp, COFFRE_JEU)
	v = ok and tonumber(v) or 0
	if v < 0 or v >= COFFRES_MAX then v = 0 end
	return v
end

-- Montre le coffre index dans la fenetre du jeu, comme sa liste deroulante
-- (inventory.lua : updateChest). Ses cases sont celles que lit ce mod.
function D:montrerCoffre(index)
	pcall(runCommand, "a", "setGuildInventoryChest", "A", index)
	if type(doUpdateChest) == "function" then pcall(doUpdateChest, index, "A", "") end
	for _, id in ipairs({ "ui:interface:inventory:content:guild:ibw:chest",
		"ui:interface:inv_guild:header_opened:ibw:chest" }) do
		pcall(function()
			local combo = getUI(id)
			if combo then combo.selection = index end
		end)
	end
end

-- Les objets presents dans l'inventaire source, tries.
function D:objets()
	local liste = {}
	for _, case in ipairs(self:cases(self.from)) do
		if fiche(case.db) ~= 0 then
			case.cle = cleDeTri(case) .. "|" .. case.db
			table.insert(liste, case)
		end
	end
	table.sort(liste, function(a, b) return a.cle < b.cle end)
	return liste
end

---------------------------------------------------------------------------------------------------
-- Affichage

function D:optionLines()
	local lines = {}
	for _, inv in ipairs(INVENTAIRES) do table.insert(lines, nom(inv)) end
	return lines
end

function D:status(texte)
	local win = self:window()
	if win then win:find("status").hardtext = texte end
end

function D:nbSelected()
	local n = 0
	for db in pairs(self.selected) do
		if self.present and self.present[db] then n = n + 1 end
	end
	return n
end

function D:render()
	local win = self:window()
	if win == nil then return end
	-- Reduite d'un clic sur son en-tete : rien a remplir ; on_open la remplit
	-- quand elle se rouvre.
	if not win.opened then return end
	local lines = self:optionLines()
	win:find("from_label").hardtext = fitText(lines[self.from] or "", SELECTORS[1].chars)
	win:find("to_label").hardtext = fitText(lines[self.to] or "", SELECTORS[2].chars)
	local hall = self:avecHall() and true or false
	for _, part in ipairs({ "title", "back", "label", "arrow", "open" }) do
		local el = win:find("chest_" .. part)
		if el and el.active ~= hall then el.active = hall end
	end
	if hall then
		local courant = self:coffreJeu()
		local texte = mod:t("chest_n", courant + 1)
		for _, c in ipairs(self:coffres()) do
			if c.index == courant then texte = c.nom end
		end
		win:find("chest_label").hardtext = fitText(texte, SELECTORS[3].chars)
	end
	self.items = self:objets()
	self.present = {}
	for _, o in ipairs(self.items) do self.present[o.db] = true end
	self:redimensionner(true)
	win:find("count").hardtext = mod:t("count", #self.items)
	self:remplir(win)
	win:find("move").hardtext = mod:t("move", self:nbSelected())
	-- Le bilan du dernier lot reste affiche jusqu'a la prochaine action.
	if not self.queue then
		if self.message then self:status(self.message)
		-- Plus d'explication en bas quand tout va bien (demande de Ludo) : la
		-- ligne ne sert qu'aux messages et a l'inventaire vide.
		elseif #self.items == 0 then self:status(mod:t("empty")) else self:status("") end
	end
	self.lastRender = nltime.getLocalTime()
end

-- Le nombre de colonnes et de lignes qui tiennent dans la fenetre (gardes
-- dans les reglages "colonnes" et "lignes"), puis les cases.
function D:redimensionner(sansRemplir)
	local win = self:window()
	if win == nil or self.items == nil then return end
	local w = tonumber(win.w) or WIN_W
	local h = tonumber(win.h) or WIN_H
	-- Fenetre fermee, repliee ou pas encore dessinee (le jeu appelle aussi
	-- on_resize avec l'en-tete seul) : plus petite que sa taille minimale,
	-- elle ne dit rien de la taille choisie ; rien n'est retenu ni refait.
	-- (03/11 : 3 lignes x 8 colonnes, le minimum, avait ete retenu a la
	-- place de la taille du joueur, perdue a chaque connexion.)
	if not win.active or w < largeur(COLS_MIN) - 2 or h < hauteur(ROWS_MIN) - 2 then return end
	local cols = math.max(COLS_MIN, math.min(COLS_MAX, math.floor((w - 24) / SLOT)))
	local rows = math.max(ROWS_MIN, math.min(ROWS_MAX, math.floor((h - HAUT - BAS) / SLOT)))
	-- Le jeu appelle on_resize a chaque pas de souris pendant l'etirement :
	-- la grille n'est refaite que si une ligne ou une colonne change.
	local change = false
	if cols ~= self.cols then
		if self.cols and cols ~= mod:setting("colonnes") then mod:setSetting("colonnes", cols) end
		self.cols, change = cols, true
	end
	if rows ~= self.rows then
		if self.rows and rows ~= mod:setting("lignes") then mod:setSetting("lignes", rows) end
		self.rows, change = rows, true
	end
	if change and not sansRemplir then self:remplir(win) end
end

-- Les cases visibles, a partir de la ligne self.ligne (0 = la premiere).
function D:remplir(win)
	local cols, rows = self.cols or COLS, self.rows or ROWS
	local parPage = cols * rows
	local pages = math.max(1, math.ceil(#self.items / parPage))
	local derniere = math.max(0, math.ceil(#self.items / cols) - rows)
	self.ligne = math.max(0, math.min(derniere, self.ligne or 0))
	local page = self.ligne >= derniere and pages or math.floor(self.ligne / rows) + 1
	win:find("page").hardtext = mod:t("page", page, pages)
	self.decalage = self.ligne * cols
	-- La zone de la molette suit la grille.
	local molette = win:find("molette")
	if molette and (molette.w ~= cols * SLOT or molette.h ~= rows * SLOT) then
		molette.w, molette.h = cols * SLOT, rows * SLOT
		win:invalidateCoords()
	end
	-- La case n de la grille (COLS_MAX par ligne) montre l'objet rang de la
	-- page, compte sur les colonnes visibles.
	-- Les vues de chaque case sont cherchees une seule fois (find est lent),
	-- et une propriete n'est ecrite que si elle change.
	self.rang = {}
	self.vues = self.vues or {}
	for n = 1, COLS_MAX * ROWS_MAX do
		local r, c = math.floor((n - 1) / COLS_MAX) + 1, (n - 1) % COLS_MAX + 1
		local rang = (c <= cols and r <= rows) and (r - 1) * cols + c or nil
		self.rang[n] = rang
		local o = rang and self.items[self.decalage + rang] or nil
		local v = self.vues[n]
		if v == nil then
			v = { bg = win:find("bg" .. n), slot = win:find("slot" .. n), sel = win:find("sel" .. n) }
			self.vues[n] = v
		end
		local plein, sheet = o ~= nil, o and o.db or VIDE
		local choisi = plein and self.selected[o.db] == true
		if v.plein ~= plein then v.bg.active, v.slot.active, v.plein = plein, plein, plein end
		if v.sheet ~= sheet then v.slot.sheet, v.sheet = sheet, sheet end
		if v.choisi ~= choisi then v.sel.active, v.choisi = choisi, choisi end
	end
end

---------------------------------------------------------------------------------------------------
-- Boutons

function D:click(n)
	if self.queue then return end
	self.message = nil
	local rang = self.rang and self.rang[n]
	local o = rang and self.items and self.items[(self.decalage or 0) + rang]
	if o == nil then return end
	self.selected[o.db] = not self.selected[o.db] or nil
	self:render()
end

function D:selectAll(on)
	if self.queue then return end
	self.message = nil
	self.selected = {}
	if on then
		for _, o in ipairs(self.items or {}) do self.selected[o.db] = true end
	end
	self:render()
end

-- Les boutons Prec. et Suiv. : une page de lignes.
function D:shiftPage(delta)
	self:defiler(delta * (self.rows or ROWS))
end

-- La molette : delta lignes.
function D:defiler(delta)
	if self.queue then return end
	self.ligne = (self.ligne or 0) + delta
	local win = self:window()
	if win and self.items then self:remplir(win) end
end

-- Les lignes d'une liste : les inventaires, ou les coffres du hall.
function D:menuLines(which)
	if which ~= "chest" then return self:optionLines() end
	local lines = {}
	for _, c in ipairs(self:coffres()) do table.insert(lines, c.nom) end
	return lines
end

function D:openMenu(which)
	if self.queue then return end
	local menu = getUI("ui:interface:lune_deplacer_" .. which .. "_menu")
	if menu == nil then
		mod:say(mod:t("no_menu"))
		return
	end
	local ok = pcall(function()
		local root = menu:getRootMenu()
		root:reset()
		for i, line in ipairs(self:menuLines(which)) do
			local text = line
			if type(getUCtf8) == "function" then
				local okc, wrapped = pcall(getUCtf8, line)
				if okc and wrapped ~= nil then text = wrapped end
			end
			root:addLine(text, "lua", string.format("LuneDeplacer:pick('%s', %d)", which, i), "lune_deplacer_" .. which .. i)
		end
	end)
	if not ok then
		mod:say(mod:t("no_menu"))
		return
	end
	pcall(launchContextMenuInGame, "ui:interface:lune_deplacer_" .. which .. "_menu")
end

function D:pick(which, index)
	self.message = nil
	if which == "chest" then
		local c = self:coffres()[index]
		if c == nil then return end
		self:montrerCoffre(c.index)
		self.selected = {}
		self.ligne = 0
		self:render()
		-- Le serveur envoie le contenu du coffre un peu apres : relire bientot.
		self.lastRender = nltime.getLocalTime() - 8500
		return
	end
	if INVENTAIRES[index] == nil then return end
	if which == "from" then
		if index ~= self.from then
			self.from = index
			self.selected = {}
			self.ligne = 0
		end
	else
		self.to = index
	end
	self:render()
end

---------------------------------------------------------------------------------------------------
-- Deplacement, un objet a la fois

function D:start()
	if self.queue then return end
	if self.from == self.to then
		self.message = mod:t("same")
		self:status(self.message)
		return
	end
	local file = {}
	for _, o in ipairs(self.items or {}) do
		if self.selected[o.db] then table.insert(file, { id = o.id, db = o.db, fiche = fiche(o.db) }) end
	end
	if #file == 0 then return end
	-- Les cases de la destination, lues une fois pour tout le lot.
	self.queue = { items = file, next = 1, done = 0, reserved = {}, dest = self:cases(self.to),
		versHall = INVENTAIRES[self.to].guild }
	self:status(mod:t("running", 0, #file))
end

-- Une case vide de la destination, pas deja promise a un objet de ce lot.
function D:caseLibre()
	for _, case in ipairs(self.queue.dest) do
		if fiche(case.db) == 0 and not self.queue.reserved[case.db] then return case end
	end
	return nil
end

-- Le contenu des cases de la destination (fiche et quantite) en un texte :
-- il change quand le serveur a range l'objet.
function D:etat(cases)
	local t = {}
	for i, case in ipairs(cases) do
		t[i] = fiche(case.db) .. "x" .. (tonumber(getDbProp(case.db .. ":QUANTITY")) or 0)
	end
	return t
end

function D:empreinte(cases)
	return table.concat(self:etat(cases), ",")
end

function D:finish(texte)
	self.queue = nil
	self.selected = {}
	self.message = texte
	self:render()
end

-- A chaque tick du serveur : attendre la confirmation du deplacement en cours,
-- sinon lancer le suivant.
-- 15/11/2026 (Ludo : "tres lent") : un tick de gagne par objet. Hors hall, le
-- suivant part dans le tick meme ou le precedent est confirme (avant : au tick
-- d'apres) ; les objets qui ont bouge depuis la selection sont sautes tous dans
-- le meme tick (avant : un tick chacun). L'attente de la confirmation reste.
-- Vers le hall : stepHall, par lots.
function D:step()
	local q = self.queue
	if q == nil then return end
	if q.versHall then return self:stepHall() end
	local w = q.waiting
	if w then
		local parti = fiche(w.db) ~= w.fiche
		local arrive = not q.versHall or self:empreinte(q.dest) ~= w.empreinte
		if not (parti and arrive) then
			w.ticks = w.ticks + 1
			if w.ticks > ATTENTE_MAX then
				-- Nothing happened: the hall can refuse a deposit without a word
				-- when its session counter changed on the server (another
				-- member used the hall); the next try, with the new counter,
				-- goes through (seen 02/11/2026: each first deposit lost, the
				-- second one by hand accepted). Resend the same item, up to
				-- ESSAIS_MAX times, while it is still in its source slot.
				if not parti and w.essais < ESSAIS_MAX and self:envoyer(w.objet, w.essais + 1, w.case) then return end
				self:finish(mod:t("stopped", q.done))
			end
			return
		end
		q.done = q.done + 1
		q.waiting = nil
		self:status(mod:t("running", q.done, #q.items))
		if q.versHall then return end
	end
	-- Le prochain objet encore a sa place ; ceux qui ont bouge depuis la
	-- selection sont sautes sans attendre.
	while true do
		local o = q.items[q.next]
		if o == nil then
			self:finish(mod:t("done", q.done))
			return
		end
		q.next = q.next + 1
		if fiche(o.db) == o.fiche and getUI(o.id) ~= nil then
			if not self:envoyer(o, 1) then self:finish(mod:t("stopped", q.done)) end
			return
		end
	end
end

-- Send one item to a free slot of the destination, and wait for it (step).
-- A resend reuses the slot of the refused try while it is still empty.
-- False when the destination has no free slot left.
function D:envoyer(o, essais, avant)
	local q = self.queue
	local libre = self:caseLibre()
	if avant and fiche(avant.db) == 0 then libre = avant end
	if libre == nil then return false end
	q.reserved[libre.db] = true
	q.waiting = { db = o.db, fiche = o.fiche, ticks = 0, essais = essais, objet = o, case = libre,
		empreinte = q.versHall and self:empreinte(q.dest) or nil }
	runAH(getUI(libre.id), "swap_item", "src=" .. o.id)
	-- Une pile : la fenetre "combien ?" s'ouvre avec la pile entiere ; on la
	-- valide comme son bouton OK.
	local pile = getUI("ui:interface:stack_dialog")
	if pile ~= nil and pile.active then runAH(nil, "proc", "stack_dialog_ok") end
	return true
end

-- Vers le hall, par lots (27/11/2026). Le serveur (ryzomcore,
-- CGuild::putItem) ne verifie pas le compteur de session pour un depot et
-- range l'objet lui-meme dans une case libre : rien n'oblige a attendre la
-- reponse de chaque depot. LOT_HALL depots partent dans le meme tick ; le lot
-- est fini quand chaque objet a quitte le sac et que le hall n'a plus bouge
-- depuis CALME ticks (ou apres ATTENTE_MAX ticks). Ceux restes dans le sac
-- repartent dans le lot suivant, ESSAIS_MAX envois au plus chacun.
function D:deposer(o)
	local libre = self:caseLibre()
	if libre == nil then return false end
	self.queue.reserved[libre.db] = true
	runAH(getUI(libre.id), "swap_item", "src=" .. o.id)
	local pile = getUI("ui:interface:stack_dialog")
	if pile ~= nil and pile.active then runAH(nil, "proc", "stack_dialog_ok") end
	return true
end

function D:stepHall()
	local q = self.queue
	local lot = q.lot
	local objets = {}
	if lot then
		local etat = self:etat(q.dest)
		local e = table.concat(etat, ",")
		if e ~= lot.empreinte then
			lot.empreinte, lot.calme, lot.bouge = e, 0, true
		else
			lot.calme = lot.calme + 1
		end
		lot.ticks = lot.ticks + 1
		local encore, partis = {}, 0
		for _, o in ipairs(lot.objets) do
			if fiche(o.db) == o.fiche then table.insert(encore, o) else partis = partis + 1 end
		end
		local fini = #encore == 0 and lot.bouge and lot.calme >= CALME
		if not fini and lot.ticks <= ATTENTE_MAX then return end
		-- a stack leaves the bag at once (the game empties its slot without
		-- waiting): only the hall slots that changed prove a deposit
		local arrives = 0
		for i, v in ipairs(etat) do
			if v ~= lot.avant[i] and not v:find("^0x") then arrives = arrives + 1 end
		end
		q.done = q.done + math.min(partis, arrives)
		q.lot = nil
		self:status(mod:t("running", q.done, #q.items))
		-- still in the bag: sent again first, up to ESSAIS_MAX times
		for _, o in ipairs(encore) do
			o.essais = o.essais + 1
			if o.essais > ESSAIS_MAX or getUI(o.id) == nil then
				self:finish(mod:t("stopped", q.done))
				return
			end
			table.insert(objets, o)
		end
	end
	while #objets < LOT_HALL do
		local o = q.items[q.next]
		if o == nil then break end
		q.next = q.next + 1
		if fiche(o.db) == o.fiche and getUI(o.id) ~= nil then
			o.essais = 1
			table.insert(objets, o)
		end
	end
	if #objets == 0 then
		self:finish(mod:t("done", q.done))
		return
	end
	-- the hall is up to date now: every empty slot can be used again
	q.reserved = {}
	local envoyes = {}
	for _, o in ipairs(objets) do
		if not self:deposer(o) then break end
		table.insert(envoyes, o)
	end
	if #envoyes == 0 then
		self:finish(mod:t("stopped", q.done))
		return
	end
	local avant = self:etat(q.dest)
	q.lot = { objets = envoyes, avant = avant, empreinte = table.concat(avant, ","), calme = 0, bouge = false, ticks = 0 }
end

function D:tick()
	-- La fenetre a change de taille : autant de lignes que de place.
	local win = self:window()
	if win and win.active and self.items and (tonumber(win.h) ~= self.hVue or tonumber(win.w) ~= self.wVue) then
		self.hVue, self.wVue = tonumber(win.h), tonumber(win.w)
		self:redimensionner()
	end
	if self.queue then
		self:step()
		return
	end
	-- Fenetre ouverte : la grille relit l'inventaire toutes les 10 s seulement
	-- (le relire et le trier a chaque instant faisait ramer le jeu).
	local win = self:window()
	if win and win.active and nltime.getLocalTime() - (self.lastRender or 0) > 10000 then self:render() end
end

function D:toggle()
	local win = self:window()
	win.active = not win.active
	if win.active then self:render() end
end

mod:onCommand("move", function()
	LuneDeplacer:toggle()
end)

mod:onStart(function()
	-- La taille choisie la derniere fois.
	local lignes = math.max(ROWS_MIN, math.min(ROWS_MAX, mod:setting("lignes")))
	local colonnes = math.max(COLS_MIN, math.min(COLS_MAX, mod:setting("colonnes")))
	LuneDeplacer:window().h = hauteur(lignes)
	LuneDeplacer:window().w = largeur(colonnes)
	local tick = "@UI:VARIABLES:CURRENT_SERVER_TICK"
	removeOnDbChange(LuneDeplacer:window(), tick)
	addOnDbChange(LuneDeplacer:window(), tick, "LuneDeplacer:tick()")
end)
