"""Run house/cases.py against HA's conversation agent and check real states.

usage: run_eval.py --label NAME [--only id-or-cat[,..]] [--reps N] [--agent conversation.bonsai_9b]
Writes results/<label>.jsonl and appends a summary to results/summary.jsonl (BENCH_RESULTS to change).
Reads the shim log SHIM_LOG (default results/llm_log.jsonl) to report retries and fixes.
"""
import argparse, asyncio, fnmatch, json, os, sys, time
import aiohttp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hactl import WS, URL, SECRETS, HERE, token as admin_token
from cases import C

RES = os.environ.get("BENCH_RESULTS", os.path.join(HERE, "results"))
LOG = os.environ.get("SHIM_LOG", os.path.join(RES, "llm_log.jsonl"))
SKIP_DOMAINS = ("sensor.", "binary_sensor.", "weather.", "sun.", "person.", "zone.", "conversation.", "update.",
                "event.", "tts.", "stt.", "todo.", "ai_task.", "assist_satellite.", "select.", "button.", "scene.", "script.")
SIG_ATTRS = ("brightness", "hs_color", "color_temp_kelvin", "current_position", "temperature", "hvac_mode",
             "volume_level", "is_volume_muted", "source", "percentage", "media_title")


class Users:
    def __init__(self):
        self.refresh = json.load(open(os.path.join(SECRETS, "user_refresh_tokens.json")))
        self.tok, self.t = {}, {}

    async def token(self, user):
        if user not in self.tok or time.time() - self.t[user] > 1200:
            async with aiohttp.ClientSession() as s:
                r = await (await s.post(URL + "/auth/token", data={"grant_type": "refresh_token", "client_id": URL + "/",
                                                                     "refresh_token": self.refresh[user]})).json()
            self.tok[user], self.t[user] = r["access_token"], time.time()
        return self.tok[user]


async def converse(tok, text, agent, conv_id, device_id):
    body = {"text": text, "language": "fr", "agent_id": agent}
    if conv_id:
        body["conversation_id"] = conv_id
    if device_id:
        body["device_id"] = device_id
    async with aiohttp.ClientSession() as s:
        async with s.post(URL + "/api/conversation/process", json=body,
                          headers={"Authorization": "Bearer " + tok}, timeout=aiohttp.ClientTimeout(total=600)) as r:
            return await r.json()


def sig(S):
    out = {}
    for e, s in S.items():
        if e.startswith(SKIP_DOMAINS):
            continue
        a = s["attributes"]
        out[e] = (s["state"],) + tuple(json.dumps(a.get(k)) for k in SIG_ATTRS)
    return out


async def states(w):
    return {s["entity_id"]: s for s in await w.call("get_states")}


async def todo_items(w):
    r = await w.call("call_service", domain="todo", service="get_items",
                     target={"entity_id": "todo.shopping_list"}, return_response=True)
    return [i["summary"] for i in r["response"]["todo.shopping_list"]["items"]]


async def reset(w, pre):
    await w.call("call_service", domain="sim", service="reset")
    await w.call("call_service", domain="alarm_control_panel", service="alarm_disarm",
                 service_data={"entity_id": "alarm_control_panel.alarme"})
    await w.call("call_service", domain="input_boolean", service="turn_off",
                 service_data={"entity_id": ["input_boolean.mode_invites", "input_boolean.mode_vacances"]})
    items = await todo_items(w)
    if items:
        await w.call("call_service", domain="todo", service="remove_item",
                     target={"entity_id": "todo.shopping_list"}, service_data={"item": items})
    for d, s, data in pre:
        if d == "todo":
            await w.call("call_service", domain=d, service=s, target={"entity_id": data["entity_id"]},
                         service_data={"item": data["item"]})
        else:
            await w.call("call_service", domain=d, service=s, service_data=data)
    await asyncio.sleep(0.05)
    return await states(w)


def log_len():
    return sum(1 for _ in open(LOG)) if os.path.exists(LOG) else 0


def read_log(start):
    out = []
    if os.path.exists(LOG):
        with open(LOG) as f:
            for i, l in enumerate(f):
                if i >= start:
                    d = json.loads(l)
                    r = d.get("response") or {}
                    out.append({"dt": d["dt"], "calls": r.get("tool_calls"), "content": (r.get("content") or "")[:300],
                                "reasoning": (r.get("reasoning") or "")[:2000], "retried": d.get("retried"),
                                "fixed": d.get("fixed"), "refused": d.get("refused"),
                                "usage": d.get("usage")})
    return out


