# Checklist
Last updated: 2026-02-14
Compare to Alex Zheng Implementation - from pypi
Add concurrency safety rules

Construction plan and phase sequencing live in `CONSTRUCTION_BLUEPRINT.md`.


## Basic
### DSPy knobs
- [x] LM configured (dspy.LM + dspy.configure, or pass sub_lm)
  - [x] spec complete; implementation in code pending
- [x] Primary LM config: model, model_type, temperature, max_tokens, cache, num_retries, provider
  - [x] model: OpenRouter Kimi K2 (paid/non-free tier; exact provider SKU to confirm in code)
  - [x] model_type: chat
  - [x] temperature: 1.0
  - [x] max_tokens: None (provider/model default)
  - [x] cache: true
  - [x] num_retries: 3
  - [x] provider: auto
- [x] Signature (inputs → outputs) and output typing
  - [x] signature string: context, query -> answer
  - [x] output typing: untyped answer (plain text)

### RLM knobs
- [x] max_iterations: 6
- [x] max_llm_calls: 12
- [x] max_output_chars: 20000
  - [X] Revisit and explore these three limits in more detail after initial runs
- [x] interpreter: default PythonInterpreter
- [x] tools (additional callable tools exposed to REPL)
  - [x] Built-in RLM tools available by default: llm_query, llm_query_batched, SUBMIT, print
  - [ ] If we want "skills", build a separate skills sub-program/registry that maps to Python tools
- [x] sub_lm (use primary LM or a cheaper LM for llm_query)
  - [x] use OpenRouter Kimi K2 (paid/non-free tier) for sub-LLM calls
- [x] verbose: true

### Sandbox policy (PythonInterpreter)
- [x] enable_read_paths / enable_write_paths
- [x] enable_env_vars / enable_network_access
  - [x] enable_env_vars: whitelist which environment variable names sandboxed code may read
  - [x] enable_network_access: whitelist which domains/IPs sandboxed code may call
- [x] sync_files
  - [x] Wrap the whole program in Docker so the RLM uses its own container filesystem
  - [x] Access container-mounted paths via enable_read_paths and enable_write_paths

### Project-level strategy (not native dspy.RLM constructor knobs)
- [x] Data access pattern (full doc vs chunk index vs retrieval)
  - [x] full_doc (v1)
- [x] Safety constraints (sandbox limits, tool restrictions)
  - [x] Covered by sandbox allowlists, tool allowlist, and budget caps above

### Implementation anchors (keep lightweight; fill details during build)
- [x] Config alignment: sync selected checklist values into `program/config.toml` and runtime code
- [x] Runtime wiring: load config and apply `dspy.configure(...)` + `dspy.RLM(...)` from one source of truth
- [x] Structured failure schema: `reason_code`, `message`, `run_id`, `iteration_count`, `llm_calls_used`, `started_at`, `ended_at`, `artifact_paths`
- [x] Persistence destinations: `artifacts/<run_id>/` with keep-all retention for baseline

### Architecture-critical additions (from DSPy RLM implementation + paper)
- [x] Version pinning and compatibility gate
  - [x] Pin DSPy version (RLM is experimental) and record tested version/hash
  - [x] Add startup check that validates required RLM features exist before run
  - [x] Install DSPy runtime dependencies in local environment (`dspy` + `cloudpickle` verified)
  - [x] Locked constructor wiring set: signature, max_iterations, max_llm_calls, max_output_chars, verbose, tools, sub_lm, interpreter
  - [x] Locked built-in tools contract to validate at startup: llm_query, llm_query_batched, SUBMIT, print
- [x] Explicit termination policy parity with DSPy behavior
  - [x] P0 decision: allow DSPy extract fallback on max iterations
  - [x] Termination reason taxonomy: submit_success, max_iterations_extract, llm_call_budget, interpreter_error, type_error, timeout, cancelled
- [x] Concurrency safety contract
  - [x] Do not share custom interpreter instances across threads (PythonInterpreter and custom interpreter ownership rules)
  - [x] Per-run isolation: new tool state/counters and unique run directories
  - [x] P0 async policy: sync only (`forward`); defer `aforward`
- [ ] Tool governance and host-side safety
  - [x] Enforce tool registry rules (valid identifiers; reserved names blocked: llm_query, llm_query_batched, SUBMIT, print)
  - [ ] Add policy for tool side effects, timeouts, and exception normalization
  - [ ] Add allowlist for which tools are enabled per environment/profile
- [ ] Cost/runtime governance
  - [ ] Track root-LM calls separately from sub-LM calls (`max_llm_calls` only limits sub-calls)
  - [x] Wall-clock timeout budgets: run=120s, iteration=20s
  - [x] Set recursion strategy/depth policy explicitly (baseline depth=1; define if deeper recursion is allowed later)
  - [ ] Add routing rule for small-input regime (optionally bypass RLM and call base LM directly)
  - [ ] Add percentile cost/latency reporting (P50/P90/P99) to catch long-tail trajectories
