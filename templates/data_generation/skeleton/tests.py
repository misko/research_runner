"""Project-level smoke test for data_generation projects."""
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
        # Run scrape then annotate
        subprocess.run([sys.executable, str(project_root / "scrape.py"), "--exp", "smoke"],
                       env=env, check=True, timeout=30)
        subprocess.run([sys.executable, str(project_root / "annotate.py"), "--exp", "smoke"],
                       env=env, check=True, timeout=60)
        m = json.loads((run_dir / "metrics.json").read_text())
        if "headline" not in m:
            print("metrics.json::headline missing", file=sys.stderr)
            return 1
        if not (run_dir / "annotated_sample").is_dir():
            print("annotated_sample/ missing (data_generation requirement)", file=sys.stderr)
            return 1
        print(f"smoke test passed: {m['headline']['name']}={m['headline']['value']}")
        return 0


if __name__ == "__main__":
    raise SystemExit(smoke_test())
