-- Menu de la Lune : une liste des mods, une ligne par mod avec son icone (plus
-- grande que dans le Mod Menu d'Atys Workshop) et son nom a cote. Mod pour le
-- Mod Loader d'Atys Workshop, installe par l'installateur PadUI de La Lune
-- Eternelle.
ModLoader.register {
	id          = "lune_menu",
	name        = "Menu de la Lune",
	version     = "1.1.1",
	author      = "Xiom (La Lune Eternelle)",
	description = "La liste des mods, avec leur icone et leur nom.",
	tags        = { "interface", "toolbar" },

	loader      = 1,
	depends     = {},

	files = {
		lua = { "lune_menu.lua" },
	},

	commands = {
		{ name = "menulune", usage = "/menulune", help = "Ouvre ou ferme le Menu de la Lune" },
	},
	windows  = { "lune_menu_main", "lune_commandes", "lune_textures" },
	-- La taille du Menu de la Lune choisie par le joueur (0 : celle de depart),
	-- sa place retenue en meme temps (x et y emballes, 0 : jamais retenue), et
	-- le choix de la fenetre Textures du jeu (0 : jamais choisi), lu par hd.py.
	settings = { hauteur = 0, largeur = 0, textures = 0, place = 0 },

	uses = {},
}
