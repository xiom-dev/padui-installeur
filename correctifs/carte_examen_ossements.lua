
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
