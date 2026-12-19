"""Fake llama-server: replays logged answers so both shims see the same model. Records every body it gets."""
import hashlib, json, sys
from aiohttp import web

table = json.load(open(sys.argv[1]))          # said -> {"content", "tool_calls", "retried"}
out = {port: open(f"upstream-{port}.jsonl", "w") for port in (18090, 18091)}

def reply(msg, usage=True):
    r = {"id": "mock", "object": "chat.completion", "created": 1, "model": "m",
         "choices": [{"index": 0, "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop", "message": msg}]}
    if usage:
        r["usage"] = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    return r

def answer(body):
    msgs = body.get("messages") or []
    said = next((m.get("content") for m in reversed(msgs) if m.get("role") == "user"), "") or ""
    said = said.split("[Demande]\n", 1)[-1] if isinstance(said, str) else ""
    rec = table.get(said, {})
    h = int(hashlib.sha1(said.encode()).hexdigest(), 16)
    if body.get("tool_choice") == "none":
        return reply({"role": "assistant", "content": ["D'accord, c'est fait.", "Je ne peux pas.", "<tool_call>x</tool_call>", ""][h % 4]})
    if msgs and msgs[-1].get("role") == "tool":
        return reply({"role": "assistant", "content": "C'est fait."})
    calls = [{"id": f"c{i}", "type": "function", "function": f} for i, f in enumerate(rec.get("tool_calls") or [])]
    if body.get("tool_choice") == "required":
        calls = calls or [{"id": "c0", "type": "function", "function": {"name": "HassTurnOn", "arguments": "{\"area\": \"salon\"}"}}]
        return reply({"role": "assistant", "content": "", "tool_calls": calls})
    if rec.get("retried") is not None and not any(m.get("role") == "system" and "refusé" in (m.get("content") or "")[-400:] for m in msgs[:1]):
        return reply({"role": "assistant", "content": rec["retried"]})
    if h % 11 == 0 and calls:
        calls[0] = {**calls[0], "function": {**calls[0]["function"], "arguments": "{\"name\": oops"}}
    if h % 13 == 0:
        return reply({"role": "assistant", "content": "<tool_call>\n<function=HassTurnOff>\n<parameter=area>\nCuisine\n</parameter>\n</function>\n</tool_call>"}, False)
    return reply({"role": "assistant", "content": rec.get("content") or "", "tool_calls": calls or None})

async def handle(req):
    body = await req.json()
    out[req.app["port"]].write(json.dumps(body, ensure_ascii=False) + "\n")
    out[req.app["port"]].flush()
    return web.json_response(answer(body))

async def main():
    for port in out:
        app = web.Application(client_max_size=64 * 2**20)
        app["port"] = port
        app.router.add_post("/v1/chat/completions", handle)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
    import asyncio
    await asyncio.Event().wait()

import asyncio
asyncio.run(main())
