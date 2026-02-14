from __future__ import annotations

import os
from pathlib import Path


def load_env_for_config(config_path: str | Path, *, override: bool = False) -> list[Path]:
    """Load .env files relevant to the run.

    Load order (first to last):
    - repo_root/.env
    - repo_root/program/.env
    - config_dir/.env

    Later files can set additional keys. Existing environment values are preserved
    unless override=True.
    """
    config = Path(config_path)
    config_dir = config.parent if config.parent.as_posix() else Path(".")
    repo_root = Path(__file__).resolve().parents[1]

    candidates = [
        repo_root / ".env",
        repo_root / "program" / ".env",
        config_dir / ".env",
    ]

    loaded: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        resolved = path.resolve()
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if not resolved.exists() or not resolved.is_file():
            continue
        _load_dotenv_file(resolved, override=override)
        loaded.append(resolved)
    return loaded


def _load_dotenv_file(path: Path, *, override: bool) -> None:
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue

        if value and value[0] in {"'", '"'} and value[-1:] == value[0]:
            value = value[1:-1]
        else:
            # Drop trailing inline comments only for unquoted values.
            if " #" in value:
                value = value.split(" #", 1)[0].rstrip()

        if override or key not in os.environ:
            os.environ[key] = value
