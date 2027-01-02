import subprocess, base64

js = r'''
const sqlite3 = require('/root/n8n-lab/node_modules/sqlite3');
const db = new sqlite3.Database('/root/n8n-lab/data/.n8n/database.sqlite', sqlite3.OPEN_READONLY);
db.get("SELECT nodes FROM workflow_entity WHERE id='DHWbgMrXRnGLZaWv'", (e, row) => {
  if (e) { console.log('err', e.message); db.close(); return; }
  const nodes = JSON.parse(row.nodes);
  for (const n of nodes) {
    if (n.type && n.type.includes('webhook')) {
      console.log('webhook node:', JSON.stringify({ path: n.parameters?.path, method: n.parameters?.httpMethod, responseMode: n.parameters?.responseMode }));
    }
  }
  db.close();
});
'''
b64 = base64.b64encode(js.encode()).decode()
cmd = f"echo {b64} | base64 -d > /tmp/dbprobe2.js && /root/n8n-lab/node-runtime/bin/node /tmp/dbprobe2.js"
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c', cmd], capture_output=True, text=True, timeout=120)
print(r.stdout, r.stderr[:300])
