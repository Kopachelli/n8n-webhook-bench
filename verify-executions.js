// verify-executions.js — post-test functional correctness check.
// After deadlock-test: did the probe executions actually RUN, or just ACK fast?
// Queries the n8n REST API for recent executions and reports status counts.
//
// Usage: node verify-executions.js [baseUrl] [--email x] [--password y]
// Zero dependencies. Node 18+.

const BASE = process.argv[2] || 'http://localhost:5678';
const argVal = (flag, dflt) => {
  const i = process.argv.indexOf(flag);
  return i >= 0 ? process.argv[i + 1] : dflt;
};
const EMAIL = argVal('--email', 'bench@example.com');
const PASSWORD = argVal('--password', 'BenchMeasure123!');

let cookie = null;
async function req(path, method = 'GET', body = null) {
  const headers = { 'Content-Type': 'application/json' };
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, {
    method, headers, body: body ? JSON.stringify(body) : undefined
  });
  const setCookie = res.headers.get('set-cookie');
  if (setCookie && setCookie.includes('n8n-auth')) cookie = setCookie.split(';')[0];
  return { status: res.status, data: await res.json().catch(() => null) };
}

(async () => {
  let login = await req('/rest/login', 'POST', { emailOrLdapLoginId: EMAIL, password: PASSWORD });
  if (login.status !== 200) login = await req('/rest/login', 'POST', { email: EMAIL, password: PASSWORD });
  if (login.status !== 200) throw new Error('login failed: ' + login.status);

  const r = await req('/rest/executions?limit=30');
  const list = r.data?.data?.results || r.data?.data || [];
  if (!Array.isArray(list) || list.length === 0) {
    console.log('no executions found — check API shape');
    console.log('raw:', JSON.stringify(r.data)?.slice(0, 300));
    return;
  }
  const counts = {};
  const recent = [];
  for (const ex of list) {
    const st = ex.status || 'unknown';
    counts[st] = (counts[st] || 0) + 1;
    recent.push(`${ex.id}: ${st} (${ex.mode || '?'}, started ${ex.startedAt?.slice(11, 19) || '?'})`);
  }
  console.log(`last ${list.length} executions on ${BASE}:`);
  console.log('  status counts:', JSON.stringify(counts));
  console.log('  recent:', recent.slice(0, 8).join(' | '));
  const bad = Object.keys(counts).filter(s => !['success', 'running', 'waiting'].includes(s));
  console.log(bad.length === 0
    ? '\nverdict: all completed executions succeeded — ACK decoupling did not break execution'
    : `\nverdict: unexpected statuses present: ${bad.join(', ')} — investigate`);
})();
