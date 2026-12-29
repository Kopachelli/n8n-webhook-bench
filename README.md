# n8n-webhook-bench

Measurement harness for n8n webhook ingestion latency.

I run n8n in production and my workflows felt slow at the trigger. Not slow in the
logic — slow before the logic even starts. So I built a small rig and measured what
n8n actually does with a webhook, end to end, on controlled hardware.

This repo is that rig. Three scripts, zero dependencies, Node 18+.

## What it measures

Two things:

1. **Baseline ingestion cost.** What does it cost n8n to acknowledge a trivial
   webhook — one node, no logic, `responseMode: onReceived` — under different
   traffic shapes? Compared against a bare Node HTTP server on the same machine,
   so the overhead is isolated from the hardware.

2. **The concurrency-queue interaction** ([issue #29726](https://github.com/n8n-io/n8n/issues/29726)).
   When execution capacity is saturated, does an `onReceived` acknowledgement
   still return immediately — or does it wait for a slot? `deadlock-test.js`
   reproduces this exactly: it fills the slots with slow executions, then fires
   independent probes through the saturation window and reports when each one
   came back.

## Reference results

Measured on n8n 2.49.9, self-hosted, regular mode, SQLite, Node 24, Linux,
loopback only. Full data in [results/reference-v2.49.9.md](results/reference-v2.49.9.md).

**Ingestion cost, trivial webhook vs bare-Node control on the same machine:**

| traffic shape | bare Node | n8n 2.49.9 |
|---|---|---|
| sparse (300ms gaps) | ~4ms | 139ms p50 |
| back-to-back | ~4ms | 250ms p50 |
| 5 concurrent | — | 1018ms p50 |
| 10 concurrent | — | 2199ms p50 |

**Queue interaction** (`N8N_CONCURRENCY_PRODUCTION_LIMIT=2`, two 8-second
executions occupying both slots):

```
echo @0.5s -> back @9.23s   8735ms   <-- BLOCKED
echo @7.01s -> back @10.26s  3254ms   <-- BLOCKED
pre-saturation baseline:     ~180-350ms
```

The acknowledgement documented as "respond when the request is received" waited
for execution capacity — and the blocking outlasted the saturation window itself,
because the backed-up probes became queued executions draining serially.

## Quickstart

You need: Node 18+, a running n8n instance you can restart, 10 minutes.

```bash
# 1. start the control server (leave running)
node baseline-server.js

# 2. point n8n at it and provision the test workflows
node provision.js http://localhost:5678

# 3. measure baseline ingestion cost
node bench.js http://localhost:5999/echo 100 1 300          # control first!
node bench.js http://localhost:5678/webhook/bench-echo 100 1 300

# 4. restart n8n with a low concurrency limit
N8N_CONCURRENCY_PRODUCTION_LIMIT=2 n8n start

# 5. reproduce the queue blocking
node deadlock-test.js http://localhost:5678 2 8000
```

`provision.js` creates two workflows: `webhook-echo-bench` (one node, does
nothing) and `webhook-slow-saturator` (calls the control server's `/slow`
endpoint, which holds the execution open). It authenticates with
`N8N_API_KEY` if you set one, otherwise it uses the owner-account cookie flow
and can create the owner on a fresh instance.

## The tools

| script | job |
|---|---|
| `bench.js` | latency distribution client — p50/p90/p95/p99, raw series, oscillation detection |
| `baseline-server.js` | bare-Node control — instant `/echo`, delayable `/slow?ms=N` |
| `deadlock-test.js` | saturation reproduction — independent probes through the window |
| `provision.js` | workflow setup — create, activate, verify endpoints |

Every script prints its usage when run without arguments.

## How to read the numbers

- **Always measure the control first.** `bench.js` against
  `baseline-server.js` gives your machine's floor. If bare Node shows 4ms and
  n8n shows 140ms for the same trivial round-trip, the difference is what n8n
  costs — the hardware is not the excuse.
- **Sparse vs continuous traffic is the honest split.** A single isolated
  webhook is the best case. Real traffic arrives while prior executions
  finalize, and the cost under continuous traffic is the number production
  actually feels.
- **Linear growth with concurrency means serialization.** If 10 concurrent
  trivial webhooks take 10x the single-request time, the pipeline handles them
  one at a time — no amount of hardware fixes that.
- **First hits are expensive.** n8n spins up task runners lazily. The bench
  warms up before measuring, but expect the first seconds of any fresh boot to
  be outliers.

## What this does not measure

- **n8n Cloud networking.** These are loopback measurements of the software.
  Cloud adds network latency and multi-tenant effects on top — this rig
  isolates the software's own cost, which is the part that travels with you
  anywhere.
- **Queue mode / Postgres.** I measured the default self-hosted setup (regular
  mode, SQLite). Scaling mode with workers and a real database has different
  characteristics — if you run it, the rig works the same and I would like to
  see your numbers.
- **Editor/front-end latency.** This is the execution-path rig only.

## Contributing

If you run this against your own setup — different version, different database,
queue mode, Docker, whatever — the numbers are interesting. Open an issue with
your results table and environment, or a PR adding the run to `results/`.

## License

MIT — do what you want, measure everything.