- [ ] Sandbox and filesystem hardening
  - [x] Install/verify Deno on host (`deno --version`) [installed: 2.6.9]
  - [x] Validate Deno availability and interpreter health at startup (fail-fast if missing/unhealthy)
  - [x] Dev allowlists baseline: `enable_read_paths=["C:/Users/franc/node_modules"]`, `enable_write_paths=[]`, `enable_env_vars=[]`, `enable_network_access=[]`
  - [x] Ensure host network policy allows Deno/Pyodide bootstrap (deno.land + npm registry access, or preseeded cache)
  - [ ] Verify read/write mount paths avoid basename collisions in sandbox mounts
  - [ ] Define explicit env var/domain allowlists per deployment target (dev/staging/prod)
- [ ] Output contract and typing plan
  - [ ] Decide when to move from untyped single-output to typed/multi-output SUBMIT contracts
  - [ ] Add compatibility tests for coercion and missing-field retries
- [ ] Evaluation and regression strategy
  - [ ] Add unit tests with MockInterpreter plus integration tests with PythonInterpreter (Deno required)
  - [ ] Add baseline comparison suite vs direct long-context LM across context-length buckets
  - [ ] Add golden trajectory tests for critical tasks and failure modes

## Nice to have
### DSPy knobs
- [x] Adapter: ChatAdapter (v1 baseline; revisit JSONAdapter after baseline eval)
- [x] Cache policy: local DSPy cache on (memory + disk), no rollout_id by default
  - [x] LM cache: true (primary + sub_lm)
  - [x] configure_cache: enable_disk_cache=true, enable_memory_cache=true
  - [x] configure_cache: disk_cache_dir=".dspy_cache", disk_size_limit_bytes=5GB, memory_max_entries=50,000
  - [x] rollout_id: leave unset for baseline; use only during experiment sweeps
- [X] Settings: rm, callbacks, async_max_workers, send_stream/stream_listeners, disable_history
  - [x] rm: intentionally unset for `full_doc` (v1); enable and configure when moving to chunk retrieval/RAG
  - [x] callbacks: use for persisted tracing/telemetry (LM + tool + module start/end events); also store `pred.trajectory` for RLM reasoning/code/output per run
  - [x] async_max_workers: 4 (baseline when using `dspy.asyncify`; revisit after rate-limit/latency checks)
  - [x] send_stream / stream_listeners: leave unset for now (optional for UI/client token streaming)
  - [x] disable_history: false (keep LM history enabled during baseline/debug phase)
- [X] Usage/limits: track_usage, num_threads, max_errors, max_history_size, max_trace_size
  - [x] track_usage: true (capture token/usage metrics; note cache hits may not count toward usage totals)
  - [x] num_threads: 4 (baseline parallelism for batch/eval flows; tune with rate-limit behavior)
  - [x] max_errors: 5 (allow some noisy failures, then fail fast on systemic issues)
  - [x] max_history_size: 5000 (retain LM history for debugging without unbounded growth)
  - [x] max_trace_size: 2000 (keep DSPy trace separate from `pred.trajectory`; modest bounded trace buffer)
- [X] Tool sync policy: allow_tool_async_sync_conversion
  - [x] allow_tool_async_sync_conversion: false (keep strict mode for now; revisit if/when async tools are added to sync flows)

### RLM knobs
- [X] Memory/trajectory retention policy (what to store)
  - [X] Store targets selected: RLM `pred.trajectory`, callback telemetry, usage metrics, history/trace snapshots, and chat/session history
  - [X] Baseline retention policy: keep-all in `artifacts/` (revisit window/redaction later)
- [X] Termination fallback (what happens if SUBMIT never occurs)
  - [X] P0 policy: keep DSPy extract fallback at max iterations
  - [X] Structured failure still used for non-submit/error exits (timeout/interpreter/type/budget/cancel)
- [X] Evaluation plan (metrics, test cases, success criteria)
  - [X] Deferred: revisit after initial baseline runs and failure-mode review
- [X] Custom sandbox launch (deno_command) + output_fields for typed SUBMIT

## RLM summary (brief)
RLMs are an inference strategy where the LLM uses a REPL to inspect long context, call sub-LLMs, and iteratively refine outputs.
They enable scalable long-context reasoning, structured extraction/synthesis, and tool-augmented exploration.

Pros: handles very long inputs via external memory; encourages iterative verification; supports modular tool use.
Cons: higher latency/cost; more moving parts (sandbox/tools); harder to debug if the REPL loop goes off-track.

## REPL vs sandbox (brief)
A REPL (read–eval–print loop) is an interactive programming session where code is executed incrementally and state persists between steps.
A sandbox is the isolation boundary that controls what that code can access (files, network, system calls), limiting risk.
In RLMs, the REPL is the interaction model; the sandbox is the safety model.
