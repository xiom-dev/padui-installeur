-- PadUI settings: local presentation preferences only. Lua 5.1 compatible.
PadUISettings=PadUISettings or {}
local S=PadUISettings
local ROOT='ui:interface:padui_settings'
local SAVE='UI:SAVE:PADUI:'
local COLORS={'110 235 225','120 185 255','190 145 255','255 185 100','255 145 180','170 225 120'}
local words={
 de={title='PadUI Einstellungen',appearance='Darstellung',layout='Anordnung',timer_scale='Timergröße (Miniansicht)',team_scale='Teamgröße',team_layout='Teamfenster',item_layout='Itemleiste',vertical='Vertikal',horizontal='Horizontal',automatic='Automatisch',layout_note='Team horizontal: 5 Spalten, in kleinen Fenstern 3×3. Itemleiste bricht bei Platzmangel um.',windows='Fenster',auras='PadAuras',accent='Akzentfarbe',name='Charakter im Kopf anzeigen',transparency='Transparenz',font='Schrift der kompakten Anzeigen',language='Sprache',saved='Wird pro Charakter sofort gespeichert.',normal='Standard',small='Kleiner',large='Größer',on='An',off='Aus',defaults='Darstellung zurücksetzen',close='Schließen',timers='Timer',team='Team',inventory='Tascheninfo',items='Itemleiste',player='Spieler',target='Ziel',warning='Warnung vor Ablauf',mode='Überwachte Effekte',both='Buffs + Debuffs',buffs='Nur Buffs',debuffs='Nur Debuffs',filters='Einzelne Effekte auswählen',test='Test / Platzieren',stop_test='Test beenden',position='Position zurücksetzen',aura_defaults='Zurücksetzen',placement='Test starten; Kachel am Hintergrund ziehen.',effects='Erkannte Effekte — Klick zum Überwachen',visibility='Anzeigen / Ausblenden',self='Eigenen Charakter im Team',sort='Teamsortierung',sort_name='Beitritt',sort_hp='HP',sort_missing='Fehlende HP',semantic='Balken- und Warnfarben bleiben unverändert.',colors={'Türkis','Blau','Violett','Orange','Rosa','Grün'}},
 en={title='PadUI Settings',appearance='Appearance',layout='Layout',timer_scale='Timer size (compact)',team_scale='Team size',team_layout='Team window',item_layout='Item bar',vertical='Vertical',horizontal='Horizontal',automatic='Automatic',layout_note='Horizontal team: 5 columns, 3×3 in small windows. Item bar wraps if space is limited.',windows='Windows',auras='PadAuras',accent='Accent colour',name='Show character in header',transparency='Transparency',font='Compact display text',language='Language',saved='Changes are saved immediately per character.',normal='Default',small='Smaller',large='Larger',on='On',off='Off',defaults='Reset appearance',close='Close',timers='Timer',team='Team',inventory='Bag info',items='Item bar',player='Player',target='Target',warning='Warning before expiry',mode='Monitored effects',both='Buffs + debuffs',buffs='Buffs only',debuffs='Debuffs only',filters='Choose individual effects',test='Test / Position',stop_test='Stop preview',position='Reset position',aura_defaults='Reset',placement='Start preview; drag the tile background.',effects='Observed effects — click to monitor',visibility='Show / Hide',self='Own character in team',sort='Team sorting',sort_name='Joined',sort_hp='HP',sort_missing='Missing HP',semantic='Resource bars and warning colours stay unchanged.',colors={'Turquoise','Blue','Purple','Orange','Pink','Green'}},
 fr={title='Réglages PadUI',appearance='Apparence',layout='Disposition',timer_scale='Taille des minuteurs (réduits)',team_scale='Taille de l’équipe',team_layout='Fenêtre d’équipe',item_layout='Barre d’objets',vertical='Verticale',horizontal='Horizontale',automatic='Automatique',layout_note='Équipe horizontale : 5 colonnes, 3×3 en petite fenêtre. Objets : retour si nécessaire.',windows='Fenêtres',auras='PadAuras',accent='Couleur d’en-tête',name='Personnage dans l’en-tête',transparency='Transparence',font='Texte des affichages compacts',language='Langue',saved='Modifications enregistrées par personnage.',normal='Défaut',small='Plus petit',large='Plus grand',on='Oui',off='Non',defaults='Réinitialiser l’apparence',close='Fermer',timers='Minuteurs',team='Équipe',inventory='Encombrement du sac',items='Barre d’objets',player='Personnage',target='Cible',warning='Alerte avant expiration',mode='Effets surveillés',both='Bonus + malus',buffs='Bonus seuls',debuffs='Malus seuls',filters='Choisir les effets individuels',test='Test / Placer',stop_test='Arrêter le test',position='Replacer',aura_defaults='Réinitialiser',placement='Lancer le test ; déplacer par le fond.',effects='Effets observés — cliquer pour surveiller',visibility='Afficher / Masquer',self='Son personnage dans l’équipe',sort='Tri de l’équipe',sort_name='Arrivée',sort_hp='PV',sort_missing='PV manquants',semantic='Couleurs des jauges et alertes conservées.',colors={'Turquoise','Bleu','Violet','Orange','Rose','Vert'}}
}
local function db(key) return tonumber(getDbProp(SAVE..key)) or 0 end
local function node(path) return getUI(ROOT..path) end
local function text(path,value) local n=node(path);if n then n.hardtext=value end end
function S:texts() return words[PadUI:language()] or words.en end
function S:accent(alpha)
 local index=db('ACCENT');if index<0 or index>5 or index~=math.floor(index) then index=0 end
 return COLORS[index+1]..' '..tostring(alpha or 255)
end
function S:brand(compact)
 if db('SHOW_NAME')==1 and (not isPlayerReady or isPlayerReady()) then
  local ok,name=pcall(getPlayerName)
  if ok and type(name)=='string' and name~='' then return 'PadUI · '..name end
 end
 return compact and 'PadUI' or ('PadUI '..PadUI.version)
end
function S:transparency()
 local value=tonumber(getDbProp(SAVE..'TRANSPARENCY'))
 if value and value>=0 and value<=100 then return math.floor(value) end
 local alpha=db('BACKGROUND_ALPHA')
 if alpha>=1 and alpha<=255 then return math.floor((1-alpha/255)*100+0.5) end
 return 8 -- slider starting point; unchanged legacy backgrounds keep their defaults.
end
function S:setTimerScale()
 local value=tonumber(getDbProp('UI:VARIABLES:PADUI:TIMER_SCALE'))
 if value then S:set('TIMER_SCALE',math.max(50,math.min(150,math.floor(value/25+0.5)*25))) end
end
function S:setTeamScale()
 local value=tonumber(getDbProp('UI:VARIABLES:PADUI:TEAM_SCALE'))
 if value then S:set('TEAM_SCALE',math.max(75,math.min(150,math.floor(value/25+0.5)*25))) end
