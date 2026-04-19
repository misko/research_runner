#!/usr/bin/env python3
"""Minimal eval.py for paper_recreation projects (v1 stub)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main(run_dir: Path) -> int:
    m_path = run_dir / "metrics.json"
    if not m_path.exists():
        return 1
    m = json.loads(m_path.read_text())
    print(f"eval.py: {m.get('headline', {}).get('name')}={m.get('headline', {}).get('value')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
