// deadlock-test.js — reproduction harness for n8n issue #29726.
//
// The claim under test: a webhook in `onReceived` response mode should
// acknowledge when the request is RECEIVED. If the production concurrency
// limit is saturated, does the ACK still return immediately — or does it
// wait for execution capacity?
//
// Method:
//   1. Warm up and measure the echo webhook with capacity free (baseline).
//   2. Fire N saturating requests at the slow workflow — each occupies an
//      execution slot for `windowMs` (set N = your concurrency limit).
//   3. Fire echo probes at fixed offsets through the saturation window.
//      Probes are independent: each fires at its scheduled time even if
//      earlier probes are still blocked. That is the point of the test —
//      a blocked probe must not delay the next measurement.
//   4. Report for every probe: when it fired, when it returned, how long
//      it took. An onReceived ACK that returns only when a slot frees is
//      the reproduction.
//
// Prereqs:
//   - n8n running with N8N_CONCURRENCY_PRODUCTION_LIMIT=2 (or your choice)
//   - provision.js completed (echo + slow workflows active)
//   - baseline-server.js running (the slow workflow calls it)
//
// Usage:
//   node deadlock-test.js [baseUrl] [saturationCount] [windowMs]
//
//   node deadlock-test.js http://localhost:5678 2 8000
//
// Zero dependencies. Node 18+.

const { performance } = require('perf_hooks');

const BASE = process.argv[2] || 'http://localhost:5678';
const SATURATION = parseInt(process.argv[3] || '2', 10);
const WINDOW = parseInt(process.argv[4] || '8000', 10);

const ECHO = `${BASE}/webhook/bench-echo`;
const SLOW = `${BASE}/webhook/bench-slow`;

async function hit(url) {
  const t0 = performance.now();
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}'
    });
    await res.text();
    return { start: t0, end: performance.now(), ms: performance.now() - t0, status: res.status };
  } catch (e) {
    return { start: t0, end: performance.now(), ms: performance.now() - t0, status: 0, err: e.message };
  }
}

const sleep = ms => new Promise(r => setTimeout(r, ms));
const rel = (t, T0) => +((t - T0) / 1000).toFixed(2);

(async () => {
  console.log(`deadlock reproduction against ${BASE}`);
  console.log(`saturation: ${SATURATION} x ${WINDOW}ms executions\n`);

  // phase 1 — warmup (runner spin-up cost lives here, discard)
  console.log('warmup...');
  for (let i = 0; i < 6; i++) await hit(ECHO);

  // phase 2 — pre-saturation baseline
  const pre = [];
  for (let i = 0; i < 4; i++) pre.push((await hit(ECHO)).ms);
  console.log(`pre-saturation echo latencies: ${pre.map(x => x.toFixed(0)).join(' ')}ms\n`);

  // phase 3 — saturate: N slow executions, slots fill for WINDOW ms
  const T0 = performance.now();
  console.log(`T=0: firing ${SATURATION}x slow — execution slots fill`);
  const slowPromises = Array.from({ length: SATURATION }, () => hit(SLOW));

  // phase 4 — independent probes at fixed offsets, before/during/after the window
  const offsets = [500, 1500, 3000, 5000, 7000, WINDOW + 500, WINDOW + 1500];
  const probes = offsets.map(offsetMs =>
    sleep(offsetMs - (performance.now() - T0)).then(async () => {
      const r = await hit(ECHO);
      return {
        firedAt: rel(r.start, T0),
        returnedAt: rel(r.end, T0),
        ms: +r.ms.toFixed(0),
        status: r.status
      };
    })
  );

  const results = await Promise.all(probes);
  const slows = await Promise.all(slowPromises);

  console.log('\nprobe results (fired -> returned, duration):');
  for (const p of results) {
    const blocked = p.ms > 1000 ? '  <-- BLOCKED' : '';
    console.log(`  echo @${p.firedAt}s -> back @${p.returnedAt}s   ${p.ms}ms  status:${p.status}${blocked}`);
  }
  console.log(`\nsaturating slow ACKs: ${slows.map(s => s.ms.toFixed(0) + 'ms').join(' / ')}` +
    '  (fast because slots were free when they arrived)');

  const blockedCount = results.filter(p => p.ms > 1000).length;
  console.log(`\nverdict: ${blockedCount > 0
    ? `REPRODUCED — ${blockedCount} onReceived probe(s) blocked >1s behind unrelated executions`
    : 'no blocking observed — ACKs returned promptly despite saturation'}`);
})();
