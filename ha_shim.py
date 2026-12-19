"""Small proxy between Home Assistant and llama-server that makes a small local
model reliable as Home Assistant's conversation agent.

What it does to each chat request (all on by default, see env):
1. Removes the "floor" and "device_class" arguments from the tool schemas. Small
   models fill them with guesses and Home Assistant then finds no device.
2. A block <contexte>...</contexte> in the system prompt (who speaks, from which
   room, current states) is moved into the last user message (CTX_PLACE=user)
   or to the end of the system prompt (CTX_PLACE=system). The long tools and
   system part then stays identical between requests: llama-server keeps a
   checkpoint at each user message and only processes the changing end. With a
   hybrid model (Qwen 3.5 / Bonsai) a change inside the system prompt would mean
   processing the whole 8k-token prompt again (about 5 s on an RTX 3060).
3. Tool calls the model wrote as text instead of a real call are recovered.
4. RETRY: the request is sent again with tool_choice "required" when the model
   claims an action without calling a tool ("Je ferme le store"), or answers a
   question about the house, the date or the weather without reading anything.
5. FIX_ARGS: "name" and "area" are matched against the device list that Home
   Assistant puts in the system prompt and replaced by one exact name and room
   (the model copies "Salon, séjour", partial names, typos, wrong domains). A
   floor or "maison" given as a room becomes one call per room. A request from a
   voice satellite with no room gets the satellite's room. Turning on or off an
   alarm, a sensor or a window sensor is refused instead of faking a success.
6. MAX_STEPS: after N rounds of tool calls for one request the model must answer.
7. CONFIRM_UNLOCK=1: unlocking a door is only sent to Home Assistant after the
   user said yes to a confirmation question, whatever the request looked like.
8. MISSING=1: a request about a device type or a room that the house does not
   have ("la télé de la cuisine", "le four", "la cave") is answered at once
   ("Il n'y a pas de télé dans la pièce Cuisine."), so the model cannot act on
   a neighbouring device instead.
9. SMART_THINK=1: reasoning is turned on only for calculations and date questions;
   CALC_FACTS=1 computes simple arithmetic, conversions and date offsets in
   Python and hands the exact results to the model (the prompt must contain the
   line "Nous sommes le <jour> <n> <mois> <année>, il est HH:MM").
   Guards: a script unrelated to the request, or a device outside the room the
   user named (or the satellite's room for a situation such as "je gèle"), is
   refused; the model then gets one more try with the reason. "sauf X" drops X.
   Climate and volume directions are corrected from the wording ("je gèle",
   "je n'entends pas"). A vacuum tool aimed at another device becomes TurnOn;
   room cleaning becomes a plain start (VACUUM_START=1). Tool arguments that are
   not valid JSON make the shim ask the model once more.
10. THINK=1 turns the model's reasoning on, THINK_BUDGET=N caps it at N tokens.

Upstream is called without streaming and the answer is replayed to Home
Assistant as a stream, so the corrections stay invisible to it.

usage: python ha_shim.py   (listens on :8081, forwards to :8080)
env:   UPSTREAM=http://127.0.0.1:8080  HOST=127.0.0.1  PORT=8081
       STRIP_PARAMS=floor,device_class  RETRY=1  FIX_ARGS=1  MAX_STEPS=3  CONFIRM_UNLOCK=1
       MISSING=1  SMART_THINK=1  SMART_BUDGET=1024  CALC_FACTS=1  VACUUM_START=1
       THINK=0  THINK_BUDGET=-1  CTX_PLACE=system  MAX_TOKENS=400
       LOG=/path/log.jsonl (optional)
needs: pip install aiohttp
"""
import copy
import datetime
import json
import os
import re
import time
import unicodedata
from difflib import SequenceMatcher

from aiohttp import ClientSession, ClientTimeout, web

UPSTREAM = os.environ.get("UPSTREAM", "http://127.0.0.1:8080")
STRIP = [p for p in os.environ.get("STRIP_PARAMS", "floor,device_class").split(",") if p]
RETRY = os.environ.get("RETRY", "1") == "1"
FIX_ARGS = os.environ.get("FIX_ARGS", "1") == "1"
MAX_STEPS = int(os.environ.get("MAX_STEPS", "3"))
THINK = os.environ.get("THINK", "0") == "1"
THINK_BUDGET = int(os.environ.get("THINK_BUDGET", "-1"))
CTX_PLACE = os.environ.get("CTX_PLACE", "system")
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", "400"))
CONFIRM_UNLOCK = os.environ.get("CONFIRM_UNLOCK", "1") == "1"
MISSING = os.environ.get("MISSING", "1") == "1"
SMART_THINK = os.environ.get("SMART_THINK", "1") == "1"
SMART_BUDGET = int(os.environ.get("SMART_BUDGET", "1024"))
CALC_FACTS = os.environ.get("CALC_FACTS", "1") == "1"
VACUUM_START = os.environ.get("VACUUM_START", "1") == "1"   # room cleaning needs per-vacuum setup in HA

# Device words -> (domain, word that must appear in the device name or None)
NOUNS = {
    "lumiere": ("light", None), "lumieres": ("light", None), "lampe": ("light", None), "lampes": ("light", None),
    "eclairage": ("light", None), "plafonnier": ("light", None), "lustre": ("light", None),
    "applique": ("light", None), "veilleuse": ("light", "veilleuse"), "chevet": ("light", "chevet"),
    "volet": ("cover", None), "volets": ("cover", None), "store": ("cover", "store"), "rideau": ("cover", "rideau"),
    "rideaux": ("cover", "rideau"), "velux": ("cover", "velux"),
    "radiateur": ("climate", None), "chauffage": ("climate", None), "thermostat": ("climate", None),
    "clim": ("climate", "clim"), "climatisation": ("climate", "clim"),
    "tele": ("media_player", "tele"), "television": ("media_player", "tele"), "tv": ("media_player", "tele"),
    "enceinte": ("media_player", None), "musique": ("media_player", None), "radio": ("media_player", None),
    "ventilateur": ("fan", None), "ventilo": ("fan", None), "purificateur": ("fan", "purificateur"),
}
APPLIANCES = ["lave vaisselle", "four", "frigo", "refrigerateur", "congelateur", "seche linge", "hotte", "micro ondes",
              "bouilloire", "grille pain", "tondeuse", "jacuzzi", "spa", "aquarium", "cheminee", "plaques", "induction",
              "lave linge", "robot cuiseur", "thermomix", "sonnette", "camera", "climatiseur", "deshumidificateur",
              "humidificateur", "ordinateur", "pc", "box", "imprimante", "portail", "piscine"]
