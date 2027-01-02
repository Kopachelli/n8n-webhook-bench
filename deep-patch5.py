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
if 'probe-before-regular' in src:
    print('already patched')
    raise SystemExit

# probe right before the mode check — mode value + arrival evidence
old = """                if (this.executionsConfig.mode === 'regular') {
                    const __twAs0 = process.hrtime.bigint();"""
new = """                try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'probe-before-regular mode=' + (this.executionsConfig && this.executionsConfig.mode) + '\\n'); } catch {}
                if (this.executionsConfig.mode === 'regular') {
                    const __twAs0 = process.hrtime.bigint();"""
assert old in src, 'anchor1 missing'
src = src.replace(old, new, 1)

# probe inside the branch before the write try
old2 = """                    try {
                        const __twCatchLog = 'write-reached';"""
new2 = """                    try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'probe-inside-regular\\n'); } catch {}
                    try {
                        const __twCatchLog = 'write-reached';"""
assert old2 in src, 'anchor2 missing'
src = src.replace(old2, new2, 1)

# fix the buggy catch — no reference to try-scoped const
old3 = """                    } catch (e) { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'add-hook: ' + (e && e.message) + ' | mode=' + (this.executionsConfig && this.executionsConfig.mode) + ' | ' + __twCatchLog + '\\n'); }"""
new3 = """                    } catch (e) { try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'add-hook-err: ' + (e && e.message) + '\\n'); } catch {} }"""
assert old3 in src, 'anchor3 missing'
src = src.replace(old3, new3, 1)

# probe right after the create() await — does control survive it
old4 = """                const __twA1 = process.hrtime.bigint();"""
new4 = """                const __twA1 = process.hrtime.bigint();
                try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'probe-after-create\\n'); } catch {}"""
assert old4 in src, 'anchor4 missing'
src = src.replace(old4, new4, 1)

# probe after reserve
old5 = """                    var __twAr1 = process.hrtime.bigint();
                }
                try { require"""
if old5 in src:
    pass
# simpler — probe after the reserve closing brace via the recordStarter line region instead
old6 = """                await this.unsavedManualExecutionService.recordStarter(executionId, executionData);"""
new6 = """                await this.unsavedManualExecutionService.recordStarter(executionId, executionData);
                try { require('fs').appendFileSync('/root/n8n-lab/hook-errors.log', 'probe-after-starter\\n'); } catch {}"""
assert old6 in src, 'anchor6 missing'
src = src.replace(old6, new6, 1)

ok = wsl_write(path, src)
print('written:', ok)
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '/root/n8n-lab/node-runtime/bin/node',
                    '--check', path], capture_output=True, text=True, timeout=120)
print('node-check:', 'OK' if r.returncode == 0 else r.stderr[:300])
