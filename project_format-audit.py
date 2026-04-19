#!/usr/bin/env python3
# derived_from_spec_hash: c2dd673630d61cca
"""
Deterministic audit (Phase 1) for projects.

Per Principle #9 of research_runner.md: every *_format.md must have a paired *_format-audit.py.
Implements every rule from the workspace project_format.md that can be checked deterministically,
plus the type-specific extensions in templates/<type>/project_format.md (selected by project_type).
Semantic checks (goal sensibility, banned-pattern recognition) are Phase 2 (LLM Auditor swarm).

Usage:
    python project_format-audit.py <project_repo>

Exit code:
    0 — no CRITICAL findings
    1 — at least one CRITICAL finding
    2 — script error
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

CRITICAL = "CRITICAL"
WARN = "WARN"

REQUIRED_FRONTMATTER_KEYS = {
    "name", "description", "project_type", "format_version",
    "repo", "default_branch", "created", "updated", "goals",
    "backends", "resource_requirements", "read_only_paths",
    "modifiable_paths", "experiment_module", "allowed_train_flags",
    "allowed_env", "headline_metric", "slow_sanity_allowed",
    "banned_experiments", "tags",
}

REQUIRED_PROJECT_FILES = ["project.md", "experiment_format.md", "experiment_format-audit.py"]

REQUIRED_TYPE_FILES = {
    "ml_training": ["train.py", "baseline.py", "eval.py", "tests.py"],
    "data_generation": ["scrape.py", "annotate.py", "eval.py", "tests.py"],
    "paper_recreation": ["train.py", "eval.py", "target_metrics.json", "tests.py"],
    "benchmark_comparison": ["benchmark.py", "tests.py"],
}

VALID_PROJECT_TYPES = set(REQUIRED_TYPE_FILES.keys())

GOAL_GRAMMAR = re.compile(
    r"^\s*(?P<metric>[a-zA-Z_][\w\-]*)\s*(?P<op>(<=|>=|<|>|==))\s*(?P<value>-?\d+(\.\d+)?)"
)


@dataclass
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    suggested_fix: str = ""
    # Optional: when set, marks this WARN/CRITICAL as eligible for /rr-migrate-schema fan-out.
    migration_kind: str = ""


REQUIRED_RUNTIME_KEYS = {
    "python_version", "venv_path", "requirements_file",
    "setup_command", "python_executable",
}


def audit(project_repo: Path) -> list[Finding]:
    findings: list[Finding] = []

    # Required project files
    for f in REQUIRED_PROJECT_FILES:
        if not (project_repo / f).exists():
            findings.append(Finding(
                rule="project_format.md§1",
                severity=CRITICAL,
                path=str(project_repo / f),
                message=f"Required project file missing: {f}",
            ))

    project_md = project_repo / "project.md"
    if not project_md.exists():
        return findings

    text = project_md.read_text()
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        findings.append(Finding(
            rule="project_format.md§2",
            severity=CRITICAL,
            path=str(project_md),
            message="project.md missing YAML frontmatter.",
        ))
        return findings

    fm = fm_match.group(1)
    present = {line.split(":", 1)[0].strip() for line in fm.splitlines() if ":" in line and not line.startswith(" ")}
    missing = REQUIRED_FRONTMATTER_KEYS - present
    for k in sorted(missing):
        findings.append(Finding(
            rule="project_format.md§2",
            severity=CRITICAL,
            path=str(project_md),
            message=f"Frontmatter missing required key: {k}",
        ))

    # project_type validity
    pt_match = re.search(r"^project_type:\s*(\S+)\s*$", fm, re.MULTILINE)
    if pt_match:
        pt = pt_match.group(1)
        if pt not in VALID_PROJECT_TYPES:
            findings.append(Finding(
                rule="project_format.md§2 / research_runner.md §3.6",
                severity=CRITICAL,
                path=str(project_md),
                message=f"Unknown project_type: {pt!r}. Must be one of {sorted(VALID_PROJECT_TYPES)}.",
            ))
        else:
            # Type-specific required files
            for f in REQUIRED_TYPE_FILES[pt]:
                if not (project_repo / f).exists():
                    findings.append(Finding(
                        rule=f"templates/{pt}/project_format.md",
                        severity=CRITICAL,
                        path=str(project_repo / f),
                        message=f"Required {pt} framework file missing: {f}",
                    ))

    # Goals parseability
    goals_block = re.search(r"^goals:\n((?:\s+-\s+.+\n)+)", fm, re.MULTILINE)
    if goals_block:
        for line in goals_block.group(1).splitlines():
            g = line.strip()
            if not g.startswith("-"):
                continue
            g_text = g[1:].strip().strip("\"'")
            if not GOAL_GRAMMAR.match(g_text):
                findings.append(Finding(
                    rule="project_format.md / research_runner.md §3.5",
                    severity=CRITICAL,
                    path=str(project_md),
                    message=f"Goal not parseable: {g_text!r}",
                    suggested_fix="Use grammar: <metric_name> <op> <value> [at <condition>]",
                ))

    # headline_metric must appear in goals
    hm_match = re.search(r"^headline_metric:\s*(\S+)\s*$", fm, re.MULTILINE)
    if hm_match and goals_block:
        hm = hm_match.group(1)
        if hm not in goals_block.group(1):
            findings.append(Finding(
                rule="project_format.md / research_runner.md §3.5",
                severity=CRITICAL,
                path=str(project_md),
                message=f"headline_metric={hm!r} does not appear in any goal.",
                suggested_fix=f"Add a goal naming {hm}, or pick a headline_metric that's in goals.",
            ))

    # Workspace-root files NOT permitted in project repo (sanity check the user didn't conflate)
    if (project_repo / "research_runner.md").exists():
        findings.append(Finding(
            rule="project_format.md / research_runner.md §4",
            severity=WARN,
            path=str(project_repo),
            message="research_runner.md found in project repo — that file belongs in the workspace, not in projects.",
        ))

    # ---- v2: runtime contract -----------------------------------------------
    # Determine format version. v2+ requires the runtime: block.
    fv_match = re.search(r"^format_version:\s*([\w.]+)\s*$", fm, re.MULTILINE)
    format_version = fv_match.group(1) if fv_match else "v1"

    runtime_block = re.search(r"^runtime:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
    if runtime_block:
        rt_keys = set(re.findall(r"^[ \t]+([a-z_]+):", runtime_block.group(1), re.MULTILINE))
        for k in sorted(REQUIRED_RUNTIME_KEYS - rt_keys):
            findings.append(Finding(
                rule="project_format.md§2.1 (runtime contract)",
                severity=CRITICAL,
                path=str(project_md),
                message=f"runtime block missing required key: {k}",
                suggested_fix=f"Add `{k}: ...` under runtime: per project_format.md §2.1.",
            ))
        # requirements_file must exist on disk
        req_match = re.search(r"^[ \t]+requirements_file:\s*\"?([^\"\n]+)\"?", runtime_block.group(1), re.MULTILINE)
        if req_match:
            req_file = project_repo / req_match.group(1).strip()
            if not req_file.exists():
                findings.append(Finding(
                    rule="project_format.md§2.1 (runtime contract / requirements_file)",
                    severity=CRITICAL,
                    path=str(req_file),
                    message=f"runtime.requirements_file declared as {req_match.group(1)!r} but file does not exist at {req_file}.",
                    suggested_fix=f"Create {req_match.group(1)} listing the project's base pip dependencies, or update runtime.requirements_file.",
                ))
    else:
        # No runtime block. CRITICAL on v2+, WARN with migration tag on v1.
        sev = CRITICAL if format_version >= "v2" else WARN
        findings.append(Finding(
            rule="project_format.md§2.1 (runtime contract)",
            severity=sev,
            path=str(project_md),
            message=(
                f"project.md missing required `runtime:` block (format_version={format_version}). "
                "Without it, the Runner has no way to know which Python interpreter to use; "
                "dispatched runs will crash on missing imports."
            ),
            suggested_fix="Add a runtime: block per project_format.md §2.1 (python_version, venv_path, requirements_file, setup_command, python_executable). Bump format_version to v2.",
            migration_kind="project_v1_to_v2_runtime",
        ))

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2

    project_repo = Path(argv[1])
    if not project_repo.is_dir():
        print(f"ERROR: {project_repo} is not a directory", file=sys.stderr)
        return 2

    try:
        findings = audit(project_repo)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    out = [asdict(f) for f in findings]
    print(json.dumps({
        "audit": "project_format",
        "target": str(project_repo),
        "critical_count": sum(1 for f in findings if f.severity == CRITICAL),
        "warn_count": sum(1 for f in findings if f.severity == WARN),
        "findings": out,
    }, indent=2))

    return 1 if any(f.severity == CRITICAL for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