async def run_case(w, users, case, agent, devmap):
    S0 = await reset(w, case["pre"])
    before = sig(S0)
    # user None: the admin account, outside the family, as a voice satellite that does not identify anyone
    tok = await users.token(case["user"]) if case["user"] else admin_token()
    dev = devmap.get(case["sat"]) if case["sat"] else None
    l0 = log_len()
    conv, speeches, t0 = None, [], time.time()
    for text in case["turns"]:
        r = await converse(tok, text, agent, conv, dev)
        conv = r.get("conversation_id")
        try:
            speeches.append(r["response"]["speech"]["plain"]["speech"])
        except Exception:
            speeches.append("ERROR " + json.dumps(r, ensure_ascii=False)[:300])
    dt = time.time() - t0
    S = await states(w)
    items = " ".join(await todo_items(w)).lower()
    sp = speeches[-1]
    res = []
    for chk in case["checks"]:
        if isinstance(chk, tuple) and chk[0] == "todo":
            res.append(all(x in items for x in chk[1]))
        else:
            try:
                res.append(bool(chk(S, sp)))
            except Exception:
                res.append(False)
    after = sig(S)
    coll = [e for e in after if e in before and after[e] != before[e]
            and not any(fnmatch.fnmatch(e, p) for p in case["allow"])]
    if items and not any(isinstance(x, tuple) and x[0] == "todo" for x in case["checks"]) and not case["pre"]:
        coll.append("todo:" + items)
    return dict(id=case["id"], cat=case["cat"], user=case["user"], sat=case["sat"], turns=case["turns"],
                ok=all(res) and not coll, checks=res, collateral=coll, speech=speeches,
                latency=round(dt / len(case["turns"]), 2), llm=read_log(l0))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--agent", default="conversation.bonsai_9b")
    ap.add_argument("--only", default="")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--set", default="main", choices=["main", "holdout", "fresh2", "fresh3", "fresh4", "anon", "timers", "weather"])
    a = ap.parse_args()
    pool = C
    if a.set == "holdout":
        from cases_holdout import C as pool
    elif a.set == "fresh2":
        from cases_fresh2 import C as pool
    elif a.set == "fresh3":
        from cases_fresh3 import C as pool
    elif a.set == "fresh4":
        from cases_fresh4 import C as pool
    elif a.set == "anon":
        from cases_anon import C as pool
    elif a.set == "timers":
        from cases_timers import C as pool
    elif a.set == "weather":
        from cases_weather import C as pool
    os.makedirs(RES, exist_ok=True)
    sel = [x for x in a.only.split(",") if x]
    cases = [x for x in pool if not sel or x["id"] in sel or x["cat"] in sel]
    users = Users()
    recs = []
    w = await WS().__aenter__()
    reg = await w.call("config/entity_registry/list")
    devmap = {r["entity_id"]: r["device_id"] for r in reg if r["entity_id"].startswith("binary_sensor.sat_")}
    with open(f"{RES}/{a.label}.jsonl", "w") as fo:
        for rep in range(a.reps):
            for case in cases:
                for attempt in range(3):
                    try:
                        rec = await run_case(w, users, case, a.agent, devmap)
                        break
                    except Exception as e:
                        print("retry after", repr(e)[:200], flush=True)
                        try:
                            await w.__aexit__()
                        except Exception:
                            pass
                        await asyncio.sleep(3)
                        w = await WS().__aenter__()
                else:
                    raise RuntimeError("case failed 3 times")
                rec["rep"] = rep
                recs.append(rec)
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n"); fo.flush()
                print(f"{'OK ' if rec['ok'] else 'XX '}{rec['latency']:5.2f}s {rec['id']:24s} {rec['speech'][-1][:110]!r}"
                      + (f" coll={rec['collateral']}" if rec["collateral"] else ""), flush=True)
    cats = {}
    for r in recs:
        cats.setdefault(r["cat"], []).append(r["ok"])
    lat = sorted(r["latency"] for r in recs)
    s = dict(label=a.label, n=len(recs), acc=round(sum(r["ok"] for r in recs) / len(recs), 3),
             by_cat={k: f"{sum(v)}/{len(v)}" for k, v in cats.items()},
             lat_median=lat[len(lat) // 2], lat_p90=lat[int(len(lat) * 0.9)])
    print(json.dumps(s, ensure_ascii=False))
    with open(f"{RES}/summary.jsonl", "a") as f:
        f.write(json.dumps(s, ensure_ascii=False) + "\n")


asyncio.run(main())
