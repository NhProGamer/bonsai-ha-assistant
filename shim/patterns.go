package main

// Word lists and patterns, kept identical to the Python version. All patterns run on folded text (see Re).

type noun struct{ domain, needed string }

var nouns = map[string]noun{
	"lumiere": {"light", ""}, "lumieres": {"light", ""}, "lampe": {"light", ""}, "lampes": {"light", ""},
	"eclairage": {"light", ""}, "plafonnier": {"light", ""}, "lustre": {"light", ""},
	"applique": {"light", ""}, "veilleuse": {"light", "veilleuse"}, "chevet": {"light", "chevet"},
	"volet": {"cover", ""}, "volets": {"cover", ""}, "store": {"cover", "store"}, "rideau": {"cover", "rideau"},
	"rideaux": {"cover", "rideau"}, "velux": {"cover", "velux"},
	"radiateur": {"climate", ""}, "chauffage": {"climate", ""}, "thermostat": {"climate", ""},
	"clim": {"climate", "clim"}, "climatisation": {"climate", "clim"},
	"tele": {"media_player", "tele"}, "television": {"media_player", "tele"}, "tv": {"media_player", "tele"},
	"enceinte": {"media_player", ""}, "musique": {"media_player", ""}, "radio": {"media_player", ""},
	"ventilateur": {"fan", ""}, "ventilo": {"fan", ""}, "purificateur": {"fan", "purificateur"},
}

var appliances = []string{"lave vaisselle", "four", "frigo", "refrigerateur", "congelateur", "seche linge", "hotte",
	"micro ondes", "bouilloire", "grille pain", "tondeuse", "jacuzzi", "spa", "aquarium", "cheminee", "plaques",
	"induction", "lave linge", "robot cuiseur", "thermomix", "sonnette", "camera", "climatiseur", "deshumidificateur",
	"humidificateur", "ordinateur", "pc", "box", "imprimante", "portail", "piscine"}

var places = []string{"cave", "grenier", "sous sol", "veranda", "mezzanine", "jardin hiver", "dressing", "buanderie",
	"atelier", "cellier", "abri", "abri jardin", "chaufferie", "studio", "bureau", "garage", "terrasse", "balcon",
	"dependance", "chambre amis", "salle jeux", "salle sport", "cinema"}

