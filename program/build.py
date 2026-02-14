from __future__ import annotations

import time
import os
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from program.compat import resolve_deno_binary, verify_deno_available
from program.settings import LMSettings, Settings
from program.tools import validate_user_tools


class StartupCheckError(RuntimeError):
    pass


@dataclass(frozen=True)
class RuntimeBundle:
    dspy: Any
    rlm: Any
    interpreter: Any


def _build_lm(dspy: Any, lm: LMSettings) -> Any:
    kwargs: dict[str, Any] = {
        "model": lm.model,
        "model_type": lm.model_type,
        "temperature": lm.temperature,
        "cache": lm.cache,
        "num_retries": lm.num_retries,
        "provider": lm.provider,
    }
    if lm.max_tokens is not None:
        kwargs["max_tokens"] = lm.max_tokens
    return dspy.LM(**kwargs)


def _resolve_deno_command(settings: Settings) -> list[str] | None:
    if settings.sandbox.deno_command:
        return list(settings.sandbox.deno_command)

    # Let PythonInterpreter build the full command (permissions + runner.js),
    # but ensure Deno binary location is on PATH when installed in ~/.deno/bin.
    binary = resolve_deno_binary(settings.sandbox.deno_command)
    if binary and binary != "deno":
        bin_dir = str(Path(binary).parent)
        path_items = os.environ.get("PATH", "").split(os.pathsep)
        if bin_dir not in path_items:
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + bin_dir
    return None


def _build_timed_interpreter_class(dspy: Any):
    class TimedPythonInterpreter(dspy.PythonInterpreter):
        def __init__(self, *args, iteration_timeout_seconds: int, **kwargs):
            super().__init__(*args, **kwargs)
            self._iteration_timeout_seconds = iteration_timeout_seconds

        def _send_request(self, method: str, params: dict, context: str) -> dict:
            """Robust JSON-RPC request handling for noisy startup streams."""
            self._request_id += 1
            request_id = self._request_id
            msg = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": request_id})
            self.deno_process.stdin.write(msg + "\n")
            self.deno_process.stdin.flush()

            max_lines = 200
            for _ in range(max_lines):
                response_line = self.deno_process.stdout.readline().strip()
                if not response_line:
                    exit_code = self.deno_process.poll()
                    if exit_code is not None:
                        stderr = self.deno_process.stderr.read() if self.deno_process.stderr else ""
                        raise RuntimeError(f"Deno exited (code {exit_code}) {context}: {stderr}")
                    continue

                if not response_line.startswith("{"):
                    continue
                try:
                    response = json.loads(response_line)
                except json.JSONDecodeError:
                    continue

                # Ignore unsolicited messages or responses for other request IDs.
                if response.get("id") != request_id:
                    continue
                if "error" in response:
                    message = response["error"].get("message", "Unknown error")
                    raise RuntimeError(f"Error {context}: {message}")
                return response

            raise RuntimeError(f"No matching response {context}: expected id={request_id}")

        def execute(self, code: str, variables: dict[str, Any] | None = None) -> Any:
            start = time.monotonic()
            result = super().execute(code, variables=variables)
            elapsed = time.monotonic() - start
            if elapsed > self._iteration_timeout_seconds:
                raise TimeoutError(
                    f"Iteration exceeded timeout budget: {elapsed:.2f}s > {self._iteration_timeout_seconds}s"
                )
            return result

        def shutdown(self) -> None:
            try:
                super().shutdown()
            except OSError as exc:
                if getattr(exc, "errno", None) == 22:
                    return
                raise

        def _mount_files(self):
            if getattr(self, "_mounted_files", False):
                return

            read_paths = list(getattr(self, "enable_read_paths", []) or [])
            write_paths = list(getattr(self, "enable_write_paths", []) or [])
            paths_to_mount = read_paths + write_paths
            if not paths_to_mount:
                return

            for path in paths_to_mount:
                p = Path(path)
                # Keep directory allow-read permissions, but skip mount_file for dirs.
                if p.is_dir():
                    continue
                if not p.exists():
                    if path in write_paths:
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.touch(exist_ok=True)
                    else:
                        continue
                virtual_path = f"/sandbox/{p.name}"
                self._send_request(
                    "mount_file",
                    {"host_path": str(p), "virtual_path": virtual_path},
                    f"mounting {p}",
                )
            self._mounted_files = True

    return TimedPythonInterpreter