PLACES = ["cave", "grenier", "sous sol", "veranda", "mezzanine", "jardin hiver", "dressing", "buanderie", "atelier",
          "cellier", "abri", "abri jardin", "chaufferie", "studio", "bureau", "garage", "terrasse", "balcon",
          "dependance", "chambre amis", "salle jeux", "salle sport", "cinema"]
GENERIC_AREA_WORDS = {"chambre", "salle", "pièce", "piece", "de", "d"}
CALC = re.compile(r"\b(fois|divis[ée]|multipli|plus|moins|pour ?cent|%|convert|racine|carr[ée]|combien de (jours|semaines|"
                  r"mois|heures|minutes)|dans \d+ (jours|semaines)|quel jour|quelle date|[ée]cart|diff[ée]rence|kilowatt|"
                  r"moyenne|total)\b|\d+ ?[-+*/x×] ?\d+", re.I)
QUESTION_ONLY = re.compile(r"\?|^\s*(combien|quel|quelle|quand|convertis|calcule)", re.I)
SITUATION = re.compile(r"\b(froid|chaud|chaleur|caille|gel|sombre|noir|nuit|clair|soleil|[ée]blou|bruit|fort|entends|"
                       r"humid|bu[ée]e|odeur|sent|lourd|[ée]touffe|dormir|dors|couche|r[ée]veil|pars|partons|"
                       r"rentr|film|lire|travaill|renvers|sale|miettes|poussi[èe]re|plus de|acheter|cauchemar|peur|"
                       r"courant d'air|bain|douche|invit|vois rien|voit rien|y vois|aveugl)", re.I)
YES = re.compile(r"^\W*(oui|ouais|yes|je confirme|confirme|vas-y|d'accord|ok|exact)\b", re.I)
POSSESSIVE = re.compile(r"\b(ma|mon|mes|notre|nos) (chambre|volets?|radiateur|chauffage|lampes?|lumi[èe]res?|t[ée]l[ée]|musique|"
                        r"enceinte|console|led|chevet|ventilateur|ventilo|veilleuse|clim|store|rideaux?|plafonnier|"
                        r"pi[èe]ce)\b|chez moi", re.I)
LOG = os.environ.get("LOG")

# Text that reports or announces an action on a device.
CLAIM = re.compile(
    r"\b(j'ai|je (vais|viens|lance|ferme|ouvre|allume|[ée]teins|mets|baisse|monte|r[èe]gle|d[ée]marre|coupe|"
    r"active|d[ée]sactive|verrouille|d[ée]verrouille|augmente|diminue|ajoute|remonte|descends|passe)|"
    r"j'(allume|ouvre|[ée]teins|active|augmente|arr[êe]te|ajoute|baisse|monte|lance|mets)|"
    r"c'est fait|voil[àa])\b|"
    r"\b(est|sont) (maintenant |d[ée]sormais |bien )?(allum|[ée]teint|ferm|ouvert|verrouill|d[ée]verrouill|r[ée]gl|"
    r"lanc|activ|d[ée]sactiv|baiss|mont|arr[êe]t|d[ée]marr|coup|ajout|mis)|"
    r"\b(activ|allum|[ée]teint|ferm|lanc|d[ée]marr|coup|baiss|mont|r[ée]gl)[ée]e?s?\s*[.!]?\s*$|"
    r"^\s*(allume|[ée]teins|ferme|ouvre|mets|baisse|monte|lance|coupe|d[ée]marre|allumer|[ée]teindre|fermer|"
    r"ouvrir|mettre|baisser|monter|lancer|couper|d[ée]marrer|activer)\b",
    re.I)
COMMAND = re.compile(
    r"^\W*(?:(?:euh|h[ée]|bon|alors|vas-y|stp|s'il te pla[iî]t|tu peux|peux-tu|pourrais-tu|bonjour)\W+)*"
    r"(allume|[ée]teins?|ferme|ouvre|mets|met|baisse|monte|lance|coupe|d[ée]marre|arr[êe]te|r[èe]gle|active|"
    r"d[ée]sactive|passe|remonte|descends|rentre|sors|verrouille|d[ée]verrouille|ajoute|rajoute|remets|relance|"
    r"augmente|diminue|joue)\b", re.I)
REFUSAL = re.compile(r"^\s*non\b|n'existe pas|pas d'appareil|aucun appareil|je ne (vois|trouve) pas|"
                     r"ne (peux|peut) pas|indisponible|impossible|n'est pas (disponible|connect)", re.I)
GENERIC = {"lumiere", "lumieres", "lampe", "lampes", "eclairage", "lumi"}
PCT = re.compile(r"(\d{1,3}) ?(%|pour ?cent)|[àa] moiti[ée]", re.I)
QUESTION = re.compile(
    r"\?|^\s*(quel|quelle|quels|quelles|combien|est-ce|qu'est|o[uù] |quand|comment|il fait|il y a|y a-t-il|"
    r"c'est quand|la .* est|le .* est)", re.I)
TIME_WORDS = {"heure", "jour", "date", "aujourd", "demain", "semaine", "mois", "noel", "meteo", "temps", "pleuv",
              "pluie", "neige", "dehors", "exterieur", "temperature", "chaud", "froid"}
AREA_TOOLS = ("HassTurnOn", "HassTurnOff", "HassLightSet", "HassSetVolume", "HassSetVolumeRelative",
              "HassMediaPlayerMute", "HassMediaPlayerUnmute", "HassMediaPause", "HassMediaUnpause", "HassMediaNext",
              "HassMediaPrevious", "HassClimateSetTemperature", "HassSetPosition", "HassFanSetSpeed")
READ_ONLY = {"alarm_control_panel", "binary_sensor", "sensor", "weather", "camera", "event"}
STOP = {"le", "la", "les", "l", "du", "de", "des", "d", "un", "une", "a", "au", "aux", "en", "et"}
CTX = re.compile(r"<contexte>(.*?)</contexte>\n?", re.S)


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    words = re.findall(r"[a-z0-9]+", text)
    return " ".join(w for w in words if w not in STOP)


