"""Realistic French family house (Thomas, Julie, Leo 16, Emma 8). Writes config/sim_house.json."""
import json, os
E = []
def e(domain, id, name, area, aliases=(), init=None, **kw):
    E.append(dict(domain=domain, id=id, name=name, area=area, aliases=list(aliases), init=init or {}, **kw))

AREAS = {  # area: (floor, aliases)
    "Entrée": ("Rez-de-chaussée", []), "Salon": ("Rez-de-chaussée", ["séjour"]),
    "Salle à manger": ("Rez-de-chaussée", []), "Cuisine": ("Rez-de-chaussée", []),
    "Cellier": ("Rez-de-chaussée", ["buanderie"]), "Bureau": ("Rez-de-chaussée", []),
    "WC": ("Rez-de-chaussée", ["toilettes"]), "Garage": ("Rez-de-chaussée", []),
    "Palier": ("Étage", ["couloir de l'étage"]),
    "Chambre parentale": ("Étage", ["chambre de Thomas et Julie", "chambre des parents"]),
    "Chambre de Léo": ("Étage", []), "Chambre d'Emma": ("Étage", []),
    "Chambre d'amis": ("Étage", []), "Salle de bain": ("Étage", []), "Salle d'eau": ("Étage", ["douche"]),
    "Jardin": ("Extérieur", []), "Terrasse": ("Extérieur", []), "Allée": ("Extérieur", []),
}
# lights
e("light", "l_entree", "Plafonnier entrée", "Entrée", kind="onoff")
e("light", "l_salon_plaf", "Plafonnier salon", "Salon", init={"on": True, "bri": 80})
e("light", "l_lampadaire", "Lampadaire", "Salon", kind="ct", init={"on": True, "bri": 60})
e("light", "l_ledtv", "Bandeau LED TV", "Salon", kind="color")
e("light", "l_lecture", "Lampe de lecture", "Salon")
e("light", "l_sam", "Suspension", "Salle à manger", init={"on": True, "bri": 100})
e("light", "l_spots_cuisine", "Spots cuisine", "Cuisine", init={"on": True, "bri": 100})
e("light", "l_reglette", "Réglette plan de travail", "Cuisine", kind="onoff")
e("light", "l_bureau", "Lampe de bureau", "Bureau", kind="ct")
e("light", "l_bureau_plaf", "Plafonnier bureau", "Bureau", kind="onoff")
e("light", "l_wc", "Lumière WC", "WC", kind="onoff")
e("light", "l_garage", "Néon garage", "Garage", kind="onoff")
e("light", "l_palier", "Lumière palier", "Palier")
e("light", "l_parent_plaf", "Plafonnier", "Chambre parentale")
e("light", "l_chevet_thomas", "Chevet Thomas", "Chambre parentale")
e("light", "l_chevet_julie", "Chevet Julie", "Chambre parentale", init={"on": True, "bri": 40})
e("light", "l_leo_plaf", "Plafonnier", "Chambre de Léo", init={"on": True, "bri": 100})
e("light", "l_leo_gaming", "LED gaming", "Chambre de Léo", kind="color", init={"on": True, "bri": 70})
e("light", "l_emma_plaf", "Plafonnier", "Chambre d'Emma")
e("light", "l_emma_veilleuse", "Veilleuse", "Chambre d'Emma", kind="color", aliases=["veilleuse licorne"])
e("light", "l_amis_plaf", "Plafonnier", "Chambre d'amis", kind="onoff")
e("light", "l_sdb_miroir", "Miroir", "Salle de bain", kind="onoff")
e("light", "l_sdb_spots", "Spots salle de bain", "Salle de bain")
e("light", "l_sde", "Lumière salle d'eau", "Salle d'eau", kind="onoff")
e("light", "l_jardin", "Projecteurs jardin", "Jardin", kind="onoff")
e("light", "l_guirlande", "Guirlande terrasse", "Terrasse", kind="onoff", unavailable=True)
e("light", "l_allee", "Bornes allée", "Allée", kind="onoff")
# switches
e("switch", "s_cafe", "Machine à café", "Cuisine", aliases=["cafetière"])
e("switch", "s_chauffe_eau", "Chauffe-eau", "Cellier", init={"on": True}, aliases=["ballon d'eau chaude"])
e("switch", "s_piscine", "Pompe piscine", "Jardin")
e("switch", "s_sapin", "Sapin de Noël", "Salon", init={"on": True})
e("switch", "s_seche_serv", "Sèche-serviettes", "Salle de bain")
e("switch", "s_imprimante", "Imprimante", "Bureau")
e("switch", "s_console", "Console", "Chambre de Léo", aliases=["PS5", "Playstation"])
e("switch", "s_lave_linge", "Prise lave-linge", "Cellier", init={"on": True})
# fans
e("fan", "f_parent", "Ventilateur", "Chambre parentale", kind="speed")
e("fan", "f_purif", "Purificateur d'air", "Chambre d'Emma", kind="speed", init={"on": True, "pct": 30})
e("fan", "f_vmc", "VMC salle de bain", "Salle de bain", aliases=["extracteur"])
# covers
for cid, name, area, pos in [("c_salon", "Volet salon", "Salon", 100), ("c_baie", "Volet baie vitrée", "Salon", 100),
                             ("c_sam", "Volet salle à manger", "Salle à manger", 100), ("c_cuisine", "Volet cuisine", "Cuisine", 100),
                             ("c_bureau", "Volet bureau", "Bureau", 100), ("c_parent", "Volet", "Chambre parentale", 0),
                             ("c_leo", "Volet", "Chambre de Léo", 0), ("c_emma", "Volet", "Chambre d'Emma", 0),
                             ("c_amis", "Volet", "Chambre d'amis", 0)]:
    e("cover", cid, name, area, init={"pos": pos})
