-- Ajout (22/11/2026) : les annonces G/E d'Environs avec le lien de position
-- du chat (patch du jeu du 22/11) : un clic sur le lien montre la carte et
-- propose d'en faire un repere. Le jeu ne partage depuis le Lua que la
-- position du joueur (celle d'un point de la carte demande un vrai clic
-- droit sur la carte) : le roi est a portee de vue d'Environs. Le message
-- part par la saisie du chat principal ("/g texte" puis le lien, comme si
-- le joueur appuyait sur Entree). Sans saisie utilisable, l'annonce part
-- comme avant, en texte avec le lieu.
M.COMMANDES_LIEN={[3]='/g ',[2]='/p '}
function M.saisieChat()
 local eb=getUI('ui:interface:main_chat:content:ebw:eb')
 if eb then return eb end
 local chat=getUI('ui:interface:main_chat')
 if chat then
  local ok,trouve=pcall(function() return chat:find('eb') end)
  if ok then return trouve end
 end
 return nil
end
-- true si le message est parti avec le lien. joueur : en message prive
-- (/tell joueur), sinon au canal du mode (guilde, equipe).
function M:envoyerAvecLien(texte,mode,joueur)
 local cmd=joueur and ('/tell '..joueur..' ') or M.COMMANDES_LIEN[tonumber(mode)]
 local eb=cmd and M.saisieChat()
 if not eb then return false end
 -- La saisie prend d'abord la main : le jeu efface alors son texte d'aide
 -- ("Appuyez sur ENTREE pour discuter"), qui sinon effacerait le message
 -- au moment ou le lien est pose. Reste ce que le joueur ecrivait.
 pcall(function() eb:setFocusOnText() end)
 local ok,avant=pcall(function() return eb.input_string end)
 if not ok or type(avant)~='string' then return false end
 -- Jamais le texte d'aide rendu comme s'il avait ete tape.
 local okA,aide=pcall(function() return i18n.get('uiDefaultChatInput'):toUtf8() end)
 if okA and avant==aide then avant='' end
 local debut=cmd..texte..' '
 eb.input_string=debut
 eb.cursor_pos=#debut
 pcall(runAH,nil,'share_map_position','source=player|destination=main')
 local apres=eb.input_string
 if type(apres)~='string' or #apres<=#debut or apres:sub(1,#debut)~=debut then
  -- Pas de lien pose (position inconnue, saisie pleine...).
  eb.input_string=avant
  pcall(function() eb:cancelFocusOnText() end)
  return false
 end
 pcall(runAH,eb,'chat_box_entry','')
 -- Ce que le joueur ecrivait lui est rendu, et le clavier revient au jeu.
 if avant~='' and eb.input_string=='' then eb.input_string=avant end
 pcall(function() eb:cancelFocusOnText() end)
 return true
end
-- M:announce construit le texte puis l'envoie par runAH 'talk' : il est
-- appele une fois sans le lieu (le lien le donne) et sans rien envoyer, le
-- texte part avec le lien ; sinon M:announce d'avant, tel quel.
function M:brancherLien()
 -- De nouveau si le jeu a recharge ce fichier (M.announce d'origine
 -- revenue), jamais deux fois.
 if M.announce==M.annonceLien then return end
 local annonce=M.announce
 M.annonceOrigine=annonce
 M.annonceLien=function(self,index,mode)
  local vrai,where=runAH,M.where
  local talk
  runAH=function(c,ah,p,...)
   if ah=='talk' then talk=p return end
   return vrai(c,ah,p,...)
  end
  M.where=function() return {} end
  local ok=pcall(annonce,self,index,mode)
  runAH,M.where=vrai,where
  local texte=ok and type(talk)=='string' and talk:match('|text=(.*)$') or nil
  if texte and texte~='' and M:envoyerAvecLien(texte,mode) then return end
  return annonce(self,index,mode)
 end
 M.announce=M.annonceLien
end
-- Le texte d'une annonce (nom, niveau, epees ; le lieu si avecLieu), sans
-- rien envoyer : M:announce d'origine, son envoi intercepte.
function M:texteAnnonce(index,avecLieu)
 local annonce=M.annonceOrigine or M.announce
 local vrai,where=runAH,M.where
 local talk
 runAH=function(c,ah,p,...)
  if ah=='talk' then talk=p return end
  return vrai(c,ah,p,...)
 end
 if not avecLieu then M.where=function() return {} end end
 local ok=pcall(annonce,self,index,3)
 runAH,M.where=vrai,where
 return ok and type(talk)=='string' and talk:match('|text=(.*)$') or nil
end
-- Bouton J : la fenetre "Destinataire" (celle du jeu pour partager un lien
-- en message prive, reprise dans PadUI : celle du jeu n'envoie que le lien),
-- puis le message prive au joueur choisi, texte et lien.
M.FENETRE_JOUEUR='ui:interface:padui_joueur'
function M:annonceJoueur(index)
 local texte=M:texteAnnonce(index,false)
 if not texte or texte=='' then return end
 M.joueurIndex=index
 M.joueurTexte=texte
 local eb=getUI(M.FENETRE_JOUEUR..':receiver:eb')
 if eb then eb.input_string='' end
 pcall(runAH,nil,'enter_modal','group='..M.FENETRE_JOUEUR)
end
function M:envoyerJoueur()
 local eb=getUI(M.FENETRE_JOUEUR..':receiver:eb')
 local nom=eb and eb.input_string or ''
 nom=tostring(nom):gsub('^%s+',''):gsub('%s+$','')
 pcall(runAH,nil,'leave_modal','')
 local texte=M.joueurTexte
 M.joueurTexte=nil
 if nom=='' or not texte then return end
 if M:envoyerAvecLien(texte,nil,nom) then return end
 -- Sans lien possible : le texte avec le lieu, en message prive.
 local avecLieu=M.joueurIndex and M:texteAnnonce(M.joueurIndex,true) or texte
 local chat=M.saisieChat()
 if not chat then return end
 pcall(function() chat:setFocusOnText() end)
 chat.input_string='/tell '..nom..' '..avecLieu
 pcall(runAH,chat,'chat_box_entry','')
 pcall(function() chat:cancelFocusOnText() end)
end
