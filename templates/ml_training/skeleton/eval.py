#!/usr/bin/env python3
"""Minimal eval.py for ml_training projects.

For the v1 plumbing test, train.py writes metrics.json directly. A real eval.py
would load a checkpoint, compute final metrics, and emit metrics.json per
experiment_format.md §5. This stub just verifies metrics.json exists and is
well-formed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main(run_dir: Path) -> int:
    metrics_path = run_dir / "metrics.json"
    if not metrics_path.exists():
        print(f"ERROR: metrics.json missing at {metrics_path}", file=sys.stderr)
        return 1
    try:
        m = json.loads(metrics_path.read_text())
    except json.JSONDecodeError as e:
        print(f"ERROR: metrics.json malformed: {e}", file=sys.stderr)
        return 1
    headline = m.get("headline", {})
    print(f"eval.py: headline {headline.get('name')}={headline.get('value')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
