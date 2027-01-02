import subprocess, base64

def wsl_read(path):
    r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'cat', path], capture_output=True, timeout=120)
    return r.stdout.decode('utf-8', errors='replace')

def wsl_write(path, content):
    b64 = base64.b64encode(content.encode()).decode()
    p1 = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'tee', '/tmp/payload.b64'],
                        input=b64.encode(), capture_output=True, timeout=120)
    if p1.returncode != 0:
        return False
    p2 = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c',
                         'base64 -d /tmp/payload.b64 > ' + path],
                        capture_output=True, timeout=120)
    return p2.returncode == 0

path = '/root/n8n-lab/node_modules/n8n/dist/active-executions.js'
src = wsl_read(path)

# __twAr0 must be function-scoped like __twAr1 — change const to var
old = """                    const __twAr0 = process.hrtime.bigint();"""
new = """                    var __twAr0 = process.hrtime.bigint();"""
count = src.count(old)
print('const __twAr0 occurrences:', count)
src = src.replace(old, new)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