end
function S:setTransparency()
 local value=tonumber(getDbProp('UI:VARIABLES:PADUI:TRANSPARENCY'))
 if not value then return end
 S:set('TRANSPARENCY',math.max(0,math.min(100,math.floor(value))))
end
function S:set(key,value)
 value=tonumber(value)
 if not value or value~=math.floor(value) then return end
 local valid=(key=='ACCENT' and value>=0 and value<=5)
  or (key=='SHOW_NAME' and (value==0 or value==1))
  or (key=='BACKGROUND_ALPHA' and (value==0 or value==204 or value==230 or value==255))
  or (key=='TRANSPARENCY' and value>=0 and value<=100)
  or (key=='TIMER_SCALE' and value>=50 and value<=150)
  or (key=='TEAM_SCALE' and value>=75 and value<=150)
  or (key=='TEAM_LAYOUT' and value>=0 and value<=1)
  or (key=='ITEM_LAYOUT' and value>=0 and value<=2)
  or (key=='FONT_DELTA' and value>=-1 and value<=1)
  or (key=='LANGUAGE' and value>=0 and value<=3)
 if not valid then return end
 setDbProp(SAVE..key,value)
 if key=='TRANSPARENCY' then S.nativeWindowAlpha={};S.transparencyChanged=true end
 if key=='ACCENT' then S:applyNativeAccent() end
 S:apply(true)
 if key=='ITEM_LAYOUT' and PadUIQuickbar then PadUIQuickbar.lastRefresh=nil;PadUIQuickbar:update() end
 if key=='LANGUAGE' then
  PadUI:localize(true)
  if RyzomInventoryCompact then RyzomInventoryCompact.lastRefresh=nil;RyzomInventoryCompact:update() end
  if PadUIQuickbar then PadUIQuickbar.lastRefresh=nil;PadUIQuickbar:update() end
 end
 S:refresh()
end
function S:toggleName() S:set('SHOW_NAME',db('SHOW_NAME')==1 and 0 or 1) end
-- Ajout : l'alerte boss au centre de l'ecran (Environs), allumee ou coupee.
function S:toggleBossAlert()
 setDbProp(SAVE..'BOSS_ALERT_OFF',db('BOSS_ALERT_OFF')==1 and 0 or 1)
 if db('BOSS_ALERT_OFF')==1 then
  local alert=getUI('ui:interface:padui_boss_alert');if alert then alert.active=false end
 end
 S:refresh()
end
function S:defaults()
 for _,key in ipairs({'ACCENT','SHOW_NAME','BACKGROUND_ALPHA','FONT_DELTA'}) do setDbProp(SAVE..key,0) end
 setDbProp(SAVE..'TRANSPARENCY',-1)
 setDbProp(SAVE..'TEAM_SCALE',100)
 setDbProp(SAVE..'TIMER_SCALE',100)
 S:applyNativeAccent()
 S:apply(true);S:refresh()
end
function S:page(value)
 if value~=0 and value~=1 and value~=2 and value~=3 then return end
 S.currentPage=value;S:refresh()
end
-- Shared alpha for static styles and colours refreshed by live resource updates.
function S:withTransparency(color)
 local transparency=tonumber(getDbProp(SAVE..'TRANSPARENCY'))
 local alpha
 if transparency and transparency>=0 and transparency<=100 then
  alpha=math.floor(255*(100-transparency)/100+0.5)
 else
  local saved=db('BACKGROUND_ALPHA')
  if saved==204 or saved==230 or saved==255 then alpha=saved end
 end
 return alpha and (color:gsub('%d+%s*$',tostring(alpha))) or color
end
-- Use Ryzom's native global background alpha. No window enumeration or dynamic UI.
function S:applyNativeWindows(custom,alpha)
 -- Undo the global 0.8.9 rollover change once, without continually replacing user settings.
 if tonumber(getDbProp('UI:SAVE:PADUI:ROLLOVER_RESTORED_0810'))~=1 then
  if tonumber(getDbProp('UI:SAVE:CONTAINER_ROLLOVER_FACTOR'))==0 then
   setDbProp('UI:SAVE:CONTAINER_ROLLOVER_FACTOR',255)
  end
  setDbProp('UI:SAVE:PADUI:ROLLOVER_RESTORED_0810',1)
 end
 if not custom then return end
 -- Modifie : seulement quand le joueur bouge le curseur Transparence,
 -- jamais a la connexion : sinon l'opacite reglee fenetre par fenetre
 -- (clic droit), gardee par le jeu, etait ecrasee a chaque fois.
 if not S.transparencyChanged then return end
 S.transparencyChanged=false
 if tonumber(getDbProp('UI:SAVE:CONTAINER_ALPHA'))~=alpha then
  setDbProp('UI:SAVE:CONTAINER_ALPHA',alpha)
 end
 S.nativeWindowAlpha=S.nativeWindowAlpha or {}
 for _,path in ipairs(PadUINativeWindows or {}) do
  if S.nativeWindowAlpha[path]~=alpha then
   local window=getUI(path)
   if window then
    -- Native action also disables local rollover fading and keeps content legible.
    runAH(nil,'set_alpha','target='..path..'|alpha='..alpha)
    S.nativeWindowAlpha[path]=alpha
   end
  end
 end
end
-- Native palette changes only after an explicit accent choice, never at login.
function S:applyNativeAccent()
 if not game or not game.InGameDbInitialized then return end
 local r,g,b=S:accent():match('^(%d+) (%d+) (%d+)')
 if not r then return end
 local ok,value=pcall(runExpr,'makeRGB('..r..','..g..','..b..',255)')
 value=ok and tonumber(value) or nil
 if not value then return end
 for _,category in ipairs({'PLA','ANI','COM','INV','OPT','LAB','MEM','MAP','HELP','INFOS','TRADE','BOT'}) do
  local path='UI:SAVE:WIN:COLORS:'..category
  if tonumber(getDbProp(path))~=value then setDbProp(path,value) end
 end
