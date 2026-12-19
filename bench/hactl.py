"""Tiny HA websocket/REST helper.
HA_URL (default http://127.0.0.1:8123); long-lived admin token in HA_TOKEN or in the file HA_TOKEN_FILE
(default bench/.secrets/token.txt)."""
import asyncio, json, os, sys, aiohttp
HERE = os.path.dirname(os.path.abspath(__file__))
SECRETS = os.environ.get("BENCH_SECRETS", os.path.join(HERE, ".secrets"))
URL = os.environ.get("HA_URL", "http://127.0.0.1:8123")
def token():
    if os.environ.get("HA_TOKEN"):
        return os.environ["HA_TOKEN"]
    return open(os.environ.get("HA_TOKEN_FILE", os.path.join(SECRETS, "token.txt"))).read().strip()

class WS:
    async def __aenter__(self):
        self.s = aiohttp.ClientSession()
        self.ws = await self.s.ws_connect(URL + "/api/websocket", max_msg_size=0)
        await self.ws.receive_json()
        await self.ws.send_json({"type": "auth", "access_token": token()})
        r = await self.ws.receive_json(); assert r["type"] == "auth_ok", r
        self.i = 0
        return self
    async def __aexit__(self, *a):
        await self.ws.close(); await self.s.close()
    async def call(self, type_, **kw):
        self.i += 1
        await self.ws.send_json({"id": self.i, "type": type_, **kw})
        while True:
            r = await self.ws.receive_json()
            if r.get("id") == self.i and r["type"] == "result":
                if not r["success"]:
                    raise RuntimeError(r["error"])
                return r["result"]

async def rest(method, path, data=None):
    async with aiohttp.ClientSession() as s:
        async with s.request(method, URL + path, json=data, headers={"Authorization": "Bearer " + token()}) as r:
            t = await r.text()
            try: return json.loads(t)
            except Exception: return t
