// bench.js — webhook latency measurement client.
// Measures round-trip latency distribution against any HTTP endpoint.
//
// Usage:
//   node bench.js <url> [count] [concurrency] [gapMs]
//
//   url          target endpoint (POST with small JSON body)
//   count        total requests (default 100)
//   concurrency  parallel workers (default 1)
//   gapMs        delay between requests per worker (default 0 = back-to-back)
//
// Examples:
//   node bench.js http://localhost:5999/echo 100 1 300   control, sparse traffic
//   node bench.js http://localhost:5678/webhook/bench-echo 100 10 0   n8n under load
//
// Zero dependencies. Node 18+.

const { performance } = require('perf_hooks');

const [target, count = '100', concurrency = '1', gapMs = '0'] = process.argv.slice(2);

if (!target) {
  console.error('usage: node bench.js <url> [count] [concurrency] [gapMs]');
  process.exit(1);
}

const N = parseInt(count, 10);
const C = parseInt(concurrency, 10);
const GAP = parseInt(gapMs, 10);

async function oneRequest() {
  const t0 = performance.now();
  try {
    const res = await fetch(target, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bench: true })
    });
    await res.text();
    return { ms: performance.now() - t0, status: res.status };
  } catch (e) {
    return { ms: performance.now() - t0, status: 0, err: e.message };
  }
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

function stats(arr) {
  const s = [...arr].sort((a, b) => a - b);
  const q = p => s[Math.min(s.length - 1, Math.floor(s.length * p))];
  return {
    n: s.length,
    min: +s[0].toFixed(1),
    p50: +q(0.5).toFixed(1),
    p90: +q(0.9).toFixed(1),
    p95: +q(0.95).toFixed(1),
    p99: +q(0.99).toFixed(1),
    max: +s[s.length - 1].toFixed(1),
    mean: +(s.reduce((a, b) => a + b, 0) / s.length).toFixed(1)
  };
}

async function worker(id, results) {
  while (true) {
    const idx = results.issued++;
    if (idx >= N) return;
    const r = await oneRequest();
    results.series.push(r.ms);
    results.statuses[r.status] = (results.statuses[r.status] || 0) + 1;
    if (r.err) results.errors.push(r.err);
    if (GAP > 0) await sleep(GAP);
  }
}

(async () => {
  console.log(`bench: ${target}`);
  console.log(`  ${N} requests, concurrency ${C}, gap ${GAP}ms`);

  // warmup — first hits on n8n pay runner/JIT spin-up cost, discard them
  for (let i = 0; i < 3; i++) await oneRequest();

  const results = { issued: 0, series: [], statuses: {}, errors: [] };
  const t0 = performance.now();
  await Promise.all(Array.from({ length: C }, (_, i) => worker(i, results)));
  const wall = performance.now() - t0;

  const st = stats(results.series);
  console.log(`\nresults (${st.n} requests, wall ${(wall / 1000).toFixed(1)}s):`);
  console.log(`  min ${st.min}  p50 ${st.p50}  p90 ${st.p90}  p95 ${st.p95}  p99 ${st.p99}  max ${st.max}  mean ${st.mean}  (ms)`);
  console.log(`  status counts: ${JSON.stringify(results.statuses)}`);
  if (results.errors.length) {
    console.log(`  errors (${results.errors.length}): ${results.errors[0]}`);
  }
  console.log(`\nraw series (ms, first 60):`);
  console.log('  ' + results.series.slice(0, 60).map(x => x.toFixed(0)).join(' '));

  // bimodal/oscillation detector — alternating high-low pattern shows in diff sign flips
  const diffs = results.series.slice(1).map((v, i) => v - results.series[i]);
  const flips = diffs.slice(1).filter((d, i) => Math.sign(d) !== Math.sign(diffs[i])).length;
  if (C === 1 && diffs.length > 10) {
    console.log(`\noscillation check: ${flips}/${diffs.length - 1} sign flips in successive diffs` +
      (flips > (diffs.length - 1) * 0.8 ? '  <-- strong alternating pattern' : ''));
  }
})();
