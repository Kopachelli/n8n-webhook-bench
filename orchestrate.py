import subprocess, time, json, re, sys

def sh(cmd, timeout=120):
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c', cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.stdout, r.stderr

def wait_ready(limit=200):
    for i in range(limit // 4):
        out, _ = sh("curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://localhost:5678/healthz", timeout=30)
        if out.strip() == '200':
            print(f'healthz 200 after ~{i*4}s')
            return True
        time.sleep(4)
    print('never became ready')
    return False

def runner_cpu():
    out, _ = sh("pid=$(pgrep -f 'task-runner' | head -1); echo pid=$pid; if [ -n \"$pid\" ]; then awk '{print $14+$15}' /proc/$pid/stat 2>/dev/null; fi", timeout=30)
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    pid = None
    cpu = None
    for l in lines:
        if l.startswith('pid=') and l[4:].isdigit():
            pid = l[4:]
        elif l.isdigit():
            cpu = int(l)
    return pid, cpu

if not wait_ready():
    sys.exit(1)

# warm probe + registration settle
sh("curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d '{}' --max-time 10 http://localhost:5678/webhook/bench-echo", timeout=30)
time.sleep(2)
sh("curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d '{}' --max-time 10 http://localhost:5678/webhook/bench-echo", timeout=30)
time.sleep(1)

# clear logs AFTER warmup so rows align with the measured series; bench.js does its own
# 3-hit warmup internally, which we skip at analysis time as before
sh('rm -f /root/n8n-lab/timing-log.jsonl /root/n8n-lab/timing-runner.jsonl', timeout=30)

pid, cpu0 = runner_cpu()
print(f'runner pid={pid} cpu-ticks-start={cpu0}')

out, err = sh("/root/n8n-lab/node-runtime/bin/node /tmp/bench.js http://localhost:5678/webhook/bench-echo 60 1 300", timeout=180)
print(out[:900])

pid2, cpu1 = runner_cpu()
print(f'runner cpu-ticks-end={cpu1}')
if cpu0 is not None and cpu1 is not None:
    delta_ticks = cpu1 - cpu0
    print(f'runner CPU consumed during series: {delta_ticks} ticks = {delta_ticks/100.0:.2f} cpu-seconds over 60 requests = {delta_ticks/100.0/60*1000:.1f} cpu-ms per request')

# pull the logs to F:
for name in ['timing-log.jsonl', 'timing-runner.jsonl']:
    content, _ = sh('cat /root/n8n-lab/' + name + ' 2>/dev/null', timeout=30)
    with open('F:/n8n-webhook-bench/results/' + name, 'w') as f:
        f.write(content)
    rows = len([l for l in content.splitlines() if l.strip()])
    print(f'{name}: {rows} rows pulled')
