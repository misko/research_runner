"""Project-level smoke test for ml_training projects.

Per project_format.md (ml_training): runs train.py on baseline for ≤120s
and verifies metrics.json::headline is produced.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def smoke_test() -> int:
    """Run train.py briefly and verify metrics.json is produced."""
    project_root = Path(__file__).parent
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / "results" / "smoke-test"
        env = os.environ.copy()
        env["RUNNER_RUN_DIR"] = str(run_dir)
        env["RUNNER_EXPERIMENT_ID"] = "smoke-test"
        env["RUNNER_RUN_ID"] = "smoke"
        result = subprocess.run(
            [sys.executable, str(project_root / "train.py"), "--exp", "smoke-test"],
            env=env, capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            print(f"train.py exited {result.returncode}", file=sys.stderr)
            print(result.stderr, file=sys.stderr)
            return 1
        metrics_path = run_dir / "metrics.json"
        if not metrics_path.exists():
            print(f"metrics.json missing: {metrics_path}", file=sys.stderr)
            return 1
        m = json.loads(metrics_path.read_text())
        if "headline" not in m or "name" not in m["headline"]:
            print("metrics.json::headline.name missing", file=sys.stderr)
            return 1
        print(f"smoke test passed: headline {m['headline']['name']}={m['headline']['value']}")
        return 0


if __name__ == "__main__":
    sys.exit(smoke_test())
