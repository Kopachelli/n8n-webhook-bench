# Reference measurements — n8n 2.49.9

## Environment

- n8n 2.49.9 (current stable from npm, December 2026)
- self-hosted, regular mode, SQLite
- Node 24.24.0
- Ubuntu 24.04 (WSL2), 8 cores, loopback only — no network noise
- test workflow: one Webhook node, `responseMode: onReceived`, nothing else

## Matrix A — baseline ingestion cost

Default configuration, no concurrency limit (`N8N_CONCURRENCY_PRODUCTION_LIMIT=-1`).

| traffic shape | bare Node control | n8n 2.49.9 p50 | factor |
|---|---|---|---|
| sparse (300ms gaps) | ~4ms | 138.7ms | ~35x |
| back-to-back | ~4ms | 249.6ms | ~60x |
| 5 concurrent | — | 1017.7ms | serialization |
| 10 concurrent | — | 2198.8ms | ~220ms per queued request |

Additional observations:

- Under continuous back-to-back traffic the latency series strictly alternates
  high-low-high-low — a deterministic oscillation, not random variance. Under
  sparse traffic the alternation disappears. Something in the pipeline
  oscillates under load; cause not identified.
- n8n 1.123.x measured ~33ms p50 sparse and ~904ms at 10 concurrent in earlier
  pre-tests on different hardware (Windows). Rough signal only, but v2 does
  not look faster than v1 here — consistent with the task-runner/broker IPC
  added per execution.
- Boot to healthy: ~12 seconds warm. Relevant for scale-down-to-idle deployments.

## Matrix B — queue interaction (#29726 reproduction)

`N8N_CONCURRENCY_PRODUCTION_LIMIT=2`. Saturating workflow: Webhook -> HTTP Request
to control endpoint with 8s delay.

### Run 1 (single-probe design)

```
pre-saturation echo:        178-194ms
echo @T+0.5s:               8051ms    <- blocked the entire window
echo @T+8.56s:               219ms    <- normal the moment a slot freed
echo @T+8.77s:               199ms
slow ACKs:                337/368ms   <- fast, slots were free at arrival
```

### Run 2 (independent concurrent probes — deadlock-test.js as published)

```
pre-saturation echo:        276-352ms   (machine under heavier load this run)
echo @0.5s  -> back @9.23s   8735ms     BLOCKED
echo @1.51s -> back @9.4s    7889ms     BLOCKED
echo @3.01s -> back @9.53s   6524ms     BLOCKED
echo @5s    -> back @10.13s  5134ms     BLOCKED
echo @7.01s -> back @10.26s  3254ms     BLOCKED
echo @8.51s -> back @10.38s  1867ms     BLOCKED
echo @9.51s -> back @10.52s  1012ms     BLOCKED
slow ACKs:                  488/692ms
```

Every probe blocked — including probes fired after the nominal window end.
The saturation tail outlasts the saturation: backed-up webhook executions
themselves occupy slots while draining, extending the blocking.

## Interpretation

- With capacity free, acknowledging an empty webhook costs 139ms at best —
  35x the bare-Node floor on identical hardware.
- Latency grows linearly with concurrency: the ingestion pipeline serializes.
- With capacity saturated, `onReceived` acknowledgements wait for execution
  capacity. The blocking is exact — it ends when slots free — and the tail
  outlasts the saturation event.
- Production interaction: HTTP clients time out long before 8 seconds, retry,
  and the retries join the same saturated queue. The system amplifies its own
  congestion.

## Reproduce

See quickstart in the README. The whole matrix takes about 10 minutes.
