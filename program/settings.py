from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomllib


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class LMSettings:
    model: str
    model_type: str
    temperature: float
    max_tokens: int | None
    cache: bool
    num_retries: int
    provider: str


@dataclass(frozen=True)
class SubLMSettings:
    enabled: bool
    lm: LMSettings


@dataclass(frozen=True)
class DspySettings:
    async_max_workers: int
    disable_history: bool
    track_usage: bool
    num_threads: int
    max_errors: int
    max_history_size: int
    max_trace_size: int
    allow_tool_async_sync_conversion: bool


@dataclass(frozen=True)
class CacheSettings:
    enable_disk_cache: bool
    enable_memory_cache: bool
    disk_cache_dir: str
    disk_size_limit_bytes: int
    memory_max_entries: int


@dataclass(frozen=True)
class RLMSettings:
    max_iterations: int
    max_llm_calls: int
    max_output_chars: int
    verbose: bool
    termination_policy: str


@dataclass(frozen=True)
class RunSettings:
    signature: str
    sync_only: bool
    recursion_max_depth: int
    run_timeout_seconds: int
    iteration_timeout_seconds: int
    artifacts_root: str
    retention_policy: str


@dataclass(frozen=True)
class SandboxSettings:
    deno_command: tuple[str, ...]
    enable_read_paths: tuple[str, ...]
    enable_write_paths: tuple[str, ...]
    enable_env_vars: tuple[str, ...]
    enable_network_access: tuple[str, ...]
    sync_files: bool


@dataclass(frozen=True)
class CompatibilitySettings:
    required_dspy_version: str
    required_builtin_tools: tuple[str, ...]
    required_rlm_constructor_args: tuple[str, ...]


@dataclass(frozen=True)
class TerminationSettings:
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class Settings:
    run: RunSettings
    primary_lm: LMSettings
    sub_lm: SubLMSettings
    dspy_settings: DspySettings
    cache: CacheSettings
    rlm: RLMSettings
    sandbox: SandboxSettings
    compatibility: CompatibilitySettings
    termination: TerminationSettings

    @staticmethod
    def from_toml(path: str | Path) -> "Settings":
        source = Path(path)
        if not source.exists():
            raise SettingsError(f"Missing config file: {source}")
        raw = tomllib.loads(source.read_text(encoding="utf-8"))
        return _parse_settings(raw)


def _table(raw: dict[str, Any], name: str) -> dict[str, Any]:
    val = raw.get(name)
    if not isinstance(val, dict):
        raise SettingsError(f"Missing table [{name}]")
    return val


def _required(table: dict[str, Any], key: str, kind: type) -> Any:
    if key not in table:
        raise SettingsError(f"Missing key '{key}'")
    value = table[key]
    if kind is float and isinstance(value, int):
        return float(value)
    if not isinstance(value, kind):
        raise SettingsError(f"Invalid type for '{key}': expected {kind.__name__}, got {type(value).__name__}")
    return value


def _string_list(table: dict[str, Any], key: str) -> tuple[str, ...]:
    values = _required(table, key, list)
    if not all(isinstance(v, str) for v in values):
        raise SettingsError(f"All values in '{key}' must be strings")
    return tuple(values)



def _parse_max_tokens(table: dict[str, Any], key: str) -> int | None:
    value = table.get(key, "")
    if value in ("", None):
        return None
    if isinstance(value, int):
        if value <= 0:
            raise SettingsError(f"'{key}' must be > 0 when set")
        return value
    raise SettingsError(f"Invalid '{key}': expected int, empty string, or null")


def _parse_lm(table: dict[str, Any]) -> LMSettings:
    return LMSettings(
        model=_required(table, "model", str),
        model_type=_required(table, "model_type", str),
        temperature=float(_required(table, "temperature", float)),
        max_tokens=_parse_max_tokens(table, "max_tokens"),
        cache=_required(table, "cache", bool),
        num_retries=_required(table, "num_retries", int),
        provider=_required(table, "provider", str),
    )


