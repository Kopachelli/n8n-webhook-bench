"""decompose.py — wall-clock decomposition of n8n webhook ingestion.

Correlates client-series measurements with server-side hook rows.
The timing log contains 3 warmup rows followed by the 60 measured rows.
"""
import json, subprocess

CLIENT_SERIES = [219, 254, 229, 164, 169, 133, 159, 252, 154, 136, 119, 231, 148, 195,
                 223, 263, 212, 414, 165, 165, 263, 343, 172, 147, 197, 589, 148, 165,
                 260, 246, 289, 164, 211, 114, 222, 125, 231, 164, 219, 141, 319, 119,
                 119, 138, 133, 131, 133, 128, 140, 130, 149, 139, 147, 134, 131, 348,
                 144, 145, 144, 133]

def wsl_read(path):
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'cat', path], capture_output=True, timeout=60)
    return r.stdout.decode('utf-8', errors='replace')

def pct(values, p):
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)

def stats(name, values):
    print(f'{name:32s} p50 {pct(values, 50):7.1f}  p90 {pct(values, 90):7.1f}  p99 {pct(values, 99):7.1f}  mean {sum(values)/len(values):7.1f}')

raw = wsl_read('/root/n8n-lab/timing-log.jsonl')
rows = [json.loads(l) for l in raw.splitlines() if l.strip()]
measured = rows[3:]  # drop warmups
assert len(measured) == len(CLIENT_SERIES), f'row count {len(measured)} vs client {len(CLIENT_SERIES)}'

pre = [r['preprocessMs'] for r in measured]
adm = [r['admissionMs'] for r in measured]
srv = [r['totalToAdmissionMs'] for r in measured]
resid = [CLIENT_SERIES[i] - srv[i] for i in range(len(measured))]

print(f'n = {len(measured)} correlated request pairs (sequential probes, uncontended)\n')
stats('client round-trip total', [float(x) for x in CLIENT_SERIES])
stats('server: preprocess (T0->T1)', pre)
stats('server: admission (T1->T2)', adm)
stats('server: total-to-admission', srv)
stats('residual: post-admission+net', resid)

# share of total at p50-ish levels, using per-request means
mean_total = sum(CLIENT_SERIES) / len(CLIENT_SERIES)
mean_pre = sum(pre) / len(pre)
mean_adm = sum(adm) / len(adm)
mean_res = sum(resid) / len(resid)
print(f'\nmean decomposition of the {mean_total:.0f}ms webhook round-trip:')
print(f'  preprocess      {mean_pre:6.1f} ms  ({100*mean_pre/mean_total:.0f}%)  parse, workflow load, response eval')
print(f'  admission       {mean_adm:6.1f} ms  ({100*mean_adm/mean_total:.0f}%)  inside WorkflowRunner.run() until admitted')
print(f'  residual        {mean_res:6.1f} ms  ({100*mean_res/mean_total:.0f}%)  response write, execution completion path, network')

# correlation check: does admission track client total closely?
import statistics as st
pairs = list(zip(adm, CLIENT_SERIES))
mean_a, mean_c = st.mean(adm), st.mean(CLIENT_SERIES)
cov = sum((a - mean_a) * (c - mean_c) for a, c in pairs) / len(pairs)
corr = cov / (st.stdev(adm) * st.stdev(CLIENT_SERIES))
print(f'\npearson corr(admission, client total) = {corr:.2f}')
