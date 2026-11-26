-- Partage de balise.
--
-- Envoi : une ligne "Partager avec la guilde" sur le menu du clic droit d'un
-- drapeau. Elle ecrit dans le canal de guilde (action talk, mode 3, celle de
-- la commande /g) une ligne lisible avec, a la fin, la position en code :
--   [Balise] Source supreme {B:12345/-6789}
-- La position vient de Balises (Beacon:placesNamed) : les drapeaux du joueur
-- (fichier save/landmarks_*.xml) et les epingles de Map Pins. Le jeu ne donne
-- pas aux mods la position d'un clic sur la carte, ni celle de ses propres
-- reperes (missions, teleporteurs...).
--
-- Reception : chaque seconde, les dernieres lignes des listes du chat (onglet
-- Guilde et fenetres de chat du joueur) sont lues comme le fait Joueurs ici
-- (right_click_params de la ligne). Une ligne avec le code, pas encore vue,
-- dresse une balise par Balises (Beacon:raise), a la hauteur du joueur comme
-- ses balises de drapeau. Rien si une balise est deja a moins de 3 m. Les
-- lignes deja dans le chat au demarrage ne comptent pas.

local mod = ModLoader:get("lune_balise")

LuneBalise = LuneBalise or {}
local L = LuneBalise

local TICK = "@UI:VARIABLES:CURRENT_SERVER_TICK"
local VEILLE = "lune_balise_veille"
local LIGNE = "lune_balise_partage"
-- Les menus du clic droit d'un drapeau et d'une epingle de Map Pins (les memes
-- que Balises).
local MENUS = { "user_land_mark_menu", "user_land_mark_menu_base", "map_menu", "map_menu_island" }
local CODE = "{B:(%-?%d+)/(%-?%d+)}"
local LISTES = { "ui:interface:main_chat:content:cb:guild:text_list",
	"ui:interface:main_chat:content:cb:user:text_list" }
