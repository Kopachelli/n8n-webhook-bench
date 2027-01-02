"""analyze-timing.py — correlate server-side hook timings with client measurements.

Reads:
  - timing-log.jsonl (written by the instrumented webhook-helpers.js inside wsl)
  - a client-side bench output file (ms per request, one json per line or the
    bench.js summary pasted as text — we only need the distribution)

Produces the wall-clock decomposition:
  preprocessMs   T0->T1  webhook entry to just before WorkflowRunner.run()
  admissionMs    T1->T2  run() admission+startup (capacity reserve, active-execution
                         registration, runner IPC dispatch until admitted)
  residual       client total minus the two server segments minus network baseline
"""
import json, subprocess, sys, statistics as st

def wsl_read(path):
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'cat', path], capture_output=True, timeout=60)
    return r.stdout.decode('utf-8', errors='replace')

def pct(values, p):
    if not values:
        return float('nan')
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)

def stats(values):
    return {
        'n': len(values),
        'p50': round(pct(values, 50), 1),
        'p90': round(pct(values, 90), 1),
        'p99': round(pct(values, 99), 1),
        'mean': round(st.mean(values), 1) if values else float('nan'),
    }

raw = wsl_read('/root/n8n-lab/timing-log.jsonl')
rows = []
for line in raw.splitlines():
    line = line.strip()
    if not line:
        continue
    try:
        rows.append(json.loads(line))
    except json.JSONDecodeError:
        pass

print(f'timing rows: {len(rows)}')
if not rows:
    sys.exit(0)

pre = [r['preprocessMs'] for r in rows]
adm = [r['admissionMs'] for r in rows]
tot = [r['totalToAdmissionMs'] for r in rows]

print('preprocess (T0->T1):    ', stats(pre))
print('admission  (T1->T2):    ', stats(adm))
print('total-to-admission:     ', stats(tot))

# optional: correlate with client bench json if provided
if len(sys.argv) > 1:
    client = json.load(open(sys.argv[1]))
    cms = [x['ms'] for x in client if x.get('status') == 200]
    print('client round-trip:      ', stats(cms))
    n = min(len(cms), len(tot))
    if n:
        resid = [cms[i] - tot[i] for i in range(n)]
        print('residual (client - server-to-admission):', stats(resid))
