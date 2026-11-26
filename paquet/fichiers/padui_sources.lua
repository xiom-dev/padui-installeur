-- Ajout : sur la carte, seuls les drapeaux des sources qui sortent.
-- Dans les Primes, PadUI masque les drapeaux du joueur (filtre de recherche de
-- la carte, gere par padui_mobmap.lua) et ne reaffiche que ses drapeaux de
-- forage dont la matiere sort avec la saison et le temps du moment, comme
-- l'ecran Meteo de ZyRoom.
-- Donnees (padui_sources_data.lua, produit par outils/padui-sources.py) :
-- drapeaux du joueur (save/landmarks_<perso>.xml), releve de xiom.be/forage
-- (quoi sort, par zone, saison et temps) et zones des gisements de ZyRoom.
-- Orange = sort en supreme, bleu = sort en XL. Hors des Primes, la carte
-- redevient normale.
PadUISources = PadUISources or {}
local S = PadUISources
local SECTION = 'padui_sources'
local SEASONS = {'Printemps', 'Été', 'Automne', 'Hiver'}      -- computeCurrSeason() : 1 a 4
local WEATHER = {Best = 'Excellent', Good = 'Bon', Bad = 'Mauvais', Worst = 'Exécrable'}
-- Meme continent meteo que ZyRoom (meteo.CONTINENT_DE_ZONE).
local CONTINENT = {['Sources Interdites'] = 'sources', ['Terre de la Continuité'] = 'terre',
                   ['Cité Engloutie'] = 'terre', ['Profondeurs Interdites'] = 'terre'}
local NEAR = 2500   -- m : au-dela du drapeau le plus proche, on n'est pas dans les Primes
local EVERY = 10000 -- ms entre deux verifications

local function message(text)
 local ok = pcall(displaySystemInfo, text, 'SYS')
 if not ok and ucstring then pcall(function() displaySystemInfo(ucstring(text), 'SYS') end) end
end
-- Seuils du jeu, comme meteo.condition_de de ZyRoom.
local function condition(value)
 if value <= 0.1666 then return 'Best' end
 if value < 0.5 then return 'Good' end
 if value <= 0.8333 then return 'Bad' end
 return 'Worst'
end

-- Le continent meteo du joueur : celui du drapeau de forage le plus proche.
function S:continent()
 local px, py = getPlayerPos()
 if type(px) ~= 'number' or type(py) ~= 'number' then return nil end
 local best, zone = nil, nil
 for _, flag in ipairs(PadUISourcesData and PadUISourcesData.flags or {}) do
  local d = (flag.x - px) ^ 2 + (flag.y - py) ^ 2
  if not best or d < best then best, zone = d, flag.zone end
 end
 if not best or best > NEAR * NEAR then return nil end
 return CONTINENT[zone]
end

-- Les drapeaux du moment, au format des points de la carte de map.lua :
-- {x, y, titre, texture, parametre clic, parametre survol}.
function S:points(season, weather, continent)
 local points, count = {}, 0
 local moment = season .. '|' .. weather
 for i, flag in ipairs(PadUISourcesData and PadUISourcesData.flags or {}) do
  local when = PadUISourcesData.moments[flag.zone .. '|' .. flag.mp]
  if when and CONTINENT[flag.zone] == continent then
   local quality = (when.supp[moment] and 'Supp') or (when.xl[moment] and 'XL') or nil
   if quality then
    count = count + 1
    -- Marque de fin de titre commune a PadUI (padui_mobmap.lua) : le filtre
    -- de la carte la laisse passer.
    points['f' .. i] = {flag.x, flag.y, flag.title .. ' - ' .. flag.mp .. ' ' .. quality .. ' '
     .. (PadUIMobMap and PadUIMobMap.TAG or ''),
     quality == 'Supp' and 'padui_source_supp.tga' or 'padui_source_xl.tga', '', ''}
   end
  end
 end
 return points, count
end

-- Remet les points de la carte : game:onLoadMap (map.lua du jeu) efface puis
-- repose toutes les sections de game.mapArkPoints, dont la notre.
function S:refreshMap()
 if game.currentMap then pcall(function() game:onLoadMap(game.currentMap) end) end
end

function S:update()
 local season = SEASONS[tonumber(computeCurrSeason())]
 local value = tonumber(getWeatherValue())
 local continent = S:continent()
 local weather = value and condition(value)
 -- Lu par padui_mobmap.lua, qui pose le filtre de la carte dans les Primes.
 S.inPrimes = continent ~= nil
 local key = tostring(season) .. ':' .. tostring(weather) .. ':' .. tostring(continent)
 if key == S.key then return end
 S.key = key
 game.mapArkPoints = game.mapArkPoints or {}
 if not (season and weather and continent) or (PadUIMobMap and PadUIMobMap:showAll()) then
  -- Hors des Primes, ou case "Tout afficher" cochee : la carte redevient normale.
  game.mapArkPoints[SECTION] = nil
 else
  local points, count = S:points(season, weather, continent)
  game.mapArkPoints[SECTION] = points
  -- Une ligne a chaque changement de saison, de temps ou de continent.
  message('PadUI sources : ' .. season .. ', temps ' .. WEATHER[weather]
   .. ' : ' .. count .. ' drapeaux de sources qui sortent.')
 end
 S:refreshMap()
end

-- Appelee a chaque tick serveur (lien dans interaction.xml).
function S:tick()
 if not game or not game.InGameDbInitialized then S.key = nil; return end
 local now = nltime.getLocalTime()
 if S.last and now >= S.last and now - S.last < EVERY then return end
 S.last = now
 local ok, err = pcall(S.update, S)
 if not ok and not S.failed then S.failed = true; message('PadUI sources : ' .. tostring(err)) end
end
