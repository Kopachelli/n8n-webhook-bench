"""decompose2.py — intra-admission decomposition from the deep hooks.

timing-runner.jsonl rows: stage 'run'  (preflightMs, mainProcessMs) per execution
                          stage 'main' (contextMs, dbAndHooksMs, dispatchMs) per execution
Joined by executionId. The chain: admission = preflight + mainProcess,
                              mainProcess ~= context + dbAndHooks + dispatch (+tail)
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
        rows.setdefault(r['executionId'], {})[r['stage']] = r
    return rows

def pct(values, p):
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)

def stats(name, values):
    print(f'{name:30s} p50 {pct(values,50):7.1f}  p90 {pct(values,90):7.1f}  mean {sum(values)/len(values):7.1f}')

def corr(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    cov = sum((x-mx)*(y-my) for x, y in zip(xs, ys)) / len(xs)
    sx, sy = st.stdev(xs), st.stdev(ys)
    return cov / (sx*sy) if sx and sy else float('nan')

rows = load('F:/n8n-webhook-bench/results/timing-runner.jsonl')
both = {eid: r for eid, r in rows.items() if 'run' in r and 'main' in r}
print(f'executions with both stages: {len(both)}\n')

pre = [r['run']['preflightMs'] for r in both.values()]
mp = [r['run']['mainProcessMs'] for r in both.values()]
ctx = [r['main']['contextMs'] for r in both.values()]
dbh = [r['main']['dbAndHooksMs'] for r in both.values()]
dis = [r['main']['dispatchMs'] for r in both.values()]
total = [r['run']['preflightMs'] + r['run']['mainProcessMs'] for r in both.values()]

print('=== level 1: inside WorkflowRunner.run() ===')
stats('preflight (creds+prepare+dbInsert)', pre)
stats('mainProcess total', mp)
print()
print('=== level 2: inside runMainProcess ===')
stats('context (Workflow+getBase)', ctx)
stats('dbAndHooks (setRunning+hooks)', dbh)
stats('dispatch initiation', dis)
print()
print('=== what explains total admission variance ===')
for name, seg in [('preflight', pre), ('context', ctx), ('dbAndHooks', dbh), ('dispatch', dis)]:
    print(f'corr({name:10s}, totalAdmission) = {corr(seg, total):.3f}')

m = sum(total)/len(total)
print(f'\nmean admission {m:.1f}ms decomposed:')
for name, seg in [('preflight', pre), ('context', ctx), ('dbAndHooks', dbh), ('dispatch', dis)]:
    mean = sum(seg)/len(seg)
    print(f'  {name:12s} {mean:7.1f} ms ({100*mean/m:.0f}%)')
mpm = sum(mp)/len(mp)
subsum = sum(ctx)/len(ctx) + sum(dbh)/len(dbh) + sum(dis)/len(dis)
print(f'\n  [mainProcess mean {mpm:.1f} vs sub-segment sum {subsum:.1f} — diff is tail after dispatch hook]')

# spread check — is dispatch bimodal?
srt = sorted(dis)
print(f'\ndispatch distribution: min {srt[0]:.1f}  p25 {pct(dis,25):.1f}  p50 {pct(dis,50):.1f}  p75 {pct(dis,75):.1f}  p90 {pct(dis,90):.1f}  max {srt[-1]:.1f}')
