-- Textes de Forage de la Lune. Les noms des matieres viennent du jeu (la fiche
-- de l'objet), ceux des zones du releve de xiom.be/forage.

local fr = {
	title = "FORAGE DE LA LUNE",
	["tab.supremes"] = "Suprêmes",
	["tab.excellents"] = "Excellents",
	prev = "Préc.",
	next = "Suiv.",
	["season.1"] = "Printemps",
	["season.2"] = "Été",
	["season.3"] = "Automne",
	["season.4"] = "Hiver",
	season_current = "%s (saison actuelle)",
	["meteo.0"] = "Toute météo",
	["meteo.1"] = "Météo : meilleure",
	["meteo.2"] = "Météo : bonne",
	["meteo.3"] = "Météo : mauvaise",
	["meteo.4"] = "Météo : pire",
	["meteo.5"] = "Météo actuelle",
	["meteo.now"] = "Actuelle : %s",   -- court : la liste fermee fait 19 caracteres
	["meteo.name.1"] = "meilleure",
	["meteo.name.2"] = "bonne",
	["meteo.name.3"] = "mauvaise",
	["meteo.name.4"] = "pire",
	["meteo.unknown"] = "inconnue",
	icon_now = "Maintenant : %s",
	icon_next = "Ensuite : %s",
	["countdown.days"] = "Changement de saison dans {d} j {h} h {m} min",
	["countdown.hours"] = "Changement de saison dans {h} h {m} min {s} s",
	["countdown.unknown"] = "Heure d'Atys inconnue",
	info_tip = "Relevé de la guilde sur xiom.be/forage, du %s. Une matière assombrie est donnée par une autre source : à confirmer en jeu.",
	empty = "Rien de relevé ici pour cette saison et cette météo.",
	no_data = "Pas de relevé : relance l'installateur PadUI (case « Mise à jour des drapeaux »).",
	no_menu = "Liste indisponible.",
}

ModLoader:get("lune_forage"):strings {
	fr = fr,
	-- La guilde joue en francais : les autres langues reprennent le francais.
	en = fr,
}
