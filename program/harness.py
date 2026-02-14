from __future__ import annotations
# Future: treat type hints as strings (helps with typing/forward refs).
# concurrent.futures: run work in the background (threads/processes) and wait for results.
import concurrent.futures
from pathlib import Path
from typing import Any

from program.artifacts import atomic_write_json, ensure_run_dir, make_run_id
from program.build import build_runtime, run_startup_checks
from program.compat import CompatibilityError, verify_dspy_compatibility
from program.env_loader import load_env_for_config
from program.models import RunFailure, RunResult, utc_now_iso
from program.runtime_env import RuntimeImportError, load_dspy
from program.settings import Settings


DEFAULT_CONFIG_PATH = Path("program/config.toml")


# run() table of contents:
# 1. SETUP
# 2. PREFLIGHT
# 3. EXECUTE
# 4. FINALIZE
# 5. ERROR HELPERS (module-level helpers below run)
def run(
    context: str,
    query: str,
    *,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    user_tools: list | None = None,
    recursion_depth: int = 1,
) -> RunResult:
    #####################################################################
    # SETUP START
    #####################################################################
    # Local variables intialized at the start of run. 
    # Load env vars from .env files, with later files taking precedence. Used by .env_loader.py.
    # Load settings from the config file. 
    # Generate a unique run ID.
    # Create a directory for artifacts which are written during the run.
    started_at = utc_now_iso()
    load_env_for_config(config_path)
    settings = Settings.from_toml(config_path)
    run_id = make_run_id()
    run_dir = ensure_run_dir(settings.run.artifacts_root, run_id)
    artifact_paths: list[str] = []

    def write_artifact(name: str, payload: dict[str, Any] | list[Any]) -> str:
        target = run_dir / name
        atomic_write_json(target, payload)
        rel = str(target.as_posix())
        artifact_paths.append(rel)
        return rel

    #####################################################################
    # SETUP END / PREFLIGHT START
    #####################################################################
    if recursion_depth > settings.run.recursion_max_depth:
        failure = _failure(
            settings,
            reason_code="cancelled",
            message=f"Recursion depth {recursion_depth} exceeds max {settings.run.recursion_max_depth}",
            run_id=run_id,
            started_at=started_at,
            artifact_paths=artifact_paths,
        )
        write_artifact("failure.json", failure.to_dict())
        result = RunResult(
            run_id=run_id,
            answer=None,
            trajectory=[],
            started_at=started_at,
            ended_at=failure.ended_at,
            artifact_dir=str(run_dir.as_posix()),
            failure=failure,
            meta={},
        )
        write_artifact("result.json", result.to_dict())
        return result

    try:
        dspy = load_dspy()
        verify_dspy_compatibility(dspy, settings)
        deno_info = run_startup_checks(dspy, settings)
    except (RuntimeImportError, CompatibilityError, Exception) as exc:
        failure = _failure(
            settings,
            reason_code="interpreter_error",
            message=str(exc),
            run_id=run_id,
            started_at=started_at,
            artifact_paths=artifact_paths,
        )
        write_artifact("failure.json", failure.to_dict())
        result = RunResult(
            run_id=run_id,
            answer=None,
            trajectory=[],
            started_at=started_at,
            ended_at=failure.ended_at,
            artifact_dir=str(run_dir.as_posix()),
            failure=failure,
            meta={},
        )
        write_artifact("result.json", result.to_dict())
        return result

    #####################################################################
    # PREFLIGHT END
    #####################################################################
    bundle = build_runtime(settings, dspy, user_tools=user_tools)
    meta = {
        "dspy_version": getattr(bundle.dspy, "__version__", None),
        "deno_info": deno_info,
        "termination_policy": settings.rlm.termination_policy,
        "sync_only": settings.run.sync_only,
    }
    write_artifact("meta.json", meta)

    #####################################################################
    # EXECUTE START
    #####################################################################
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(bundle.rlm, context=context, query=query)
            pred = future.result(timeout=settings.run.run_timeout_seconds)
    except concurrent.futures.TimeoutError:
        bundle.interpreter.shutdown()
        failure = _failure(
            settings,
            reason_code="timeout",
            message=f"Run exceeded timeout budget: {settings.run.run_timeout_seconds}s",
            run_id=run_id,
            started_at=started_at,
            artifact_paths=artifact_paths,
            iteration_count=None,
            llm_calls_used=None,
        )
        write_artifact("failure.json", failure.to_dict())
        result = RunResult(
            run_id=run_id,
            answer=None,
            trajectory=[],
            started_at=started_at,
            ended_at=failure.ended_at,
            artifact_dir=str(run_dir.as_posix()),
            failure=failure,
            meta=meta,
        )
        write_artifact("result.json", result.to_dict())
        return result
    except Exception as exc:
        reason_code = _classify_exception(exc)
        failure = _failure(
            settings,
            reason_code=reason_code,
            message=str(exc),
            run_id=run_id,
            started_at=started_at,
            artifact_paths=artifact_paths,
        )
        write_artifact("failure.json", failure.to_dict())
        result = RunResult(
            run_id=run_id,
            answer=None,
            trajectory=[],
            started_at=started_at,
            ended_at=failure.ended_at,
            artifact_dir=str(run_dir.as_posix()),
            failure=failure,
            meta=meta,
        )
        write_artifact("result.json", result.to_dict())
        return result
    finally:
        bundle.interpreter.shutdown()

    #####################################################################
    # EXECUTE END / FINALIZE START
    #####################################################################
    answer = getattr(pred, "answer", None)
    trajectory = list(getattr(pred, "trajectory", []))
    write_artifact("answer.json", {"answer": answer})
    write_artifact("trajectory.json", trajectory)

    ended_at = utc_now_iso()
    result = RunResult(
        run_id=run_id,
        answer=answer,
        trajectory=trajectory,
        started_at=started_at,
        ended_at=ended_at,
        artifact_dir=str(run_dir.as_posix()),
        failure=None,
        meta=meta,
    )
    write_artifact("result.json", result.to_dict())
    #####################################################################
    # FINALIZE END
    #####################################################################
    return result


#####################################################################
# ERROR HELPERS
#####################################################################
def _failure(
    settings: Settings,
    *,
    reason_code: str,
    message: str,
    run_id: str,
    started_at: str,
    artifact_paths: list[str],
    iteration_count: int | None = None,
    llm_calls_used: int | None = None,
) -> RunFailure:
    if reason_code not in settings.termination.reason_codes:
        reason_code = "cancelled"
    return RunFailure(
        reason_code=reason_code,
        message=message,
        run_id=run_id,
        iteration_count=iteration_count,
        llm_calls_used=llm_calls_used,
        started_at=started_at,
        ended_at=utc_now_iso(),
        artifact_paths=list(artifact_paths),
    )


def _classify_exception(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "timeout"
    text = str(exc).lower()
    if "llm call limit exceeded" in text:
        return "llm_call_budget"
    if "[type error]" in text or "validationerror" in text:
        return "type_error"
    return "interpreter_error"
