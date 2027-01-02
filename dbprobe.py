import subprocess, base64

js = r'''
const sqlite3 = require('/root/n8n-lab/node_modules/sqlite3');
const db = new sqlite3.Database('/root/n8n-lab/data/.n8n/database.sqlite', sqlite3.OPEN_READONLY);
db.all("SELECT email, length(password) as pwlen, disabled FROM user", (e, rows) => {
  if (e) { console.log('user-err', e.message); }
  else console.log('users:', JSON.stringify(rows));
  db.all("SELECT id, name, active, activeVersionId IS NOT NULL as hasActiveVersion FROM workflow_entity", (e2, rows2) => {
    if (e2) {
      db.all("SELECT id, name, active FROM workflow_entity", (e3, rows3) => {
        console.log('workflows:', JSON.stringify(rows3));
        db.close();
      });
    } else {
      console.log('workflows:', JSON.stringify(rows2));
      db.close();
    }
  });
});
'''
b64 = base64.b64encode(js.encode()).decode()
cmd = f"echo {b64} | base64 -d > /tmp/dbprobe.js && /root/n8n-lab/node-runtime/bin/node /tmp/dbprobe.js"
r = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', 'bash', '-c', cmd], capture_output=True, text=True, timeout=120)
print(r.stdout, r.stderr[:300])