end
function S:apply(force)
 if not game or not game.InGameDbInitialized then return end
 local signature=tostring(db('TIMER_SCALE'))..':'..tostring(db('TEAM_SCALE'))..':'..S:accent()..':'..db('SHOW_NAME')..':'..db('BACKGROUND_ALPHA')..':'..db('FONT_DELTA')..':'..tostring(getDbProp(SAVE..'TRANSPARENCY'))
 if not force and S.signature==signature then return end
 S.signature=signature
 local alpha=db('BACKGROUND_ALPHA')
 if alpha~=204 and alpha~=230 and alpha~=255 then alpha=0 end
 local transparency=tonumber(getDbProp(SAVE..'TRANSPARENCY'))
 local custom=transparency and transparency>=0 and transparency<=100
 if custom then alpha=math.floor(255*(100-transparency)/100+0.5) end
 S:applyNativeWindows(custom,alpha)
 if PadUIInfobulles then pcall(PadUIInfobulles) end -- Ajout : infobulles sur fond sombre.
 local delta=db('FONT_DELTA');if delta<-1 or delta>1 then delta=0 end
 for _,spec in ipairs(PadUIStyle or {}) do
  local n=getUI(spec[1])
  if n then
   if spec[2]=='accent' then n.color=S:accent(spec[3])
   -- Ajout : une jauge ne devient jamais transparente.
   elseif spec[2]=='jauge' then n.color=spec[3]..' '..spec[4]
   elseif spec[2]=='background' then n.color=spec[3]..' '..((not custom and alpha==0) and spec[4] or alpha)
   -- Ajout : la taille du texte se regle dans l'installateur (le jeu refuse fontsize en Lua).
   end
  end
 end
 if RyzomTeamUI then RyzomTeamUI.lastTick=nil;RyzomTeamUI:update() end
 -- Modifie : la fenetre Personnage zoomee remet ses tailles de texte apres ce
 -- passage (qui les remet a 100 %).
 if game and game.updatePlayerBars then game.playerFontSignature=nil;pcall(function() game:updatePlayerBars() end) end
 if PadUIAuras then PadUIAuras.settingsDirty=true;PadUIAuras:update() end
 if PadUITimers then PadUITimers.layoutSignature=nil;PadUITimers:refresh() end
end
S.windows={
 {'team_compact','TEAM_COMPACT','team'},
 {'inventory_compact','INVENTORY_COMPACT','inventory'},
 {'padui_items','PADUI_ITEMS','items'},
 {'padui_auras','PADUI_AURAS','auras'},
 {'player','PLAYER','player'},
 {'target','TARGET','target'},
 {'padui_timers','PADUI_TIMERS','timers'},
 -- Ajout : les fenetres des mods (Mod Loader), libelle en 4e place.
 {'lune_forage_main','LUNE_FORAGE','lune','Forage de la Lune'},
 {'craft_main','CRAFT','craft','Artisanat'},
 {'lune_deplacer_main','LUNE_DEPLACER','deplacer','Déplacement'},
 -- Ajout : les fenetres des mods ajoutes depuis.
 {'xpbar_main','XPBAR','xpbar',"Barre d'XP"},
 {'resists_main','RESISTS','resists','Résistances','resists'},
 {'compass_main','COMPASS','compass','Bandeau radar'},
 {'tracker_main','TRACKER','tracker','Suivi des récoltes'},
 {'lune_menu_main','LUNE_MENU','lunemenu','Menu de la Lune'},
 {'beacon_main','BEACON','beacon','Balises'}
}
-- Ajout : une fenetre menee par son mod (5e place) : allumee ou eteinte
-- par la commande du mod, cochee quand le mod est allume.
function S:windowOn(spec,w)
 if spec[5]=='resists' then return Resists~=nil and Resists.enabled~=nil and Resists:enabled() end
 return w~=nil and w.active==true
end
function S:toggleWindow(index)
 local spec=S.windows[tonumber(index) or 0];if not spec then return end
 if spec[5] then
  if ModLoader and ModLoader.command then pcall(ModLoader.command,ModLoader,spec[5],spec[5],'') end
  S:refresh();return
 end
 -- Ajout (amont, 25/10) : PadAuras s'allume ou s'eteint, la fenetre suit.
 if spec[1]=='padui_auras' and PadUIAuras and PadUIAuras.toggleEnabled then
  PadUIAuras:toggleEnabled();S:refresh();return
 end
 local w=getUI('ui:interface:'..spec[1]);if not w then return end
 w.active=not w.active
 setDbProp('UI:VARIABLES:ISACTIVE:'..spec[2],w.active and 1 or 0)
 if w.active then runAH(nil,'set','target_property=ui:interface:'..spec[1]..':opened|value=1') end
 S:refresh()
end
-- Ajout (PadUI-Public, 30/10) : l'alerte vie basse, allumee ou coupee, et son seuil.
function S:toggleLowHP()
 local key=SAVE..'LOW_HP:ENABLED'
 setDbProp(key,(tonumber(getDbProp(key)) or 0)==1 and 0 or 1)
 if PadUILowHealth then PadUILowHealth:update(true) end
 S:refresh()
end
function S:setLowHPThreshold(value)
 if value~=15 and value~=25 and value~=35 then return end
 setDbProp(SAVE..'LOW_HP:THRESHOLD',value)
 if PadUILowHealth then PadUILowHealth:update(true) end
 S:refresh()
end
function S:toggleSelf()
 if RyzomTeamUI then RyzomTeamUI:toggleSelf() end
 S:refresh()
end
function S:sort(mode)
 if mode~='name' and mode~='hp' and mode~='missing' then return end
 if RyzomTeamUI then RyzomTeamUI:setSort(mode) end
 S:refresh()
