// provision.js — create and activate the bench workflows in a running n8n.
//
// What it does:
//   1. Authenticates — API key if N8N_API_KEY is set, otherwise the
//      owner-account cookie flow (creates the owner on first boot).
//   2. Creates the echo and slow bench workflows (skips any that exist).
//   3. Activates them (version-aware, works with the v2 publish system).
//   4. Verifies both webhook endpoints respond.
//
// Usage:
//   node provision.js [baseUrl] [--email x] [--password y]
//
//   node provision.js http://localhost:5678
//   N8N_API_KEY=xxx node provision.js http://localhost:5678
//
// Defaults for the cookie flow: bench@example.com / BenchMeasure123!
// (this is a measurement lab account — use throwaway credentials)
//
// Zero dependencies. Node 18+.

const { readFileSync } = require('fs');
const { join } = require('path');

const HERE = __dirname;
const BASE = process.argv[2] || 'http://localhost:5678';
const argVal = (flag, dflt) => {
  const i = process.argv.indexOf(flag);
  return i >= 0 ? process.argv[i + 1] : dflt;
};
const EMAIL = argVal('--email', 'bench@example.com');
const PASSWORD = argVal('--password', 'BenchMeasure123!');
const BASELINE_URL = process.env.BASELINE_URL || 'http://127.0.0.1:5999/slow';

const apiKey = process.env.N8N_API_KEY;
let cookie = null;

async function req(path, method = 'GET', body = null, usePublicApi = false) {
  const headers = { 'Content-Type': 'application/json' };
  if (apiKey) headers['X-N8N-API-KEY'] = apiKey;
  else if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined
  });
  const setCookie = res.headers.get('set-cookie');
  if (setCookie && setCookie.includes('n8n-auth')) {
    cookie = setCookie.split(';')[0];
  }
  const data = await res.json().catch(() => null);
  return { status: res.status, data };
}

function loadWorkflow(file) {
  const wf = JSON.parse(readFileSync(join(HERE, 'workflows', file), 'utf8'));
  if (file === 'slow.json') {
    const httpNode = wf.nodes.find(n => n.type === 'n8n-nodes-base.httpRequest');
    if (httpNode) httpNode.parameters.url = BASELINE_URL;
  }
  delete wf.active; // activation is a separate step; some versions reject the field
  return wf;
}

async function ensureAuth() {
  if (apiKey) {
    console.log('auth: using N8N_API_KEY (public API)');
    return 'apikey';
  }
  // try login first — owner may already exist
  // v2 expects emailOrLdapLoginId; v1 accepted email — try v2 shape, fall back
  let login = await req('/rest/login', 'POST', { emailOrLdapLoginId: EMAIL, password: PASSWORD });
  if (login.status !== 200) {
    login = await req('/rest/login', 'POST', { email: EMAIL, password: PASSWORD });
  }
  if (login.status === 200) {
    console.log(`auth: logged in as ${EMAIL}`);
    return 'cookie';
  }
  // first boot — create the owner account
  const setup = await req('/rest/owner/setup', 'POST', {
    email: EMAIL, firstName: 'Bench', lastName: 'Measure', password: PASSWORD
  });
  if (setup.status === 200 || setup.status === 201) {
    console.log(`auth: owner account created (${EMAIL})`);
    return 'cookie';
  }
  throw new Error(`auth failed — login ${login.status}, setup ${setup.status}: ${JSON.stringify(setup.data)?.slice(0, 200)}`);
}

async function listWorkflows(mode) {
  const path = mode === 'apikey' ? '/api/v1/workflows' : '/rest/workflows';
  const r = await req(path);
  return r.data?.data || r.data || [];
}

async function createWorkflow(mode, wf) {
  const path = mode === 'apikey' ? '/api/v1/workflows' : '/rest/workflows';
  const r = await req(path, 'POST', wf);
  const w = r.data?.data || r.data;
  if (!w?.id) throw new Error(`create ${wf.name} failed (${r.status}): ${JSON.stringify(r.data)?.slice(0, 200)}`);
  return w;
}

async function activate(mode, id) {
  if (mode === 'apikey') {
    const r = await req(`/api/v1/workflows/${id}/activate`, 'POST');
    return r.status;
  }
  const detail = await req('/rest/workflows/' + id);
  const w = detail.data?.data || detail.data;
  if (!w?.versionId) throw new Error(`no versionId for workflow ${id}`);
  const r = await req(`/rest/workflows/${id}/activate`, 'POST', { versionId: w.versionId });
  return r.status;
}

async function verifyEndpoint(path) {
  try {
    const res = await fetch(`${BASE}/webhook/${path}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
    });
    return res.status;
  } catch {
    return 0;
  }
}

(async () => {
  console.log(`provisioning ${BASE}\n`);
  const mode = await ensureAuth();

  const existing = await listWorkflows(mode);
  const byName = new Map((Array.isArray(existing) ? existing : []).map(w => [w.name, w]));

  for (const file of ['echo.json', 'slow.json']) {
    const wf = loadWorkflow(file);
    let rec = byName.get(wf.name);
    if (rec) {
      console.log(`${wf.name}: exists (id=${rec.id}) — ensuring active`);
    } else {
      rec = await createWorkflow(mode, wf);
      console.log(`${wf.name}: created (id=${rec.id})`);
    }
    if (!rec.active) {
      const st = await activate(mode, rec.id);
      console.log(`  activate -> ${st}`);
    }
  }

  console.log('\nverifying webhook endpoints (first hit pays runner spin-up, can be slow):');
  for (const path of ['bench-echo', 'bench-slow']) {
    const st = await verifyEndpoint(path);
    console.log(`  /webhook/${path} -> ${st}${st === 200 ? ' OK' : '  <-- NOT READY (check activation)'}`);
  }
  console.log('\ndone. Measure with:');
  console.log(`  node bench.js ${BASE}/webhook/bench-echo 100 1 300`);
})();