def stems(text: str) -> set:
    return {w[:5] for w in norm(text).split() if len(w) >= 4}


class House:
    """What the system prompt says about the home: devices, floors, satellite room."""

    def __init__(self, system: str):
        self.devices = []
        cur = None
        start = system.find("Static Context")
        for line in system[start:].splitlines() if start >= 0 else []:
            m = re.match(r"^(- |  )(names|domain|areas): ?(.*)$", line)
            if not m:
                continue
            if m.group(1) == "- ":
                cur = {"names": [], "domain": "", "areas": []}
                self.devices.append(cur)
            if cur is None:
                continue
            val = m.group(3).strip().strip("'\"")
            if m.group(2) == "domain":
                cur["domain"] = val
            else:
                cur[m.group(2)] = [v.strip() for v in val.split(", ") if v.strip()]
        self.areas = {}
        for d in self.devices:
            for a in d["areas"]:
                self.areas.setdefault(norm(a), d["areas"][0])
        self.floors = {}
        m = re.search(r"[ÉE]tages ?:\n((?:- .+\n?)+)", system)
        for line in (m.group(1).splitlines() if m else []):
            fm = re.match(r"- (.+?) : (.+)", line)
            if fm:
                self.floors[norm(fm.group(1))] = [a.strip() for a in fm.group(2).split(",")]
        self.unavailable = {norm(n) for n in re.findall(r"^\s*- (.+?) \(.+?\) : indisponible", system, re.M)}
        m = re.search(r"Sa chambre est la pi[èe]ce « ([^»]+) »", system)
        self.own_room = m.group(1).strip() if m else None
        m = re.search(r"depuis la pi[èe]ce « ([^»]+) »", system)
        self.sat_area = m.group(1).strip() if m else None
        self.setpoints = {}
        for name, area, value in re.findall(r"^- (.+?) \((.+?)\) : [^\n]*?consigne ([0-9.,]+) ?°C", system, re.M):
            self.setpoints[(norm(name), norm(area))] = float(value.replace(",", "."))
        self.area_keys = []
        for d in self.devices:
            for a in d["areas"]:
                full = norm(a.replace("'", " ").replace("-", " ")).split()
                self.area_keys.append((full, d["areas"][0]))
                m = re.match(r"Chambre (?:de |d')([A-ZÉÈ]\w+)$", a)
                if m:
                    self.area_keys.append((norm(m.group(1)).split(), d["areas"][0]))
        self.vocab = set()
        for d in self.devices:
            for n in d["names"] + d["areas"]:
                self.vocab |= stems(n)

    def area(self, value: str):
        for part in [value] + value.split(","):
            if norm(part) in self.areas:
                return self.areas[norm(part)]
        best = max(self.areas, key=lambda a: SequenceMatcher(None, norm(value), a).ratio(), default=None)
        if best and SequenceMatcher(None, norm(value), best).ratio() >= 0.8:
            return self.areas[best]
        return value

    def floor_areas(self, value: str, domains):
        key = norm(value)
        if key in ("maison", "toute maison", "partout", "tout"):
            areas = sorted({d["areas"][0] for d in self.devices if d["areas"]})
        elif key in self.floors:
            areas = self.floors[key]
        else:
            return None
        if domains:
            areas = [a for a in areas if any(d["domain"] in domains and d["areas"] and d["areas"][0] == a
                                             for d in self.devices)]
        return areas

    def name(self, value: str, area, domains):
        """Return (exact name, device or None if not unique)."""
        pool = [d for d in self.devices if not domains or d["domain"] in domains] or self.devices
        local = [d for d in pool if d["areas"] and d["areas"][0] == area] if area else []
        parts = [value] + [p for p in value.split(",") if p.strip() and p != value]

        def exact(group):
            return [(n, d) for d in group for n in d["names"] for p in parts if norm(n) == norm(p)]

        def fuzzy(group):
            ranked = sorted(((max(score(p, n) for p in parts), n, d) for d in group for n in d["names"]),
                            key=lambda x: -x[0])
            if ranked and ranked[0][0] >= 0.75 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= 0.05
                                                     or ranked[1][2] is ranked[0][2]):
                return ranked[0][1], ranked[0][2]
            return None

        if local:
            hits = exact(local)
            if hits:
                return hits[0]
            hit = fuzzy(local)
            if hit:
                return hit
        for group in (pool, self.devices):
            hits = exact(group)
            if hits:
                return hits[0][0], (hits[0][1] if len({id(d) for _, d in hits}) == 1 else None)
        return fuzzy(pool) or (value, None)


def mentioned_areas(text: str, house: House) -> list:
    words = norm(text.replace("-", " ").replace("'", " ")).split()
    found = []
    for key, area in house.area_keys:
        n = len(key)
        if any(words[i:i + n] == key for i in range(len(words) - n + 1)) and area not in found:
            found.append(area)
    if house.own_room and POSSESSIVE.search(text) and house.own_room not in found:
        found.append(house.own_room)
    return found


def missing(text: str, house: House):
    """Sentence telling that the requested device or room does not exist, or None."""
    if not house.devices:
        return None
    t = " " + norm(text.replace("-", " ").replace("'", " ")) + " "
    names = " | ".join(norm(n.replace("-", " ")) for d in house.devices for n in d["names"] + d["areas"])
    for word in APPLIANCES:
        if f" {word} " in t and word not in names:
            return f"Il n'y a pas de {word.replace(' ', '-') if ' ' in word else word} connecté dans la maison."
    area_words = {w for a in house.areas for w in a.split()}
    for place in PLACES:
        if f" {place} " in t and not all(w in area_words for w in place.split()):
            return f"Il n'y a pas de pièce « {place} » dans la maison."
    areas = mentioned_areas(text, house)
    if not areas:
        return None
    for word in norm(text.replace("-", " ").replace("'", " ")).split():
        if word not in NOUNS:
            continue
        domain, needed = NOUNS[word]
        ok = any(d["domain"] == domain and d["areas"] and d["areas"][0] in areas
                 and (needed is None or any(needed in norm(n) for n in d["names"])) for d in house.devices)
        if not ok:
            where = " ni ".join(f"« {a} »" for a in areas)
            label = {"light": "lumière", "cover": "volet", "climate": "chauffage", "fan": "ventilateur",
                     "media_player": "enceinte ni de télé"}[domain] if needed is None else {
                "tele": "télé", "television": "télévision", "tv": "télé"}.get(word, word)
            return f"Il n'y a pas de {label} dans la pièce {where}."
    return None


