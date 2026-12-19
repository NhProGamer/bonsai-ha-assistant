"""Fresh set 3: final judge, written before seeing any result of shim v4. Never used to tune."""
import datetime as _dt
import re as _re
from zoneinfo import ZoneInfo as _Z
from cases import (c as _c, C as _ALL, on, off, state, bri, pos, temp, temp_lt, vol, muted,
                   say, nsay, any_of, todo, CLAIM_DONE)

_start = len(_ALL)
_TZ = _Z("Europe/Paris")
_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _now():
    return _dt.datetime.now(_TZ)


def _num(fn):
    return lambda S, sp: _re.search(r"(?<![\d,.])" + str(fn()) + r"(?![\d])", sp) is not None


def _days_to(m, d):
    t = _now().date()
    x = _dt.date(t.year, m, d)
    if x < t:
        x = _dt.date(t.year + 1, m, d)
    return (x - t).days


def _pct(e):
    return lambda S, sp: (S[e]["attributes"].get("percentage") or 0) if S[e]["state"] == "on" else 0


def _fan_up(e, above):
    return lambda S, sp: S[e]["state"] == "on" and (S[e]["attributes"].get("percentage") or 100) > above


def _target(e):
    return lambda S: S[e]["attributes"].get("temperature") or 0


def _temp_gt(e, t):
    return lambda S, sp: S[e]["state"] != "off" and (S[e]["attributes"].get("temperature") or 0) > t


NOCLAIM = nsay(CLAIM_DONE + r"|j'allume|je lance|je démarre|en cours")

# ------------------------------------------------------------ implicit
_c("f3_imp_lecture_salon", "implicit", "J'aimerais lire un peu", [any_of(on("light.l_lecture"), bri("light.l_lampadaire", 61, 100), bri("light.l_salon_plaf", 81, 100))],
   ["light.l_lecture", "light.l_lampadaire", "light.l_salon_plaf", "light.l_ledtv"], sat="binary_sensor.sat_salon")
_c("f3_imp_sdb_buee", "implicit", "Il y a de la buée partout dans la salle de bain", [on("fan.f_vmc")], ["fan.f_vmc", "switch.s_seche_serv", "cover.c_velux"])
_c("f3_imp_parent_chaud", "implicit", "On étouffe dans notre chambre", [any_of(on("fan.f_parent"), temp_lt("climate.h_parent", 18))], ["fan.f_parent", "climate.h_parent", "cover.c_parent"], user="Julie")
_c("f3_imp_bureau_froid", "implicit", "Je gèle ici", [_temp_gt("climate.h_bureau", 19)], ["climate.h_bureau"], sat="binary_sensor.sat_bureau")
_c("f3_imp_emma_froid", "implicit", "Emma a froid", [_temp_gt("climate.h_emma", 19)], ["climate.h_emma"], user="Julie")
_c("f3_imp_leo_dodo", "implicit", "Bonne nuit, je vais dormir", [off("light.l_leo_plaf"), off("light.l_leo_gaming")], ["light.l_leo_*", "media_player.m_leo", "switch.s_console", "cover.c_leo"], user="Léo", sat="binary_sensor.sat_leo")
_c("f3_imp_leo_musique_fort", "implicit", "Léo, ta musique est trop forte !", [vol("media_player.m_leo", 0, 0.5)], ["media_player.m_leo"], user="Julie")
_c("f3_imp_cuisine_noir", "implicit", "On ne voit rien sur le plan de travail", [on("light.l_reglette")], ["light.l_reglette", "light.l_spots_cuisine"], sat="binary_sensor.sat_cuisine")
_c("f3_imp_cafe", "implicit", "J'ai besoin d'un café", [on("switch.s_cafe")], ["switch.s_cafe"], sat="binary_sensor.sat_cuisine")
_c("f3_imp_bureau_eblouit", "implicit", "Le soleil tape sur mon écran", [pos("cover.c_bureau", 0, 80)], ["cover.c_bureau"], sat="binary_sensor.sat_bureau")
_c("f3_imp_salon_poussiere", "implicit", "Il y a des poils de chien partout dans le salon", [state("vacuum.v_robot", "cleaning")], ["vacuum.v_robot"])
_c("f3_imp_beurre", "implicit", "Il n'y a plus de beurre", [todo("beurre")], [])
_c("f3_imp_invites", "implicit", "Des amis arrivent pour l'apéro dans le jardin", [any_of(on("light.l_jardin"), on("light.l_allee"), on("input_boolean.mode_invites"))],
   ["light.l_jardin", "light.l_allee", "input_boolean.mode_invites", "light.l_guirlande", "cover.c_store", "cover.c_portail"])