end
function S:seconds(value) if PadUIAuras then PadUIAuras:setSeconds(value) end S:refresh() end
function S:mode(value) if PadUIAuras then PadUIAuras:setMode(value) end S:refresh() end
function S:filters() S:page(2) end
function S:position() if PadUIAuras then PadUIAuras:resetPosition() end end
function S:auraDefaults() if PadUIAuras then PadUIAuras:defaults() end S:refresh() end
function S:test() if PadUIAuras then PadUIAuras:test() end S:refresh() end
function S:refresh()
 local t=S:texts();local page=S.currentPage or 0
 local function label(id,value) text(':content:'..id,value) end
 text(':header_opened:title',t.title)
 text(':header_opened:close_text','×')
 label('saved',t.saved)
 for i,key in ipairs({'appearance','windows','auras','layout'}) do
  label('tab'..(i-1)..'_text',t[key])
  local back=node(':content:tab'..(i-1)..'_back')
  if back then back.color=page==i-1 and S:accent(60) or '35 45 53 220' end
  local body=node(':content:page'..(i-1));if body then body.active=page==i-1 end
 end
 local function pl(p,id,value) text(':content:page'..p..':'..id,value) end
 for _,key in ipairs({'accent','transparency','font','language','semantic','defaults'}) do pl(0,key..'_text',t[key]) end
 for i=0,5 do
  pl(0,'color'..i..'_text',(db('ACCENT')==i and '[x] ' or '')..t.colors[i+1])
 end
 local ok,character = false, ""
 if not isPlayerReady or isPlayerReady() then
  ok,character=pcall(getPlayerName)
 end
 pl(0,'version_text','PadUI '..PadUI.version..(ok and type(character)=='string' and character~='' and (' · '..character) or ''))
 local percentage=S:transparency()
 if getDbProp('UI:VARIABLES:PADUI:TRANSPARENCY')~=percentage then
  setDbProp('UI:VARIABLES:PADUI:TRANSPARENCY',percentage)
 end
 local custom=tonumber(getDbProp(SAVE..'TRANSPARENCY')) or -1
 pl(0,'alpha_value',custom<0 and db('BACKGROUND_ALPHA')==0 and t.normal or (percentage..'%'))
 local slider=node(':content:page0:alpha_slider');if slider then slider.tooltip=PadUIuc(t.transparency..' (0–100%)') end
 for i,key in ipairs({'small','normal','large'}) do pl(0,'font'..(i-2)..'_text',(db('FONT_DELTA')==i-2 and '[x] ' or '')..t[key]) end
 for i,value in ipairs({PadUI:tr('auto'),'Deutsch','English','Français'}) do pl(0,'lang'..(i-1)..'_text',(db('LANGUAGE')==i-1 and '[x] ' or '')..value) end
 pl(1,'visibility_text',t.visibility);pl(1,'self_text',t.self);pl(1,'sort_text',t.sort)
 for i,spec in ipairs(S.windows) do
  local w=getUI('ui:interface:'..spec[1])
  pl(1,'window'..i..'_text',(S:windowOn(spec,w) and '[x] ' or '[ ] ')..(t[spec[3]] or spec[4]))
 end
 pl(1,'self_button_text',RyzomTeamUI and RyzomTeamUI:showSelf() and t.on or t.off)
 local mode=RyzomTeamUI and RyzomTeamUI:sortMode() or 0
 mode=({[0]='name',[1]='hp',[2]='missing'})[mode] or 'name'
 for _,key in ipairs({'name','hp','missing'}) do pl(1,'sort_'..key..'_text',(mode==key and '[x] ' or '')..t['sort_'..key]) end
 pl(2,'warning_text',t.warning);pl(2,'mode_text',t.mode)
 local seconds=PadUIAuras and PadUIAuras:warningSeconds() or 5
 for _,value in ipairs({3,5,10,15,30}) do pl(2,'time'..value..'_text',(seconds==value and '[x] ' or '')..value..' s') end
 local kind=PadUIAuras and PadUIAuras:mode() or 0
 for i,key in ipairs({'both','buffs','debuffs'}) do pl(2,'mode'..(i-1)..'_text',(kind==i-1 and '[x] ' or '')..t[key]) end
 pl(2,'test_text',PadUIAuras and PadUIAuras.placing and t.stop_test or t.test)
 pl(2,'position_text',t.position);pl(2,'aura_defaults_text',t.aura_defaults)
 pl(2,'placement_text',t.placement);pl(2,'effects_text',t.effects)
 if PadUIAuras then PadUIAuras:refreshSettings() end
 local scale=db('TEAM_SCALE');if scale<75 or scale>150 then scale=100 end
 scale=math.floor(scale/25+0.5)*25
 local ts=db('TIMER_SCALE');if ts<50 or ts>150 then ts=100 end
 ts=math.floor(ts/25+0.5)*25
 pl(3,'timer_scale_text',t.timer_scale);pl(3,'timer_scale_value',ts..'%')
 if getDbProp('UI:VARIABLES:PADUI:TIMER_SCALE')~=ts then setDbProp('UI:VARIABLES:PADUI:TIMER_SCALE',ts) end
 pl(3,'team_scale_text',t.team_scale);pl(3,'team_scale_value',scale..'%')
 if getDbProp('UI:VARIABLES:PADUI:TEAM_SCALE')~=scale then setDbProp('UI:VARIABLES:PADUI:TEAM_SCALE',scale) end
 -- Ajout : la rangee de l'alerte boss (BOSS_ALERT_OFF).
 local lang=PadUI:language()
 pl(3,'boss_alert_text',lang=='de' and 'Boss-Warnung in Bildschirmmitte'
  or (lang=='fr' and 'Alerte boss au centre de l’écran' or 'Boss alert in mid-screen'))
 pl(3,'boss_alert_button_text',db('BOSS_ALERT_OFF')==1 and t.off or t.on)
 pl(3,'team_layout_text',t.team_layout);
-- Ajout (amont) : la rangee de l'alerte vie basse (LOW_HP).
 pl(3,'lowhp_text',PadUI:language()=='de' and 'Warnung bei wenig Leben'
  or (PadUI:language()=='fr' and 'Alerte vie basse' or 'Low health warning'))
 pl(3,'lowhp_toggle_text',(tonumber(getDbProp(SAVE..'LOW_HP:ENABLED')) or 0)==1 and t.on or t.off)
 local hpLimit=tonumber(getDbProp(SAVE..'LOW_HP:THRESHOLD')) or 25
 for _,v in ipairs({15,25,35}) do pl(3,'lowhp_'..v..'_text',(hpLimit==v and '[x] ' or '')..v..'%') end
 pl(3,'item_layout_text',t.item_layout);pl(3,'layout_note',t.layout_note)
 for i,key in ipairs({'vertical','horizontal'}) do pl(3,'team_layout'..(i-1)..'_text',(db('TEAM_LAYOUT')==i-1 and '[x] ' or '')..t[key]) end
 for i,key in ipairs({'automatic','horizontal','vertical'}) do pl(3,'item_layout'..(i-1)..'_text',(db('ITEM_LAYOUT')==i-1 and '[x] ' or '')..t[key]) end
 PadUI:setText('ui:interface:gestion_windows:inventory:padui_settings:text',t.title)
 S.lastLanguage=PadUI:language()
end
function S:onActive()
 setDbProp('UI:VARIABLES:ISACTIVE:PADUI_SETTINGS',1)
 S:apply(true);S:refresh()
