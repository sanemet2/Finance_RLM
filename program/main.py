from __future__ import annotations

import argparse
import json

from program.harness import run

# Feeds context and query from the command line, runs the harness, and prints the result as JSON.
def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run the DSPy RLM harness.")
    p.add_argument("--context", required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--config", default="program/config.toml")
    return p

# CLI entry point for the harness. Args parses the command-line args, which where built by _parser. 
# Result runs the harness with the keyword run from harness and arguments passed. Failure is a field from RunResult. 
# 0 or 1 tells us if the program ran succesfully. 
def main() -> int:
    args = _parser().parse_args()
    result = run(context=args.context, query=args.query, config_path=args.config)
    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.failure is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
