"""Send every request to one shim, save what it answers."""
import json, sys, urllib.request
url, out = sys.argv[1], open(sys.argv[2], "w")
for line in open("reqs.jsonl"):
    req = urllib.request.Request(url + "/v1/chat/completions", data=line.encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out.write(json.dumps({"status": r.status, "ct": r.headers.get("Content-Type", "").split(";")[0],
                                  "body": r.read().decode()}, ensure_ascii=False) + "\n")
    except urllib.error.HTTPError as e:
        out.write(json.dumps({"status": e.code, "body": e.read().decode()}, ensure_ascii=False) + "\n")
