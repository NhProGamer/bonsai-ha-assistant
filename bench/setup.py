"""Configure the simulated house in HA: floors, areas, sim entry, aliases, exposure, users."""
import asyncio, json, os, sys, aiohttp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hactl import WS, rest, URL, SECRETS, HERE
SPEC = json.load(open(os.path.join(HERE, "config", "sim_house.json")))
PASSWORD = os.environ.get("SIM_PASSWORD", "maison-")   # test users' password prefix (local test house only)
USERS = ["Thomas", "Julie", "Léo"]

async def main():
    async with WS() as w:
        floors = {f["name"]: f["floor_id"] for f in await w.call("config/floor_registry/list")}
        for i, fl in enumerate(["Rez-de-chaussée", "Étage", "Extérieur"]):
            if fl not in floors:
                floors[fl] = (await w.call("config/floor_registry/create", name=fl, level=i if i < 2 else None))["floor_id"]
        areas = {a["name"]: a for a in await w.call("config/area_registry/list")}
        for name, (fl, al) in SPEC["areas"].items():
            if name in areas:
                await w.call("config/area_registry/update", area_id=areas[name]["area_id"], floor_id=floors[fl], aliases=al)
            else:
                areas[name] = await w.call("config/area_registry/create", name=name, floor_id=floors[fl], aliases=al)
        for a in list(areas.values()):
            if a["name"] not in SPEC["areas"]:
                await w.call("config/area_registry/delete", area_id=a["area_id"])
        entries = await rest("GET", "/api/config/config_entries/entry")
        if not any(e["domain"] == "sim" for e in entries):
            f = await rest("POST", "/api/config/config_entries/flow", {"handler": "sim"})
            print("sim flow", f.get("type"))
            await asyncio.sleep(5)
        reg = {r["entity_id"]: r for r in await w.call("config/entity_registry/list")}
        # remove orphans (old demo stuff)
        for eid, r in reg.items():
            if r["platform"] in ("demo", "universal") or (r["platform"] == "template" and eid.startswith("lock.")):
                await w.call("config/entity_registry/remove", entity_id=eid)
        aid = {n: a["area_id"] for n, a in areas.items()}
        devs = {tuple(i) : d for d in await w.call("config/device_registry/list") for i in d["identifiers"]}
        for d in SPEC["entities"]:
            dev = devs.get(("sim", d["id"]))
            if dev and dev["area_id"] != aid[d["area"]]:
                await w.call("config/device_registry/update", device_id=dev["id"], area_id=aid[d["area"]])
        expose = []
        for d in SPEC["entities"]:
            eid = f'{d["domain"]}.{d["id"]}'
            await w.call("config/entity_registry/update", entity_id=eid, aliases=[None] + d["aliases"])
            if not d.get("noexpose"):
                expose.append(eid)
        states = [s["entity_id"] for s in await w.call("get_states")]
        extra = [s for s in states if s.split(".")[0] in ("scene", "script", "alarm_control_panel", "weather", "todo", "input_boolean")]
        expose += extra
        for s in extra:
            if s.startswith("alarm_control_panel") or s.startswith("input_boolean"):
                await w.call("config/entity_registry/update", entity_id=s, area_id=aid["Entrée"]) if s.startswith("alarm") else None
        await w.call("config/entity_registry/update", entity_id="todo.shopping_list", name="Liste de courses")
        await w.call("homeassistant/expose_entity", assistants=["conversation"], entity_ids=[s for s in states if s not in expose], should_expose=False)
        await w.call("homeassistant/expose_entity", assistants=["conversation"], entity_ids=expose, should_expose=True)
        print("exposed", len(expose))
        # users
        users = {u["name"]: u for u in await w.call("config/auth/list")}
        persons = {p["name"] for p in (await w.call("person/list"))["storage"]}
        for name in USERS:
            if name not in users:
                u = await w.call("config/auth/create", name=name, group_ids=["system-users"])
                uid = u["user"]["id"]
                await w.call("config/auth_provider/homeassistant/create", user_id=uid, username=name.lower().replace("é", "e"), password=PASSWORD + name.lower().replace("é", "e"))
                users[name] = u["user"]
            if name not in persons:
                await w.call("person/create", name=name, user_id=users[name]["id"])
        if "Emma" not in persons:
            await w.call("person/create", name="Emma")
    # refresh tokens per user
    toks = {}
    async with aiohttp.ClientSession() as s:
        for name in USERS:
            un = name.lower().replace("é", "e")
            cid = URL + "/"
            r = await (await s.post(URL + "/auth/login_flow", json={"client_id": cid, "handler": ["homeassistant", None], "redirect_uri": cid})).json()
            r = await (await s.post(URL + f"/auth/login_flow/{r['flow_id']}", json={"client_id": cid, "username": un, "password": PASSWORD + un})).json()
            t = await (await s.post(URL + "/auth/token", data={"grant_type": "authorization_code", "code": r["result"], "client_id": cid})).json()
            toks[name] = t["refresh_token"]
    os.makedirs(SECRETS, exist_ok=True)
    json.dump(toks, open(os.path.join(SECRETS, "user_refresh_tokens.json"), "w"))
    print("users ok")

asyncio.run(main())
