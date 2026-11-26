-- Deplacement multiple : choisir plusieurs objets d'un inventaire et les
-- envoyer d'un coup vers un autre (sac, appartement, hall de guilde, animaux).
-- Mod pour le Mod Loader d'Atys Workshop, installe par l'installateur PadUI de
-- La Lune Eternelle.
ModLoader.register {
	id          = "lune_deplacer",
	name        = "Deplacement multiple",
	version     = "1.0.0",
	author      = "Xiom (La Lune Eternelle)",
	description = "Deplacer plusieurs objets d'un inventaire a un autre en une fois.",
	tags        = { "inventory", "items" },

	loader      = 1,
	depends     = {},

	files = {
		lua = { "lune_deplacer_strings.lua", "lune_deplacer.lua" },
	},

	commands = {
		{ name = "move", usage = "/move", help = "Ouvre ou ferme la fenetre Deplacement multiple" },
	},
	windows  = { "lune_deplacer_main" },
	-- L'icone du Mod Menu (une caisse) : lune_deplacer.tga, une image simple
	-- dans le dossier du mod, comme les .tga de PadUI (le jeu fouille user/ et
	-- ses sous-dossiers). Une planche chargee par le Mod Loader ne s'affichait pas.
	menu     = { icon = "lune_deplacer.tga", command = "move", tooltip = "Deplacement multiple" },
	-- lignes, colonnes : la taille choisie (en cases d'objets), gardee d'une
	-- connexion a l'autre par le Mod Loader.
	settings = { lignes = 9, colonnes = 12 },

	uses = {},
}
