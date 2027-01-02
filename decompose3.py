"""decompose3.py — final-level decomposition: the four preflight segments.

Chain: client total
  = preprocess (webhook-helpers)          [timing-log.jsonl]
  + admission (workflow-runner.run)
      = establishContext + credsCheck + preExecute + execInsert   [timing-runner.jsonl 'run']
      + mainProcess
          = context + dbAndHooks + dispatch                        [timing-runner.jsonl 'main']
"""
import json, statistics as st

def load(path):
    rows = {}
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows.setdefault(r.get('executionId'), {})[r.get('stage', 'webhook')] = r
    return rows

def pct(values, p):
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)

def corr(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    cov = sum((x-mx)*(y-my) for x, y in zip(xs, ys)) / len(xs)
    sx, sy = st.stdev(xs), st.stdev(ys)
    return cov / (sx*sy) if sx and sy else float('nan')

rows = load('F:/n8n-webhook-bench/results/timing-runner.jsonl')
both = {eid: r for eid, r in rows.items() if 'run' in r and 'main' in r and 'establishMs' in r['run']}
print(f'fully-instrumented executions: {len(both)}')
withadd = {eid: r for eid, r in both.items() if 'add' in r}
print(f'of which with add-stage detail: {len(withadd)}\n')

if withadd:
    create = [r['add']['createMs'] for r in withadd.values()]
    reserve = [r['add']['reserveMs'] for r in withadd.values() if r['add']['reserveMs'] >= 0]
    setrun = [r['add']['setRunningInAddMs'] for r in withadd.values()]
    exin = [r['run']['execInsertMs'] for r in withadd.values()]
    print('=== final split: inside the execInsert segment (activeExecutions.add) ===')
    print(f'{"segment":26s} {"mean":>7s} {"p50":>7s} {"p90":>7s} {"corr-w-insert":>13s}')
    for name, v in [('persistence.create', create), ('capacity.reserve', reserve), ('setRunning(in add)', setrun)]:
        if not v:
            continue
        mean = sum(v)/len(v)
        print(f'{name:26s} {mean:7.1f} {pct(v,50):7.1f} {pct(v,90):7.1f} {corr(v, exin):13.3f}')
    other = [exin[i] - create[i] - (reserve[i] if i < len(reserve) else 0) - setrun[i] for i in range(len(exin))]
    print(f'\ninsert segment mean {sum(exin)/len(exin):.1f}ms; unexplained remainder mean {sum(other)/len(other):.1f}ms\n')

segs = {
    'establishContext': [r['run']['establishMs'] for r in both.values()],
    'credsCheck':       [r['run']['credsCheckMs'] for r in both.values()],
    'preExecute':       [r['run']['preExecuteMs'] for r in both.values()],
    'execInsert(db)':   [r['run']['execInsertMs'] for r in both.values()],
    'mainProcess':      [r['run']['mainProcessMs'] for r in both.values()],
    '  context':        [r['main']['contextMs'] for r in both.values()],
    '  dbAndHooks':     [r['main']['dbAndHooksMs'] for r in both.values()],
    '  dispatch':       [r['main']['dispatchMs'] for r in both.values()],
}
total = [sum(r['run'][k] for k in ('establishMs','credsCheckMs','preExecuteMs','execInsertMs')) + r['run']['mainProcessMs'] for r in both.values()]

m = sum(total)/len(total)
print(f'admission total: p50 {pct(total,50):.1f}  mean {m:.1f} ms   (n={len(total)})\n')
print(f'{"segment":22s} {"mean":>7s} {"share":>6s} {"p50":>7s} {"p90":>7s} {"corr-w-total":>12s}')
for name, v in segs.items():
    mean = sum(v)/len(v)
    print(f'{name:22s} {mean:7.1f} {100*mean/m:5.0f}% {pct(v,50):7.1f} {pct(v,90):7.1f} {corr(v,total):12.3f}')