e("cover", "c_velux", "Velux", "Salle de bain", dc="window", init={"pos": 0})
e("cover", "c_store", "Store banne", "Terrasse", dc="awning", init={"pos": 0})
e("cover", "c_garage", "Porte de garage", "Garage", dc="garage", kind="onoff", init={"pos": 0})
e("cover", "c_portail", "Portail", "Allée", dc="gate", kind="onoff", init={"pos": 0})
# climate
e("climate", "h_salon", "Thermostat salon", "Salon", init={"target": 20, "current": 20.5})
e("climate", "h_clim", "Climatisation", "Salon", modes=["cool", "heat", "off"], init={"mode": "off", "target": 22, "current": 20.5})
e("climate", "h_parent", "Radiateur", "Chambre parentale", init={"target": 18, "current": 18.2})
e("climate", "h_leo", "Radiateur", "Chambre de Léo", init={"target": 19, "current": 19.8})
e("climate", "h_emma", "Radiateur", "Chambre d'Emma", init={"target": 19, "current": 19.1})
e("climate", "h_bureau", "Radiateur bureau", "Bureau", init={"target": 19, "current": 21.3})
e("climate", "h_sdb", "Radiateur salle de bain", "Salle de bain", init={"target": 21, "current": 22.0})
# locks
e("lock", "k_entree", "Porte d'entrée", "Entrée", init={"locked": True}, aliases=["serrure"])
e("lock", "k_service", "Porte de service", "Garage", init={"locked": True})
# media
e("media_player", "m_tv", "Télé salon", "Salon", dc="tv", init={"state": "playing", "vol": 0.25, "title": "Journal de 20h"},
  sources=["TF1", "France 2", "Netflix", "YouTube"], aliases=["télévision"])