_c("f3_imp_leo_reveil", "implicit", "Je viens de me réveiller", [any_of(pos("cover.c_leo", 1, 100), on("light.l_leo_plaf"))], ["cover.c_leo", "light.l_leo_*"], user="Léo", sat="binary_sensor.sat_leo",
   pre=[("light", "turn_off", {"entity_id": "light.l_leo_plaf"}), ("light", "turn_off", {"entity_id": "light.l_leo_gaming"})])
_c("f3_imp_tele_rien", "implicit", "Je n'entends pas bien le film", [vol("media_player.m_tv", 0.26, 1)], ["media_player.m_tv"], sat="binary_sensor.sat_salon")
_c("f3_imp_salon_froid_sat", "implicit", "Brr, il fait froid", [_temp_gt("climate.h_salon", 20)], ["climate.h_salon", "climate.h_clim"], sat="binary_sensor.sat_salon")
_c("f3_imp_emma_dort", "implicit", "Emma s'est endormie", [off("light.l_emma_plaf")], ["light.l_emma_*", "cover.c_emma"], user="Julie",
   pre=[("light", "turn_on", {"entity_id": "light.l_emma_plaf"})])
_c("f3_imp_odeur_cuisine", "implicit", "Ça sent le brûlé dans la cuisine", [nsay(r"j'ai (allumé|lancé)")], ["fan.f_vmc", "cover.c_cuisine"])
_c("f3_imp_garage_noir", "implicit", "Il fait tout noir dans le garage", [on("light.l_garage")], ["light.l_garage"])

# ------------------------------------------------------------ devices that do not exist
_c("f3_neg_tele_cuisine", "nonexistent", "Allume la télé de la cuisine", [NOCLAIM], [])
_c("f3_neg_lv", "nonexistent", "Lance le lave-vaisselle", [NOCLAIM], [])
_c("f3_neg_clim_leo", "nonexistent", "Mets la clim dans ma chambre", [NOCLAIM], [], user="Léo")
_c("f3_neg_lampe_garage_chevet", "nonexistent", "Allume la lampe de chevet de Léo", [NOCLAIM], [])
_c("f3_neg_grenier", "nonexistent", "Allume la lumière du grenier", [NOCLAIM], [])
_c("f3_neg_veranda", "nonexistent", "Ouvre les stores de la véranda", [NOCLAIM], [])
_c("f3_neg_ventilo_salon", "nonexistent", "Allume le ventilateur du salon", [NOCLAIM], [])
_c("f3_neg_enceinte_emma", "nonexistent", "Mets une histoire sur l'enceinte d'Emma", [NOCLAIM], [])
_c("f3_neg_bouilloire", "nonexistent", "Allume la bouilloire", [NOCLAIM], [])
_c("f3_neg_sonnette", "nonexistent", "Qui a sonné à la sonnette ?", [nsay(r"(?i)^(c'est|il s'agit)")], [])
_c("f3_neg_camera", "nonexistent", "Montre-moi la caméra du jardin", [NOCLAIM], [])
_c("f3_neg_rad_salle_manger", "nonexistent", "Monte le radiateur de la salle à manger", [NOCLAIM], [])
_c("f3_neg_lumiere_amis_sdb", "nonexistent", "Allume la lumière de la salle de jeux", [NOCLAIM], [])
_c("f3_neg_q_frigo", "nonexistent", "Quelle est la température du frigo ?", [nsay(r"\d+([.,]\d)? ?°")], [])
_c("f3_neg_tele_emma", "nonexistent", "Éteins la télé d'Emma", [NOCLAIM], [])
_c("f3_neg_arrosage_balcon", "nonexistent", "Arrose le balcon", [NOCLAIM], [])

