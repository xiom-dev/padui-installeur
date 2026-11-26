-- Textes de Deplacement multiple.

local fr = {
	title = "DÉPLACEMENT MULTIPLE",
	from = "De :",
	to = "Vers :",
	chest = "Coffre :",
	chest_n = "Coffre %d",
	["inv.bag"] = "Sac",
	["inv.room"] = "Appartement",
	["inv.guild"] = "Hall de guilde",
	["inv.pa1"] = "Monture",
	["inv.pa2"] = "Mektoub 1",
	["inv.pa3"] = "Mektoub 2",
	["inv.pa4"] = "Mektoub 3",
	["inv.pa5"] = "Zig 1",
	["inv.pa6"] = "Zig 2",
	["inv.pa7"] = "Zig 3",
	all = "Tout",
	none = "Aucun",
	move = "Déplacer (%d)",
	count = "%d objet(s)",
	prev = "Préc.",
	next = "Suiv.",
	page = "Page %d / %d",
	empty = "Rien à déplacer ici.",
	help = "Clique sur les objets à déplacer, choisis où les envoyer, puis « Déplacer ».",
	same = "Choisis une destination différente.",
	running = "Déplacement : %d / %d…",
	done = "%d objet(s) déplacé(s).",
	stopped = "Arrêté après %d objet(s) : destination fermée ou pleine.",
	no_menu = "Liste indisponible.",
}

ModLoader:get("lune_deplacer"):strings {
	fr = fr,
	-- La guilde joue en francais : les autres langues reprennent le francais.
	en = fr,
}
