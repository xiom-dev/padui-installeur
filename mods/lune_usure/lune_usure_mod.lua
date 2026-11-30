-- Usure de l'equipement : une fenetre (/usure ou le Menu de la Lune) qui montre
-- l'equipement porte, icones seules, avec le % d'usure sous chaque objet.
-- Mod pour le Mod Loader d'Atys Workshop, installe par l'installateur PadUI de
-- La Lune Eternelle.
ModLoader.register {
	id          = "lune_usure",
	name        = "Usure de l'equipement",
	version     = "1.1.3",
	author      = "Xiom (La Lune Eternelle)",
	description = "Le % d'usure de chaque objet porte (armure, bijoux, mains), dans une fenetre.",
	tags        = { "inventory", "items" },

	loader      = 1,
	depends     = {},

	files = {
		lua = { "lune_usure_strings.lua", "lune_usure_icones.lua", "lune_usure.lua" },
	},

	commands = {
		{ name = "usure", usage = "/usure", help = "Ouvre ou ferme la fenetre Usure de l'equipement" },
	},
	windows  = { "lune_usure_main" },
	-- Game texture (the empty helmet slot of the inventory).
	menu     = { icon = "W_AR_helmet.tga", command = "usure", tooltip = "Usure de l'equipement" },
	-- Size of the window (0 = default), see U:retenirTaille.
	settings = { largeur = 0, hauteur = 0 },

	uses = {},
}
