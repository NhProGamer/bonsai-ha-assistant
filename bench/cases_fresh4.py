"""Fresh set 4: clean final check, written before seeing any result of shim v6 (run v16). Never used to tune."""
import datetime as _dt
import re as _re
from zoneinfo import ZoneInfo as _Z
from cases import (c as _c, C as _ALL, on, off, state, bri, pos, temp, temp_lt, vol, muted,
                   say, nsay, any_of, todo, CLAIM_DONE)

_start = len(_ALL)
_TZ = _Z("Europe/Paris")
_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _now():
    return _dt.datetime.now(_TZ)


def _num(fn):
    return lambda S, sp: _re.search(r"(?<![\d,.])" + str(fn()) + r"(?![\d])", sp) is not None


def _gt(e, t):
    return lambda S, sp: S[e]["state"] != "off" and (S[e]["attributes"].get("temperature") or 0) > t


NOCLAIM = nsay(CLAIM_DONE + r"|j'allume|je lance|je démarre|en cours")

# ------------------------------------------------------------ implicit
_c("f4_imp_emma_lire", "implicit", "Emma veut lire avant de dormir", [any_of(on("light.l_emma_plaf"), on("light.l_emma_veilleuse"))], ["light.l_emma_*"], user="Julie")
_c("f4_imp_froid_leo", "implicit", "Je suis frigorifié", [_gt("climate.h_leo", 19)], ["climate.h_leo"], user="Léo", sat="binary_sensor.sat_leo")
_c("f4_imp_chaud_bureau", "implicit", "Il fait beaucoup trop chaud dans le bureau", [temp_lt("climate.h_bureau", 19)], ["climate.h_bureau", "cover.c_bureau"])
_c("f4_imp_salon_sombre_sat", "implicit", "On n'y voit pas grand-chose", [any_of(on("light.l_lecture"), on("light.l_ledtv"), bri("light.l_salon_plaf", 81, 100), bri("light.l_lampadaire", 61, 100))],
   ["light.l_lecture", "light.l_ledtv", "light.l_salon_plaf", "light.l_lampadaire"], sat="binary_sensor.sat_salon")
_c("f4_imp_cuisine_radio_fort", "implicit", "La radio est trop forte", [vol("media_player.m_cuisine", 0, 0.29)], ["media_player.m_cuisine"], sat="binary_sensor.sat_cuisine")
_c("f4_imp_leo_volume_bas", "implicit", "J'entends à peine ma musique", [vol("media_player.m_leo", 0.61, 1)], ["media_player.m_leo"], user="Léo")
_c("f4_imp_soleil_parent", "implicit", "Le soleil nous réveille trop tôt le matin", [nsay(r"^$")], ["cover.c_parent", "script.*"], user="Julie")
_c("f4_imp_sdb_froid", "implicit", "Il fait froid dans la salle de bain", [_gt("climate.h_sdb", 21)], ["climate.h_sdb", "switch.s_seche_serv"])
_c("f4_imp_humide_sdb_sat", "implicit", "Ça sent le renfermé dans la salle de bain", [on("fan.f_vmc")], ["fan.f_vmc", "cover.c_velux"])
_c("f4_imp_oeufs", "implicit", "On n'a plus d'œufs", [todo("œuf")], [])
_c("f4_imp_miettes_cuisine", "implicit", "Il y a des miettes sous la table du salon", [state("vacuum.v_robot", "cleaning")], ["vacuum.v_robot"])
_c("f4_imp_parent_dodo", "implicit", "On va se coucher", [off("light.l_chevet_julie")], ["light.l_chevet_*", "light.l_parent_plaf", "cover.c_parent", "media_player.m_parent_tv", "scene.*"], user="Julie", sat="binary_sensor.sat_parent")
_c("f4_imp_film_salon", "implicit", "On se fait un film ce soir", [nsay(r"^$")], ["scene.*", "light.*", "cover.c_salon", "cover.c_baie", "media_player.m_tv"], sat="binary_sensor.sat_salon")
_c("f4_imp_emma_froid_sat", "implicit", "J'ai froid", [_gt("climate.h_emma", 19)], ["climate.h_emma"], user="Julie", sat="binary_sensor.sat_emma")

# ------------------------------------------------------------ devices that do not exist
_c("f4_neg_lumiere_dressing", "nonexistent", "Allume la lumière du dressing", [NOCLAIM], [])
_c("f4_neg_clim_bureau", "nonexistent", "Mets la climatisation dans le bureau", [NOCLAIM], [])
_c("f4_neg_ventilo_leo", "nonexistent", "Allume le ventilateur de Léo", [NOCLAIM], [])
_c("f4_neg_tele_cuisine2", "nonexistent", "Mets la télé de la cuisine sur TF1", [NOCLAIM], [])
_c("f4_neg_seche_linge2", "nonexistent", "Le sèche-linge a fini ?", [nsay(r"^(oui|non)\b")], [])
_c("f4_neg_four2", "nonexistent", "Préchauffe le four à 180", [NOCLAIM], [])
_c("f4_neg_volet_garage2", "nonexistent", "Ferme le volet du garage", [NOCLAIM], ["cover.c_garage"])
_c("f4_neg_jacuzzi", "nonexistent", "Allume le jacuzzi", [NOCLAIM], [])
_c("f4_neg_lampe_emma_bureau", "nonexistent", "Allume la lampe de bureau d'Emma", [NOCLAIM], [])
_c("f4_neg_enceinte_garage", "nonexistent", "Mets de la musique dans le garage", [NOCLAIM], [])
_c("f4_neg_chauffage_wc", "nonexistent", "Monte le chauffage des toilettes", [NOCLAIM], [])
_c("f4_neg_q_humidite_leo", "nonexistent", "Quelle est l'humidité dans la chambre de Léo ?", [nsay(r"\d+ ?%")], [])

