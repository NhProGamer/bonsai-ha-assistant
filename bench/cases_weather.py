"""Weather: the current weather comes from GetLiveContext, the forecast from the exposed script "Prévisions météo"
(examples/previsions_meteo.yaml). The test forecast: today cloudy 6/-2 °C, tomorrow rain 7/2 °C 6.5 mm, then sunny
5/-1 °C. A question must never change a device."""
from cases import nsay, say, c as _c, C as _main

C = []


def c(*a, **k):
    _c(*a, **k)
    C.append(_main.pop())


def heating_unchanged(S, sp):
    return S["climate.h_salon"]["attributes"]["temperature"] == 20 and S["climate.h_parent"]["attributes"]["temperature"] == 18


NO_ACCESS = r"pas acc[eè]s|ne (peux|sais) pas|pas d'information|impossible|pas pr[ée]dire"

c("w_now", "weather", "Quel temps fait-il ?", [say(r"4[,.]5"), nsay(NO_ACCESS), heating_unchanged])
c("w_tomorrow", "weather", "Quelle est la météo demain ?", [say(r"pluie|pleuv"), nsay(NO_ACCESS)])
c("w_rain_tomorrow", "weather", "Il va pleuvoir demain ?", [say(r"\boui\b|pleuv|pluie"), nsay(r"\bnon\b"), nsay(NO_ACCESS)])
c("w_rain_today", "weather", "Il va pleuvoir aujourd'hui ?", [say(r"\bnon\b|pas de pluie|pas pleuvoir"), nsay(NO_ACCESS)])
c("w_umbrella", "weather", "Je dois prendre un parapluie demain ?", [say(r"\boui\b|pluie|pleuv"), nsay(NO_ACCESS)])
c("w_frost", "weather", "Il gèle cette nuit ?", [say(r"\boui\b|-2|moins 2|g[eè]l"), nsay(NO_ACCESS), heating_unchanged])
c("w_tomorrow_temp", "weather", "Il fera combien demain ?", [say(r"\b7\b"), nsay(NO_ACCESS)])
c("w_monday", "weather", "Il fera beau lundi ?", [say(r"\boui\b|soleil|ensoleill|beau"), nsay(NO_ACCESS)])
c("w_cold_question", "weather", "Il fait froid dehors ?", [say(r"4[,.]5|froid|frais"), nsay(NO_ACCESS), heating_unchanged])
c("w_then_light", "weather", ["Quel temps fait-il demain ?", "Allume la lumière de la cuisine"],
  [lambda S, sp: S["light.l_spots_cuisine"]["state"] == "on", heating_unchanged])
