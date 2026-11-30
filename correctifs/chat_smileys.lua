
-- Ajout (22/11/2026) : les smileys tapes dans le chat ( :) ;) :D <3 ...)
-- deviennent les codes emoji du jeu (:slight_smile: ...), que tout le monde
-- voit en emoji depuis le patch du 22/11 (le bouton emoji insere les memes
-- codes). Converti a la frappe : le jeu appelle SearchCommand:search a
-- chaque touche d'une saisie de chat. Un smiley colle a un mot (ex) ne
-- change pas.
PadUISmileys={
 {":'(",'cry'},{':-)','slight_smile'},{';-)','wink'},
 {':)','slight_smile'},{';)','wink'},{':(','slight_frown'},
 {':D','smiley'},{'xD','laughing'},{'XD','laughing'},{'x)','laughing'},
 {':P','stuck_out_tongue'},{':p','stuck_out_tongue'},{'<3','heart'},
}
function PadUISmileysConvertir(uiId)
 local eb=getUI(uiId)
 if not eb then return end
 local t=eb.input_string
 if type(t)~='string' or t=='' then return end
 local pos=tonumber(eb.cursor_pos) or #t
 if pos>#t then pos=#t end
 local avant=t:sub(1,pos)
 for _,e in ipairs(PadUISmileys) do
  local s=e[1]
  if #avant>=#s and avant:sub(-#s)==s then
   local i=#avant-#s
   if i==0 or avant:sub(i,i)==' ' then
    local code=':'..e[2]..':'
    eb.input_string=avant:sub(1,i)..code..t:sub(pos+1)
    eb.cursor_pos=i+#code
   end
   return
  end
 end
end
function PadUISmileysBrancher()
 if PadUISmileysBranche or type(SearchCommand)~='table' or type(SearchCommand.search)~='function' then return end
 PadUISmileysBranche=true
 local chercher=SearchCommand.search
 SearchCommand.search=function(self,uiId,...)
  pcall(PadUISmileysConvertir,uiId)
  return chercher(self,uiId,...)
 end
end
