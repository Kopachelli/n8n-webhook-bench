# Where the time goes — CPU-profile decomposition of n8n webhook ingestion

Measured 2026-01-02 on n8n 2.49.9 (npm stable, regular mode, SQLite, Node 24)
using Node's `--cpu-prof` against the live ingestion path under bench load
(120 webhook requests, concurrency 2).

## Finding 1 — ingestion latency is architectural waiting, not computation

Under load, the main-process event loop is **85.7% idle**. The per-request CPU
work is a few milliseconds at most. The 350ms+ per-request latency is not the
cost of computing anything — it is the cost of *waiting*: inter-process round
trips to the task-runner system, serialized database access, and pipeline
handoffs.

Practical consequence: **throwing hardware at n8n webhook latency cannot fix
it.** The cost is structural — it lives in the architecture of the ingestion
pipeline, not in the efficiency of any function. Only design changes (fewer
round trips, less serialization) move the number.

## Finding 2 — the visible per-execution CPU costs

Within the small CPU share, the hot spots under load:

| cost center | share of window CPU |
|---|---|
| tracing hooks (`lib/trace.js` computed wrappers) | 1.1% |
| isolated-vm sandbox spin-up/teardown per execution | ~1.2% combined |
| sqlite driver work | 1.0% |
| TypeORM query-builder machinery (many small entries) | ~1% combined |
| `util.inspect` formatting (debug/logging paths) | ~0.3% |

Nothing here is a smoking gun individually — but note what is present on every
single execution of a *no-op* workflow: sandbox spin-up, ORM query building,
tracing overhead. Death by a thousand cuts, then multiplied by the round trips.

## Finding 3 — boot cost is module-loading dominated

The boot profile (12-15s to healthy on this machine) decomposes to:

| cost | share of boot CPU window |
|---|---|
| file reads + UTF8 decoding (thousands of small dist files) | ~64% |
| module stat calls + package.json resolution | ~20% |
| everything else (migrations, init, GC) | remainder |

n8n's compiled output is thousands of tiny CommonJS files, and Node's loader
stats and reads each one synchronously at startup. Boot time matters anywhere
instances scale down when idle — including, presumably, cloud infrastructure.
A bundling or compile-cache strategy would cut this sharply; none is applied.

## Method notes

- `--cpu-prof` profiles the main process only; task-runner processes have their
  own CPU cost not captured here. That does not change Finding 1: the user-felt
  latency is wall-clock regardless of which process burns the CPU.
- The profiler adds overhead to absolute latencies; decomposition ratios are
  unaffected.
- Open question for deeper instrumentation: exact wall-clock split of the
  request path (pre-processing vs admission vs runner round trip vs ACK write).
  That needs timing hooks inside the pipeline — doable, but the idle-dominated
  profile already answers the big question: the time is *waiting*.
