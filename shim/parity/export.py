"""Export inputs from the shim log and the Python shim's results, for the Go differential test."""
import os, copy, hashlib, json, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import ha_shim as S

random.seed(7)
LOG, OUT = sys.argv[1], sys.argv[2]
systems, cases = {}, []
seen = set()

def house_summary(h):
    return {"devices": [[d["names"], d["domain"], d["areas"]] for d in h.devices],
            "areas": sorted(h.areas.items()), "floors": sorted(h.floors.items()),
            "unavailable": sorted(h.unavailable), "own_room": h.own_room or "", "sat_area": h.sat_area or "",
            "setpoints": sorted([[k[0], k[1], v] for k, v in h.setpoints.items()]),
            "area_keys": [[k, a] for k, a in h.area_keys], "vocab": sorted(h.vocab)}

houses = {}
for line in open(LOG):
    try:
        e = json.loads(line)
    except ValueError:
        continue
    body = e.get("request") or {}
    msgs = body.get("messages") or []
    if not msgs or msgs[0].get("role") != "system" or not isinstance(msgs[0].get("content"), str):
        continue
    system = msgs[0]["content"]
    if "Static Context" not in system:
        continue
    sh = hashlib.sha1(system.encode()).hexdigest()
    said = S.last_user(body)
    turn = S.turn_user(body)
    resp = e.get("response") or {}
    key = (sh, said, turn, json.dumps(resp.get("tool_calls")), e.get("retried"))
    if key in seen:
        continue
    seen.add(key)
    if sh not in systems:
        systems[sh] = system
        houses[sh] = S.House(system)
        cases.append({"kind": "house", "sys": sh, "want": house_summary(houses[sh]),
                      "now": S.house_now(system).isoformat()})
    h = houses[sh]
    for text in {said, turn} - {""}:
        cases.append({"kind": "text", "sys": sh, "text": text, "want": {
            "missing": S.missing(text, h) or "", "areas": S.mentioned_areas(text, h),
            "calc": S.calc_facts(text, S.house_now(system)),
            "smart": bool(S.CALC.search(text) and S.QUESTION_ONLY.search(text)),
            "script_fits": {s: S.script_fits(s, text) for s in ("depart_maison", "bonne_nuit", "soiree_film", "reveil")}}})
    slim = {"tools": [1] if body.get("tools") else [], "messages": msgs[1:]}
    if body.get("tool_choice"):
        slim["tool_choice"] = body["tool_choice"]
    answers = {resp.get("content") or "", e.get("retried") or ""}
    for a in answers:
        msg = {"role": "assistant", "content": a}
        cases.append({"kind": "retry", "sys": sh, "body": slim, "msg": msg,
                      "want": S.needs_retry(slim, msg, h)})
    said_fix = next((m.get("content") for m in reversed(msgs) if m.get("role") == "user"
                     and isinstance(m.get("content"), str)), "").split("[Demande]\n", 1)[-1]
    calls = [c for c in resp.get("tool_calls") or []]
    for i, raw in enumerate(e.get("fixed") or []):
        if calls and isinstance(raw[0], str):
            calls.append({"name": calls[min(i, len(calls) - 1)]["name"], "arguments": raw[0]})
    for fn in calls:
        call = {"id": "call_x", "type": "function", "function": dict(fn)}
        got, ref = S.fix_call(copy.deepcopy(call), h, said_fix)
        cases.append({"kind": "fix", "sys": sh, "call": call, "said": said_fix,
                      "want": {"calls": [[c["id"], c["function"]["name"], c["function"]["arguments"]] for c in got],
                               "refused": ref or "", "unlock": S.is_unlock(copy.deepcopy(call), h)}})
    names = [n for d in h.devices for n in d["names"]]
    for _ in range(3):
        q = random.choice(names + [said or "x"])
        n = random.choice(names)
        cases.append({"kind": "score", "q": q, "n": n, "want": S.score(q, n),
                      "area": h.area(q), "name": list(S.House.name(h, q, None, [])[:1])})
json.dump({"systems": systems, "cases": cases}, open(OUT, "w"), ensure_ascii=False)
from collections import Counter
print(len(systems), "systems", Counter(c["kind"] for c in cases))
