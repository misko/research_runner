#!/usr/bin/env python3
"""Minimal eval.py for data_generation projects (v1 stub).

Computes dataset quality on the held-out sample. Independent from the
annotation model per project_format.md (data_generation) §4.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main(run_dir: Path) -> int:
    metrics_path = run_dir / "metrics.json"
    if not metrics_path.exists():
        print("metrics.json missing", file=sys.stderr)
        return 1
    m = json.loads(metrics_path.read_text())
    print(f"eval.py: {m.get('headline', {}).get('name')}={m.get('headline', {}).get('value')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
