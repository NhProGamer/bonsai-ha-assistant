"""Build HA-like requests (context block put back in place) and the mock's answer table from the shim log."""
import json, random, sys
random.seed(3)
table, reqs, seen = {}, [], set()
for line in open(sys.argv[1]):
    e = json.loads(line)
    body = e.get("request") or {}
    msgs = body.get("messages") or []
    if not msgs or "Static Context" not in str(msgs[0].get("content")):
        continue
    said = next((m.get("content") for m in reversed(msgs) if m.get("role") == "user"), "")
    said = said.split("[Demande]\n", 1)[-1] if isinstance(said, str) else ""
    resp = e.get("response") or {}
    calls = resp.get("tool_calls") or []
    raws = [f[0] for f in e.get("fixed") or [] if isinstance(f[0], str)]
    calls = [{"name": c["name"], "arguments": raws[i] if i < len(raws) else c["arguments"]} for i, c in enumerate(calls)]
    if msgs[-1].get("role") == "user":
        table.setdefault(said, {"content": resp.get("content"), "tool_calls": calls, "retried": e.get("retried")})
    key = (said, len(msgs), msgs[-1].get("role"))
    if key in seen:
        continue
    seen.add(key)
    sysm = msgs[0]["content"]
    i = sysm.find("\nNous sommes le")
    if i > 0:
        sysm = "<contexte>" + sysm[i:] + "\n</contexte>\n" + sysm[:i]
    b = json.loads(json.dumps(body))
    b["messages"][0]["content"] = sysm
    b.pop("chat_template_kwargs", None)
    b["max_tokens"] = random.choice([None, 150, 1024])
    if b["max_tokens"] is None:
        del b["max_tokens"]
    if random.random() < 0.5:
        b["stream"] = True
        b["stream_options"] = {"include_usage": True}
    for t in b.get("tools") or []:
        p = t.get("function", {}).get("parameters", {})
        if "area" in (p.get("properties") or {}) and random.random() < 0.5:
            p["properties"]["floor"] = {"type": "string"}
            p.setdefault("required", []).append("floor")
    reqs.append(b)
random.shuffle(reqs)
reqs = reqs[:2500]
json.dump(table, open("table.json", "w"), ensure_ascii=False)
with open("reqs.jsonl", "w") as f:
    for b in reqs:
        f.write(json.dumps(b, ensure_ascii=False) + "\n")
print(len(table), "answers,", len(reqs), "requests")
