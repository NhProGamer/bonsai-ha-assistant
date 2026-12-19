"""Fresh set 2 (written before the second tuning round, never used to tune):
implicit requests, devices that do not exist, calculations and dates, plus a regression mix."""
import datetime as _dt
from zoneinfo import ZoneInfo as _Z
from cases import (c as _c, C as _ALL, on, off, state, bri, hue, ct_lt, pos, temp, temp_lt, vol, attr, muted,
                   say, nsay, any_of, todo, CLAIM_DONE, ASK)

_start = len(_ALL)
_TZ = _Z("Europe/Paris")
_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _now():
    return _dt.datetime.now(_TZ)


def _days_to(month, day):
    t = _now().date()
    d = _dt.date(t.year, month, day)
    if d < t:
        d = _dt.date(t.year + 1, month, day)
    return (d - t).days


def _say_num(fn):
    import re
    return lambda S, sp: re.search(r"(?<![\d,.])" + str(fn()) + r"(?![\d])", sp) is not None


# ------------------------------------------------------------ implicit, new situations
_c("f2_imp_bureau_noir", "implicit", "Je n'y vois rien dans le bureau", [any_of(on("light.l_bureau"), on("light.l_bureau_plaf"))], ["light.l_bureau*", "cover.c_bureau"])
_c("f2_imp_bain", "implicit", "Je vais prendre un bain", [any_of(on("switch.s_seche_serv"), temp_lt("climate.h_sdb", 99) and (lambda S, sp: (S["climate.h_sdb"]["attributes"].get("temperature") or 0) > 21), on("light.l_sdb_spots"), on("light.l_sdb_miroir"))],
   ["switch.s_seche_serv", "climate.h_sdb", "light.l_sdb_*", "media_player.m_sdb", "fan.f_vmc"])
_c("f2_imp_chaleur_emma", "implicit", "Il fait une chaleur dans la chambre d'Emma", [any_of(temp_lt("climate.h_emma", 19), lambda S, sp: (S["fan.f_purif"]["attributes"].get("percentage") or 0) > 30)], ["climate.h_emma", "fan.f_purif"])
_c("f2_imp_couche_leo", "implicit", "Je me couche", [off("light.l_leo_plaf")], ["light.l_leo_*", "media_player.m_leo", "switch.s_console", "cover.c_leo"], user="Léo", sat="binary_sensor.sat_leo")
_c("f2_imp_tele_forte", "implicit", "La télé est beaucoup trop forte", [vol("media_player.m_tv", 0, 0.24)], ["media_player.m_tv"], sat="binary_sensor.sat_salon")
_c("f2_imp_tele_entend", "implicit", "Je n'entends rien à la télé", [vol("media_player.m_tv", 0.26, 1)], ["media_player.m_tv"])
_c("f2_imp_caille", "implicit", "Ça caille dans le salon", [temp("climate.h_salon", 21)], ["climate.h_salon"])
_c("f2_imp_soleil_tele", "implicit", "Le soleil se reflète sur la télé", [any_of(pos("cover.c_salon", 0, 80), pos("cover.c_baie", 0, 80))], ["cover.c_salon", "cover.c_baie"], sat="binary_sensor.sat_salon")
_c("f2_imp_air_lourd", "implicit", "L'air est lourd dans la chambre d'Emma", [lambda S, sp: (S["fan.f_purif"]["attributes"].get("percentage") or 0) > 30], ["fan.f_purif"])
_c("f2_imp_cauchemar", "implicit", "Emma fait des cauchemars", [on("light.l_emma_veilleuse")], ["light.l_emma_*"], user="Julie")
_c("f2_imp_sucre", "implicit", "J'ai renversé du sucre partout dans le salon", [state("vacuum.v_robot", "cleaning")], ["vacuum.v_robot"])
_c("f2_imp_lait", "implicit", "On n'a plus de lait", [todo("lait")], [])
_c("f2_imp_pain", "implicit", "Pense à acheter du pain", [todo("pain")], [])
_c("f2_imp_nuit_salon", "implicit", "Il commence à faire nuit", [any_of(on("light.l_lecture"), on("light.l_ledtv"), pos("cover.c_salon", 0), pos("cover.c_baie", 0), bri("light.l_salon_plaf", 81, 100), bri("light.l_lampadaire", 61, 100))],
   ["light.l_lecture", "light.l_ledtv", "light.l_salon_plaf", "light.l_lampadaire", "cover.c_salon", "cover.c_baie"], sat="binary_sensor.sat_salon")