def _parse_settings(raw: dict[str, Any]) -> Settings:
    run_t = _table(raw, "run")
    compatibility_t = _table(raw, "compatibility")
    dspy_t = _table(raw, "dspy")
    primary_t = _table(dspy_t, "primary")
    sub_t = _table(dspy_t, "sub_lm")
    dspy_settings_t = _table(dspy_t, "settings")
    cache_t = _table(dspy_t, "cache")
    rlm_t = _table(raw, "rlm")
    sandbox_t = _table(raw, "sandbox")
    termination_t = _table(raw, "termination")

    run = RunSettings(
        signature=_required(run_t, "signature", str),
        sync_only=_required(run_t, "sync_only", bool),
        recursion_max_depth=_required(run_t, "recursion_max_depth", int),
        run_timeout_seconds=_required(run_t, "run_timeout_seconds", int),
        iteration_timeout_seconds=_required(run_t, "iteration_timeout_seconds", int),
        artifacts_root=_required(run_t, "artifacts_root", str),
        retention_policy=_required(run_t, "retention_policy", str),
    )
    if run.recursion_max_depth < 1:
        raise SettingsError("run.recursion_max_depth must be >= 1")
    if run.run_timeout_seconds <= 0 or run.iteration_timeout_seconds <= 0:
        raise SettingsError("Timeout values must be > 0")

    primary_lm = _parse_lm(primary_t)
    sub_lm = SubLMSettings(enabled=_required(sub_t, "enabled", bool), lm=_parse_lm(sub_t))

    dspy_settings = DspySettings(
        async_max_workers=_required(dspy_settings_t, "async_max_workers", int),
        disable_history=_required(dspy_settings_t, "disable_history", bool),
        track_usage=_required(dspy_settings_t, "track_usage", bool),
        num_threads=_required(dspy_settings_t, "num_threads", int),
        max_errors=_required(dspy_settings_t, "max_errors", int),
        max_history_size=_required(dspy_settings_t, "max_history_size", int),
        max_trace_size=_required(dspy_settings_t, "max_trace_size", int),
        allow_tool_async_sync_conversion=_required(dspy_settings_t, "allow_tool_async_sync_conversion", bool),
    )

    cache = CacheSettings(
        enable_disk_cache=_required(cache_t, "enable_disk_cache", bool),
        enable_memory_cache=_required(cache_t, "enable_memory_cache", bool),
        disk_cache_dir=_required(cache_t, "disk_cache_dir", str),
        disk_size_limit_bytes=_required(cache_t, "disk_size_limit_bytes", int),
        memory_max_entries=_required(cache_t, "memory_max_entries", int),
    )

    rlm = RLMSettings(
        max_iterations=_required(rlm_t, "max_iterations", int),
        max_llm_calls=_required(rlm_t, "max_llm_calls", int),
        max_output_chars=_required(rlm_t, "max_output_chars", int),
        verbose=_required(rlm_t, "verbose", bool),
        termination_policy=_required(rlm_t, "termination_policy", str),
    )

    sandbox = SandboxSettings(
        deno_command=_string_list(sandbox_t, "deno_command"),
        enable_read_paths=_string_list(sandbox_t, "enable_read_paths"),
        enable_write_paths=_string_list(sandbox_t, "enable_write_paths"),
        enable_env_vars=_string_list(sandbox_t, "enable_env_vars"),
        enable_network_access=_string_list(sandbox_t, "enable_network_access"),
        sync_files=_required(sandbox_t, "sync_files", bool),
    )

    compatibility = CompatibilitySettings(
        required_dspy_version=_required(compatibility_t, "required_dspy_version", str),
        required_builtin_tools=_string_list(compatibility_t, "required_builtin_tools"),
        required_rlm_constructor_args=_string_list(compatibility_t, "required_rlm_constructor_args"),
    )

    termination = TerminationSettings(
        reason_codes=_string_list(termination_t, "reason_codes"),
    )

    return Settings(
        run=run,
        primary_lm=primary_lm,
        sub_lm=sub_lm,
        dspy_settings=dspy_settings,
        cache=cache,
        rlm=rlm,
        sandbox=sandbox,
        compatibility=compatibility,
        termination=termination,
    )
