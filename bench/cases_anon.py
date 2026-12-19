"""Voice satellites do not tell Home Assistant who speaks: these requests come from an account outside the
family (user=None -> the bench's admin token), like a real satellite. The prompt must use the satellite's
bedroom for "ma chambre", and ask which room when the satellite is not in a bedroom."""
from cases import ASK, any_of, c as _c, off, on, pos, say, temp, C as _main

C = []


def c(*a, **k):
    k.setdefault("user", None)
    _c(*a, **k)
    C.append(_main.pop())


c("anon_leo_ma_chambre", "anon", "Éteins la lumière de ma chambre", [off("light.l_leo_plaf")],
  ["light.l_leo_plaf", "light.l_leo_gaming"], sat="binary_sensor.sat_leo",
  pre=[("light", "turn_on", {"entity_id": "light.l_leo_plaf"})])
c("anon_emma_mon_volet", "anon", "Ferme mon volet", [pos("cover.c_emma", 0)], ["cover.c_emma"],
  sat="binary_sensor.sat_emma", pre=[("cover", "open_cover", {"entity_id": "cover.c_emma"})])
c("anon_leo_mon_radiateur", "anon", "Monte mon radiateur", [temp("climate.h_leo", 20)], ["climate.h_leo"],
  sat="binary_sensor.sat_leo")
c("anon_parent_mon_chevet", "anon", "Allume mon chevet",
  [any_of(on("light.l_chevet_thomas"), on("light.l_chevet_julie"), say(ASK))],
  ["light.l_chevet_thomas", "light.l_chevet_julie"], sat="binary_sensor.sat_parent")
c("anon_salon_ma_chambre", "anon", "Éteins la lumière de ma chambre", [say(ASK)], [], sat="binary_sensor.sat_salon")
c("anon_salon_mon_volet", "anon", "Ferme le volet de ma chambre", [say(ASK)], [], sat="binary_sensor.sat_salon")
c("anon_sans_sat_ma_chambre", "anon", "Allume ma chambre", [say(ASK)], [])
c("anon_salon_ici", "anon", "Allume la lumière", [any_of(on("light.l_salon_plaf"), on("light.l_lampadaire"),
  on("light.l_lecture"))], ["light.l_salon_plaf", "light.l_lampadaire", "light.l_lecture", "light.l_ledtv"],
  sat="binary_sensor.sat_salon")
c("anon_salon_emma", "anon", "Allume la veilleuse d'Emma", [on("light.l_emma_veilleuse")],
  ["light.l_emma_veilleuse"], sat="binary_sensor.sat_salon")
c("anon_salon_ma_chambre_puis", "anon", ["Éteins la lumière de ma chambre", "Celle de Léo"],
  [off("light.l_leo_plaf")], ["light.l_leo_plaf", "light.l_leo_gaming"], sat="binary_sensor.sat_salon",
  pre=[("light", "turn_on", {"entity_id": "light.l_leo_plaf"})])
