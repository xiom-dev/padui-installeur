-- Textes de Partage de balise.

local fr = {
	["menu"] = "Partager avec la guilde",
	["envoye"] = "Balise partagée avec la guilde : %s.",
	["sans_nom"] = "Ce repère n'a pas de nom : impossible de le partager.",
	["introuvable"] = "%s n'est pas un de tes drapeaux : sa position n'est pas lisible, impossible de le partager.",
	["recue"] = "Balise partagée par la guilde : %s.",
	["deja"] = "Balise partagée par la guilde : %s (déjà dressée ici).",
	["aucune"] = "Aucune balise dressée à partager.",
	["chez"] = "position de %s",
	["sans_balises"] = "Balise partagée par la guilde : %s. Le mod Balises n'est pas actif, rien n'est dressé.",
}

ModLoader:get("lune_balise"):strings {
	fr = fr,
	-- La guilde joue en francais : les autres langues reprennent le francais.
	en = fr,
}
