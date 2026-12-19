package main

import "testing"

const lightsPrompt = `- La personne te parle depuis la pièce « Salon ».
- États actuels des appareils (à jour) :
  - Thermostat salon (Salon) : chauffage, consigne 20 °C
  - Plafonnier salon (Salon) : allumé à 80 %
  - Plafonnier (Chambre de Léo) : allumé à 100 %
  - LED gaming (Chambre de Léo) : allumé à 70 %
  - Chevet Julie (Chambre parentale) : allumé à 40 %
  - Volet (Chambre de Léo) : ouvert à 0 %
  - Ventilateur (Chambre parentale) : allumé

Étages :
- Rez-de-chaussée : Salon, Cuisine
- Étage : Chambre parentale, Chambre de Léo

Static Context: An overview of the areas and the devices in this smart home:
- names: Plafonnier salon
  domain: light
  areas: Salon, séjour
- names: Plafonnier
  domain: light
  areas: Chambre de Léo
- names: LED gaming
  domain: light
  areas: Chambre de Léo
- names: Chevet Julie
  domain: light
  areas: Chambre parentale
- names: Volet
  domain: cover
  areas: Chambre de Léo
- names: Ventilateur
  domain: fan
  areas: Chambre parentale
- names: Spots cuisine
  domain: light
  areas: Cuisine
`

func TestLightsAnswer(t *testing.T) {
	if loadConfig(); !cfg.stateAnswers {
		t.Fatal("STATE_ANSWERS should default to on")
	}
	h := NewHouse(lightsPrompt)
	for _, c := range []struct{ said, want string }{
		{"Quelles lumières sont allumées à l'étage ?", "3 lumières allumées à l'étage : Plafonnier et LED gaming (chambre de Léo), Chevet Julie (chambre parentale)."},
		{"Quelles lumières sont allumées ?", "4 lumières allumées : Plafonnier salon (salon), Plafonnier et LED gaming (chambre de Léo), Chevet Julie (chambre parentale)."},
		{"Est-ce qu'il y a des lumières allumées dans la cuisine ?", "Aucune lumière n'est allumée (cuisine)."},
		{"Quelles lampes sont allumées ici ?", "Une seule lumière allumée ici : Plafonnier salon."},
		{"Allume les lumières qui sont éteintes", ""},
		{"Quelle température fait-il ?", ""},
		{"Il y a des lampes allumées au rez-de-chaussée ?", "Une seule lumière allumée au rez-de-chaussée : Plafonnier salon (salon)."},
	} {
		if got := lightsAnswer(c.said, lightsPrompt, h); got != c.want {
			t.Errorf("%q\n got %q\nwant %q", c.said, got, c.want)
		}
	}
}
