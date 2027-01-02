// activate.js — ensure bench workflows are active after an n8n restart.
// Usage: node activate.js [base]
const BASE = process.argv[2] || 'http://localhost:5678';
const EMAIL = 'bench@example.com';
const PASSWORD = 'BenchMeasure123!';
let cookie = null;

async function req(path, method = 'GET', body = null) {
  const headers = { 'Content-Type': 'application/json' };
  if (cookie) headers['Cookie'] = cookie;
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

(async () => {
  let login = await req('/rest/login', 'POST', { emailOrLdapLoginId: EMAIL, password: PASSWORD });
  if (login.status !== 200) login = await req('/rest/login', 'POST', { email: EMAIL, password: PASSWORD });
  if (login.status !== 200) throw new Error('login failed: ' + login.status);
  console.log('logged in');

  const list = await req('/rest/workflows');
  const wfs = list.data?.data || list.data || [];
  console.log('workflows:', wfs.map(w => `${w.name}(${w.id}) active=${w.active}`).join('  '));

  for (const wf of wfs) {
    if (wf.active) continue;
    const act = await req(`/rest/workflows/${wf.id}/activate`, 'POST');
    if (act.status === 200) {
      console.log(`activated ${wf.name} via /activate`);
      continue;
    }
    const patch = await req(`/rest/workflows/${wf.id}`, 'PATCH', { active: true });
    console.log(`${wf.name}: activate=${act.status} patch=${patch.status}`);
  }

  for (const probe of ['bench-echo']) {
    const t0 = Date.now();
    const r = await fetch(`${BASE}/webhook/${probe}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}'
    });
    console.log(`probe /webhook/${probe}: ${r.status} in ${Date.now() - t0}ms`);
  }
})().catch(e => { console.error(e.message); process.exit(1); });
