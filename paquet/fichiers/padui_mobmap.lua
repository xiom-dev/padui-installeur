-- Ajout : drapeaux de spawn des nommes, masques 50 min apres leur mort, et
-- gestion du filtre de la carte pour PadUI.
-- Les drapeaux sont ceux du joueur (save/landmarks_<perso>.xml, copies dans
-- padui_sources_data.lua par outils/padui-sources.py) : PadUI n'en cree
-- aucun. Un drapeau dont le titre nomme un nomme du catalogue (pop mukah,
-- spawn fylish torbak 210...) est son point de spawn.
-- - "Vous avez tue le <nom>." dans les infos systeme : ce drapeau disparait
--   50 minutes (le temps de repop), puis revient. Les rois ne disparaissent
--   jamais (repop aleatoire).
-- - Le jeu ne permet pas de masquer un seul drapeau du joueur : PadUI active
--   le filtre de la carte (qui les masque tous) et reaffiche lui-meme les
--   drapeaux du continent, sauf ceux des nommes morts. Dans les Primes, seuls
--   les drapeaux des sources qui sortent (padui_sources.lua) et ceux des
--   nommes restent. Ailleurs, sans nomme mort, la carte reste normale.
-- - Les drapeaux partages par Xiom (s=true, ajoutes par l'installateur sauf
--   doublons) n'existent pas dans le jeu du joueur : PadUI les pose aussi
--   quand la carte est normale ou "Tout afficher" cochee.
PadUIMobMap = PadUIMobMap or {}
local M = PadUIMobMap
local SECTION = 'padui_landmarks'
local MAP = 'ui:interface:map:content:map_content:actual_map'
local SAVE = 'UI:SAVE:PADUI:MOBMAP:'
local CAPACITY = 64       -- places declarees dans interaction.xml
local NAME_BYTES = 32
local REPOP = 50 * 60     -- s : repop d'un nomme
local EVERY = 1000        -- ms entre deux passages
-- Marque en fin de titre de tous les points de PadUI : le filtre de la carte
-- ne garde qu'eux.
M.TAG = '·'
-- Listes ou s'ecrivent les infos systeme (fenetre detachee ou chat principal).
local CHATS = {'ui:interface:system_info:content:cb:text_list',
               'ui:interface:main_chat:content:cb:text_list'}

local function db(path) return tonumber(getDbProp(path)) or 0 end
local function now() local ok, t = pcall(os.time); return ok and t or 0 end
local function message(text)
 local ok = pcall(displaySystemInfo, text, 'SYS')
 if not ok and ucstring then pcall(function() displaySystemInfo(ucstring(text), 'SYS') end) end
end

-- Noms ranges en clair dans la sauvegarde, 4 octets par entier.
local function readName(slot)
 local base = SAVE .. slot .. ':'
 local length = db(base .. 'LEN')
 if length < 1 or length > NAME_BYTES then return nil end
 local bytes = {}
 for block = 0, math.ceil(length / 4) - 1 do
  local packed = db(base .. 'NAME:' .. block)
  if packed < 0 then packed = packed + 4294967296 end
  for offset = 0, 3 do
   if #bytes < length then bytes[#bytes + 1] = string.char(math.floor(packed / (256 ^ offset)) % 256) end
  end
 end
 return table.concat(bytes)
