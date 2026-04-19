#!/usr/bin/env python3
"""Minimal scrape.py for data_generation projects (v1 stub).

Reads source URLs/files from a project-defined manifest and produces raw
records. This stub fakes the scrape — replace with real source ingestion.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_dir = Path(os.environ.get("RUNNER_RUN_DIR", f"results/{args.exp}"))
    run_dir.mkdir(parents=True, exist_ok=True)

    # Stub: pretend to scrape 10 records
    records = [{"id": i, "raw": f"fake-source-{i}"} for i in range(10)]
    raw_path = run_dir / "raw_records.jsonl"
    with open(raw_path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    print(f"scrape.py wrote {len(records)} records to {raw_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