def score(query: str, name: str) -> float:
    q, n = norm(query), norm(name)
    if not q or not n:
        return 0.0
    if q == n:
        return 1.0
    qs, ns = set(q.split()), set(n.split())
    if qs <= ns:
        return 0.9 - 0.02 * len(ns - qs)
    return SequenceMatcher(None, q, n).ratio()


LOWER = re.compile(r"baiss|diminu|moins|descend|r[ée]duis|trop chaud|chaleur|[ée]touff|cr[èe]ve de chaud|canicule", re.I)
RAISE = re.compile(r"mont|augment|plus chaud|froid|rel[èe]ve|g[èe]le|gel[ée]|caille|frais|glac|brr|frigorifi|grelott", re.I)
VOL_DOWN = re.compile(r"trop fort|moins fort|baiss|diminu|plus bas|moins de bruit|assourdi|casse les oreilles", re.I)
VOL_UP = re.compile(r"n'entends|entend pas|entends pas|entends rien|pas assez fort|plus fort|mont|augment|on n'entend", re.I)


def fix_call(call: dict, house: House, said: str = "") -> tuple:
    """Correct one tool call. Returns (calls to keep, refused device name or None)."""
    fn = call.get("function", {})
    tool = fn.get("name", "")
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except ValueError:
        return [call], None
    if not isinstance(args, dict):
        return [call], None
    for k, v in list(args.items()):
        if isinstance(v, str) and v.lower() in ("true", "false"):
            args[k] = v.lower() == "true"
    domains = args.get("domain")
    domains = [domains] if isinstance(domains, str) else (domains or [])
    area = args.get("area")
    if isinstance(area, str) and area and not args.get("name") and norm(house.area(area)) not in house.areas:
        new, dev = house.name(area, None, domains)
        if dev:
            args["name"] = new
            del args["area"]
    for name_key, area_key in (("name", "area"), ("player_name", "player_area")):
        area = args.get(area_key)
        if isinstance(area, str) and area:
            area = house.area(area)
            args[area_key] = area
        name = args.get(name_key)
        if isinstance(name, str) and name.strip("' "):
            new, dev = house.name(name, area, domains)
            args[name_key] = new
            if dev:
                if domains and dev["domain"] not in domains:
                    args["domain"] = [dev["domain"]]
                    domains = [dev["domain"]]
                if not dev["areas"]:
                    args.pop(area_key, None)
                elif area and dev["areas"][0] != area:
                    args[area_key] = dev["areas"][0]
                if tool.endswith(("HassTurnOn", "HassTurnOff")) and dev["domain"] in READ_ONLY:
                    return [], new
            elif house.sat_area and not area and tool.endswith(AREA_TOOLS):
                same = [d for d in house.devices if new in d["names"] and d["areas"]]
                if any(d["areas"][0] == house.sat_area for d in same):
                    args[area_key] = house.sat_area
        elif name_key in args:
            del args[name_key]
    room = house.own_room
    other_named = any(norm(a).split()[-1] in norm(said).split() for a in house.areas.values()
                      if norm(a) and norm(a) != norm(room or ""))
    if room and POSSESSIVE.search(said) and not other_named:
        cur_area = args.get("area")
        name = args.get("name") if isinstance(args.get("name"), str) else ""
        dev_areas = [d["areas"][0] for d in house.devices if name and name in d["names"] and d["areas"]]
        if (cur_area and cur_area != room) or (dev_areas and room not in dev_areas):
            old_area = cur_area or dev_areas[0]
            core = set(norm(name).split()) - set(norm(old_area).split())
            best, best_s = None, 0.0
            for d in house.devices:
                if d["areas"] and d["areas"][0] == room and (not domains or d["domain"] in domains):
                    for n in d["names"]:
                        sc = score(" ".join(core), " ".join(set(norm(n).split()) - set(norm(room).split()))) if core else 0
                        if sc > best_s:
                            best, best_s = n, sc
            if name and best and best_s >= 0.6:
                args["name"] = best
            elif name:
                args.pop("name", None)
            if "area" in args or not name or not best:
                args["area"] = room
    if isinstance(args.get("name"), str) and isinstance(args.get("area"), str):
        words = set(norm(args["name"]).split()) - set(norm(args["area"]).split())
        if words and words <= GENERIC and not any(args["name"] in d["names"] for d in house.devices):
            del args["name"]
    if tool.endswith(AREA_TOOLS) and isinstance(args.get("area"), str) and not args.get("name"):
        said_words = set(norm(said).split())
        cands = [n for d in house.devices if d["areas"] and d["areas"][0] == args["area"]
                 and (not domains or d["domain"] in domains) for n in d["names"]
                 if set(norm(n).split()) <= said_words and len(norm(n).split()) >= 2]
        if len(cands) == 1:
            args["name"] = cands[0]
    if tool.endswith("HassClimateSetTemperature") and isinstance(args.get("temperature"), (int, float)):
        t = args["temperature"]
        cur = house.setpoints.get((norm(args.get("name") or ""), norm(args.get("area") or "")))
        if cur is not None:
            down, up = bool(LOWER.search(said)), bool(RAISE.search(said)) and not LOWER.search(said)
            explicit = re.search(r"\d", said)
            if t < 0 or (t <= 3 and down):
                t = cur - abs(t)
            elif t <= 3:
                t = cur + t
            elif not explicit and down and t >= cur:
                t = cur - 1
            elif not explicit and up and (t <= cur or t - cur > 2):
                t = cur + 1
            args["temperature"] = t
    if tool.endswith("HassSetVolumeRelative") and args.get("volume_step") in ("up", "down"):
        if VOL_DOWN.search(said) and not VOL_UP.search(said):
            args["volume_step"] = "down"
        elif VOL_UP.search(said) and not VOL_DOWN.search(said):
            args["volume_step"] = "up"
    if tool.split("__")[-1].startswith("HassVacuum") and args.get("name"):
        dev = next((d for d in house.devices if args["name"] in d["names"]), None)
        if dev and dev["domain"] != "vacuum":
            fn["name"] = "intent__HassTurnOn" if "__" in tool else "HassTurnOn"
            tool = fn["name"]
            args = {k: v for k, v in args.items() if k in ("name", "area")}
            args["domain"] = [dev["domain"]]
    if tool.endswith("HassVacuumCleanArea") and VACUUM_START:
        fn["name"] = tool.replace("HassVacuumCleanArea", "HassVacuumStart")
        tool = fn["name"]
        args.pop("area", None) if args.get("name") else None
    target = args.get("name")
    if target and norm(target) in house.unavailable and tool.endswith(AREA_TOOLS):
        return [], target + " (indisponible)"
    is_cover = "cover" in domains or any(d["domain"] == "cover" and target in d["names"] for d in house.devices)
    m = PCT.search(said)
    if is_cover and m and tool.endswith(("HassTurnOn", "HassTurnOff")):
        fn["name"] = tool.rsplit("__", 1)[0] + "__HassSetPosition" if "__" in tool else "HassSetPosition"
        args["position"] = int(m.group(1)) if m.group(1) else 50
    is_lock = "lock" in domains or any(d["domain"] == "lock" and args.get("name") in d["names"] for d in house.devices)
    if is_lock and tool.endswith("HassTurnOn") and re.search(r"d[ée]verrouill|ouvr", said, re.I):
        fn["name"] = tool.replace("HassTurnOn", "HassTurnOff")
    elif is_lock and tool.endswith("HassTurnOff") and re.search(r"\bverrouill|ferm", said, re.I):
        fn["name"] = tool.replace("HassTurnOff", "HassTurnOn")
    if tool.endswith(("HassTurnOn", "HassTurnOff")) and set(domains) & READ_ONLY and "name" not in args:
        return [], ", ".join(domains)
    if house.sat_area and tool.endswith(AREA_TOOLS) and not args.get("name") and not args.get("area"):
        args["area"] = house.sat_area
    if "__" in tool and tool.split("__")[0] == "script" and said and not script_fits(tool.split("__", 1)[1], said):
        scenes_said = [n for d in house.devices if d["domain"] == "scene" for n in d["names"]
                       if set(norm(n).split()) <= set(norm(said).split())]
        if not scenes_said:
            return [], "le script " + tool.split("__", 1)[1] + " (sans rapport avec la demande)"
    if (said and tool.endswith(AREA_TOOLS) and not EXCEPT.search(said)
            and not (tool.split("__")[0] == "script" if "__" in tool else False)):
        asked = mentioned_areas(said, house)
        if (not asked and house.sat_area and SITUATION.search(said) and not COMMAND.search(said)
                and not QUESTION.search(said)):
            asked = [house.sat_area]
        where = args.get("area") if isinstance(args.get("area"), str) else None
        where = where or (device_area(house, args["name"]) if args.get("name") else None)
        floor = isinstance(where, str) and house.floor_areas(where, domains) is not None
        said_set = set(norm(said.replace("-", " ").replace("'", " ")).split())
        named = bool(args.get("name")) and any(len(w) > 3 and w in said_set
                                               for w in norm(args["name"].replace("'", " ")).split())
        if asked and where and not floor and where not in asked and not named:
            return [], f"{args.get('name') or where} (pas dans la pièce {' / '.join(asked)})"
    if "__" in tool and tool.split("__")[0] == "script":
        said_words = set(norm(said).split())
        scenes = [n for d in house.devices if d["domain"] == "scene" for n in d["names"]
                  if set(norm(n).split()) <= said_words]
        script_words = set(norm(tool.split("__", 1)[1].replace("_", " ")).split())
        if scenes and not script_words <= said_words:
            fn["name"] = "intent__HassTurnOn"
            args = {"name": scenes[0], "domain": ["scene"]}
    excluded = set()
    for m in re.finditer(r"\b(?:sauf|à part|a part|except[ée]|hormis) (?:dans |pour |celles? |ceux )?(?:de |du |des |d')?(?:la |le |les |l')?([^,.;]+)", said, re.I):
        excluded |= set(mentioned_areas(m.group(1), house))
    if excluded and isinstance(args.get("area"), str) and args["area"] in excluded and not args.get("name"):
        return [], None
    calls = []
    areas = house.floor_areas(args["area"], domains) if isinstance(args.get("area"), str) else None
    if areas is not None and "name" not in args:
        for i, a in enumerate([x for x in areas if x not in excluded]):
            c = copy.deepcopy(call)
            c["id"] = f"{call.get('id') or 'call'}_{i}"
            c["function"]["arguments"] = json.dumps({**args, "area": a}, ensure_ascii=False)
            calls.append(c)
        return calls, None
    fn["arguments"] = json.dumps(args, ensure_ascii=False)
    return [call], None


