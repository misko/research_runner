#!/usr/bin/env python3
"""Minimal annotate.py for data_generation projects (v1 stub).

Applies the annotation policy to raw records. The annotation policy is the
file at project.md::experiment_module.path (default annotate.py itself for
v1 simplicity). This stub assigns a fake quality score.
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


def write_heartbeat(run_dir: Path, status: str, step: int, total: int) -> None:
    hb = run_dir / "heartbeat.json"
    tmp = hb.with_suffix(".tmp")
    tmp.write_text(json.dumps({
        "ts": now_iso(),
        "step": step,
        "total_steps": total,
        "eta_seconds": max(0, total - step),
        "status": status,
        "metrics": {"annotated_count": step},
    }))
    os.replace(tmp, hb)


def fake_annotate(record: dict) -> dict:
    return {**record, "annotation": "stub", "quality": 0.85}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp", required=True)
    parser.add_argument("--resume_from", default=None)
    args = parser.parse_args()

    run_dir = Path(os.environ.get("RUNNER_RUN_DIR", f"results/{args.exp}"))
    run_dir.mkdir(parents=True, exist_ok=True)

    # Read raw records (assume scrape.py ran first)
    raw_path = run_dir / "raw_records.jsonl"
    if not raw_path.exists():
        # Stub: synthesize raw records inline
        raw = [{"id": i, "raw": f"fake-{i}"} for i in range(10)]
        with open(raw_path, "w") as f:
            for r in raw:
                f.write(json.dumps(r) + "\n")
    else:
        raw = [json.loads(l) for l in raw_path.read_text().splitlines() if l.strip()]

    # Required by data_generation experiment_format: annotated_sample/
    sample_dir = run_dir / "annotated_sample"
    sample_dir.mkdir(parents=True, exist_ok=True)

    started = now_iso()
    write_heartbeat(run_dir, "starting", 0, len(raw))
    annotated = []
    for i, rec in enumerate(raw, 1):
        time.sleep(0.05)
        annotated.append(fake_annotate(rec))
        write_heartbeat(run_dir, "annotating", i, len(raw))

    # Save full annotated set + a 3-record sample
    (run_dir / "annotated.jsonl").write_text("\n".join(json.dumps(a) for a in annotated))
    for i, a in enumerate(annotated[:3]):
        (sample_dir / f"sample_{i}.json").write_text(json.dumps(a, indent=2))

    metrics = {
        "run_id": os.environ.get("RUNNER_RUN_ID", "unknown"),
        "experiment_id": os.environ.get("RUNNER_EXPERIMENT_ID", "unknown"),
        "started_at": started,
        "ended_at": now_iso(),
        "wall_seconds": 1,
        "final_status": "done",
        "headline": {"name": "dataset_size_quality_score",
                     "value": float(len(annotated)) * 0.85},
        "all_metrics": {
            "annotated_count": len(annotated),
            "mean_annotation_quality": 0.85,
            "dataset_size_quality_score": len(annotated) * 0.85,
        },
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    write_heartbeat(run_dir, "done", len(raw), len(raw))
    print(f"annotate.py done: {len(annotated)} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
