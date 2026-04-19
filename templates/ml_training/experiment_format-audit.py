#!/usr/bin/env python3
# derived_from_spec_hash: 05f984c77bada313
"""
Deterministic audit (Phase 1) for ml_training experiments.

Per Principle #9 of research_runner.md: every *_format.md must have a paired *_format-audit.py.
Implements every rule from experiment_format.md (ml_training) that can be checked deterministically.
Semantic checks (falsifiability, prediction-metric alignment) are Phase 2 (LLM Auditor swarm).

Usage:
    python experiment_format-audit.py <experiment_dir>
    python experiment_format-audit.py --project <project_repo> --all
        # audits every experiments/*/ in the project repo

Exit code:
    0 — no CRITICAL findings (WARN findings may exist)
    1 — at least one CRITICAL finding (Runner must refuse to dispatch)
    2 — script error / unable to audit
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
    "id", "slug", "project", "project_type", "format_version",
    "tags", "created", "status", "hypothesis", "success_criteria",
    "predictions", "prediction_rationale", "banned_drift_check",
    "parent_experiments", "papers", "supersedes", "superseded_by",
}

REQUIRED_BODY_SECTIONS = [
    "Context", "Literature", "Method", "Predictions",
    "Runs", "Results discussion", "Follow-ups",
]

REQUIRED_FILES = ["summary.md", "tests.py"]
REQUIRED_DIRS = ["inputs", "results"]

REQUIRED_TESTS_FUNCTIONS = ["sanity_fast", "validate_outputs"]

# <metric_name> <op> <value> [vs <ref>] [at <condition>]
PREDICTION_GRAMMAR = re.compile(
    r"^\s*(?P<metric>[a-zA-Z_][\w]*)\s*(?P<op>(<=|>=|<|>|==))\s*(?P<value>-?\d+(\.\d+)?)"
    r"(\s+vs\s+\S+)?(\s+at\s+.+)?\s*$"
)

DIR_RE = re.compile(r"^([a-f0-9]{9})-([a-z0-9][a-z0-9\-]{0,79})$")


@dataclass
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    suggested_fix: str = ""


def audit(experiment_dir: Path) -> list[Finding]:
    findings: list[Finding] = []

    # Directory naming
    if not DIR_RE.match(experiment_dir.name):
        findings.append(Finding(
            rule="experiment_format.md§1",
            severity=CRITICAL,
            path=str(experiment_dir),
            message="Directory name does not match <hash9>-<slug>.",
            suggested_fix="Rename per research_runner.md §3.9.",
        ))

    # Required files / dirs
    for f in REQUIRED_FILES:
        if not (experiment_dir / f).exists():
            findings.append(Finding(
                rule="experiment_format.md§1",
                severity=CRITICAL,
                path=str(experiment_dir / f),
                message=f"Required file missing: {f}",
            ))
    for d in REQUIRED_DIRS:
        if not (experiment_dir / d).is_dir():
            findings.append(Finding(
                rule="experiment_format.md§1",
                severity=CRITICAL,
                path=str(experiment_dir / d),
                message=f"Required directory missing: {d}",
            ))

    summary_path = experiment_dir / "summary.md"
    if summary_path.exists():
        findings.extend(_audit_summary_md(summary_path))

    tests_path = experiment_dir / "tests.py"
    if tests_path.exists():
        text = tests_path.read_text()
        for fn in REQUIRED_TESTS_FUNCTIONS:
            if f"def {fn}" not in text:
                findings.append(Finding(
                    rule="experiment_format.md§3",
                    severity=CRITICAL,
                    path=str(tests_path),
                    message=f"tests.py missing required function: {fn}",
                    suggested_fix=f"Add `def {fn}(...)` per experiment_format.md §3",
                ))
    return findings


def _audit_summary_md(summary_path: Path) -> list[Finding]:
    findings: list[Finding] = []
    text = summary_path.read_text()

    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        findings.append(Finding(
            rule="experiment_format.md§2",
            severity=CRITICAL,
            path=str(summary_path),
            message="summary.md missing YAML frontmatter.",
        ))
        return findings

    fm = fm_match.group(1)
    present = {line.split(":", 1)[0].strip() for line in fm.splitlines() if ":" in line and not line.startswith(" ")}
    missing = REQUIRED_FRONTMATTER_KEYS - present
    for k in sorted(missing):
        findings.append(Finding(
            rule="experiment_format.md§2",
            severity=CRITICAL,
            path=str(summary_path),
            message=f"Frontmatter missing required key: {k}",
        ))

    # banned_drift_check value
    if not re.search(r"^banned_drift_check:\s*passed\s*$", fm, re.MULTILINE):
        findings.append(Finding(
            rule="experiment_format.md§2 / research_runner.md §10",
            severity=CRITICAL,
            path=str(summary_path),
            message="banned_drift_check is not set to 'passed' — RE must walk project banned_experiments list before submission.",
        ))

    # Required body sections
    body = text[fm_match.end():]
    last_pos = -1
    for section in REQUIRED_BODY_SECTIONS:
        m = re.search(rf"^##\s+{re.escape(section)}\s*$", body, re.MULTILINE)
        if not m:
            sev = WARN if section in {"Runs", "Results discussion", "Follow-ups"} else CRITICAL
            findings.append(Finding(
                rule="experiment_format.md§2",
                severity=sev,
                path=str(summary_path),
                message=f"Body section missing: ## {section}",
            ))
        else:
            if m.start() < last_pos:
                findings.append(Finding(
                    rule="experiment_format.md§2",
                    severity=WARN,
                    path=str(summary_path),
                    message=f"Body section '## {section}' is out of declared order.",
                ))
            last_pos = m.start()

    # Predictions parseability
    pred_block = re.search(r"^predictions:\n((?:\s+-\s+.+\n)+)", fm, re.MULTILINE)
    if pred_block:
        for line in pred_block.group(1).splitlines():
            pred = line.strip()
            if not pred.startswith("-"):
                continue
            pred_text = pred[1:].strip().strip("\"'")
            if not PREDICTION_GRAMMAR.match(pred_text):
                findings.append(Finding(
                    rule="experiment_format.md§2 / research_runner.md §3.5",
                    severity=CRITICAL,
                    path=str(summary_path),
                    message=f"Prediction not parseable: {pred_text!r}",
                    suggested_fix="Use grammar: <metric_name> <op> <value> [vs <ref>] [at <condition>]",
                ))

    # success_criteria parseability (same grammar)
    sc_block = re.search(r"^success_criteria:\n((?:\s+-\s+.+\n)+)", fm, re.MULTILINE)
    if sc_block:
        for line in sc_block.group(1).splitlines():
            sc = line.strip()
            if not sc.startswith("-"):
                continue
            sc_text = sc[1:].strip().strip("\"'")
            if not PREDICTION_GRAMMAR.match(sc_text):
                findings.append(Finding(
                    rule="experiment_format.md§2",
                    severity=CRITICAL,
                    path=str(summary_path),
                    message=f"success_criterion not parseable: {sc_text!r}",
                    suggested_fix="Use grammar: <metric_name> <op> <value> [at <condition>]",
                ))
    # Optional v1.1: additional_requirements must be a YAML list of pip-installable strings.
    ar_match = re.search(r"^additional_requirements:\s*(\[\]|\n((?:[ \t]+-\s+.+\n?)+))", fm, re.MULTILINE)
    if ar_match and ar_match.group(2):
        for line in ar_match.group(2).splitlines():
            stripped = line.strip()
            if not stripped.startswith("-"):
                continue
            item = stripped[1:].strip().strip('"').strip("'")
            if not item:
                findings.append(Finding(
                    rule="experiment_format.md§2 (additional_requirements)",
                    severity=WARN,
                    path=str(summary_path),
                    message="additional_requirements list contains an empty item",
                    suggested_fix="Each item must be a single non-empty line valid for `pip install <item>`.",
                ))

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2

    if argv[1] == "--project":
        project_repo = Path(argv[2])
        all_flag = "--all" in argv[3:]
        if not all_flag:
            print("ERROR: --project requires --all", file=sys.stderr)
            return 2
        exp_root = project_repo / "experiments"
        if not exp_root.is_dir():
            print(f"ERROR: {exp_root} not a directory", file=sys.stderr)
            return 2
        targets = sorted(d for d in exp_root.iterdir() if d.is_dir() and DIR_RE.match(d.name))
    else:
        targets = [Path(argv[1])]

    all_findings: list[dict] = []
    critical = 0
    warn = 0
    for d in targets:
        try:
            findings = audit(d)
        except Exception as e:
            findings = [Finding(rule="audit-script", severity=CRITICAL, path=str(d), message=f"Audit script error: {e}")]
        for f in findings:
            all_findings.append(asdict(f))
            if f.severity == CRITICAL:
                critical += 1
            elif f.severity == WARN:
                warn += 1

    print(json.dumps({
        "audit": "ml_training/experiment_format",
        "targets_audited": len(targets),
        "critical_count": critical,
        "warn_count": warn,
        "findings": all_findings,
    }, indent=2))

    return 1 if critical > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
