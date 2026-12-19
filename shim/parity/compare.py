import json, re
def sse(text):
    if not text.startswith("data: "):
        j = json.loads(text); j.pop("created", None); return j
    out = []
    for part in text.strip().split("\n\n"):
        p = part[len("data: "):]
        if p == "[DONE]":
            out.append(p); continue
        j = json.loads(p); j.pop("created", None); out.append(j)
    return out
def logent(line):
    j = json.loads(line); j.pop("t", None); j.pop("dt", None); return j
bad = {"out": 0, "up": 0, "log": 0}
shown = 0
for kind, a, b, f in [("out", "out-py.jsonl", "out-go.jsonl", lambda l: (json.loads(l)["status"], json.loads(l).get("ct"), sse(json.loads(l)["body"]))),
                      ("up", "upstream-18090.jsonl", "upstream-18091.jsonl", json.loads),
                      ("log", "log-py.jsonl", "log-go.jsonl", logent)]:
    for i, (x, y) in enumerate(zip(open(a), open(b))):
        X, Y = f(x), f(y)
        if X != Y:
            bad[kind] += 1
            if shown < 8:
                shown += 1
                print(kind, i, "\nPY", json.dumps(X, ensure_ascii=False)[:700], "\nGO", json.dumps(Y, ensure_ascii=False)[:700])
print(bad)
