"""Project-level smoke test for paper_recreation projects."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def smoke_test() -> int:
    project_root = Path(__file__).parent
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / "results" / "smoke"
        env = os.environ.copy()
        env["RUNNER_RUN_DIR"] = str(run_dir)
        env["RUNNER_EXPERIMENT_ID"] = "smoke"
        env["RUNNER_RUN_ID"] = "smoke"
        subprocess.run([sys.executable, str(project_root / "train.py"),
                        "--exp", "smoke", "--stage", "1"],
                       env=env, check=True, timeout=30)
        m = json.loads((run_dir / "metrics.json").read_text())
        if not m.get("headline", {}).get("name", "").startswith("gap_to_paper_"):
            print("headline.name must start with 'gap_to_paper_'", file=sys.stderr)
            return 1
        print(f"smoke test passed: {m['headline']['name']}={m['headline']['value']}")
        return 0


if __name__ == "__main__":
    raise SystemExit(smoke_test())
