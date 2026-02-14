from __future__ import annotations

import inspect
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

from program.settings import Settings


class CompatibilityError(RuntimeError):
    pass


def verify_dspy_compatibility(dspy: ModuleType, settings: Settings) -> None:
    errors: list[str] = []

    actual_version = getattr(dspy, "__version__", None)
    expected_version = settings.compatibility.required_dspy_version
    if actual_version != expected_version:
        errors.append(f"DSPy version mismatch: expected {expected_version}, got {actual_version!r}")

    required_attrs = ("RLM", "LM", "configure", "configure_cache", "PythonInterpreter")
    for attr in required_attrs:
        if not hasattr(dspy, attr):
            errors.append(f"Missing dspy attribute: {attr}")

    if hasattr(dspy, "RLM"):
        params = set(inspect.signature(dspy.RLM.__init__).parameters.keys())
        for arg in settings.compatibility.required_rlm_constructor_args:
            if arg not in params:
                errors.append(f"RLM constructor missing required argument: {arg}")

        # Check built-in tools contract:
        # - llm_query/llm_query_batched are injected execution tools.
        # - SUBMIT/print are sandbox intrinsics surfaced in action instructions.
        try:
            rlm = dspy.RLM(settings.run.signature, max_iterations=1, max_llm_calls=1, max_output_chars=32, verbose=False)
            tool_map = rlm._prepare_execution_tools()  # noqa: SLF001
            instructions = getattr(rlm.generate_action.signature, "instructions", "") or ""
            for tool_name in settings.compatibility.required_builtin_tools:
                if tool_name in tool_map:
                    continue
                if tool_name in {"SUBMIT", "print"} and tool_name in instructions:
                    continue
                errors.append(f"Missing required built-in tool contract: {tool_name}")
        except Exception as exc:
            errors.append(f"Failed to verify built-in tool contract: {exc}")

    if errors:
        raise CompatibilityError("\n".join(errors))


def resolve_deno_binary(configured: tuple[str, ...]) -> str:
    if configured:
        return configured[0]
    if (found := shutil.which("deno")):
        return found
    user_local = Path.home() / ".deno" / "bin" / "deno.exe"
    if user_local.exists():
        return str(user_local)
    return "deno"


def verify_deno_available(configured_command: tuple[str, ...]) -> tuple[bool, str]:
    binary = resolve_deno_binary(configured_command)
    try:
        proc = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10, check=False)
    except Exception as exc:
        return False, f"{binary}: {exc}"
    if proc.returncode != 0:
        return False, f"{binary}: {proc.stderr.strip() or proc.stdout.strip()}"
    version_line = (proc.stdout or "").strip().splitlines()[0] if proc.stdout else "unknown version"
    return True, f"{binary} ({version_line})"
