-- Forage de la Lune : les supremes et les excellentes des Primes, tires du releve
-- de la guilde (xiom.be/forage), dans une fenetre du jeu. Mod pour le Mod Loader
-- d'Atys Workshop ; installe par l'installateur PadUI de La Lune Eternelle, qui
-- ecrit aussi lune_forage_data.lua (le releve).
ModLoader.register {
	id          = "lune_forage",
	name        = "Forage de la Lune",
	version     = "1.0.0",
	author      = "Xiom (La Lune Eternelle)",
	description = "Supremes et excellentes des Primes selon le releve de xiom.be/forage.",
	tags        = { "harvest", "materials" },

	loader      = 1,
	depends     = {},

	files = {
		lua = { "lune_forage_strings.lua", "lune_forage.lua" },
	},

	commands = {
		{ name = "lune", usage = "/lune", help = "Ouvre ou ferme la fenetre Forage de la Lune" },
	},
	windows  = { "lune_forage_main" },
	menu     = { icon = "to_forage.tga", command = "lune", tooltip = "Forage de la Lune" },
	settings = { zone = 1, meteo = 5 },   -- 5 : meteo actuelle

	uses = {},
}
