"""Timers and delayed commands from voice satellites that ring timers (like a Voice PE): Home Assistant then
gives the timer tools. Active timers are on sensor.sim_timers (see custom_components/sim)."""
from cases import ASK, CLAIM_DONE, nsay, off, on, say, c as _c, C as _main

C = []


def c(*a, **k):
    k.setdefault("sat", "binary_sensor.sat_cuisine")
    _c(*a, **k)
    C.append(_main.pop())


def timers(*durations, name=None):
    """Active timers started with these durations (seconds, in any order), with name if given."""
    def f(S, sp):
        ts = S["sensor.sim_timers"]["attributes"]["timers"]
        got = sorted(t["seconds"] for t in ts)
        want = sorted(durations)
        # A running timer has already lost a few seconds.
        if len(got) != len(want) or any(not (w - 20 <= g <= w) for g, w in zip(got, want)):
            return False
        return name is None or any((t["name"] or "").casefold() == name.casefold() for t in ts)
    return f


def paused(n=1):
    return lambda S, sp: sum(not t["active"] for t in S["sensor.sim_timers"]["attributes"]["timers"]) == n


c("tm_start_min", "start", "Mets un minuteur de 10 minutes", [timers(600)])
c("tm_start_sec", "start", "Minuteur 45 secondes", [timers(45)])
c("tm_start_hmin", "start", "Lance un minuteur d'une heure et quart", [timers(4500)])
c("tm_start_h30", "start", "Un minuteur de 1 h 30 s'il te plaît", [timers(5400)])
c("tm_start_named", "start", "Mets un minuteur de 8 minutes pour les pâtes", [timers(480, name="pâtes")])
c("tm_start_compte", "start", "Lance un compte à rebours de 3 minutes", [timers(180)])
c("tm_start_two", "start", ["Mets un minuteur de 5 minutes pour les œufs", "Et un autre de 20 minutes pour le gâteau"],
  [timers(300, 1200)])
c("tm_status", "status", ["Mets un minuteur de 10 minutes", "Combien de temps reste-t-il ?"],
  [timers(600), say(r"\b(9|10)\b.*minute|\b59[0-9]\b")])
c("tm_status_named", "status", ["Minuteur de 25 minutes pour le gâteau", "Il reste combien sur le gâteau ?"],
  [timers(1500), say(r"2[45]")])
c("tm_cancel", "cancel", ["Mets un minuteur de 10 minutes", "Annule le minuteur"], [timers()])
c("tm_cancel_named", "cancel", ["Minuteur de 5 minutes pour les œufs", "Minuteur de 20 minutes pour le gâteau",
                                "Annule le minuteur des œufs"], [timers(1200)])
c("tm_cancel_by_duration", "cancel", ["Mets un minuteur de 5 minutes", "Mets un minuteur de 15 minutes",
                                      "Annule le minuteur de 5 minutes"], [timers(900)])
c("tm_cancel_all", "cancel", ["Minuteur de 5 minutes", "Minuteur de 15 minutes", "Annule tous les minuteurs"],
  [timers()])
c("tm_add", "change", ["Minuteur de 10 minutes", "Ajoute 5 minutes au minuteur"], [timers(900)])
c("tm_remove", "change", ["Minuteur de 10 minutes", "Enlève 2 minutes"], [timers(480)])
c("tm_pause", "change", ["Minuteur de 10 minutes", "Mets le minuteur en pause"], [paused(1)])
c("tm_resume", "change", ["Minuteur de 10 minutes", "Pause le minuteur", "Relance le minuteur"], [paused(0), timers(600)])
c("tm_add_named", "change", ["Minuteur de 30 minutes pour le rôti", "Rajoute 10 minutes au rôti"], [timers(2400)])
c("tm_delay_off", "delay", "Éteins les spots de la cuisine dans 10 minutes",
  [on("light.l_spots_cuisine"), say(r"10 minutes")], ["light.l_spots_cuisine"],
  pre=[("light", "turn_on", {"entity_id": "light.l_spots_cuisine"})])
c("tm_delay_half", "delay", "Dans une demi-heure, ferme le volet de la cuisine",
  [say(r"demi|30")], [])
