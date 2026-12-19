import json, os, sys
RES = os.environ.get('BENCH_RESULTS', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results'))
for l in open(os.path.join(RES, sys.argv[1] + '.jsonl')):
    d = json.loads(l)
    if d['ok'] or (len(sys.argv) > 2 and d['cat'] not in sys.argv[2].split(',')):
        continue
    calls = [(c['name'].split('__')[-1], c['arguments'][:120]) for x in d['llm'] for c in (x['calls'] or [])][:4]
    rt = [x['retried'][:50] for x in d['llm'] if x.get('retried')]
    print(f"{d['id']} [{d['user']}{'@'+d['sat'][18:] if d['sat'] else ''}] {d['checks']} {d['collateral'][:3]} | {d['speech'][-1][:100]} | {calls}" + (f" RETRY:{rt}" if rt else ""))