end
local function writeName(slot, name)
 local base = SAVE .. slot .. ':'
 for block = 0, NAME_BYTES / 4 - 1 do
  local packed = 0
  for offset = 0, 3 do packed = packed + (name:byte(block * 4 + offset + 1) or 0) * 256 ^ offset end
  if packed >= 2147483648 then packed = packed - 4294967296 end
  setDbProp(base .. 'NAME:' .. block, packed)
 end
 setDbProp(base .. 'LEN', #name)
end

-- Nommes morts : nom -> {slot, heure de repop (os.time)}.
function M:deaths()
 local list = {}
 for slot = 0, CAPACITY - 1 do
  local name = readName(slot)
  if name then list[name] = {slot = slot, repop = db(SAVE .. slot .. ':DEAD')} end
 end
 return list
end
function M:killed(name)
 local deaths = M:deaths()
 local entry = deaths[name]
 if not entry then
  local used = {}
  for _, e in pairs(deaths) do used[e.slot] = true end
  for slot = 0, CAPACITY - 1 do
   if not used[slot] then entry = {slot = slot}; writeName(slot, name); break end
  end
  if not entry then return end
 end
 setDbProp(SAVE .. entry.slot .. ':DEAD', now() + REPOP)
 M.key = nil
end

-- Un nomme qui a un drapeau de spawn chez le joueur.
function M:isNamed(name)
 for _, l in ipairs(PadUISourcesData and PadUISourcesData.landmarks or {}) do
  if l.mob == name and not l.king then return true end
 end
 return false
end

-- "Vous avez tue le Mukah." dans les infos systeme.
function M:readKills()
 M.lines = M.lines or {}
 for _, path in ipairs(CHATS) do
  local list = getUI(path)
  local count = list and tonumber(list.childrenNb) or 0
  for i = math.max(0, count - 8), count - 1 do
   local ok, line = pcall(function() return tostring(list:getChild(i).hardtext or '') end)
   if ok and line ~= '' and not M.lines[line] then
    M.lines[line] = true
    -- tue avec accent : deux octets, d'ou tu[^%s]* plutot qu'une classe.
    local victim = line:match('Vous avez tu[^%s]*%s+(.-)%.%s*$')
    if victim and M.started then
     victim = victim:gsub("^l'%s*", ''):gsub('^le%s+', ''):gsub('^la%s+', ''):gsub('^les%s+', '')
     if M:isNamed(victim) then M:killed(victim) end
    end
   end
  end
 end
 -- Les lignes deja la au demarrage ne declenchent rien.
 M.started = true
end

-- Le continent du joueur : celui de son drapeau le plus proche.
function M:continent()
 local px, py = getPlayerPos()
 if type(px) ~= 'number' or type(py) ~= 'number' then return nil end
 local best, c = nil, nil
 for _, l in ipairs(PadUISourcesData and PadUISourcesData.landmarks or {}) do
  local d = (l.x - px) ^ 2 + (l.y - py) ^ 2
  if not best or d < best then best, c = d, l.c end
 end
 return c
end

function M:filter(text)
 if M.filterText == text then return end
 M.filterText = text
 pcall(runAH, nil, 'land_mark_filter', 'map=' .. MAP .. '|text=' .. text)
end

-- Case "Tout afficher" de l'en-tete de la carte : tous les drapeaux du joueur,
-- sans filtre ni tri, tant qu'elle est cochee (gardee pour ce personnage).
local ALL = 'UI:SAVE:PADUI:MAP_ALL'
function M:showAll() return db(ALL) == 1 end
function M:toggleAll()
 setDbProp(ALL, M:showAll() and 0 or 1)
 M.key = nil
 if PadUISources then PadUISources.key = nil; pcall(PadUISources.update, PadUISources) end
 pcall(M.update, M)
end

function M:update()
 local t = now()
 local dead = {}
 for name, e in pairs(M:deaths()) do if e.repop > t then dead[name] = true end end
 local continent = M:continent()
 local primes = PadUISources and PadUISources.inPrimes
 local deadHere = false
 for _, l in ipairs(PadUISourcesData and PadUISourcesData.landmarks or {}) do
  if l.c == continent and l.mob and dead[l.mob] then deadHere = true end
 end
 local on = (primes or deadHere) and not M:showAll()
 local points, key = {}, {tostring(on)}
 for i, l in ipairs(PadUISourcesData and PadUISourcesData.landmarks or {}) do
  if l.c == continent then
   local show
   if on then
    -- Dans les Primes : nommes et rois seulement (les sources sont gerees par
    -- padui_sources.lua). Ailleurs : tous les drapeaux, sauf nommes morts.
    show = (l.mob and (l.king or not dead[l.mob])) or (not l.mob and not primes)
   else
    -- Carte normale : ceux du joueur y sont deja, on ajoute les partages.
    show = l.s
   end
   if show then
    points['l' .. i] = {l.x, l.y, l.title .. ' ' .. M.TAG,
     l.mob and (l.king and 'padui_roi.tga' or 'padui_nomme.tga') or 'lm_user.tga', '', ''}
    key[#key + 1] = i
   end
  end
 end
 M:filter(on and M.TAG or '')
 key = table.concat(key, ';')
 if key == M.key then return end
 M.key = key
 game.mapArkPoints = game.mapArkPoints or {}
 game.mapArkPoints[SECTION] = points
 if game.currentMap then pcall(function() game:onLoadMap(game.currentMap) end) end
end

-- Appelee a chaque tick serveur (lien dans interaction.xml).
function M:tick()
 if not game or not game.InGameDbInitialized then M.key = nil; M.filterText = nil; return end
 local t = nltime.getLocalTime()
 if M.last and t >= M.last and t - M.last < EVERY then return end
 M.last = t
 for _, step in ipairs({M.readKills, M.update}) do
  local ok, err = pcall(step, M)
  if not ok and not M.failed then M.failed = true; message('PadUI carte : ' .. tostring(err)) end
 end
end

-- Ajout (17/11/2026) : l'examen des ossements d'un roi (« Votre examen vous
-- permet de determiner que ces restes sont ceux d'un Timketh mort voici
-- environ 12 heure(s). ») s'affiche par displaySystemInfo, que le jeu
-- n'ecrit pas dans son journal (save/log_<perso>.txt : seul le canal de chat
-- du serveur y va). Quand /chatLog est actif, la ligne y est recopiee au
-- format du jeu, canal SYSTEM/OSS : xiom.be/padui/deposer.php et
-- outils/rois-releve.py y lisent le roi et l'heure de sa mort.
PadUIOssements = PadUIOssements or {}
local O = PadUIOssements
-- Le nom du journal, comme buildPlayerNameForSaveFile du client : sans le
-- "(serveur)", tout ce qui n'est pas lettre ASCII, chiffre ou _ devient _.
function O:journal()
 local ok, nom = pcall(getPlayerName)
 if not ok or type(nom) ~= 'string' or nom == '' then return nil end
 nom = string.gsub(nom, '%(.*$', '')
 nom = string.lower(string.gsub(nom, '[^A-Za-z0-9_]', '_'))
 return 'save/log_' .. nom .. '.txt'
end
function O:noter(t)
 local s = t
 if type(s) == 'userdata' then s = s:toUtf8() end
 if type(s) ~= 'string' or not string.find(s, 'ces restes sont ceux d', 1, true) then return end
 if tonumber(getDbProp('UI:SAVE:CHATLOG_STATE')) ~= 1 then return end
 local chemin = O:journal()
 if not chemin then return end
 s = string.gsub(string.gsub(s, '@%b{}', ''), '[\r\n]+', ' ')
 local f = io.open(chemin, 'a')
 if not f then return end
 f:write(os.date('%Y/%m/%d %H:%M:%S') .. ' (SYSTEM/OSS) * ' .. s .. '\n')
 f:close()
end
-- Une seule fois, meme si l'interface recharge ce fichier.
if type(displaySystemInfo) == 'function' and not O.original then
 O.original = displaySystemInfo
 displaySystemInfo = function(t, cat, ...)
  pcall(O.noter, O, t)
  return O.original(t, cat, ...)
 end
end