def salvage(msg: dict, tools: list) -> None:
    """Turn a tool call written as text into a real tool call."""
    text = msg.get("content") or ""
    if msg.get("tool_calls") or not text:
        return
    names = [t.get("function", {}).get("name", "") for t in tools or []]
    for name in sorted(names, key=len, reverse=True):
        if not name or name not in text:
            continue
        if text.strip() != name and "<parameter=" not in text and "</function>" not in text:
            continue
        args = {}
        for k, v in re.findall(r"<parameter=(\w+)>\s*(.*?)\s*</parameter>", text, re.S):
            try:
                args[k] = json.loads(v)
            except ValueError:
                args[k] = v
        msg["tool_calls"] = [{"id": "call_salvaged", "type": "function",
                              "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]
        msg["content"] = ""
        return


MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
NOW_LINE = re.compile(r"Nous sommes le \w+ (\d+) (\w+) (\d{4}), il est (\d+):(\d+)")
HOLIDAYS = {"noel": (12, 25), "nouvel an": (1, 1), "jour de l an": (1, 1), "saint valentin": (2, 14),
            "fete nationale": (7, 14), "14 juillet": (7, 14), "halloween": (10, 31), "toussaint": (11, 1),
            "1er mai": (5, 1), "fete du travail": (5, 1), "11 novembre": (11, 11), "8 mai": (5, 8),
            "15 aout": (8, 15), "saint sylvestre": (12, 31)}
NUM = r"(-?\d+(?:[.,]\d+)?)"
OPS = {"fois": "*", "x": "*", "×": "*", "*": "*", "multiplie par": "*", "plus": "+", "+": "+", "moins": "-",
       "-": "-", "divise par": "/", "sur": "/", "/": "/"}


def house_now(system: str) -> datetime.datetime:
    m = NOW_LINE.search(system or "")
    if m:
        mon = norm(m.group(2))
        if mon in MOIS:
            return datetime.datetime(int(m.group(3)), MOIS.index(mon) + 1, int(m.group(1)),
                                     int(m.group(4)), int(m.group(5)))
    return datetime.datetime.now()


def fmt(x: float) -> str:
    x = round(x, 2)
    return (str(int(x)) if x == int(x) else str(x)).replace(".", ",")


def fdate(d: datetime.date) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'][d.month - 1]} {d.year}"


def calc_facts(said: str, now: datetime.datetime) -> list:
    """Exact results for the arithmetic and date questions this text asks."""
    words_num = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
                 "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30}
    said = re.sub(r"\b(" + "|".join(words_num) + r")\b(?= (jours?|semaines?|mois|heures?)\b)",
                  lambda m: str(words_num[m.group(1).lower()]), said, flags=re.I)
    t = norm(said.replace("'", " ").replace("-", " "))
    raw = said.lower().replace("\u202f", " ").replace("\xa0", " ")
    out = []
    arith = re.search(r"\b(combien|calcule|font|fait|égal|egal|résultat)\b|=", raw)
    for m in re.finditer(NUM + r" ?(fois|x|×|\*|multiplié par|plus|\+|moins|-|divisé par|sur|/) ?" + NUM, raw):
        if not arith or (m.group(2) == "-" and not re.search(r"\d - \d", m.group(0))):
            continue
        a, b = float(m.group(1).replace(",", ".")), float(m.group(3).replace(",", "."))
        op = OPS.get(norm(m.group(2)), OPS.get(m.group(2)))
        if op == "/" and b == 0:
            continue
        r = {"*": a * b, "+": a + b, "-": a - b, "/": a / b if b else 0}[op]
        out.append(f"{m.group(1)} {m.group(2)} {m.group(3)} = {fmt(r)}")
    for m in re.finditer(NUM + r" ?(?:%|pour ?cent) (?:de |d')" + NUM, raw):
        a, b = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
        out.append(f"{m.group(1)} % de {m.group(2)} = {fmt(a * b / 100)}")
    for m in re.finditer(NUM + r" ?(?:°|degr[ée]s?)? ?(fahrenheit|celsius|°f|°c)\b", raw):
        v = float(m.group(1).replace(",", "."))
        if m.group(2) in ("fahrenheit", "°f"):
            out.append(f"{m.group(1)} °F = {fmt((v - 32) * 5 / 9)} °C")
        else:
            out.append(f"{m.group(1)} °C = {fmt(v * 9 / 5 + 32)} °F")
    today = now.date()
    for m in re.finditer(r"dans (\d+) (jours?|semaines?|mois)", t):
        n = int(m.group(1))
        unit = m.group(2)
        if unit.startswith("mois"):
            y, mo = divmod(today.month - 1 + n, 12)
            import calendar
            d = today.replace(year=today.year + y, month=mo + 1,
                              day=min(today.day, calendar.monthrange(today.year + y, mo + 1)[1]))
        else:
            d = today + datetime.timedelta(days=n * (7 if unit.startswith("semaine") else 1))
        out.append(f"dans {n} {unit} : {fdate(d)}")
    for m in re.finditer(r"il y a (\d+) (jours?|semaines?)", t):
        n = int(m.group(1)) * (7 if m.group(2).startswith("semaine") else 1)
        out.append(f"il y a {m.group(1)} {m.group(2)} : {fdate(today - datetime.timedelta(days=n))}")
    for name, (mo, da) in HOLIDAYS.items():
        if re.search(r"\b" + name + r"\b", t):
            d = datetime.date(today.year, mo, da)
            if d < today:
                d = datetime.date(today.year + 1, mo, da)
            out.append(f"{name} : {fdate(d)}, dans {(d - today).days} jours")
    if "minuit" in t:
        left = datetime.datetime.combine(today + datetime.timedelta(days=1), datetime.time()) - now
        h, mn = divmod(int(left.total_seconds()) // 60, 60)
        out.append(f"temps restant avant minuit : {h} h {mn:02d} min")
    if re.search(r"\b(demain|apres demain|hier)\b", t) and re.search(r"\b(quel|quelle|date|jour)\b", t):
        for w, k in (("apres demain", 2), ("demain", 1), ("hier", -1)):
            if w in t:
                out.append(f"{w} : {fdate(today + datetime.timedelta(days=k))}")
                break
    if out:
        out.insert(0, f"maintenant : {fdate(today)}, {now.hour} h {now.minute:02d}")
    return out


SCRIPT_HINTS = {
    "depart": "pars part partons quitte quittons sors sortons absent absents vacances week end depart",
    "reveil": "reveil reveille leve levons debout matin",
    "nuit": "dormir dors couche couchons dodo nuit",
    "film": "film films serie cinema",
    "diner": "diner repas mange table",
    "arrivee": "rentre rentrons arrive arrivons retour",
}
EXCEPT = re.compile(r"\b(sauf|à part|a part|except[ée]|hormis|partout|toute la maison|tout le|toutes les pi[èe]ces)\b", re.I)
PROPOSAL = re.compile(r"\b(je peux|veux[- ]tu|voulez[- ]vous|souhaites[- ]tu|souhaitez[- ]vous|dois[- ]je|faut[- ]il que je)\b", re.I)


def script_fits(name: str, said: str) -> bool:
    words = set(norm(name.replace("_", " ")).split()) - {"de", "la", "le", "du", "des", "maison", "script", "scene"}
    text = set(norm(said.replace("'", " ").replace("-", " ")).split())
    if words & text or any(w[:5] in " ".join(text) for w in words if len(w) > 4):
        return True
    for key, hints in SCRIPT_HINTS.items():
        if any(key in w for w in words) and set(hints.split()) & text:
            return True
    return False


def device_area(house: "House", name: str):
    for d in house.devices:
        if name in d["names"] and d["areas"]:
            return d["areas"][0]
    return None


def with_note(body: dict, note: str) -> dict:
    """Body with a note appended to the system message (the chat template only accepts one, first)."""
    msgs = [dict(m) for m in body.get("messages") or []]
    if msgs and msgs[0].get("role") == "system" and isinstance(msgs[0].get("content"), str):
        msgs[0]["content"] = msgs[0]["content"].rstrip() + "\n\n" + note
    else:
        msgs.insert(0, {"role": "system", "content": note})
    return {**body, "messages": msgs}


def bad_args(msg: dict) -> bool:
    """True when a tool call carries arguments that are not a JSON object."""
    for tc in msg.get("tool_calls") or []:
        raw = tc.get("function", {}).get("arguments")
        if raw in (None, ""):
            continue
        try:
            if not isinstance(json.loads(raw) if isinstance(raw, str) else raw, dict):
                return True
        except ValueError:
            return True
    return False


def turn_user(body: dict) -> str:
    """Text of the latest user message, also while tool results follow it."""
    for m in reversed(body.get("messages") or []):
        if m.get("role") == "user":
            c = m.get("content")
            c = c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [])
            return c.split("[Demande]\n", 1)[-1]
    return ""


def last_user(body: dict) -> str:
    msgs = body.get("messages") or []
    if not msgs or msgs[-1].get("role") != "user":
        return ""
    c = msgs[-1].get("content")
    c = c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [])
    return c.split("[Demande]\n", 1)[-1]


def needs_retry(body: dict, msg: dict, house: House) -> bool:
    if not RETRY or not body.get("tools") or body.get("tool_choice") or msg.get("tool_calls"):
        return False
    text = last_user(body)
    answer = msg.get("content") or ""
    if not text:
        return False
    if CLAIM.search(answer):
        return True
    if COMMAND.search(text) and "?" not in answer and not REFUSAL.search(answer):
        return True
    if (not QUESTION.search(text) and not COMMAND.search(text) and SITUATION.search(text)
            and ("?" not in answer or PROPOSAL.search(answer)) and not REFUSAL.search(answer)):
        return True
    if QUESTION.search(text) and "?" not in answer and not REFUSAL.search(answer):
        words = stems(text)
        return bool(words & house.vocab) or any(w.startswith(t[:5]) for w in words for t in TIME_WORDS)
    return False


def move_context(body: dict) -> None:
    msgs = body.get("messages") or []
    if not msgs or msgs[0].get("role") != "system" or not isinstance(msgs[0].get("content"), str):
        return
    text = msgs[0]["content"]
    blocks = CTX.findall(text)
    if not blocks:
        return
    ctx = "\n".join(b.strip() for b in blocks)
    msgs[0]["content"] = CTX.sub("", text).rstrip()
    last = max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=-1)
    if CTX_PLACE == "user" and last > 0 and isinstance(msgs[last].get("content"), str):
        msgs[last]["content"] = "[Contexte]\n" + ctx + "\n\n[Demande]\n" + msgs[last]["content"]
    else:
        msgs[0]["content"] += "\n\n" + ctx


