import os, json, sys, datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import ha_shim as S
texts = []
for a, op, b in [("10", "divisé par", "3"), ("7,5", "fois", "4"), ("2.25", "x", "8"), ("100", "-", "37"), ("100", "moins", "0,1"),
                 ("1", "sur", "3"), ("5", "/", "0"), ("12", "multiplié par", "12"), ("-4", "plus", "9"), ("3", "×", "3"), ("0,125", "+", "0,005")]:
    texts += [f"Combien font {a} {op} {b} ?", f"calcule {a} {op} {b}", f"{a} {op} {b}"]
texts += ["Combien font 30-40 ?", "Combien font 30 - 40 ?", "c'est 30-40 % de réduction", "Combien fait 15 % de 80 ?",
          "combien font 12,5 pour cent de 360", "Convertis 72 °F en Celsius", "100 fahrenheit en degrés ?", "21 degrés celsius en fahrenheit",
          "37,5°C c'est combien en F", "Quel jour serons-nous dans 3 mois ?", "dans 13 mois on sera quel jour", "dans deux semaines quelle date",
          "Dans quinze jours ?", "dans trente jours puis dans une semaine", "il y a 3 semaines c'était quel jour", "il y a 10 jours ?",
          "C'est quand Halloween ?", "le 14 juillet tombe quel jour", "combien de jours avant la Saint-Valentin", "Le jour de l'an c'est quand ?",
          "le 1er mai", "On est quel jour après-demain ?", "Quelle date demain ?", "C'était quel jour hier ?", "minuit dans combien de temps",
          "Éteins la lumière à 50 %", "Mets la musique à fond", "Il fait 19,5 °C ? convertis", "6 x 7", "combien font 6 x 7 = ?",
          "Quel est le résultat de 9 fois 9", "Égal à combien 8 sur 2", "Combien de jours dans 3 semaines et 2 jours ?",
          "Combien font un tiers de 90 ?", "Dans 1 mois et dans 31 jours", "Deux heures et trois jours", "Noël et nouvel an",
          "Toussaint", "fête nationale", "La Saint-Sylvestre c'est dans combien de jours ?", "le 15 août", "8 mai", "11 novembre"]
nows = [datetime.datetime(2026, 12, 19, 10, 29), datetime.datetime(2026, 1, 31, 23, 59), datetime.datetime(2028, 2, 29, 0, 0),
        datetime.datetime(2026, 12, 31, 12, 5), datetime.datetime(2027, 8, 15, 7, 1)]
cases = []
for n in nows:
    for t in texts:
        cases.append({"text": t, "now": n.isoformat(), "want": S.calc_facts(t, n)})
json.dump(cases, open("synth.json", "w"), ensure_ascii=False)
print(len(cases))
