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
if '__twA0' in src:
    print('already patched')
    raise SystemExit

LOG = "require('fs').appendFileSync('/root/n8n-lab/timing-runner.jsonl', "

# entry of add()
a1 = '''    async add(executionData, existingExecution) {
        let executionStatus = existingExecution ? 'running' : 'new';'''
n1 = '''    async add(executionData, existingExecution) {
        const __twA0 = process.hrtime.bigint();
        let executionStatus = existingExecution ? 'running' : 'new';'''
assert a1 in src, 'a1 missing'
src = src.replace(a1, n1)

# mark right after create() — same block scope
a2 = '''                executionId = await this.executionPersistence.create(fullExecutionData, {}, { source: executionData.source });'''
n2 = a2 + '''
                const __twA1 = process.hrtime.bigint();'''
assert a2 in src, 'a2 missing'
src = src.replace(a2, n2)

# wrap reserve with marks — same block scope
a3 = '''                    await capacityReservation.reserve({ mode, executionId });'''
n3 = '''                    const __twAr0 = process.hrtime.bigint();
                    await capacityReservation.reserve({ mode, executionId });
                    var __twAr1 = process.hrtime.bigint();'''
assert a3 in src, 'a3 missing'
src = src.replace(a3, n3)

# write the row after setRunning inside the regular-mode branch — same block scope chain
a4 = '''                if (this.executionsConfig.mode === 'regular') {
                    await this.executionRepository.setRunning(executionId);'''
n4 = '''                if (this.executionsConfig.mode === 'regular') {
                    const __twAs0 = process.hrtime.bigint();
                    await this.executionRepository.setRunning(executionId);
                    try {
                        const __twA3 = process.hrtime.bigint();
                        ''' + LOG + '''JSON.stringify({ executionId, stage: 'add',
                            createMs: Number(__twA1 - __twA0) / 1e6,
                            reserveMs: typeof __twAr1 !== 'undefined' ? Number(__twAr1 - __twAr0) / 1e6 : -1,
                            setRunningInAddMs: Number(__twA3 - __twAs0) / 1e6,
                            t: Date.now() }) + '\\n');
                    } catch {}'''
assert a4 in src, 'a4 missing'
src = src.replace(a4, n4, 1)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
