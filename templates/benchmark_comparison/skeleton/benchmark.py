#!/usr/bin/env python3
"""Minimal benchmark.py for benchmark_comparison projects (v1 stub).

Iterates over models × datasets, calls each model adapter on each dataset,
aggregates scores into the headline aggregate_score.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def aggregate(scores: dict) -> float:
    """Project-defined aggregation. v1: simple mean of per-(model,dataset) scores."""
    if not scores:
        return 0.0
    return sum(scores.values()) / len(scores)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp", required=True)
    parser.add_argument("--models", default="all")
    parser.add_argument("--datasets", default="all")
    parser.add_argument("--resume_from", default=None)
    args = parser.parse_args()

    run_dir = Path(os.environ.get("RUNNER_RUN_DIR", f"results/{args.exp}"))
    run_dir.mkdir(parents=True, exist_ok=True)
    project_root = Path(os.environ.get("RUNNER_RUN_DIR", ".")).parents[2] if "RUNNER_RUN_DIR" in os.environ else Path(".")

    # Discover models + datasets
    models_dir = project_root / "models"
    datasets_dir = project_root / "datasets"
    models = [m.name for m in models_dir.iterdir() if m.is_dir()] if models_dir.exists() else ["stub-model"]
    datasets = [d.name for d in datasets_dir.iterdir() if d.is_dir()] if datasets_dir.exists() else ["stub-dataset"]

    # Stub: fake scores
    scores = {}
    for model in models:
        for dataset in datasets:
            key = f"{model}::{dataset}"
            scores[key] = 0.75 + 0.05 * (hash(key) % 5) / 5.0  # 0.75-0.80 range

    started = now_iso()
    agg = aggregate(scores)

    hb = run_dir / "heartbeat.json"
    hb.write_text(json.dumps({
        "ts": now_iso(), "step": 1, "total_steps": 1,
        "eta_seconds": 0, "status": "done",
        "metrics": {"aggregate_score": agg},
    }))

    # benchmark_comparison-specific: scores.json grid
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=2))

    metrics = {
        "run_id": os.environ.get("RUNNER_RUN_ID", "unknown"),
        "experiment_id": os.environ.get("RUNNER_EXPERIMENT_ID", "unknown"),
        "started_at": started,
        "ended_at": now_iso(),
        "wall_seconds": 1,
        "final_status": "done",
        "headline": {"name": "aggregate_score", "value": agg},
        "all_metrics": {"aggregate_score": agg, **scores},
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"benchmark.py done: aggregate_score={agg:.4f} ({len(scores)} cells)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