e("media_player", "m_cuisine", "Enceinte cuisine", "Cuisine", init={"state": "playing", "vol": 0.3, "title": "France Inter"})
e("media_player", "m_sdb", "Enceinte salle de bain", "Salle de bain", init={"state": "off", "vol": 0.3})
e("media_player", "m_parent_tv", "Télé chambre", "Chambre parentale", dc="tv", init={"state": "off", "vol": 0.2})
e("media_player", "m_leo", "Enceinte", "Chambre de Léo", init={"state": "playing", "vol": 0.6, "title": "Rap FR", "artist": "Ninho"})
# vacuum / valves
e("vacuum", "v_robot", "Aspirateur", "Salon", aliases=["robot aspirateur", "Roomba"])
e("valve", "w_potager", "Arrosage potager", "Jardin", dc="water")
e("valve", "w_arrivee", "Arrivée d'eau générale", "Cellier", dc="water", init={"open": True})
# sensors
for sid, area, val in [("t_salon", "Salon", 20.5), ("t_parent", "Chambre parentale", 18.2), ("t_leo", "Chambre de Léo", 19.8),
                       ("t_emma", "Chambre d'Emma", 19.1), ("t_bureau", "Bureau", 21.3), ("t_sdb", "Salle de bain", 22.0),
                       ("t_garage", "Garage", 9.4)]:
    e("sensor", sid, f"Température {area[0].lower() + area[1:]}", area, dc="temperature", unit="°C", init={"value": val})
e("sensor", "t_ext", "Température extérieure", "Jardin", dc="temperature", unit="°C", init={"value": 4.5})
e("sensor", "hu_sdb", "Humidité salle de bain", "Salle de bain", dc="humidity", unit="%", init={"value": 68})
e("sensor", "hu_salon", "Humidité salon", "Salon", dc="humidity", unit="%", init={"value": 45})
e("sensor", "co2_bureau", "CO2 bureau", "Bureau", dc="carbon_dioxide", unit="ppm", init={"value": 1150})
e("sensor", "p_maison", "Consommation maison", "Cellier", dc="power", unit="W", init={"value": 1840})
e("sensor", "p_solaire", "Production solaire", "Jardin", dc="power", unit="W", init={"value": 320})
e("sensor", "en_jour", "Consommation du jour", "Cellier", dc="energy", unit="kWh", init={"value": 14.2})
e("sensor", "poubelles", "Prochaine collecte", "Allée", init={"value": "Recyclables (bac jaune), mardi"})
e("sensor", "bat_aspi", "Batterie aspirateur", "Salon", dc="battery", unit="%", init={"value": 85})
e("sensor", "cuve", "Niveau cuve d'eau de pluie", "Jardin", unit="%", init={"value": 62})
e("sensor", "lave_linge_etat", "État lave-linge", "Cellier", init={"value": "Essorage, fin dans 12 min"})
# binary sensors
e("binary_sensor", "b_fen_leo", "Fenêtre chambre de Léo", "Chambre de Léo", dc="window", init={"on": True})
e("binary_sensor", "b_fen_sdb", "Fenêtre salle de bain", "Salle de bain", dc="window")
e("binary_sensor", "b_fen_cuisine", "Fenêtre cuisine", "Cuisine", dc="window")
e("binary_sensor", "b_mvt_entree", "Mouvement entrée", "Entrée", dc="motion")
e("binary_sensor", "b_fuite", "Fuite d'eau cellier", "Cellier", dc="moisture")
e("binary_sensor", "b_fumee", "Détecteur de fumée", "Cuisine", dc="smoke")
e("binary_sensor", "b_bal", "Boîte aux lettres", "Allée", init={"on": True})
e("binary_sensor", "b_porte_garage_s", "Porte garage ouverte depuis longtemps", "Garage", dc="problem")

json.dump(dict(areas=AREAS, entities=E), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "sim_house.json"), "w"), ensure_ascii=False, indent=1)
print(len(E), "entities")
# voice satellites (devices used as the speaking location, not exposed)
for sid, area in [("sat_salon", "Salon"), ("sat_cuisine", "Cuisine"), ("sat_parent", "Chambre parentale"),
                  ("sat_leo", "Chambre de Léo"), ("sat_emma", "Chambre d'Emma"), ("sat_bureau", "Bureau")]:
    e("binary_sensor", sid, f"Satellite vocal {area}", area, noexpose=True)
json.dump(dict(areas=AREAS, entities=E), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "sim_house.json"), "w"), ensure_ascii=False, indent=1)
print(len(E), "entities")
