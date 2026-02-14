# Construction Blueprint: DSPy RLM Harness (v1)
Last updated: 2026-02-14

## Goal
Build a minimal but architecturally sound RLM harness that is easy to understand, run, and extend.

## Build Strategy
Use phased construction:
- `P0`: get a correct, runnable, inspectable baseline.
- `P1`: harden reliability and observability.
- `P2`: optimize performance and add advanced capabilities.

## Locked Decisions (2026-02-14)
- Primary LM: OpenRouter Kimi K2 (paid/non-free tier; exact provider SKU to confirm in code/config).
- Sub-LM: OpenRouter Kimi K2 (paid/non-free tier; same family for v1).
- Max-iteration termination policy: keep DSPy extract fallback (`A`).
- Timeout budgets: `run_timeout_seconds=120`, `iteration_timeout_seconds=20`.
- Artifact policy: `artifacts_root="artifacts/"`, retention=`keep_all` (baseline).
- Sandbox dev allowlists: `enable_read_paths=["C:/Users/franc/node_modules"]`, `enable_write_paths=[]`, `enable_env_vars=[]`, `enable_network_access=[]`.
- Async scope for P0: sync-only (`forward`), defer `aforward`.
- Failure schema fields: `reason_code`, `message`, `run_id`, `iteration_count`, `llm_calls_used`, `started_at`, `ended_at`, `artifact_paths`.
- Deno-missing behavior: fail-fast with clear setup error (`A`).
- Environment prerequisite: DSPy runtime dependencies installed and verified.
- Environment prerequisite: Deno runtime can bootstrap Pyodide dependencies (network access validated).

## Checklist Phase Mapping (full task-level plan)
### P0
- Config alignment: sync selected checklist values into `program/config.toml` and runtime code.
- Runtime wiring: load config and apply `dspy.configure(...)` + `dspy.RLM(...)` from one source of truth.
- Structured failure schema: define minimal fields for non-submit termination events.
- Persistence destinations: define where trajectory/telemetry/usage/history-trace/chat artifacts are stored.
- Version pinning and compatibility gate.
- Pin DSPy version (RLM is experimental) and record tested version/hash.
- Record pinned-version constructor defaults used (protect against docs/code drift).
- Add startup check that validates required RLM features exist before run.
- Verify v1 runtime wiring covers constructor args: `signature`, `max_iterations`, `max_llm_calls`, `max_output_chars`, `verbose`, `tools`, `sub_lm`, `interpreter`.
- Explicit termination policy parity with DSPy behavior.
- Decide whether to allow DSPy extract fallback on max iterations or override with hard structured failure.
- Record termination reason taxonomy (`submit_success`, `max_iterations_extract`, `llm_call_budget`, `interpreter_error`, `type_error`, `timeout`, `cancelled`).
- Concurrency safety contract.
- Do not share custom interpreter instances across threads (PythonInterpreter and custom interpreter ownership rules).
- Per-run isolation: new tool state/counters and unique run directories.
- Tool governance and host-side safety.
- Enforce tool registry rules (valid identifiers; reserved names blocked: `llm_query`, `llm_query_batched`, `SUBMIT`, `print`).
- Verify built-in tools contract in sandbox: `llm_query`, `llm_query_batched`, `SUBMIT`, `print`.
- Cost/runtime governance.
- Add wall-clock timeout budget per run and per iteration.
- Set recursion strategy/depth policy explicitly (baseline depth=1; define if deeper recursion is allowed later).
- Sandbox and filesystem hardening.
- Install/verify Deno on host (`deno --version`) and document install steps if missing.
- Validate Deno availability and interpreter health at startup.
- Verify interpreter argument wiring: `deno_command`, `enable_read_paths`, `enable_write_paths`, `enable_env_vars`, `enable_network_access`, `sync_files`.
- Add smoke test: fail fast when Deno/interpreter unavailable; pass with minimal SUBMIT run when available.

### P1
- Define async policy (`forward` vs `aforward`) and callback thread-safety guarantees.
- Add policy for tool side effects, timeouts, and exception normalization.
- Add allowlist for which tools are enabled per environment/profile.
- Track root-LM calls separately from sub-LM calls (`max_llm_calls` only limits sub-calls).
- Verify read/write mount paths avoid basename collisions in sandbox mounts.
- Add compatibility tests for coercion and missing-field retries.
- Add unit tests with MockInterpreter plus integration tests with PythonInterpreter (Deno required).
- Add golden trajectory tests for critical tasks and failure modes.

