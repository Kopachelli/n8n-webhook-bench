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
if '__twCatchLog' in src:
    print('already patched')
    raise SystemExit

# expose the silent catch — write the error message to a debug file
old = """                    } catch {}"""
new = """                    } catch (e) { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'add-hook: ' + (e && e.message) + ' | mode=' + (this.executionsConfig && this.executionsConfig.mode) + ' | ' + __twCatchLog + '\\n'); }"""
assert old in src, 'catch anchor missing'
src = src.replace(old, new, 1)

# add a probe marker string constant at the top of the write block so the catch can reference it
old2 = """                    try {
                        const __twA3 = process.hrtime.bigint();"""
new2 = """                    try {
                        const __twCatchLog = 'write-reached';
                        const __twA3 = process.hrtime.bigint();"""
assert old2 in src, 'try anchor missing'
src = src.replace(old2, new2, 1)

# also: unconditional marker at the TOP of add() proving the function runs and which branch
old3 = """        const __twA0 = process.hrtime.bigint();"""
new3 = """        const __twA0 = process.hrtime.bigint();
        try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'add-called existing=' + (existingExecution !== undefined) + '\\n'); } catch {}"""
assert old3 in src, 'entry anchor missing'
src = src.replace(old3, new3, 1)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