for i = 0, 9 do LISTES[#LISTES + 1] = "ui:interface:main_chat:content:cb:dyn_chat" .. i .. ":text_list" end
local DERNIERES = 20            -- lignes relues a chaque passage, par liste
local PRES = 3                  -- metres : une balise deja la

-- Une fenetre cachee : seulement pour recevoir le tick du serveur.
mod:addUI(string.format([[
<group type="container" id="%s" x="0" y="0" w="1" h="1" posref="TL TL" title=""
	movable="false" openable="false" opened="true" active="false" savable="false">
	<group id="header_closed" x="0" y="0" w="0" h="0" posref="TL TL" />
	<group id="header_opened" x="0" y="0" w="0" h="0" posref="TL TL" />
	<group id="content" x="0" y="0" w="0" h="0" posref="TL TL" />
</group>
<tree node="%s" />]], VEILLE, VEILLE))

-- Texte d'une valeur de l'interface : chaine, ou ucstring (toUtf8).
local function texte(brut)
	if brut == nil then return nil end
	if type(brut) == "string" then return brut ~= "" and brut or nil end
	local ok, t = pcall(function() return brut:toUtf8() end)
	if ok and type(t) == "string" and t ~= "" then return t end
	local ok2, t2 = pcall(tostring, brut)
	if ok2 and type(t2) == "string" and t2 ~= "" and string.sub(t2, 1, 9) ~= "userdata:" then return t2 end
	return nil
end

local function nettoye(s)
	if s == nil then return nil end
	s = string.gsub(s, "@{%x+}", "")
	s = string.gsub(s, "\194\160", " ")
	return (string.match(s, "^%s*(.-)%s*$"))
end

local function balises()
	return type(Beacon) == "table" and type(Beacon.raise) == "function" and Beacon or nil
end

---------------------------------------------------------------------------------------------------
-- Envoi

function L:partager()
	local ok, brut = pcall(function() return getUICaller().tooltip end)
	local titre = ok and texte(brut) or nil
	if titre == nil then mod:say(mod:t("sans_nom")); return end
	local B = balises()
	local trouves = B and B:placesNamed(titre, B:continent()) or {}
	if #trouves == 0 then mod:say(mod:t("introuvable", titre)); return end
	L:envoyer(titre, trouves[1].x, trouves[1].y)
end

function L:envoyer(titre, x, y)
	-- "|" separe les parametres d'une action : retire du nom.
	local nom = string.gsub(titre, "[|{}]", "")
	local ligne = string.format("[Balise] %s {B:%d/%d}", nom, math.floor(x + 0.5), math.floor(y + 0.5))
	runAH(nil, "talk", "mode=3|text=" .. ligne)
	mod:say(mod:t("envoye", nom))
end

-- Le bouton Partager de la fenetre Balises : la derniere balise dressee (ou
-- en attente du monde). Son nom : celui du drapeau (la cle de Balises est
-- "continent\0titre"), sinon le nom du joueur.
function L:partagerDerniere()
	local B = balises()
	local liste = B and ((B.pending and #B.pending > 0) and B.pending or B.raised) or {}
	local b = liste[#liste]
	if b == nil or type(b.x) ~= "number" then mod:say(mod:t("aucune")); return end
	local titre = type(b.key) == "string" and string.match(b.key, "^[^\0]*\0(.+)$") or nil
	if titre == nil then
		local ok, joueur = pcall(getPlayerName)
		titre = ok and type(joueur) == "string" and string.gsub(joueur, "%(.*", "") or "?"
		titre = mod:t("chez", titre)
	end
	L:envoyer(titre, b.x, b.y)
end

-- getLineFromId rend -1 (pas nil) quand la ligne manque (note de Balises).
local function aLaLigne(id)
	local menu = getUI("ui:interface:" .. id)
	if menu == nil then return nil end
	local ok, index = pcall(function() return menu:getRootMenu():getLineFromId(LIGNE) end)
	if not ok or type(index) ~= "number" then return nil end
	return index >= 0
end

-- A chaque tick, comme Balises : le jeu refait le menu a chaque ouverture.
function L:ligneMenu()
	L.refus = L.refus or {}
	for _, id in ipairs(MENUS) do
		if not L.refus[id] and aLaLigne(id) == false then
			local libelle = mod:t("menu")
			local okU, u = pcall(getUCtf8, libelle)
			if okU and u ~= nil then libelle = u end
			local ok = pcall(function()
				getUI("ui:interface:" .. id):getRootMenu():addLine(libelle, "lua", "LuneBalise:partager()", LIGNE)
			end)
			if not ok then L.refus[id] = true end
		end
	end
end

---------------------------------------------------------------------------------------------------
-- Reception

local function ligneA(liste, i)
	local ok, enfant = pcall(liste.getChild, liste, i)
	if not ok or enfant == nil then return nil end
	local okT, brut = pcall(function()
		local msg = enfant.right_click_params
		if msg ~= nil and msg ~= "" then return msg end
		return enfant.hardtext
	end)
	return nettoye(texte(okT and brut or nil))
end

local function nombre(liste)
	local ok, n = pcall(function() return liste.childrenNb end)
	return ok and type(n) == "number" and n or nil
end

-- Les lignes avec le code parmi les dernieres de chaque liste : { texte }.
local function lignesCodees()
	local out = {}
	for _, chemin in ipairs(LISTES) do
		local ok, liste = pcall(getUI, chemin)
		local n = ok and liste ~= nil and nombre(liste) or nil
		if n then
			for i = math.max(0, n - DERNIERES), n - 1 do
				local l = ligneA(liste, i)
				if l and string.find(l, CODE) then out[#out + 1] = l end
			end
		end
	end
	return out
end

local function dejaLa(B, x, y)
	for _, liste in ipairs({ B.raised or {}, B.pending or {} }) do
		for _, b in ipairs(liste) do
			if type(b.x) == "number" and (b.x - x) ^ 2 + (b.y - y) ^ 2 < PRES * PRES then return true end
		end
	end
	return false
end

-- Vrai si traitee (dressee, deja la, ou Balises absent) ; faux pour reessayer
-- au passage suivant (le monde n'est pas encore pret).
function L:recevoir(ligne)
	local x, y = string.match(ligne, CODE)
	x, y = tonumber(x), tonumber(y)
	if x == nil or y == nil then return true end
	local titre = string.match(ligne, "%[Balise%]%s*(.-)%s*{B:") or "?"
	local B = balises()
	if B == nil then mod:say(mod:t("sans_balises", titre)); return true end
	if dejaLa(B, x, y) then mod:say(mod:t("deja", titre)); return true end
	local _, _, z = B:playerPos()
	if z == nil then return false end
	local avant = #B.raised
	if B:raise(mod, x, y, z) then
		for i = avant + 1, #B.raised do B.raised[i].key = "lune_partage\0" .. titre end
		B:remember()
		pcall(B.changed, B)
		mod:say(mod:t("recue", titre))
	end
	return true
end

function L:lire()
	local lignes = lignesCodees()
	L.vues = L.vues or {}
	if not L.pret then
		-- Premier passage : ce qui est deja dans le chat ne compte pas.
		for _, l in ipairs(lignes) do L.vues[l] = true end
		L.pret = true
		return
	end
	for _, l in ipairs(lignes) do
		if not L.vues[l] and L:recevoir(l) then L.vues[l] = true end
	end
end

function L:tick()
	L.ticks = (L.ticks or 0) + 1
	pcall(L.ligneMenu, L)
	if L.ticks % 10 == 0 then pcall(L.lire, L) end
end

mod:onStart(function()
	local veille = getUI("ui:interface:" .. VEILLE)
	if veille ~= nil then
		pcall(removeOnDbChange, veille, TICK)
		addOnDbChange(veille, TICK, "LuneBalise:tick()")
	end
end)