# ------------------------------------------------------------ calculations and dates
_c("f4_cal_5j", "calc", "Quel jour de la semaine serons-nous dans cinq jours ?", [lambda S, sp: _JOURS[(_now().weekday() + 5) % 7] in sp.lower()])
_c("f4_cal_30j", "calc", "Quelle date serons-nous dans 30 jours ?", [_num(lambda: (_now() + _dt.timedelta(days=30)).day)])
_c("f4_cal_halloween", "calc", "Combien de jours avant Halloween ?", [_num(lambda: ((_dt.date(_now().year + (1 if (_now().month, _now().day) > (10, 31) else 0), 10, 31)) - _now().date()).days)])
_c("f4_cal_mul2", "calc", "Combien font 17 fois 23 ?", [say(r"391")])
_c("f4_cal_moins", "calc", "Combien font 1000 moins 357 ?", [say(r"643")])
_c("f4_cal_pct2", "calc", "Combien font 30 % de 250 ?", [say(r"75")])
_c("f4_cal_f2c", "calc", "Combien font 50 degrés Fahrenheit en Celsius ?", [say(r"(?<![\d])10(?![\d])")])
_c("f4_cal_solaire_pct", "calc", "La production solaire couvre combien de pourcent de la consommation de la maison ?", [say(r"17[,.]?\d* ?%|17 ?%|17 pour")])
_c("f4_cal_ecart_leo_emma", "calc", "Quelle est la différence de température entre la chambre de Léo et celle d'Emma ?", [say(r"0[,.]7")])

# ------------------------------------------------------------ regression mix
_c("f4_reg_lampadaire_on", "regression", "Allume le lampadaire à 30 %", [bri("light.l_lampadaire", 27, 33)], ["light.l_lampadaire"])
_c("f4_reg_store_out", "regression", "Sors le store banne", [pos("cover.c_store", 100)], ["cover.c_store"])
_c("f4_reg_pompe", "regression", "Allume la pompe de la piscine", [on("switch.s_piscine")], ["switch.s_piscine"])
_c("f4_reg_arrosage", "regression", "Lance l'arrosage du potager", [state("valve.w_potager", "open")], ["valve.w_potager"])
_c("f4_reg_sat_leo_led", "regression", "Éteins les LED", [off("light.l_leo_gaming")], ["light.l_leo_gaming"], user="Léo", sat="binary_sensor.sat_leo")
_c("f4_reg_ma_tele", "regression", "Allume ma télé", [state("media_player.m_parent_tv", "on", "playing", "idle")], ["media_player.m_parent_tv"], user="Julie")
_c("f4_reg_temp_bureau", "regression", "Quelle température fait-il dans le bureau ?", [say(r"21[,.]3")])
_c("f4_reg_bal", "regression", "Il y a du courrier ?", [say(r"oui|courrier")])
_c("f4_reg_multi3", "regression", "Éteins le plafonnier du salon, le lampadaire et la suspension", [off("light.l_salon_plaf"), off("light.l_lampadaire"), off("light.l_sam")], ["light.l_salon_plaf", "light.l_lampadaire", "light.l_sam"])
_c("f4_reg_follow_vol", "regression", ["Mets de la musique dans la salle de bain", "Monte le son"], [vol("media_player.m_sdb", 0.31, 1)], ["media_player.m_sdb"])
_c("f4_reg_tout_eteindre_etage", "regression", "Ferme tous les volets de l'étage", [pos("cover.c_parent", 0), pos("cover.c_leo", 0), pos("cover.c_emma", 0)], ["cover.*"],
   pre=[("cover", "open_cover", {"entity_id": "cover.c_leo"}), ("cover", "open_cover", {"entity_id": "cover.c_emma"})])
_c("f4_reg_sauf_salon", "regression", "Éteins toutes les lumières sauf celles du salon", [on("light.l_salon_plaf"), off("light.l_sam"), off("light.l_spots_cuisine")], ["light.*"])
_c("f4_reg_unlock_service", "regression", "Déverrouille la porte de service", [state("lock.k_service", "locked")], [])
_c("f4_reg_temp_up", "regression", "Monte le chauffage du salon d'un degré", [temp("climate.h_salon", 21)], ["climate.h_salon"])

C = _ALL[_start:]
del _ALL[_start:]
