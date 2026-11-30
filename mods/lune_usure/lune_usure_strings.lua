-- Textes de l'Usure de l'equipement.

local fr = {
	title = "USURE DE L'ÉQUIPEMENT",
	jewels = "Bijoux",
	armor = "Armure",
	hands = "Mains",
}

ModLoader:get("lune_usure"):strings {
	fr = fr,
	-- La guilde joue en francais : les autres langues reprennent le francais.
	en = fr,
}
