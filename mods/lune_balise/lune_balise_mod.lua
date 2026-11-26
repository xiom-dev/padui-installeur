-- Partage de balise : un drapeau partage dans le canal de guilde devient une
-- balise (mod Balises de Chris) chez les membres qui ont ce mod.
-- Mod pour le Mod Loader d'Atys Workshop, installe par l'installateur PadUI de
-- La Lune Eternelle.
ModLoader.register {
	id          = "lune_balise",
	name        = "Partage de balise",
	version     = "0.1.0",
	author      = "Xiom (La Lune Eternelle)",
	description = "Partager un drapeau avec la guilde : il devient une balise chez les autres membres.",
	tags        = { "maps" },

	loader      = 1,
	depends     = {},

	files = {
		lua = { "lune_balise_strings.lua", "lune_balise.lua" },
	},

	-- Balises dresse les balises : charge avant ce mod. Sans lui, le partage
	-- envoie encore le message mais rien n'est dresse a la reception.
	uses = { "beacon" },
}
