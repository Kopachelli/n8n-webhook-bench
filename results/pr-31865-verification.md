# Verification: PR #31865 vs the #29726 blocking

Tested 2026-12-30 with this harness. Two instances side by side on the same machine:

- **control**: n8n 2.49.9 (npm current stable), Node 24
- **patched**: PR #31865 head (f7326856, master-era, reports version 3.8.0-dev), built from source, Node 26

Both: regular mode, SQLite, `N8N_CONCURRENCY_PRODUCTION_LIMIT=2`, identical trivial
echo workflow + 8-second saturator workflow.

## The structural question: does the ACK wait for a slot?

### Control (unpatched) — saturated window 0-8.5s

```
echo @0.51s -> back @15.34s   14829ms
echo @3.01s -> back @17.34s   14325ms
echo @7.01s -> back @18.85s   11840ms
echo @9.51s -> back @20.59s   11086ms   <- still blocked 12s after window end
```

Every probe returns only after slots free, and the tail extends 12+ seconds past
the saturation window as backed-up probes drain serially. Window-end correlated.

### Patched (PR head) — saturated window 0-8.5s

```
echo @0.5s  -> back @2.77s   2273ms
echo @3.01s -> back @4.71s   1709ms
echo @5s    -> back @6.16s   1160ms
echo @7.01s -> back @7.66s    644ms    <- DURING saturation, slots full
echo @8.51s -> back @9.29s    774ms
echo @9.51s -> back @9.8s     295ms
```

No probe waits for the window. A probe fired at T+7s — with both slots still
occupied — returns in 644ms. Latencies monotonically decrease as startup
contention drains: the resource-contention signature, not the queue signature.

**The structural fix works: on the patched build, acknowledgements are decoupled
from execution capacity.**

## Functional correctness

After the deadlock test on the patched build, queried the last 20 executions
via REST API: **20/20 status=success**. The decoupled executions genuinely run —
fast ACKs are not dropping work.

## Honest confounds

1. **Baseline cost differs between the builds.** Unpatched 2.49.9 sparse-traffic
   baseline: ~139ms p50. Patched master-era build: ~746ms p50 under the same
   measurement. This is NOT evidence the PR makes things slower — the builds
   differ in era (2.49.9 vs 3.8.0-dev, months of master changes), build type
   (npm production dist vs source build), and Node version (24 vs 26). The
   valid comparison is within each build: control probes cost 30-50x their own
   baseline and correlate with the window; patched probes cost 0.4-3x their own
   baseline and do not.
2. **Early-window latency is still elevated on patched** (1.7-2.6s for the first
   probes). Plausibly SQLite write contention on the registration insert plus
   CPU contention while runners spin up — the ACK path still writes the execution
   row synchronously, and SQLite serializes writes. Worth measuring separately;
   it is a different (smaller) problem than the queue blocking.
3. Not tested here: the admission queue limit (429 behavior under flood),
   regression surface of lastNode/responseNode modes, queue-scaling mode.

## Verdict

The mechanism works as designed. The blocking behind the concurrency queue is
gone on the patched build, executions complete correctly, and the residual
latency under load is ordinary contention, not serialization.

PR #31865 implements the correct fix for #29726.
