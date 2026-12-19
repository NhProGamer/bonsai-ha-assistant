"""Set the llama_cpp conversation agent's prompt / temperature through HA's reconfigure flow.
usage: set_agent.py PROMPT_FILE|- [temperature]   (- keeps the prompt)"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hactl import WS, rest


async def find_agent():
    """(entry_id, subentry_id) of the llama.cpp conversation agent, or HA_ENTRY / HA_SUBENTRY."""
    if os.environ.get("HA_ENTRY") and os.environ.get("HA_SUBENTRY"):
        return os.environ["HA_ENTRY"], os.environ["HA_SUBENTRY"]
    entries = await rest("GET", "/api/config/config_entries/entry?domain=llama_cpp")
    if not entries:
        sys.exit("no llama_cpp integration found in Home Assistant")
    entry = entries[0]["entry_id"]
    async with WS() as w:
        subs = await w.call("config_entries/subentries/list", entry_id=entry)
    sub = next(s["subentry_id"] for s in subs if s.get("subentry_type") == "conversation")
    return entry, sub


async def main():
    ENTRY, SUB = await find_agent()
    f = await rest("POST", "/api/config/config_entries/subentries/flow",
                   {"handler": [ENTRY, "conversation"], "source": "reconfigure", "subentry_id": SUB})
    data = {}
    for fld in f["data_schema"]:
        sv = (fld.get("description") or {}).get("suggested_value")
        if sv is not None:
            data[fld["name"]] = sv
    if sys.argv[1] != "-":
        data["prompt"] = open(sys.argv[1]).read().strip()
    data["recommended"] = False
    r = await rest("POST", f"/api/config/config_entries/subentries/flow/{f['flow_id']}", data)
    while r.get("type") == "form":
        d2 = {}
        for fld in r["data_schema"]:
            sv = (fld.get("description") or {}).get("suggested_value")
            if sv is not None:
                d2[fld["name"]] = sv
        if len(sys.argv) > 2:
            d2["temperature"] = float(sys.argv[2])
        r = await rest("POST", f"/api/config/config_entries/subentries/flow/{r['flow_id']}", d2)
    print(r.get("type"), r.get("reason"))

asyncio.run(main())
