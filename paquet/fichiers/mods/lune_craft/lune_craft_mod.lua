-- Artisanat de la Lune : le mod Crafting de Chris (Atys Workshop, craft 0.2.1), repris pour
-- La Lune Eternelle. En plus de l'original : une partie peut melanger deux materiaux, et une
-- recherche approfondie, etalee sur les tics du serveur, ameliore les recettes trouvees.
-- Installe par l'installateur PadUI, qui met aussi les donnees (craft_data*.lua) dans ce dossier
-- et retire le mod craft d'origine : les deux ne peuvent pas tourner ensemble.
if ModLoader.VERSION == nil then error("needs Mod Loader 1.0.0 or newer: download modloader.zip again from atysworkshop.mepham.uk", 0) end

ModLoader.register {
	id          = "lune_craft",
	name        = "Artisanat de la Lune",
	version     = "1.0.0",
	author      = "Xiom (La Lune Eternelle), d'apres Chris (Atys Workshop)",
	description = "Les meilleures recettes pour les caracteristiques voulues, melanges compris.",
	tags        = { "crafting", "materials" },

	loader      = 1,
	needs_loader = "1.0.0",
	depends     = {},

	files = {
		lua = { "lune_craft_strings.lua", "lune_craft.lua" },
	},

	commands = {
		{ name = "craft", usage = "/craft [text|pins|debug]", help = "Show or hide the Crafting window; text chooses the plan to work on; pins shows the pinned recipes" },
	},
	windows  = { "craft_main", "craft_preview", "craft_pinned" },
	menu     = {
		{ icon = "to_hammer.tga", command = "craft" },
		{ icon = "tb_spellbook.tga", command = "craft", args = "pins",
		  window = "craft_pinned", tooltip = "Pinned recipes", tooltip_key = "menu_pins" },
	},

	-- Names come from the Sheet Index when it is there; the mod carries its own names
	-- (craft_data_<lang>.lua) and works without it, so this is not a hard dependency.
	uses = { "sheetdb" },
}
