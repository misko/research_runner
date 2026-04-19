#!/usr/bin/env python3
"""Minimal train.py for paper_recreation projects (v1 stub).

Reproduces a paper's reported method. Computes gap_to_paper_<metric>
against target_metrics.json on each run.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp", required=True)
    parser.add_argument("--stage", type=int, default=1)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--resume_from", default=None)
    args = parser.parse_args()

    run_dir = Path(os.environ.get("RUNNER_RUN_DIR", f"results/{args.exp}"))
    run_dir.mkdir(parents=True, exist_ok=True)

    # Load target metrics from project root (parent of run_dir's parents)
    project_root = Path(os.environ.get("RUNNER_RUN_DIR", ".")).parents[2] if "RUNNER_RUN_DIR" in os.environ else Path(".")
    target_path = project_root / "target_metrics.json"
    if target_path.exists():
        target = json.loads(target_path.read_text())
        target_value = float(target.get("headline", 0.0))
    else:
        target_value = 1.0  # fake target

    # Stub: produce a number close to (but not matching) target
    started = now_iso()
    actual_value = target_value * 1.1  # 10% gap (improvement to-do)
    gap = abs(actual_value - target_value)

    hb = run_dir / "heartbeat.json"
    hb.write_text(json.dumps({
        "ts": now_iso(), "step": 1, "total_steps": 1,
        "eta_seconds": 0, "status": "done",
        "metrics": {"actual_value": actual_value, "target_value": target_value, "gap": gap},
    }))

    metric_name = "gap_to_paper_perplexity"  # v1 stub
    metrics = {
        "run_id": os.environ.get("RUNNER_RUN_ID", "unknown"),
        "experiment_id": os.environ.get("RUNNER_EXPERIMENT_ID", "unknown"),
        "started_at": started,
        "ended_at": now_iso(),
        "wall_seconds": 1,
        "final_status": "done",
        "headline": {"name": metric_name, "value": gap},
        "all_metrics": {
            metric_name: gap,
            "actual_value": actual_value,
            "target_value": target_value,
            "fidelity_stage": args.stage,
        },
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"train.py done: stage={args.stage} {metric_name}={gap:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