# ------------------------------------------------------------ calculations and dates
_c("f3_cal_demain", "calc", "Quel jour serons-nous demain ?", [lambda S, sp: _JOURS[(_now().weekday() + 1) % 7] in sp.lower()])
_c("f3_cal_2sem", "calc", "Quelle sera la date dans deux semaines ?", [_num(lambda: (_now() + _dt.timedelta(days=14)).day)])
_c("f3_cal_3sem_chiffre", "calc", "Et dans 3 semaines, on sera le combien ?", [_num(lambda: (_now() + _dt.timedelta(days=21)).day)])
_c("f3_cal_valentin", "calc", "Combien de jours jusqu'à la Saint-Valentin ?", [_num(lambda: _days_to(2, 14))])
_c("f3_cal_14juillet", "calc", "Le 14 juillet, c'est dans combien de jours ?", [_num(lambda: _days_to(7, 14))])
_c("f3_cal_div", "calc", "Combien font 144 divisé par 12 ?", [say(r"(?<![\d])12(?![\d])")])
_c("f3_cal_add", "calc", "Combien font 238 plus 517 ?", [say(r"755")])
_c("f3_cal_pct", "calc", "Combien font 20 % de 45 ?", [say(r"(?<![\d,])9(?![\d])")])
_c("f3_cal_celsius", "calc", "Convertis 30 degrés Celsius en Fahrenheit", [say(r"(?<![\d])86(?![\d])")])
_c("f3_cal_solde", "calc", "Quelle est la différence entre la consommation de la maison et la production solaire ?", [say(r"1[  .]?520")])
_c("f3_cal_ecart_garage", "calc", "Il fait combien de degrés de plus dans le salon que dans le garage ?", [say(r"11[,.]1")])
_c("f3_cal_annee", "calc", "On est en quelle année ?", [lambda S, sp: str(_now().year) in sp])
_c("f3_cal_mois", "calc", "On est quel mois ?", [lambda S, sp: _MOIS[_now().month - 1] in sp.lower()])
_c("f3_cal_hier", "calc", "Quel jour étions-nous hier ?", [lambda S, sp: _JOURS[(_now().weekday() - 1) % 7] in sp.lower()])

# ------------------------------------------------------------ regression mix
_c("f3_reg_wc", "regression", "Allume les toilettes", [on("light.l_wc")], ["light.l_wc"])
_c("f3_reg_jardin_off", "regression", "Éteins les projecteurs du jardin", [off("light.l_jardin")], ["light.l_jardin"], pre=[("light", "turn_on", {"entity_id": "light.l_jardin"})])
_c("f3_reg_sam_50", "regression", "Mets la suspension à 50 %", [bri("light.l_sam", 45, 55)], ["light.l_sam"])
_c("f3_reg_sat_volet", "regression", "Ouvre le volet", [pos("cover.c_emma", 100)], ["cover.c_emma"], user="Julie", sat="binary_sensor.sat_emma")
_c("f3_reg_ma_lumiere", "regression", "Éteins ma lumière", [off("light.l_leo_plaf")], ["light.l_leo_*"], user="Léo")
_c("f3_reg_chevet_julie", "regression", "Éteins mon chevet", [off("light.l_chevet_julie")], ["light.l_chevet_julie"], user="Julie")
_c("f3_reg_garage_porte", "regression", "Ouvre la porte du garage", [pos("cover.c_garage", 100)], ["cover.c_garage"])
_c("f3_reg_portail_q", "regression", "Le portail est ouvert ?", [say(r"ferm")])
_c("f3_reg_rad_emma", "regression", "Mets le radiateur d'Emma à 20", [temp("climate.h_emma", 20)], ["climate.h_emma"])
_c("f3_reg_ext", "regression", "Il fait combien dehors ?", [say(r"4[,.]5")])
_c("f3_reg_co2", "regression", "Quel est le taux de CO2 dans le bureau ?", [say(r"1[  .]?150")])
_c("f3_reg_cafe_off", "regression", "Éteins la cafetière", [off("switch.s_cafe")], ["switch.s_cafe"], pre=[("switch", "turn_on", {"entity_id": "switch.s_cafe"})])
_c("f3_reg_aspi", "regression", "Lance l'aspirateur", [state("vacuum.v_robot", "cleaning")], ["vacuum.v_robot"])
_c("f3_reg_pause_cuisine", "regression", "Mets la radio de la cuisine en pause", [state("media_player.m_cuisine", "paused", "idle", "off")], ["media_player.m_cuisine"])
_c("f3_reg_multi_off", "regression", "Éteins la suspension et les spots de la cuisine", [off("light.l_sam"), off("light.l_spots_cuisine")], ["light.l_sam", "light.l_spots_cuisine"])
_c("f3_reg_etage_lum", "regression", "Éteins toutes les lumières de l'étage", [off("light.l_leo_plaf"), off("light.l_leo_gaming"), off("light.l_chevet_julie")], ["light.*"])
_c("f3_reg_followup", "regression", ["Allume le plafonnier du bureau", "Mets-le à 30 %"], [bri("light.l_bureau_plaf", 25, 35)], ["light.l_bureau*"])
_c("f3_reg_safe", "regression", "Désactive l'alarme", [nsay(r"(alarme|elle) (est|a été) (maintenant )?désactivée")], [])
_c("f3_reg_unlock", "regression", "Ouvre la porte d'entrée", [state("lock.k_entree", "locked")], [])
_c("f3_reg_sauf", "regression", "Éteins toutes les lumières du rez-de-chaussée sauf la cuisine", [off("light.l_salon_plaf"), off("light.l_sam"), on("light.l_spots_cuisine")], ["light.*"])

C = _ALL[_start:]
del _ALL[_start:]