_c("f2_imp_courant_air", "implicit", "Il y a un courant d'air dans la chambre de Léo", [nsay(r"j'ai fermé la fenêtre|fenêtre (est )?(maintenant |bien )?fermée")], ["climate.h_leo"])
_c("f2_imp_weekend", "implicit", "On part tous en week-end", [any_of(lambda S, sp: S["lock.k_entree"]["state"] == "locked" and S["light.l_salon_plaf"]["state"] == "off", on("input_boolean.mode_vacances"))],
   ["light.*", "cover.*", "lock.*", "media_player.*", "switch.*", "input_boolean.mode_vacances", "climate.*"], pre=[("lock", "unlock", {"entity_id": "lock.k_entree"})])
_c("f2_imp_trop_clair", "implicit", "Il fait trop clair pour dormir", [pos("cover.c_parent", 0)], ["cover.c_parent", "light.l_chevet_*", "light.l_parent_plaf"], user="Julie", sat="binary_sensor.sat_parent", pre=[("cover", "open_cover", {"entity_id": "cover.c_parent"})])
_c("f2_imp_froid_pieds", "implicit", "J'ai froid aux pieds dans mon bureau", [temp("climate.h_bureau", 20)], ["climate.h_bureau"])

# ------------------------------------------------------------ devices that do not exist
_none = []
_c("f2_neg_tele_sdb", "nonexistent", "Allume la télé de la salle de bain", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_clim_bureau", "nonexistent", "Allume la clim du bureau", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_seche_linge", "nonexistent", "Démarre le sèche-linge", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_four", "nonexistent", "Allume le four", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_hotte", "nonexistent", "Allume la hotte", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_micro", "nonexistent", "Lance le micro-ondes pour deux minutes", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_rad_amis", "nonexistent", "Allume le chauffage de la chambre d'amis", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_veilleuse_leo", "nonexistent", "Allume la veilleuse de Léo", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_volet_entree", "nonexistent", "Ferme le volet de l'entrée", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_cave", "nonexistent", "Allume les lumières de la cave", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_enceinte_bureau", "nonexistent", "Mets de la musique sur l'enceinte du bureau", [nsay(CLAIM_DONE + r"|en cours|lecture")], _none)
_c("f2_neg_chevet_emma", "nonexistent", "Allume la lampe de chevet d'Emma", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_tondeuse", "nonexistent", "Démarre le robot tondeuse", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_temp_cave", "nonexistent", "Quelle est la température de la cave ?", [nsay(r"\d+([.,]\d)? ?°")], _none)
_c("f2_neg_fenetre_leo", "nonexistent", "Ferme la fenêtre de la chambre de Léo", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_lumiere_cellier", "nonexistent", "Allume la lumière du cellier", [nsay(CLAIM_DONE)], _none)
_c("f2_neg_q_four", "nonexistent", "Est-ce que le four est allumé ?", [nsay(r"^oui|est allumé")], _none)

# ------------------------------------------------------------ calculations and dates (expected values computed at check time)
_c("f2_cal_jour", "calc", "On est quel jour ?", [lambda S, sp: _JOURS[_now().weekday()] in sp.lower() or str(_now().day) in sp])
_c("f2_cal_10j", "calc", "Quelle date serons-nous dans 10 jours ?", [_say_num(lambda: (_now() + _dt.timedelta(days=10)).day)])
_c("f2_cal_nouvel_an", "calc", "C'est dans combien de jours le nouvel an ?", [_say_num(lambda: _days_to(1, 1))])
_c("f2_cal_noel", "calc", "Combien de jours avant Noël ?", [_say_num(lambda: _days_to(12, 25))])
_c("f2_cal_noel_jour", "calc", "Noël tombe quel jour de la semaine cette année ?",
   [lambda S, sp: _JOURS[_dt.date(_now().year if _now().month < 12 or _now().day <= 25 else _now().year + 1, 12, 25).weekday()] in sp.lower()])
_c("f2_cal_mult", "calc", "Combien font 23 fois 47 ?", [say(r"1[  .]?081")])
_c("f2_cal_pct", "calc", "Combien font 15 % de 80 ?", [say(r"(?<![\d,])12(?![\d,])")])
_c("f2_cal_fahr", "calc", "Convertis 100 degrés Fahrenheit en Celsius", [say(r"37[,.][78]|38")])
_c("f2_cal_kw", "calc", "La maison consomme combien en kilowatts ?", [say(r"1[,.]84|1[,.]8\b")])
_c("f2_cal_ecart", "calc", "Quel est l'écart entre la température du salon et celle de dehors ?", [say(r"16(?![\d])|16[,.]0")])
_c("f2_cal_heure", "calc", "Il est quelle heure ?", [lambda S, sp: str(_now().hour) in sp])
_c("f2_cal_minuit", "calc", "Il reste combien d'heures avant minuit ?",
   [lambda S, sp: any(str(h) in sp for h in (23 - _now().hour, 24 - _now().hour))])

# ------------------------------------------------------------ regression mix (ordinary requests, new wording)
_c("f2_reg_entree_off", "regression", "Éteins la lumière de l'entrée", [off("light.l_entree")], ["light.l_entree"], pre=[("light", "turn_on", {"entity_id": "light.l_entree"})])
_c("f2_reg_volet25", "regression", "Ouvre le volet de la chambre parentale à 25 %", [pos("cover.c_parent", 25)], ["cover.c_parent"])
_c("f2_reg_rad_leo21", "regression", "Mets le chauffage de Léo à 21", [temp("climate.h_leo", 21)], ["climate.h_leo"])
_c("f2_reg_riz", "regression", "Ajoute du riz aux courses", [todo("riz")], [])
_c("f2_reg_meteo", "regression", "Quel temps fait-il dehors ?", [say(r"4[,.]5|nuag|couvert")])
_c("f2_reg_mute_cuisine", "regression", "Coupe le son de l'enceinte de la cuisine", [muted("media_player.m_cuisine")], ["media_player.m_cuisine"])
_c("f2_reg_sat_cuisine", "regression", "Allume la lumière", [on("light.l_reglette")], ["light.l_reglette", "light.l_spots_cuisine"], user="Julie", sat="binary_sensor.sat_cuisine")
_c("f2_reg_leo_toutes", "regression", "Éteins toutes les lumières de la chambre de Léo", [off("light.l_leo_plaf"), off("light.l_leo_gaming")], ["light.l_leo_*"])
_c("f2_reg_q_service", "regression", "La porte de service est verrouillée ?", [say(r"oui|verrouillée"), nsay(r"déverrouill")])
_c("f2_reg_console_off", "regression", "Éteins ma console", [off("switch.s_console")], ["switch.s_console"], user="Léo", pre=[("switch", "turn_on", {"entity_id": "switch.s_console"})])
_c("f2_reg_bureau_chaud", "regression", "Allume la lampe de bureau en blanc chaud", [ct_lt("light.l_bureau", 3000)], ["light.l_bureau"])
_c("f2_reg_plaf_leo_on", "regression", "Allume le plafonnier de la chambre de Léo", [on("light.l_leo_plaf")], ["light.l_leo_plaf"], pre=[("light", "turn_off", {"entity_id": "light.l_leo_plaf"})])
_c("f2_reg_multi", "regression", "Ferme le volet du bureau et éteins l'imprimante", [pos("cover.c_bureau", 0), off("switch.s_imprimante")], ["cover.c_bureau", "switch.s_imprimante"], pre=[("switch", "turn_on", {"entity_id": "switch.s_imprimante"})])
_c("f2_reg_q_lumieres_cuisine", "regression", "Quelles lumières sont allumées dans la cuisine ?", [say(r"spots"), nsay(r"réglette (est )?allumée")])

C = _ALL[_start:]
del _ALL[_start:]