def run_startup_checks(dspy: Any, settings: Settings) -> str:
    ok, deno_info = verify_deno_available(settings.sandbox.deno_command)
    if not ok:
        raise StartupCheckError(f"Deno unavailable: {deno_info}")

    TimedInterpreter = _build_timed_interpreter_class(dspy)
    interp = TimedInterpreter(
        deno_command=_resolve_deno_command(settings),
        enable_read_paths=list(settings.sandbox.enable_read_paths),
        enable_write_paths=list(settings.sandbox.enable_write_paths),
        enable_env_vars=list(settings.sandbox.enable_env_vars),
        enable_network_access=list(settings.sandbox.enable_network_access),
        sync_files=settings.sandbox.sync_files,
        iteration_timeout_seconds=settings.run.iteration_timeout_seconds,
    )
    try:
        interp.start()
    finally:
        interp.shutdown()
    return deno_info


def build_runtime(settings: Settings, dspy: Any, user_tools: list | None = None) -> RuntimeBundle:
    tools = validate_user_tools(user_tools)

    primary_lm = _build_lm(dspy, settings.primary_lm)
    sub_lm = _build_lm(dspy, settings.sub_lm.lm) if settings.sub_lm.enabled else None

    try:
        dspy.configure_cache(
            enable_disk_cache=settings.cache.enable_disk_cache,
            enable_memory_cache=settings.cache.enable_memory_cache,
            disk_cache_dir=settings.cache.disk_cache_dir,
            disk_size_limit_bytes=settings.cache.disk_size_limit_bytes,
            memory_max_entries=settings.cache.memory_max_entries,
        )
    except Exception:
        # OneDrive/SQLite can fail with transient disk I/O errors; keep runtime alive with memory cache.
        dspy.configure_cache(
            enable_disk_cache=False,
            enable_memory_cache=settings.cache.enable_memory_cache,
            disk_cache_dir=settings.cache.disk_cache_dir,
            disk_size_limit_bytes=settings.cache.disk_size_limit_bytes,
            memory_max_entries=settings.cache.memory_max_entries,
        )

    if hasattr(dspy, "settings") and hasattr(dspy.settings, "configure"):
        dspy.settings.configure(
            async_max_workers=settings.dspy_settings.async_max_workers,
            disable_history=settings.dspy_settings.disable_history,
            track_usage=settings.dspy_settings.track_usage,
            num_threads=settings.dspy_settings.num_threads,
            max_errors=settings.dspy_settings.max_errors,
            max_history_size=settings.dspy_settings.max_history_size,
            max_trace_size=settings.dspy_settings.max_trace_size,
            allow_tool_async_sync_conversion=settings.dspy_settings.allow_tool_async_sync_conversion,
        )

    dspy.configure(lm=primary_lm)

    TimedInterpreter = _build_timed_interpreter_class(dspy)
    interpreter = TimedInterpreter(
        deno_command=_resolve_deno_command(settings),
        enable_read_paths=list(settings.sandbox.enable_read_paths),
        enable_write_paths=list(settings.sandbox.enable_write_paths),
        enable_env_vars=list(settings.sandbox.enable_env_vars),
        enable_network_access=list(settings.sandbox.enable_network_access),
        sync_files=settings.sandbox.sync_files,
        iteration_timeout_seconds=settings.run.iteration_timeout_seconds,
    )

    rlm = dspy.RLM(
        settings.run.signature,
        max_iterations=settings.rlm.max_iterations,
        max_llm_calls=settings.rlm.max_llm_calls,
        max_output_chars=settings.rlm.max_output_chars,
        verbose=settings.rlm.verbose,
        tools=tools,
        sub_lm=sub_lm,
        interpreter=interpreter,
    )
    return RuntimeBundle(dspy=dspy, rlm=rlm, interpreter=interpreter)
