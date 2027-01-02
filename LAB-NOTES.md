# Lab operations notes (internal)

Hard-won transport/boot facts for the WSL n8n lab. Not evidence — operator documentation.

## WSL transport traps (cost a full session once)

1. **MSYS path conversion**: any `wsl bash -c "<payload>"` whose payload STARTS with `/`
   gets converted by Git Bash to `C:/Program Files/Git/...` before wsl.exe sees it.
   Symptom: `bash: line 1: C:/Program: No such file or directory`.
   Fix: prefix with `MSYS_NO_PATHCONV=1` or make the payload start with a non-slash token.

2. **wsl stdin bridge corrupts backslash-n**: writing files through `wsl tee` converts
   the two-character sequence `\n` (backslash, n) into a real newline. Confirmed empirically
   with od. Fix: base64 transport — write the b64 payload first (base64 alphabet has no
   backslashes), decode inside WSL: `base64 -d /tmp/payload.b64 > target`.

3. **Heredocs through the exec pipeline collapse `\\n`**: to get a literal backslash-n
   into a python heredoc you would need four backslashes. Better: never patch files via
   heredoc — write real .py files with an editor and execute them.

4. **Windows PATH leakage**: `\$PATH` expansion inside double-quoted heredocs captures the
   giant Windows-interop PATH including space-bearing `C:/Program Files/...` entries, which
   then breaks the script. Write env setup with explicit minimal PATH literals.

## n8n lab boot facts

- Boot takes **2+ minutes cold** in this environment: module loading of thousands of tiny
  files, process sits in D-state at ~15-20% CPU with ~400MB RSS. This is normal. Be patient.
- The process **rewrites its title to `n8n start`** — grep for that, not for `node`.
- `n8n start` in internal runner mode spawns the JS task runner as a child. If two n8n
  instances race, the second one's runners crash-loop on broker port 5679 contention and
  the restart-loop detector kills the whole process after 5 restarts in ~2s. NEVER boot
  two instances — check `ss -tln | grep -E '567[89]'` first.
- The Python task runner warning ("virtual environment is missing") is benign — JS runner
  is what matters.
- `N8N_LOG_LEVEL=warn` produces a completely empty boot log even on success — use `info`.
- **CRITICAL — runner spawn PATH**: n8n spawns the JS task runner with a bare
  `spawn('node', ...)` resolved through PATH. The node runtime is NOT in the default WSL
  PATH, so resolution falls through the Windows-interop entries and executes the WINDOWS
  node.exe against Linux paths — the child crashes instantly, 5 restarts in ~2s, and the
  restart-loop detector kills all of n8n (`TaskRunnerRestartLoopError`). Symptom pair:
  "n8n ready on port 5678" then endless "runner:js process errored". Fix: launch with
  `PATH=/root/n8n-lab/node-runtime/bin:/usr/local/bin:/usr/bin:/bin` so `node` resolves
  to the Linux runtime.
- Boot env that works: `PATH=/root/n8n-lab/node-runtime/bin:/usr/local/bin:/usr/bin:/bin
  N8N_USER_FOLDER=/root/n8n-lab/data DB_SQLITE_POOL_SIZE=2` +
  `/root/n8n-lab/node-runtime/bin/node node_modules/n8n/bin/n8n start` from `/root/n8n-lab`.
- After every restart, workflows come back inactive-ish: run `node activate.js` to
  reactivate and probe.

## Instrumentation

- `node_modules/n8n/dist/webhooks/webhook-helpers.js` is patched with timing hooks:
  T0 at executeWebhook entry, T1 before WorkflowRunner.run(), T2 after it resolves,
  writing JSON lines to `/root/n8n-lab/timing-log.jsonl`.
- Verify patch integrity after any edit: `node --check` the file inside WSL.
- The patch survives until node_modules is reinstalled — re-apply with the same anchors.
