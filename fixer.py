import subprocess, base64, sys

def wsl_read(path):
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'cat', path], capture_output=True, timeout=120)
    return r.stdout.decode('utf-8', errors='replace')

def wsl_write(path, content):
    # base64 transport: write payload to a temp file first (base64 alphabet has no
    # backslashes, so it survives the wsl stdin bridge), then decode inside wsl
    b64 = base64.b64encode(content.encode()).decode()
    p1 = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'tee', '/tmp/payload.b64'],
                        input=b64.encode(), capture_output=True, timeout=120)
    if p1.returncode != 0:
        return False
    p2 = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c',
                         f'base64 -d /tmp/payload.b64 > {path}'],
                        capture_output=True, timeout=120)
    return p2.returncode == 0

path = '/root/n8n-lab/node_modules/n8n/dist/webhooks/webhook-helpers.js'
src = wsl_read(path)
broken = "}) + '\n');"
fixed = "}) + '\\n');"
print('broken present:', broken in src)
print('fixed chars check:', [c for c in fixed[-6:]])
if broken in src:
    src = src.replace(broken, fixed)
    ok = wsl_write(path, src)
    print('written:', ok)
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                        '--check', path], capture_output=True, text=True, timeout=120)
    print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
