from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class RunFailure:
    reason_code: str
    message: str
    run_id: str
    iteration_count: int | None
    llm_calls_used: int | None
    started_at: str
    ended_at: str
    artifact_paths: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RunResult:
    run_id: str
    answer: str | None
    trajectory: list[dict[str, Any]]
    started_at: str
    ended_at: str
    artifact_dir: str
    failure: RunFailure | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.failure is not None:
            payload["failure"] = self.failure.to_dict()
        return payload

    @property
    def artifact_dir_path(self) -> Path:
        return Path(self.artifact_dir)
