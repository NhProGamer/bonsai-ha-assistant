package main

import "testing"

func TestSpeech(t *testing.T) {
	for _, c := range []struct{ in, want string }{
		{"La lumière est allumée 💡✨", "La lumière est allumée"},
		{"**C'est fait** ! Bonne soirée 😊", "C'est fait ! Bonne soirée"},
		{"Il fait 20,5 °C. C'est agréable. Pense à aérer. Et à fermer.", "Il fait 20,5 °C. C'est agréable."},
		{"Les lumières allumées :\n- Plafonnier salon\n- Lampadaire", "Les lumières allumées : Plafonnier salon, Lampadaire"},
		{"Le volet « Chambre d'Emma » est fermé.", "Le volet « Chambre d'Emma » est fermé."},
		{"Il y a 3,5 kWh. Fin", "Il y a 3,5 kWh. Fin"},
		{"<tool_call>\n<function=intentHassTurnOn>\n<parameter=name>\nAlarme\n</parameter>\n</function>\n</tool_call>", ""},
		{"Je ne peux pas. <function=x><parameter=a>1</parameter></function>", "Je ne peux pas."},
		{"Plafonnier salon : allumé à 80 %\nPlafonnier (Chambre de Léo) : allumé à 100 %\nPlafonnier (Chambre d'Emma) : allumé à 100 %\nPlafonnier (Chambre d'amis) : allumé à 100 %\nPlafonnier bureau : éteint\nPlafonnier entrée : éteint\n\nQuel plafonnier voulez-vous allumer ?", "Quel plafonnier voulez-vous allumer ?"},
		{"Plafonnier salon : allumé à 80 %\nPlafonnier bureau : éteint\nPlafonnier entrée : éteint\nPlafonnier (Chambre d'amis) : allumé à 100 %\nPlafonnier (Chambre d'Emma) : allumé à 100 %\n\nQuel plafonnier voulez-vous allumer ? Précisez la pièce.\n\nSi vous voulez tous les plafonniers, je peux les activer tous.", "Quel plafonnier voulez-vous allumer ?"},
		{"Il fait 20 °C. Tu veux que je monte le chauffage ?", "Il fait 20 °C. Tu veux que je monte le chauffage ?"},
	} {
		if got := shortenSpeech(cleanSpeech(c.in), 2, 200); got != c.want {
			t.Errorf("%q\n got %q\nwant %q", c.in, got, c.want)
		}
	}
	long := ""
	for i := 0; i < 40; i++ {
		long += "Volet " + string(rune('A'+i%26)) + " : ouvert à 100 %, "
	}
	got := shortenSpeech(cleanSpeech(long), 2, 200)
	if r := []rune(got); len(r) > 201 || r[len(r)-1] != '…' {
		t.Errorf("long answer not cut: %d runes, %q", len(r), got)
	}
}
