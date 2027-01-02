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
if '__twR0' in src:
    print('already patched')
    raise SystemExit

LOG = "require('fs').appendFileSync('/root/n8n-lab/timing-runner.jsonl', "

# --- hook 1: run() entry ---
a1 = '''    async run(data, loadStaticData, realtime, existingExecution, responsePromise) {
        if (this.engineV2Dispatcher.routesToEngineV2(data, existingExecution)) {'''
n1 = '''    async run(data, loadStaticData, realtime, existingExecution, responsePromise) {
        const __twR0 = process.hrtime.bigint();
        if (this.engineV2Dispatcher.routesToEngineV2(data, existingExecution)) {'''
assert a1 in src, 'anchor1 missing'
src = src.replace(a1, n1)

# --- hook 2: after activeExecutions.add ---
a2 = '''        const executionId = await this.activeExecutions.add(data, existingExecution);
        if (establishContextError) {'''
n2 = '''        const executionId = await this.activeExecutions.add(data, existingExecution);
        const __twR1 = process.hrtime.bigint();
        if (establishContextError) {'''
assert a2 in src, 'anchor2 missing'
src = src.replace(a2, n2)

# --- hook 3: after runMainProcess resolves + write row ---
a3 = '''            else {
                await this.runMainProcess(executionId, data, shouldReloadStaticData, existingExecution, executionWorkflow);
            }'''
n3 = '''            else {
                await this.runMainProcess(executionId, data, shouldReloadStaticData, existingExecution, executionWorkflow);
            }
            try {
                const __twR2 = process.hrtime.bigint();
                ''' + LOG + '''JSON.stringify({ executionId, stage: 'run',
                    preflightMs: Number(__twR1 - __twR0) / 1e6,
                    mainProcessMs: Number(__twR2 - __twR1) / 1e6,
                    t: Date.now() }) + '\\n');
            } catch {}'''
assert a3 in src, 'anchor3 missing'
src = src.replace(a3, n3)

# --- hook 4: runMainProcess entry ---
a4 = '''    async runMainProcess(executionId, data, loadStaticData, existingExecution, executionWorkflow) {
        const workflowId = data.workflowData.id;'''
n4 = '''    async runMainProcess(executionId, data, loadStaticData, existingExecution, executionWorkflow) {
        const __twM0 = process.hrtime.bigint();
        const workflowId = data.workflowData.id;'''
assert a4 in src, 'anchor4 missing'
src = src.replace(a4, n4)

# --- hook 5: after getBase additionalData built (anchor: restartExecutionId assignment) ---
a5 = '''        additionalData.restartExecutionId = existingExecution?.executionId;'''
n5 = '''        const __twM1 = process.hrtime.bigint();
        additionalData.restartExecutionId = existingExecution?.executionId;'''
assert a5 in src, 'anchor5 missing'
src = src.replace(a5, n5)

# --- hook 6: after setRunning DB write ---
a6 = '''        await this.executionRepository.setRunning(executionId);
        try {'''
n6 = '''        await this.executionRepository.setRunning(executionId);
        const __twM2 = process.hrtime.bigint();
        try {'''
assert a6 in src, 'anchor6 missing'
src = src.replace(a6, n6)

# --- hook 7: after dispatch initiation + write row ---
a7 = '''            this.activeExecutions.attachWorkflowExecution(executionId, workflowExecution);'''
n7 = '''            try {
                const __twM3 = process.hrtime.bigint();
                ''' + LOG + '''JSON.stringify({ executionId, stage: 'main',
                    contextMs: Number(__twM1 - __twM0) / 1e6,
                    dbAndHooksMs: Number(__twM2 - __twM1) / 1e6,
                    dispatchMs: Number(__twM3 - __twM2) / 1e6,
                    t: Date.now() }) + '\\n');
            } catch {}
            this.activeExecutions.attachWorkflowExecution(executionId, workflowExecution);'''
assert a7 in src, 'anchor7 missing'
src = src.replace(a7, n7)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