def prepare(body: dict) -> dict:
    move_context(body)
    for tool in body.get("tools") or []:
        params = tool.get("function", {}).get("parameters", {})
        for name in STRIP:
            (params.get("properties") or {}).pop(name, None)
            if name in (params.get("required") or []):
                params["required"].remove(name)
    msgs = body.get("messages") or []
    last = max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=-1)
    steps = sum(1 for m in msgs[last + 1:] if m.get("role") == "assistant" and m.get("tool_calls"))
    if MAX_STEPS and steps >= MAX_STEPS and body.get("tools"):
        body["tool_choice"] = "none"
    body.setdefault("chat_template_kwargs", {})["enable_thinking"] = THINK
    if MAX_TOKENS and not THINK:
        body["max_tokens"] = min(body.get("max_tokens") or MAX_TOKENS, MAX_TOKENS)
    if THINK:
        if THINK_BUDGET >= 0:
            body["reasoning_budget_tokens"] = THINK_BUDGET
        body["max_tokens"] = max(body.get("max_tokens") or 0, 4096)
    return body


def as_stream(resp: dict, model: str) -> bytes:
    msg = resp["choices"][0]["message"]
    base = {"id": resp.get("id", "shim"), "object": "chat.completion.chunk",
            "created": resp.get("created", int(time.time())), "model": resp.get("model", model)}
    chunks = [{**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": msg.get("content") or ""},
                                    "finish_reason": None}]}]
    for i, tc in enumerate(msg.get("tool_calls") or []):
        d = {"tool_calls": [{"index": i, "id": tc.get("id") or f"call_{i}", "type": "function",
                             "function": {"name": tc["function"]["name"],
                                          "arguments": tc["function"].get("arguments") or "{}"}}]}
        chunks.append({**base, "choices": [{"index": 0, "delta": d, "finish_reason": None}]})
    fin = "tool_calls" if msg.get("tool_calls") else resp["choices"][0].get("finish_reason") or "stop"
    last = {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": fin}]}
    if resp.get("usage"):
        last["usage"] = resp["usage"]
    chunks.append(last)
    out = b"".join(b"data: " + json.dumps(c, ensure_ascii=False).encode() + b"\n\n" for c in chunks)
    return out + b"data: [DONE]\n\n"


async def call(s: ClientSession, body: dict) -> dict:
    async with s.post(UPSTREAM + "/v1/chat/completions", json=body) as r:
        return await r.json()


def unlock_confirmed(body: dict) -> bool:
    msgs = [m for m in body.get("messages") or [] if m.get("role") in ("user", "assistant")]
    if len(msgs) < 2 or msgs[-1].get("role") != "user":
        return False
    prev = msgs[-2].get("content") or ""
    return "confirm" in prev.lower() and bool(YES.search(last_user(body)))


def is_unlock(tc: dict, house: House) -> str:
    fn = tc.get("function", {})
    if not fn.get("name", "").endswith("HassTurnOff"):
        return ""
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except ValueError:
        return ""
    doms = args.get("domain") or []
    doms = [doms] if isinstance(doms, str) else doms
    name = args.get("name")
    if "lock" in doms or any(d["domain"] == "lock" and name in d["names"] for d in house.devices):
        return name or "les serrures"
    return ""


def canned(text: str) -> dict:
    return {"id": "shim", "object": "chat.completion", "created": int(time.time()),
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}


async def complete(s: ClientSession, body: dict, house: House, notes: dict, second: bool = False) -> dict:
    said = last_user(body)
    if MISSING and said and body.get("tools"):
        why = missing(said, house)
        if why:
            notes["missing"] = why
            return canned(why)
    asked = turn_user(body)
    if CALC_FACTS and asked:
        sysm = (body.get("messages") or [{}])[0].get("content") if body.get("messages") else ""
        facts = calc_facts(asked, house_now(sysm if isinstance(sysm, str) else ""))
        if facts:
            notes["facts"] = facts
            body = with_note(body, "Résultats exacts calculés pour la dernière demande (utilise-les tels quels, "
                             "sans recalculer) :\n- " + "\n- ".join(facts))
    if SMART_THINK and not THINK and asked and CALC.search(asked) and QUESTION_ONLY.search(asked):
        notes["think"] = True
        body = {**body, "chat_template_kwargs": {**body.get("chat_template_kwargs", {}), "enable_thinking": True},
                "reasoning_budget_tokens": SMART_BUDGET, "max_tokens": SMART_BUDGET + 400}
    resp = await call(s, body)
    if "choices" not in resp:
        return resp
    msg = resp["choices"][0]["message"]
    if body.get("tool_choice") == "none":
        msg["tool_calls"] = None
        text = re.sub(r"<tool_call>.*?(</tool_call>|$)", "", msg.get("content") or "", flags=re.S).strip()
        msg["content"] = text or "Je n'ai pas réussi à faire cette action."
        resp["choices"][0]["finish_reason"] = "stop"
        return resp
    salvage(msg, body.get("tools"))
    if needs_retry(body, msg, house):
        notes["retried"] = msg.get("content")
        resp = await call(s, {**body, "tool_choice": "required"})
        if "choices" not in resp:
            return resp
        msg = resp["choices"][0]["message"]
        salvage(msg, body.get("tools"))
    if bad_args(msg):
        notes["bad_json"] = True
        again = await call(s, body)
        if "choices" in again:
            resp, msg = again, again["choices"][0]["message"]
            salvage(msg, body.get("tools"))
        if bad_args(msg):
            msg["tool_calls"] = [tc for tc in msg["tool_calls"] if not bad_args({"tool_calls": [tc]})] or None
            if not msg["tool_calls"] and not (msg.get("content") or "").strip():
                msg["content"] = "Je n'ai pas compris la demande, peux-tu reformuler ?"
    if FIX_ARGS and msg.get("tool_calls"):
        said = next((m.get("content") for m in reversed(body.get("messages") or [])
                     if m.get("role") == "user" and isinstance(m.get("content"), str)), "").split("[Demande]\n", 1)[-1]
        kept, refused = [], []
        for tc in msg["tool_calls"]:
            raw = tc.get("function", {}).get("arguments")
            calls, ref = fix_call(tc, house, said)
            if ref:
                refused.append(ref)
            for c in calls:
                if c["function"].get("arguments") != raw:
                    notes.setdefault("fixed", []).append([raw, c["function"]["arguments"]])
            kept += calls
        if CONFIRM_UNLOCK and not unlock_confirmed(body):
            locks = [is_unlock(tc, house) for tc in kept]
            if any(locks):
                notes["confirm"] = [l for l in locks if l]
                kept = []
                resp["choices"][0]["message"] = {"role": "assistant", "tool_calls": None,
                                                 "content": "Tu confirmes que je déverrouille "
                                                 + " et ".join(l for l in locks if l) + " ?"}
                resp["choices"][0]["finish_reason"] = "stop"
                return resp
        msg["tool_calls"] = kept or None
        if not kept and not refused:
            resp = await call(s, {**with_note(body, "Aucune action n'est nécessaire pour cette demande. "
                                                    "Réponds à l'utilisateur en une phrase."), "tool_choice": "none"})
            return resp
        guard = [r for r in refused if "sans rapport" in r or "pas dans la pièce" in r]
        if refused and not kept and guard and not second:
            notes["second_try"] = guard
            note = ("Ton appel précédent a été refusé : " + ", ".join(guard) + ". Choisis un appareil de la "
                    "liste qui se trouve dans la bonne pièce et appelle l'outil. S'il n'y en a aucun, dis-le "
                    "simplement, sans rien faire d'autre.")
            return await complete(s, with_note(body, note), house, notes, second=True)
        if refused and not kept:
            notes["refused"] = refused
            note = ("Action refusée par la maison, ne l'annonce pas comme faite : " + ", ".join(refused)
                    + ". Dis-le à l'utilisateur en une phrase.")
            resp = await call(s, {**with_note(body, note), "tool_choice": "none"})
            if "choices" in resp:
                m = resp["choices"][0]["message"]
                m["tool_calls"] = None
                if CLAIM.search(m.get("content") or "") or not (m.get("content") or "").strip():
                    m["content"] = "Je n'ai pas pu le faire : " + ", ".join(refused) + "."
    return resp


async def handle(req: web.Request) -> web.StreamResponse:
    raw = await req.read()
    if not (req.method == "POST" and req.path.endswith("/chat/completions") and raw):
        async with ClientSession(timeout=ClientTimeout(total=600)) as s:
            async with s.request(req.method, UPSTREAM + req.path_qs, data=raw or None,
                                 headers={"Content-Type": "application/json"}) as r:
                return web.Response(body=await r.read(), status=r.status, content_type=r.content_type)
    body = json.loads(raw)
    msgs = body.get("messages") or []
    system = msgs[0].get("content") if msgs and msgs[0].get("role") == "system" else ""
    if isinstance(system, list):
        system = "".join(p.get("text", "") for p in system)
    house = House(system or "")
    body = prepare(body)
    stream = body.pop("stream", False)
    body.pop("stream_options", None)
    notes = {}
    t0 = time.time()
    async with ClientSession(timeout=ClientTimeout(total=600)) as s:
        resp = await complete(s, body, house, notes)
    if LOG:
        msg = resp.get("choices", [{}])[0].get("message", {})
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": t0, "dt": round(time.time() - t0, 3), "request": body, **notes,
                                "response": {"content": msg.get("content"), "reasoning": msg.get("reasoning_content"),
                                             "tool_calls": [c["function"] for c in msg.get("tool_calls") or []]},
                                "usage": resp.get("usage")}, ensure_ascii=False) + "\n")
    if "choices" not in resp:
        return web.json_response(resp, status=500)
    if not stream:
        return web.json_response(resp)
    return web.Response(body=as_stream(resp, body.get("model", "")), content_type="text/event-stream")


if __name__ == "__main__":
    app = web.Application(client_max_size=64 * 2**20)
    app.router.add_route("*", "/{tail:.*}", handle)
    web.run_app(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8081)), print=None)
