import subprocess, base64

script = r'''#!/bin/bash
rm -f /root/n8n-lab/hook-errors.log
for i in $(seq 1 24); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://localhost:5678/healthz 2>/dev/null)
  if [ "$code" = "200" ]; then echo "up at check $i"; break; fi
  sleep 5
done
for j in 1 2; do
  curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d '{}' --max-time 10 http://localhost:5678/webhook/bench-echo
  sleep 1
done
sleep 1
echo ---HOOK-LOG---
cat /root/n8n-lab/hook-errors.log 2>/dev/null | head -16
echo ---ADD-ROWS---
grep -c 'stage.:.add' /root/n8n-lab/timing-runner.jsonl 2>/dev/null
grep 'stage.:.add' /root/n8n-lab/timing-runner.jsonl 2>/dev/null | tail -1
'''
b64 = base64.b64encode(script.encode()).decode()
cmd = f"echo {b64} | base64 -d > /tmp/probe-cycle.sh && bash /tmp/probe-cycle.sh"
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c', cmd], capture_output=True, text=True, timeout=300)
print(r.stdout)
if r.stderr:
    print('stderr:', r.stderr[:200])
