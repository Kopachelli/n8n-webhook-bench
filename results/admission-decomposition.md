# Inside the admission path — timing-hook decomposition of webhook ingestion

Measured 2026-01-02 on n8n 2.49.9 (npm stable, regular mode, SQLite, Node 24,
single small VM) by patching high-resolution timers into the compiled ingestion
path of a live instance and firing 60 sequential uncontended webhook probes at a
no-op echo workflow (one webhook trigger, one no-op node, `responseMode:
onReceived`).

Hooks sat at: webhook entry, `WorkflowRunner.run()` entry/exit, inside `run()`
around each pre-flight step, inside `runMainProcess()` around context build, the
`setRunning` write and the runner dispatch, and inside `activeExecutions.add()`
around the persistence write, the capacity reservation and the first status
update. 63 fully-instrumented executions, all rows and analyzer in this repo.

## The answer first

Of the admission cost inside `WorkflowRunner.run()` — itself 90% of the whole
webhook round trip — **94% is two serialized database writes** in
`activeExecutions.add()`:

```
admission total (mean 248ms)
├── activeExecutions.add() ............ 234ms  94%   corr 0.98
│     ├── executionPersistence.create()   119ms   ← INSERT execution + data rows
│     ├── capacityReservation.reserve()     0ms   ← admission control is FREE
│     └── executionRepository.setRunning()115ms   ← UPDATE status
├── workflow pre-execute .................  4ms
├── context establishment ................  1ms
├── credentials check ....................  0ms
└── runMainProcess .......................  9ms
        ├── Workflow object + getBase        1ms
        ├── second setRunning + hooks        5ms
        └── runner IPC dispatch              3ms   ← the task-runner round trip
```

Correlation of the insert segment with total admission variance: **0.98**.
Everything else is noise by comparison.

## What this means

**1. The webhook ACK is gated on database-write durability, twice in series.**

Before n8n even dispatches the execution to a runner, the admission path performs
an INSERT of the execution rows and then an UPDATE of the execution status —
synchronously, one after the other, in the request path. In this environment each
of those writes costs ~105-160ms (p50). The response the client waits for cannot
be written until both complete. The architecture serializes durability into the
latency-critical path — per request, every request.

**2. The concurrency-control theory is wrong — admission control costs nothing.**

`capacityReservation.reserve()` measured **0.0ms mean** (corr 0.007) when
uncontended. The mechanism discussed in the latency issue threads as a suspect is
in-memory and free. The cost was never the gate — it is the persistence writes
that precede it. (Under saturation, `reserve()` is of course where requests block
— but they block waiting for capacity release, which is itself serialized through
the same slow write path. Both regimes trace to the same root.)

**3. The task-runner IPC is nearly free.**

The runner dispatch handshake measured **3ms mean**. Whatever the task-runner
architecture costs, it is not in the dispatch round trip. The runner process
being a separate process is not the problem either.

**4. The write cost is not uniform — and the asymmetry points at transactions.**

The second `setRunning` (in `runMainProcess`, a few hundred microseconds after
the first) costs 5ms, not 115ms. Same UPDATE statement, same row. Whatever makes
the two writes in `add()` expensive, it is not the statement itself. The
plausible reading — offered as a hypothesis, not a measurement — is that the
~115ms attached to each write in `add()` is really the cost of two separate
transaction commits (each paying full storage-flush latency), while the later
write rides a different, cheaper commit path. Either way the architectural fact
stands: durability is paid synchronously, twice, inside the admission path of
every webhook request.

## Honest caveats

- Absolute millisecond numbers are environment-specific. This lab's disk (a
  virtualized small VM) is slow at flush; a bare-metal NVMe box would show smaller
  absolute numbers. What does NOT change with hardware: the architecture — two
  serialized synchronous persistence writes inside the admission path, before
  dispatch. Every deployment pays them in proportion to its storage latency.
  Small self-hosted boxes with cheap or network-attached disks — exactly the
  deployments in the latency reports — live in this regime.
- Measured with SQLite, the default self-hosted database. Postgres removes the
  single-writer serialization but not the synchronous-write placement in the
  admission path; whether the same decomposition holds there is measurable with
  the same hooks.
- One no-op workflow shape. Real workflows write larger execution payloads,
  which makes the INSERT more expensive, not less.

## Methodology notes (reproducibility)

- Hooks are `process.hrtime.bigint()` reads injected into the compiled dist
  files (`webhook-helpers.js`, `workflow-runner.js`, `active-executions.js`),
  writing JSON lines per execution; zero timing logic in the measurement path
  beyond two clock reads per segment boundary (~microseconds each).
- The probes: `bench.js`, 60 sequential requests, 300ms apart — deliberately
  uncontended, so nothing in the measurement is admission-control queuing.
- Verification chain: insert-segment internals sum to the outer measurement
  within 0.4ms mean; the three hook levels corroborate each other
  (webhook-level admission = runner-level preflight + mainProcess).
- Raw rows: `results/timing-log.jsonl`, `results/timing-runner.jsonl`.
  Analysis: `decompose3.py`.
