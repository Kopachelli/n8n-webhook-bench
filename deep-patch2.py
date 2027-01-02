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

path = '/root/n8n-lab/node_modules/n8n/dist/workflow-runner.js'
src = wsl_read(path)
if '__twP1' in src:
    print('already patched')
    raise SystemExit

# A: after establishContextForPersistence
a1 = '''        const establishContextError = await this.establishContextForPersistence(data);'''
n1 = a1 + '''
        const __twP1 = process.hrtime.bigint();'''
assert a1 in src, 'a1 missing'
src = src.replace(a1, n1)

# B: after the credentials check block (anchor: let executionWorkflow;)
a2 = '''        let executionWorkflow;'''
n2 = '''        const __twP2 = process.hrtime.bigint();
        let executionWorkflow;'''
assert a2 in src, 'a2 missing'
src = src.replace(a2, n2, 1)

# C: right before activeExecutions.add
a3 = '''        const executionId = await this.activeExecutions.add(data, existingExecution);
        const __twR1 = process.hrtime.bigint();'''
n3 = '''        const __twP3 = process.hrtime.bigint();
        const executionId = await this.activeExecutions.add(data, existingExecution);
        const __twR1 = process.hrtime.bigint();'''
assert a3 in src, 'a3 missing'
src = src.replace(a3, n3)

# extend the run-stage row with the four sub-segments
a4 = "JSON.stringify({ executionId, stage: 'run',"
n4 = ("JSON.stringify({ executionId, stage: 'run', "
      "establishMs: Number(__twP1 - __twR0) / 1e6, "
      "credsCheckMs: Number(__twP2 - __twP1) / 1e6, "
      "preExecuteMs: Number(__twP3 - __twP2) / 1e6, "
      "execInsertMs: Number(__twR1 - __twP3) / 1e6, ")
assert a4 in src, 'a4 missing'
src = src.replace(a4, n4, 1)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