### P2
- If we want "skills", build a separate skills sub-program/registry that maps to Python tools.
- Add routing rule for small-input regime (optionally bypass RLM and call base LM directly).
- Add percentile cost/latency reporting (P50/P90/P99) to catch long-tail trajectories.
- Define explicit env var/domain allowlists per deployment target (dev/staging/prod).
- Decide when to move from untyped single-output to typed/multi-output SUBMIT contracts.
- Add baseline comparison suite vs direct long-context LM across context-length buckets.

## System Boundaries (v1)
- Input: `context`, `query`, and runtime config.
- Core engine: DSPy `LM` + `RLM` + `PythonInterpreter`.
- Output: answer, trajectory, metadata, and structured failure if needed.
- Persistence: per-run artifact folder with deterministic file names.

## Proposed File Layout
- `program/config.toml`: single source of truth for runtime knobs.
- `program/settings.py`: typed config loader + validation.
- `program/build.py`: constructs LM, optional sub-LM, interpreter, and RLM from settings.
- `program/models.py`: typed run result and failure schema.
- `program/harness.py`: run API (`run(context, query, ...)`) and orchestration.
- `program/artifacts.py`: per-run folder creation and atomic writes.
- `program/main.py`: CLI/manual entrypoint for local execution.
- `tests/test_settings.py`: config parse/validation tests.
- `tests/test_harness_smoke.py`: first runnable harness smoke test.

## Run Lifecycle (single request)
1. Load and validate config.
2. Construct runtime objects from config.
3. Allocate `run_id` and artifact directory.
4. Execute one sync RLM run (`forward` only in P0).
5. Normalize result into `RunResult`.
6. Persist answer + trajectory + metadata.
7. Return result object.

## P0 Scope (must exist before expansion)
- Valid, loadable config.
- Single composition root for runtime object creation.
- Stable `run()` API with structured result.
- Minimal structured failure taxonomy.
- Per-run artifact persistence.
- Constructor parity: explicitly wire and verify RLM args (`signature`, `max_iterations`, `max_llm_calls`, `max_output_chars`, `verbose`, `tools`, `sub_lm`, `interpreter`).
- Built-in tool contract verified in sandbox (`llm_query`, `llm_query_batched`, `SUBMIT`, `print`).
- Interpreter wiring verified (`deno_command`, `enable_read_paths`, `enable_write_paths`, `enable_env_vars`, `enable_network_access`, `sync_files`).
- Host prerequisite: Deno installed/verified (`deno --version`).
- Startup checks for DSPy feature compatibility + Deno/interpreter health.
- Guardrails for thread ownership and no shared interpreter instances.
- Smoke test for both cases: interpreter-unavailable fail-fast, minimal SUBMIT success path.

## P1 Scope (harden after first success)
- Async policy and callback safety rules.
- Tool timeout wrappers and side-effect policy.
- Usage split tracking for root LM vs sub-LM.
- Coercion and failure-mode test coverage expansion.
- Golden trajectory regression tests.

## P2 Scope (optimize/extend)
- Small-input bypass routing.
- Cost/latency percentile reporting.
- Environment-specific sandbox policy matrix.
- Skills/tool registry framework.
- Typed multi-output contract migration.
- Baseline comparison vs direct long-context LM by context-length bucket.

## Phase Exit Criteria
### P0 exit
- One command runs end-to-end and writes artifacts for both success and failure paths.
- Config changes require no code edits for supported knobs.
- At least one smoke test passes.

### P1 exit
- Failure modes are reproducible and covered by tests.
- Tool and concurrency behaviors are explicit and enforced.

### P2 exit
- Performance and quality improvements are measurable against baseline.

## Execution Order (rubber meets road)
1. Verify host prerequisite: Deno installed (`deno --version`) and note install path if missing.
2. Pin DSPy version and record constructor defaults used by that version.
3. Fix config validity and lock v1 defaults.
4. Implement typed settings loader.
5. Implement composition root (`build.py`) with explicit constructor/interpreter argument parity checks.
6. Implement run models and failure schema.
7. Implement harness run flow.
8. Implement artifact writer.
9. Add smoke tests (missing-interpreter fail-fast + minimal SUBMIT success).
10. Run first baseline and inspect artifacts.

## Non-Goals for P0
- Full async pipeline.
- Advanced optimization/baseline benchmarking.
- Complete policy matrix across all deployment environments.