var (
	reCalc = mustRe(`(?i)\b(fois|divis[ée]|multipli|plus|moins|pour ?cent|%|convert|racine|carr[ée]|combien de (jours|semaines|` +
		`mois|heures|minutes)|dans \d+ (jours|semaines)|quel jour|quelle date|[ée]cart|diff[ée]rence|kilowatt|` +
		`moyenne|total)\b|\d+ ?[-+*/x×] ?\d+`)
	reQuestionOnly = mustRe(`(?i)\?|^\s*(combien|quel|quelle|quand|convertis|calcule)`)
	reSituation    = mustRe(`(?i)\b(froid|chaud|chaleur|caille|gel|sombre|noir|nuit|clair|soleil|[ée]blou|bruit|fort|entends|` +
		`humid|bu[ée]e|odeur|sent|lourd|[ée]touffe|dormir|dors|couche|r[ée]veil|pars|partons|` +
		`rentr|film|lire|travaill|renvers|sale|miettes|poussi[èe]re|plus de|acheter|cauchemar|peur|` +
		`courant d'air|bain|douche|invit|vois rien|voit rien|y vois|aveugl)`)
	reYes        = mustRe(`(?i)^\W*(oui|ouais|yes|je confirme|confirme|vas-y|d'accord|ok|exact)\b`)
	rePossessive = mustRe(`(?i)\b(ma|mon|mes|notre|nos) (chambre|volets?|radiateur|chauffage|lampes?|lumi[èe]res?|t[ée]l[ée]|musique|` +
		`enceinte|console|led|chevet|ventilateur|ventilo|veilleuse|clim|store|rideaux?|plafonnier|` +
		`pi[èe]ce)\b|chez moi`)
	// Text that reports or announces an action on a device.
	reClaim = mustRe(`(?i)\b(j'ai|je (vais|viens|lance|ferme|ouvre|allume|[ée]teins|mets|baisse|monte|r[èe]gle|d[ée]marre|coupe|` +
		`active|d[ée]sactive|verrouille|d[ée]verrouille|augmente|diminue|ajoute|remonte|descends|passe)|` +
		`j'(allume|ouvre|[ée]teins|active|augmente|arr[êe]te|ajoute|baisse|monte|lance|mets)|` +
		`c'est fait|voil[àa])\b|` +
		`\b(est|sont) (maintenant |d[ée]sormais |bien )?(allum|[ée]teint|ferm|ouvert|verrouill|d[ée]verrouill|r[ée]gl|` +
		`lanc|activ|d[ée]sactiv|baiss|mont|arr[êe]t|d[ée]marr|coup|ajout|mis)|` +
		`\b(activ|allum|[ée]teint|ferm|lanc|d[ée]marr|coup|baiss|mont|r[ée]gl)[ée]e?s?\s*[.!]?\s*$|` +
		`^\s*(allume|[ée]teins|ferme|ouvre|mets|baisse|monte|lance|coupe|d[ée]marre|allumer|[ée]teindre|fermer|` +
		`ouvrir|mettre|baisser|monter|lancer|couper|d[ée]marrer|activer)\b`)
	reCommand = mustRe(`(?i)^\W*(?:(?:euh|h[ée]|bon|alors|vas-y|stp|s'il te pla[iî]t|tu peux|peux-tu|pourrais-tu|bonjour)\W+)*` +
		`(allume|[ée]teins?|ferme|ouvre|mets|met|baisse|monte|lance|coupe|d[ée]marre|arr[êe]te|r[èe]gle|active|` +
		`d[ée]sactive|passe|remonte|descends|rentre|sors|verrouille|d[ée]verrouille|ajoute|rajoute|remets|relance|` +
		`augmente|diminue|joue)\b`)
	reRefusal = mustRe(`(?i)^\s*non\b|n'existe pas|pas d'appareil|aucun appareil|je ne (vois|trouve) pas|` +
		`ne (peux|peut) pas|indisponible|impossible|n'est pas (disponible|connect)`)
	rePct      = mustRe(`(?i)(\d{1,3}) ?(%|pour ?cent)|[àa] moiti[ée]`)
	reQuestion = mustRe(`(?i)\?|^\s*(quel|quelle|quels|quelles|combien|est-ce|qu'est|o[uù] |quand|comment|il fait|il y a|y a-t-il|` +
		`c'est quand|la .* est|le .* est)`)
	reLower      = mustRe(`(?i)baiss|diminu|moins|descend|r[ée]duis|trop chaud|chaleur|[ée]touff|cr[èe]ve de chaud|canicule`)
	reRaise      = mustRe(`(?i)mont|augment|plus chaud|froid|rel[èe]ve|g[èe]le|gel[ée]|caille|frais|glac|brr|frigorifi|grelott`)
	reVolDown    = mustRe(`(?i)trop fort|moins fort|baiss|diminu|plus bas|moins de bruit|assourdi|casse les oreilles`)
	reVolUp      = mustRe(`(?i)n'entends|entend pas|entends pas|entends rien|pas assez fort|plus fort|mont|augment|on n'entend`)
	reExcept     = mustRe(`(?i)\b(sauf|à part|a part|except[ée]|hormis|partout|toute la maison|tout le|toutes les pi[èe]ces)\b`)
	reExcl       = mustRe(`(?i)\b(?:sauf|à part|a part|except[ée]|hormis) (?:dans |pour |celles? |ceux )?(?:de |du |des |d')?(?:la |le |les |l')?([^,.;]+)`)
	reProposal   = mustRe(`(?i)\b(je peux|veux[- ]tu|voulez[- ]vous|souhaites[- ]tu|souhaitez[- ]vous|dois[- ]je|faut[- ]il que je)\b`)
	reUnlockWord = mustRe(`(?i)d[ée]verrouill|ouvr`)
	reLockWord   = mustRe(`(?i)\bverrouill|ferm`)
	reDigit      = mustRe(`\d`)
	reCtx        = mustRe(`(?s)<contexte>(.*?)</contexte>\n?`)
	reToolText   = mustRe(`(?s)<tool_call>.*?(</tool_call>|$)`)
	reParam      = mustRe(`(?s)<parameter=(\w+)>\s*(.*?)\s*</parameter>`)
)

var generic = set("lumiere", "lumieres", "lampe", "lampes", "eclairage", "lumi")

var timeWords = []string{"heure", "jour", "date", "aujourd", "demain", "semaine", "mois", "noel", "meteo", "temps", "pleuv",
	"pluie", "neige", "dehors", "exterieur", "temperature", "chaud", "froid"}

var areaTools = []string{"HassTurnOn", "HassTurnOff", "HassLightSet", "HassSetVolume", "HassSetVolumeRelative",
	"HassMediaPlayerMute", "HassMediaPlayerUnmute", "HassMediaPause", "HassMediaUnpause", "HassMediaNext",
	"HassMediaPrevious", "HassClimateSetTemperature", "HassSetPosition", "HassFanSetSpeed"}

var readOnly = set("alarm_control_panel", "binary_sensor", "sensor", "weather", "camera", "event")

var scriptHints = map[string]string{
	"depart":    "pars part partons quitte quittons sors sortons absent absents vacances week end depart",
	"reveil":    "reveil reveille leve levons debout matin",
	"nuit":      "dormir dors couche couchons dodo nuit",
	"film":      "film films serie cinema",
	"diner":     "diner repas mange table",
	"arrivee":   "rentre rentrons arrive arrivons retour",
	"meteo":     "demain fera ferat aujourd nuit soir week semaine combien meteo temps pleuvoir pleut pluie pleuvra neige neiger neigera beau soleil gele geler gel geleras gelera vent orage orages parapluie parasol previsions temperature",
	"prevision": "demain fera ferat aujourd nuit soir week semaine combien meteo temps pleuvoir pleut pluie pleuvra neige neiger neigera beau soleil gele geler gelera vent orage orages parapluie previsions",
}