end
-- Ajout : la memoire d'opacite des fenetres (reglee au clic droit). Une
-- valeur par fenetre, a son rang (fenetres du jeu de PadUINativeWindows, puis
-- FENETRES_MODS) : les quatre opacites (fond, contenu, fond et contenu au
-- survol) sur 8 bits chacune ; 0 = opacite globale du jeu, rien a remettre.
-- Toutes les 2 s : une fenetre vue pour la premiere fois (5 s au moins apres
-- la connexion, le jeu ayant remis les siennes) recoit sa valeur retenue ;
-- une fenetre deja vue a son changement retenu. Une fenetre creee tard (un
-- mod, une fenetre ouverte a la demande) est donc remise elle aussi.
local ALPHA='UI:SAVE:PADUI:ALPHA:'
-- Les fenetres des mods (creees apres que le jeu a remis ses reglages : il
-- ne retient pas leur opacite), la boussole, celles de PadUI et les tchats,
-- apres celles du jeu. Leur rang ne doit pas changer : n'ajouter qu'a la fin
-- (et a NB_MODS_OPACITE).
local FENETRES_MODS={'ui:interface:lune_menu_main','ui:interface:lune_commandes','ui:interface:lune_deplacer_main','ui:interface:lune_forage_main','ui:interface:craft_main','ui:interface:craft_preview','ui:interface:craft_pinned','ui:interface:beacon_main','ui:interface:compass_main','ui:interface:mappins_main','ui:interface:resists_main','ui:interface:tracker_main','ui:interface:xpbar_main','ui:interface:compass','ui:interface:target','ui:interface:player','ui:interface:team_compact','ui:interface:inventory_compact','ui:interface:padui_items','ui:interface:padui_auras','ui:interface:padui_settings','ui:interface:padui_timers','ui:interface:padui_mobs','ui:interface:padui_boss_alert','ui:interface:main_chat','ui:interface:guild_chat','ui:interface:team_chat','ui:interface:region_chat','ui:interface:universe_chat','ui:interface:around_me','ui:interface:dynamic_chat0','ui:interface:dynamic_chat1','ui:interface:dynamic_chat2','ui:interface:dynamic_chat3','ui:interface:dynamic_chat4','ui:interface:dynamic_chat5','ui:interface:dynamic_chat6','ui:interface:dynamic_chat7','ui:interface:phrase_composition','ui:interface:bonus_malus','ui:interface:players_main','ui:interface:tracker_gauges','ui:interface:market_main','ui:interface:prospector_main','ui:interface:prospector_gauges','ui:interface:prospector_forecast','ui:interface:prospector_storms'}
local function fenetresRetenues()
 local liste={}
 for _,p in ipairs(PadUINativeWindows or {}) do liste[#liste+1]=p end
 for _,p in ipairs(FENETRES_MODS) do liste[#liste+1]=p end
 return liste
end
-- Et elles s'etirent : beaucoup de mods bloquent la largeur ou la hauteur
-- (pop_min = pop_max) ; toutes les 2 s, les bornes egales s'ouvrent.
function S:etirerMods()
 local now=nltime.getLocalTime()
 if S.etireVu and now>=S.etireVu and now-S.etireVu<2000 then return end
 S.etireVu=now
 for _,path in ipairs(FENETRES_MODS) do
  local w=getUI(path)
  if w then pcall(function()
   if w.pop_max_w<=w.pop_min_w then w.pop_max_w=math.max(2000,w.pop_min_w) end
   if w.pop_max_h<=w.pop_min_h then w.pop_max_h=math.max(1600,w.pop_min_h) end
  end) end
 end
end
function S:memoireOpacite()
 local now=nltime.getLocalTime()
 S.alphaDebut=S.alphaDebut or now
 if now-S.alphaDebut<5000 then return end
 if S.alphaVu and now>=S.alphaVu and now-S.alphaVu<2000 then return end
 S.alphaVu=now
 S.alphaPret=S.alphaPret or {}
 for i,path in ipairs(fenetresRetenues()) do
  local w=getUI(path)
  if w then pcall(function()
   if not S.alphaPret[path] then
    S.alphaPret[path]=true
    local v=tonumber(getDbProp(ALPHA..i)) or 0
    if v~=0 then
     v=math.floor(v)&0xffffffff
     w.use_global_alpha_settings=false
     w.container_alpha=v&255
     w.content_alpha=(v>>8)&255
     w.rollover_container_alpha=(v>>16)&255
     w.rollover_content_alpha=(v>>24)&255
    end
    return
   end
   local v=0
   if not w.use_global_alpha_settings then
    v=(math.floor(w.container_alpha)&255)|((math.floor(w.content_alpha)&255)<<8)
     |((math.floor(w.rollover_container_alpha)&255)<<16)|((math.floor(w.rollover_content_alpha)&255)<<24)
    if v>=2147483648 then v=v-4294967296 end
   end
   if (tonumber(getDbProp(ALPHA..i)) or 0)~=v then setDbProp(ALPHA..i,v) end
  end) end
 end
end
-- Ajout : les fenetres de message prive (free_chat_<nom>), connues par
-- l'en-tete du modele contact_chat_friend (PadUIMP:connu). Une seule opacite
-- pour toutes (UI:SAVE:PADUI:ALPHA_MP, comme la memoire d'opacite) : celle
-- qu'on change sur une fenetre passe aux autres, et a chaque nouvelle. Et
-- une fenetre reduite qui recoit un message prend l'en-tete bleu (INV) au
-- lieu du rouge (INFOS) que le jeu lui donne ; il le remet normal (COM) a
-- l'ouverture. Une fenetre vue pour la premiere fois deja reduite et non
-- vide vient d'un message recu (le jeu la recree reduite si elle l'etait a
-- la session d'avant) : bleue elle aussi.
PadUIMP=PadUIMP or {ids={}}
function PadUIMP:connu(id) self.ids[id]=true end
-- Ajout : clic droit sur l'en-tete, le menu du jeu et Ajouter aux amis.
function PadUIMP:menu(id)
 self.menuId=id
 runAH(getUICaller(),'active_menu','menu=ui:interface:padui_mp_menu')
end
function PadUIMP:ami()
 local b=self.menuId and getUI('ui:interface:'..self.menuId..':header_opened:new_friend')
 if b then runAH(b,'add_teller_to_friend_list','') end
end
-- Ajout (23/11) : Invitation equipe, dans le menu d'un message prive et
-- au clic droit d'un message du chat. Jamais de parcours de ui:interface
-- (un de ses enfants fait planter le jeu) : seulement les fenetres connues.
function PadUIMP:inviter()
 local w=self.menuId and getUI('ui:interface:'..self.menuId)
 if w and w.title~='' then runAH(nil,'talk','mode=0|text=/invite '..w.title) end
end
function PadUIChatInviter()
 local caller,avant,nom=getUICaller(),{},nil
 for id in pairs(PadUIMP.ids) do
  local g=getUI('ui:interface:'..id)
  if not g then PadUIMP.ids[id]=nil
  elseif g.active then avant[id]=g.opened;g.active=false end
 end
 local ok=pcall(runAH,caller,'enter_tell','from_chat_message')
 for id in pairs(PadUIMP.ids) do
  local g=getUI('ui:interface:'..id)
  if g and avant[id]~=nil then
   if g.active then nom=g.title;pcall(resetCaptureKeyboard) end
   g.active=true;g.opened=avant[id]
  elseif g and g.active then
   nom=g.title;g.active=false;pcall(resetCaptureKeyboard)
  end
 end
 if ok and nom and nom~='' then runAH(nil,'talk','mode=0|text=/invite '..nom) end
end
local MP='UI:SAVE:PADUI:ALPHA_MP'
local function alphaLu(w)
 if w.use_global_alpha_settings then return 0 end
 local v=(math.floor(w.container_alpha)&255)|((math.floor(w.content_alpha)&255)<<8)
  |((math.floor(w.rollover_container_alpha)&255)<<16)|((math.floor(w.rollover_content_alpha)&255)<<24)
 if v>=2147483648 then v=v-4294967296 end
 return v
end
local function alphaPose(w,v)
 v=math.floor(v)&0xffffffff
 w.use_global_alpha_settings=false
 w.container_alpha=v&255
 w.content_alpha=(v>>8)&255
 w.rollover_container_alpha=(v>>16)&255
 w.rollover_content_alpha=(v>>24)&255
end
function S:messagesPrives()
 S.mpVu=S.mpVu or {};S.mpLignes=S.mpLignes or {}
 local partage=tonumber(getDbProp(MP)) or 0
 for id in pairs(PadUIMP.ids) do
  local w=getUI('ui:interface:'..id)
  if not w then PadUIMP.ids[id]=nil else pcall(function()
   local v=alphaLu(w)
   local avant=S.mpVu[id]
   -- Changee a la main depuis le dernier passage : elle devient celle de toutes.
   if avant~=nil and v~=avant and v~=0 and v~=partage then partage=v;setDbProp(MP,v) end
   S.mpVu[id]=v
   local liste=getUI('ui:interface:'..id..':content:cb:text_list')
   local n=liste and tonumber(liste.childrenNb) or 0
   if not w.opened and n>(S.mpLignes[id] or 0) then w:setHeaderColor('UI:SAVE:WIN:COLORS:INV') end
   S.mpLignes[id]=n
  end) end
 end
 if partage==0 then return end
 for id in pairs(PadUIMP.ids) do
  if S.mpVu[id]~=partage then
   local w=getUI('ui:interface:'..id)
   if w and pcall(alphaPose,w,partage) then S.mpVu[id]=partage end
  end
 end
end
-- Ajout : la fleche du bandeau de la carte (map.xml) : replie (v=1), la
-- carte remonte sous l'en-tete ; la fenetre est redessinee.
function PadUILuneCarte(v)
 setDbProp('UI:SAVE:PADUI:MAP_BANDEAU',v)
 local b=getUI('ui:interface:map:content:map_content:back')
 if b then b.y=(v==1) and -2 or -98;b.h=b.y end -- Modifie : bandeau de 98 px (82 avant).
 local w=getUI('ui:interface:map');if w then w:invalidateCoords() end
end
-- Ajout (09/11, Nizyros) : bouton du bandeau replie, retour a la carte du
-- monde. map_back du jeu remonte d'un cran (ville, region, continent, monde)
-- et rend la carte entierement dezoomee : 4 crans au plus, rien au-dela du
-- monde. Sur une ile, rien (le jeu y coupe son bouton retour : une ile ne se
-- voit pas sur la carte du monde).
-- Modifie (18/11, Ludo : depuis une ville, le bouton ramenait a la carte
-- d'Atys) : il remonte cran par cran et s'arrete sur la carte du continent
-- (continent_*, cont_* : noms de ryzom.world) ; depuis le continent, un clic
-- remonte au monde. Le nom de la carte affichee est sa propriete map, que
-- map_back change aussitot (CGroupMap::setMap) ; lu seulement quand la carte
-- a une texture (map sans carte chargee ferait planter le client).
function PadUILuneMonde()
 local m='ui:interface:map:content:map_content:actual_map'
 local g=getUI(m)
 if not g or g:isIsland() then return end
 local function nom()
  local ok,t=pcall(function() return g.texture end)
  if not ok or type(t)~='string' or t=='' then return nil end
  local ok2,n=pcall(function() return g.map end)
  if ok2 and type(n)=='string' then return n end
 end
 for i=1,4 do
  local avant=nom()
  if not avant then return end
  runAH(nil,'map_back','map='..m)
  local apres=nom()
  if not apres or apres==avant then return end
  if apres:find('^continent_') or apres:find('^cont_') then return end
 end
end
-- Ajout (09/11) : recentrer sur moi, meme depuis une autre carte. Le bouton
-- centrer du jeu (map_center) ne recentre que la carte affichee : remonte a
-- la carte du monde (PadUILuneMonde ou le bouton retour), il recentrait le
-- monde, sans revenir. Le Lua ne sait que remonter (map_back) ; pour
-- redescendre, la commande du jeu setMap (Change the map). La carte ou l'on
-- etait est suivie (PadUILuneSuivi, au tick de PadUI tant que la carte est
-- ouverte) avec son zoom ; a defaut, la plus petite carte qui contient le
-- joueur. Une carte qui le contient deja est seulement recentree, comme
-- avant. Les cartes : nom (pour setMap), texture (ce que la carte affiche),
-- bornes en metres (le repere de getPlayerPos), tirees de la feuille
-- ryzom.world comme celles du mod Map View. Sans le monde : ses bornes ne
-- sont pas en metres, il ne contient jamais le joueur.
do
local CARTE='ui:interface:map:content:map_content:actual_map'
local CARTES={
 {'continent_fyros','fyros_map.tga',15840,-27040,20320,-23840},
 {'continent_matis','matis_map.tga',320,-7840,6240,-320},
 {'continent_tryker','tryker_map.tga',13760,-34880,20000,-29440},
 {'continent_zorai','zorai_map.tga',6880,-5920,12480,-960},
 {'place_pyr','fy_cit_pyr.tga',18400,-24720,19040,-24240},
 {'continent_bagne','pr_bagne_map.tga',480,-11360,1600,-9760},
 {'continent_route_gouffre','pr_route_gouffre_map.tga',5440,-16960,7360,-9600},
 {'continent_sources','pr_source_map.tga',2560,-11360,3840,-9760},
 {'continent_terre','pr_terre_map.tga',160,-15840,3040,-13120},
 {'continent_nexus','nexus_map.tga',7680,-9440,11040,-5920},
 {'place_marauder_city','marauder_city.tga',10560,-8320,10880,-7840},
 {'cont_undernexus','undernexus.tga',7680,-9600,11040,-8480},
 {'place_yrkanis','ma_cit_yrkanis.tga',4640,-3680,4800,-3200},
 {'place_natae','ma_cit_natae.tga',3600,-3840,3840,-3680},
 {'place_davae','ma_cit_davae.tga',4160,-4240,4320,-4000},
 {'place_avalae','ma_cit_avalae.tga',4800,-4480,4960,-4320},
 {'place_dyron','fy_cit_dyron.tga',16480,-24800,16720,-24480},
 {'place_thesos','fy_cit_thesos.tga',19520,-26400,19760,-26080},
 {'place_avendale','tr_cit_avendale.tga',18000,-31200,18240,-30960},
 {'place_crystabell','tr_cit_crystabell.tga',17760,-32000,18000,-31760},
 {'place_fairhaven','tr_cit_fairhaven.tga',16960,-33280,17440,-32720},
 {'place_windermeer','tr_cit_windermeer.tga',15440,-33120,15760,-32880},
 {'place_zora','zo_cit_zora.tga',8480,-3040,8800,-2720},
 {'place_hoi_cho','zo_cit_hoi_cho.tga',9440,-3680,9680,-3360},
 {'place_jen_lai','zo_cit_jen_lai.tga',8640,-3840,8960,-3520},
 {'place_min_cho','zo_cit_min_cho.tga',9760,-4320,10080,-4000},
 {'place_matis_island_1','matis_island_map.tga',14080,-1600,15360,-320},
 {'place_matis_island_2','matis_island_2_map.tga',15680,-1600,16640,-320},
 {'region_matis_island_3','matis_island_3_map.tga',16960,-1440,18399,-320},
 {'continent_tryker_island','tryker_island_full_map.tga',21120,-30560,27200,-29440},
 {'region_tryker_island1','tryker_island_1_map.tga',21120,-29920,21760,-29440},
 {'region_tryker_island2','tryker_island_2_map.tga',22080,-30240,22720,-29440},
 {'region_tryker_island3','tryker_island_3_map.tga',23040,-30240,24320,-29440},
 {'region_tryker_island4','tryker_island_map.tga',24800,-30560,25760,-29600},
 {'region_tryker_island5','tryker_island_5_map.tga',26240,-30400,27200,-29440},
 {'continent_zorai_island','zorai_island_full_map.tga',13920,-4800,18720,-3520},
 {'continent_fyros_island','fyros_island_full_map.tga',21120,-24960,25920,-23840},
 {'region_fyros_island2','fyros_island_2_map.tga',22720,-24799,24320,-23840},
 {'region_fyros_island3','fyros_island_map.tga',24800,-24480,25920,-23840},
 {'place_starting_zone_starting_city','newbieland_city.tga',10224,-11904,10495,-11648},
 {'cont_corrupted_moor','corrupted_moor_map.tga',12480,-12160,15840,-9440},
 {'cont_kitiniere','kitiniere_map.tga',1760,-17440,3040,-16160},
}
local parTexture={}
for _,c in ipairs(CARTES) do parTexture[c[2]]=c end
local function dedans(c,x,y) return c~=nil and x>=c[3] and x<=c[5] and y>=c[4] and y<=c[6] end
local function aire(c) return (c[5]-c[3])*(c[6]-c[4]) end
local function joueur()
 local ok,x,y=pcall(getPlayerPos)
 if ok and type(x)=='number' and type(y)=='number' then return x,y end
end
local function texture(g)
 local ok,t=pcall(function() return g.texture end)
 return ok and type(t)=='string' and t or ''
end
local function zoom()
 if type(getActualMapZoom)~='function' then return nil end
 local ok,z=pcall(getActualMapZoom)
 if ok and type(z)=='number' then return z end
end
local function dire(texte)
 local ok=pcall(function() local m=ucstring();m:fromUtf8(texte);displaySystemInfo(m,'SYS') end)
 if not ok then pcall(displaySystemInfo,texte,'SYS') end
end
-- La carte affichee, quand elle contient le joueur : retenue avec son zoom.
function PadUILuneSuivi()
 local w=getUI('ui:interface:map')
 if not w or not w.active then return end
 local g=getUI(CARTE)
 if not g then return end
 local x,y=joueur()
 if not x then return end
 local c=parTexture[texture(g)]
 if dedans(c,x,y) then PadUILuneIci={carte=c,zoom=zoom()} end
end
function PadUILuneMoi()
 local g=getUI(CARTE)
 if not g then return end
 local x,y=joueur()
 local avant=texture(g)
 local ile=false
 pcall(function() ile=g:isIsland() end)
 if x and not ile and not dedans(parTexture[avant],x,y) then
  local ici=PadUILuneIci
  local cible=ici and dedans(ici.carte,x,y) and ici.carte or nil
  if not cible then
   for _,c in ipairs(CARTES) do
    if dedans(c,x,y) and (cible==nil or aire(c)<aire(cible)) then cible=c end
   end
  end
  if cible then
   pcall(runCommand,'setMap',cible[1])
   if texture(g)~=avant then
    -- Le zoom qu'avait cette carte (le jeu la rouvre entierement dezoomee).
    if ici and ici.carte==cible and ici.zoom and type(setActualMapZoom)=='function' then
     pcall(setActualMapZoom,ici.zoom)
    end
   elseif (parTexture[avant] or avant=='world.tga') and not PadUILuneSetMapDit then
    -- Une carte connue, et le jeu n'en a pas change : setMap absente ou
    -- refusee. Dit une fois par connexion.
    PadUILuneSetMapDit=true
    dire("PadUI : le jeu n'a pas changé de carte (commande /setMap), recentrage sur la carte affichée.")
   end
  end
 end
 runAH(nil,'map_center','map='..CARTE)
end
end
-- Ajout : les fleches -/+ de la Configuration du jeu (game_config.xml du
-- paquet) : un pas sur le curseur, puis la Configuration le relit comme
-- apres un glissement a la souris (ddx_scroll_end). Le curseur borne la
-- valeur lui-meme. Un reel y est compte en dix-milliemes (0,05 = 500).
function PadUIPas(chemin,pas)
 local c=getUI(chemin)
 if not c then return end
 c.value=c.value+pas
 runAH(c,'ddx_scroll_end','ui:interface:game_config:content:all')
end
-- Ajout : l'ecran de la Configuration du jeu. A son ouverture, le jeu
-- preselectionne la DERNIERE resolution de la liste a la bonne taille, quel
-- que soit l'ecran (getRyzomModes) : avec deux ecrans en 1920 x 1080,
-- Appliquer envoyait le jeu sur l'autre. On reprend l'entree de l'ecran
-- sur lequel le jeu a demarre (MonitorName du client.cfg, lu a la
-- connexion ; Appliquer le reecrit ensuite).
function S:ecranConfig()
 if S.ecranDepart==nil then
  local ok,v=pcall(getClientCfgVar,'MonitorName')
  S.ecranDepart=(ok and type(v)=='string') and v or ''
 end
 local w=getUI('ui:interface:game_config')
 local ouvert=w and w.active or false
 if ouvert and not S.configVue and S.ecranDepart~='' then pcall(function()
  local cb=getUI('ui:interface:game_config:content:general:video_modes')
  local actuel=tostring(cb.selection_text or '')
  local taille=actuel:match('^(%d+ x %d+)')
  if taille and not actuel:find('('..S.ecranDepart..')',1,true) then
   local voulu=taille..' ('..S.ecranDepart..')'
   for i=0,cb:getNumTexts()-1 do
    if tostring(cb:getText(i))==voulu then setDbProp('UI:TEMP:VID_MODE',i) break end
   end
  end
 end) end
 S.configVue=ouvert
end
-- Ajout : un bouton maintenu se repete (fleches de Balises : moteur.py
-- pose onlongclick_l="lua" params_longclick_l="PadUIRepete()"). L'appui long
-- arrive apres le delai de repetition du jeu ; ensuite, a chaque tic du
-- serveur (10 par seconde), le clic du bouton est rejoue tant que le bouton
-- gauche de la souris est enfonce (getMouseDown).
function PadUIRepete()
 PadUIRep=getUICaller()
 if not PadUIRepAccroche then
  local racine=getUI('ui:interface:padui_settings')
  if racine then
   addOnDbChange(racine,'@UI:VARIABLES:CURRENT_SERVER_TICK','PadUIRepeteTic()')
   PadUIRepAccroche=true
  end
 end
end
function PadUIRepeteTic()
 if not PadUIRep then return end
 local enfonce=getMouseDown()
 if not enfonce then PadUIRep=nil return end
 if not pcall(function() PadUIRep:runLeftClickAction() end) then PadUIRep=nil end
end
-- Ajout (23/11) : Editer action s'ouvre a la hauteur de sa composition, une
-- ligne de 28 px par brique (racine, obligatoires, options, credits), sans
-- barre de defilement. Les liaisons de phrase.xml gardent des hauteurs fixes
-- (en secours) ; ce code les corrige a chaque image ou la fenetre est
-- affichee (setOnDraw, accroche par S:tick). Mesures du jeu : liste a 2 px du
-- haut + 4 de marge, fond = liste + 36, colonnes = liste - 2, fenetre =
-- haut du fond + liste + 74, jamais moins que les 352 px du jeu (la colonne
-- de droite : total, description, balance, boutons).
local PHRASE='ui:interface:phrase_composition'
local function phrasePoser(e,k,v) if e and e[k]~=v then e[k]=v end end
function PadUIPhraseTaille()
 local e=PadUIPhraseElements
 if not e then
  local P=PHRASE..':header_opened'
  e={haut=getUI(P),back=getUI(P..':back'),root=getUI(P..':back:back_root'),
     col1=getUI(P..':back:col1'),col2=getUI(P..':back:col2'),briques=getUI(P..':bricks'),
     lignes={}}
  -- phrase_max_brick = 64 lignes (main_back0 a main_back63).
  for i=0,63 do local l=getUI(P..':bricks:main_back'..i);if l then e.lignes[#e.lignes+1]=l end end
  PadUIPhraseElements=e
 end
 if getDbProp('UI:PHRASE:BUILD:MAIN:0:SHEET')==0 then return end
 local n=0
 for _,l in ipairs(e.lignes) do if not l.active then break end;n=n+1 end
 local haut=getDbProp('UI:PHRASE:BUILD:RESTRICT_COMBAT:ENABLED')~=0 and 142 or 74
 local liste=n*28+6
 -- Jamais plus haute que l'ecran : au-dela seulement, la barre du jeu
 -- revient d'elle-meme (elle s'allume quand la liste depasse max_h).
 local _,ecran=getWindowSize()
 local vue=math.min(liste,math.max(202,(tonumber(ecran) or 1080)-60-haut-74))
 phrasePoser(e.briques,'max_h',vue)
 phrasePoser(e.back,'h',vue+36)
 phrasePoser(e.root,'h',vue+36)
 phrasePoser(e.col1,'h',vue-2)
 phrasePoser(e.col2,'h',vue-2)
 phrasePoser(e.haut,'h',math.max(352,haut+vue+74))
end
function PadUIPhraseAccrocher()
 if PadUIPhraseAccroche then return end
 local w=getUI(PHRASE)
 if w and pcall(setOnDraw,w,'pcall(PadUIPhraseTaille)') then PadUIPhraseAccroche=true end
end
function S:tick()
 if not game or not game.InGameDbInitialized then return end
 local now=nltime.getLocalTime()
 if S.lastTick and now>=S.lastTick and now-S.lastTick<500 then return end
 S.lastTick=now
 -- Retry a few times during startup to cover windows created after this module.
 local retry=(S.startupRetries or 0)>0
 if retry then S.startupRetries=S.startupRetries-1 end
 S:apply(retry)
 PadUIPhraseAccrocher()
 S:memoireOpacite()
 S:etirerMods()
 S:messagesPrives()
 S:ecranConfig()
 PadUILuneSuivi()
 local w=getUI(ROOT)
 setDbProp('UI:VARIABLES:ISACTIVE:PADUI_SETTINGS',w and w.active and 1 or 0)
 if (w and w.active) or S.lastLanguage~=PadUI:language() then S:refresh() end
end
function S:start()
 S.nativeWindowAlpha={}
 S.startupRetries=3;S.lastTick=nil;S:apply(true);S:refresh()
end

-- Ajout (PadUI-Public, 30/10) : l'alerte vie basse, teinte rouge de l'ecran.
do
PadUILowHealth = PadUILowHealth or {}
local H = PadUILowHealth
local ROOT = 'ui:interface:padui_low_hp_overlay'
local ENABLED = 'UI:SAVE:PADUI:LOW_HP:ENABLED'
local THRESHOLD = 'UI:SAVE:PADUI:LOW_HP:THRESHOLD'
local HP = 'UI:VARIABLES:USER:HP_RATIO'
local function read(path)
 local ok,value=pcall(getDbProp,path)
 return ok and tonumber(value) or nil
end
local function put(node,key,value)
 if node and node[key]~=value then node[key]=value end
end
function H:limit()
 local v=read(THRESHOLD)
 return (v==15 or v==25 or v==35) and v or 25
end
function H:hide(reset)
 local group=getUI(ROOT,false)
 put(group,'active',false)
 H.warning=false
 if reset then H.seenHP=false;H.lastTime=nil end
end
function H:update(force)
 if not game or not game.InGameDbInitialized or (isPlayerReady and not isPlayerReady()) then
  H:hide(true)
  return
 end
 local now=nltime.getLocalTime()
 if not force and H.lastTime and now>=H.lastTime and now-H.lastTime<200 then return end
 H.lastTime=now
 if read(ENABLED)~=1 then H:hide();return end
 local ratio=read(HP)
 if not ratio or ratio<0 or ratio>1024 then H:hide();return end
 -- DB initialization may expose zero HP before the character is actually ready.
 if ratio>0 then H.seenHP=true end
 if not H.seenHP then H:hide();return end
 local threshold=H:limit()
 if H.warning then
  if ratio*100 >= (threshold+5)*1024 then H.warning=false end
 elseif ratio*100 <= threshold*1024 then
  H.warning=true
 end
 if not H.warning then H:hide();return end
 local group=getUI(ROOT,false)
 if not group then return end
 local tint=getUI(ROOT..':tint',false)
 if not tint then return end
 local width,height=getWindowSize()
 width=tonumber(width);height=tonumber(height)
 if not width or not height or width<1 or height<1 then H:hide();return end
 width=math.floor(width);height=math.floor(height)
 put(group,'w',width);put(group,'h',height)
 put(tint,'w',width);put(tint,'h',height)
 -- Gentle 1.6 s triangular pulse instead of a hard blink.
 local wave=(now%1600)/800
 if wave>1 then wave=2-wave end
 local critical=ratio*100 <= 15*1024
 local base=critical and 22 or 12
 local range=critical and 30 or 24
 local alpha=math.floor(base+range*wave+0.5)
 put(tint,'color','185 15 15 '..alpha)
 put(group,'active',true)
end
function H:start()
 H.warning=false;H.seenHP=false;H.lastTime=nil
 H:update(true)
end
end

-- Ajout (amont, 25/10) : PadAuras coche dans les Reglages s'il est allume.
do
 local windowOn=S.windowOn
 function S:windowOn(spec,w)
  if spec[1]=='padui_auras' and PadUIAuras and PadUIAuras.isEnabled then return PadUIAuras:isEnabled() end
  return windowOn(self,spec,w)
 end
end
