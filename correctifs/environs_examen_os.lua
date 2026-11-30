-- Ajout (22/11/2026) : clic droit sur une ligne Ossements d'Environs. Le
-- tas est cible puis examine ("J'ai besoin de quelques informations", la
-- meme option que le menu du jeu : le perso marche jusqu'a 3 m du tas).
-- La reponse du serveur (displaySystemInfo) donne le nom du roi : il est
-- affiche au centre de l'ecran, garde sur la ligne ("Ossements
-- (Kincherkya)") et dans les annonces G/E ("Ossements de Kincherkya", lieu). Un tas deja examine : le clic
-- droit redonne seulement le nom. Le jeu n'envoie le nom du roi qu'a celui
-- qui examine : rien a lire a distance.
M.OS_EXAMEN_DELAI=6000
-- Le message du jeu, comme outils/rois-releve.py : "... ces restes sont
-- ceux d'un Timketh mort voici environ 12 heure(s)." (d'une, morte,
-- minute, jour ; apostrophe droite ou typographique). Un roi tue depuis
-- peu : "mort voici moins d'1 heure" (22/11, Kirokin pas reconnu).
function M.lireExamen(s)
 if type(s)=='userdata' then s=s:toUtf8() end
 if type(s)~='string' then return nil end
 s=s:gsub('@%b{}','')
 local roi,mort=s:match('ceux d.-une? (.-) (morte?) voici ')
 if not roi or roi=='' then return nil end
 local n,unite=s:match('voici environ (%d+) (%a+)')
 return {roi=roi,mort=mort,n=tonumber(n) or 0,unite=unite or 'heure'}
end
-- Les tas examines, par place (slot) : {roi, mort, n, unite, t, x, y}.
-- Une place reprise par une autre entite (autre endroit) est oubliee.
M.osRois=M.osRois or {}
local function posPlace(base)
 return (tonumber(getDbProp(base..'P0')) or 0)/1000,(tonumber(getDbProp(base..'P1')) or 0)/1000
end
function M:roiDuTas(slot,base)
 local r=M.osRois[slot]
 if not r then return nil end
 local x,y=posPlace(base)
 if math.abs(x-r.x)>3 or math.abs(y-r.y)>3 then M.osRois[slot]=nil;return nil end
 return r
end
-- "Ossements de Kincherkya" : le nom du roi seulement (22/11, Ludo : pas
-- l'heure de sa mort).
function M.texteOs(nom,r)
 if not r then return nom end
 return nom..' de '..r.roi
end
local function centre(texte)
 local ok=pcall(displaySystemInfo,texte,'BC')
 if not ok and ucstring then pcall(function() displaySystemInfo(ucstring(texte),'BC') end) end
end
-- La reponse du serveur : retenue pour le tas cible, puis le nom au centre.
function M:noterExamen(t)
 local r=M.lireExamen(t)
 if not r then return end
 local slot=tonumber(getDbProp('UI:VARIABLES:TARGET:SLOT')) or 0
 r.t=os.time()
 if slot>=1 and slot<255 then
  r.x,r.y=posPlace('SERVER:Entities:E'..slot..':')
  M.osRois[slot]=r
 end
 M.examen=nil
 centre(M.texteOs(M.nomTraduit(M.NOM_OSSEMENTS),r))
 M.lastTick=nil
end
-- Une seule fois, meme si l'interface recharge ce fichier ; la carte
-- (padui_mobmap.lua) garde aussi la sienne pour le journal.
if type(displaySystemInfo)=='function' and not M.dsiOriginal then
 M.dsiOriginal=displaySystemInfo
 displaySystemInfo=function(t,cat,...)
  local r=M.dsiOriginal(t,cat,...)
  pcall(M.noterExamen,M,t)
  return r
 end
end
-- Le nom du roi apres "Ossements" sur la ligne, une fois la liste dessinee
-- (M:render est retouche par plusieurs passes de l'installateur : on n'y
-- touche pas). Branche depuis M:scan, de nouveau si le jeu a recharge ce
-- fichier (M.render d'origine revenue), jamais deux fois.
function M:nomsRois()
 local rows=M.vue or {}
 local change=false
 for index=0,SIZE-1 do
  local entry=rows[(M.page or 0)*SIZE+index+1]
  if entry and entry.roiOs then
   text('row'..index..':name',entry.name..' ('..entry.roiOs.roi..')')
   change=true
  end
 end
 if change then M:largeurNoms() end
end
function M:brancherExamen()
 if M.render==M.renduExamen then return end
 local rendu=M.render
 M.renduExamen=function(self,...)
  local r=rendu(self,...)
  pcall(M.nomsRois,M)
  return r
 end
 M.render=M.renduExamen
end
-- L'option d'examen parmi celles du menu de la cible (textes du serveur) :
-- options de mission puis page web, reconnue au mot "information".
local function texteOption(chemin)
 local ok,id=pcall(getDbProp,chemin)
 id=ok and tonumber(id) or 0
 if id==0 then return nil end
 local pret=call(isDynStringAvailable,id)
 if not pret then return nil end
 local t=call(getDynString,id)
 if type(t)=='userdata' then t=t:toUtf8() end
 return tostring(t or '')
end
local function estExamen(t)
 t=string.lower(t)
 return t:find('information',1,true)~=nil or t:find('informaci',1,true)~=nil
end
function M.optionExamen()
 local vus={}
 for k=0,7 do
  local t=texteOption('LOCAL:TARGET:CONTEXT_MENU:MISSIONS_OPTIONS:'..k..':TITLE')
  if t then
   vus[#vus+1]=t
   if estExamen(t) then return 'mission_option','id='..k,vus end
  end
 end
 local t=texteOption('LOCAL:TARGET:CONTEXT_MENU:WEB_PAGE_TITLE')
 if t then
  vus[#vus+1]=t
  if estExamen(t) then return 'context_web_page','',vus end
 end
 return nil,nil,vus
end
-- Le clic droit d'une ligne.
function M:examiner(index)
 local entry=(M.vue or M.rows or {})[(M.page or 0)*SIZE+index+1]
 if not entry or not M.estOssements(entry.name) then return end
 if entry.roiOs then centre(M.texteOs(entry.name,entry.roiOs));return end
 M:aim(entry)
 M.examen={debut=nltime.getLocalTime()}
 M:examenSuite(M.examen.debut)
end
-- A chaque tick, tant que l'examen attend le menu de la cible (le serveur
-- l'envoie apres le ciblage).
function M:examenSuite(now)
 local ex=M.examen
 if not ex then return end
 local cible=M.nomTraduit(clean(call(getTargetName) or ''))
 local ah,params,vus
 if M.estOssements(cible) then ah,params,vus=M.optionExamen() end
 if ah then
  M.examen=nil
  pcall(runAH,nil,ah,params)
  return
 end
 if now-ex.debut>M.OS_EXAMEN_DELAI then
  M.examen=nil
  local options=vus and #vus>0 and (' (options : '..table.concat(vus,' / ')..')') or ''
  centre('PadUI : examen impossible, fais clic droit sur les ossements dans le jeu'..options)
 end
end
