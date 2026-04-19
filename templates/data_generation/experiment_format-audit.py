#!/usr/bin/env python3
# derived_from_spec_hash: db24f232a38311b3
"""
Deterministic audit (Phase 1) for data_generation experiments.

Per Principle #9 of research_runner.md. Implements every rule from the data_generation
experiment_format.md that can be checked deterministically. Semantic checks are Phase 2.

Usage:
    python experiment_format-audit.py <experiment_dir>

Reuses the structure of templates/ml_training/experiment_format-audit.py with data_generation-specific additions:
- requires `annotated_sample/` under `results/<run_id>/`
- frontmatter requires `annotation_policy_change`, `estimated_release_target`, `parent_release`
- forbids writes to `releases/` (would need branch diff context — left as a TODO unless invoked with --project)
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
    "annotation_policy_change", "estimated_release_target", "parent_release",
}

REQUIRED_BODY_SECTIONS = [
    "Context", "Literature", "Method", "Predictions",
    "Runs", "Results discussion", "Follow-ups",
]

REQUIRED_FILES = ["summary.md", "tests.py"]
REQUIRED_DIRS = ["inputs", "results"]
REQUIRED_TESTS_FUNCTIONS = ["sanity_fast", "validate_outputs"]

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

    if not DIR_RE.match(experiment_dir.name):
        findings.append(Finding(
            rule="experiment_format.md§1",
            severity=CRITICAL,
            path=str(experiment_dir),
            message="Directory name does not match <hash9>-<slug>.",
        ))

    for f in REQUIRED_FILES:
        if not (experiment_dir / f).exists():
            findings.append(Finding(rule="experiment_format.md§1", severity=CRITICAL,
                                     path=str(experiment_dir / f), message=f"Required file missing: {f}"))
    for d in REQUIRED_DIRS:
        if not (experiment_dir / d).is_dir():
            findings.append(Finding(rule="experiment_format.md§1", severity=CRITICAL,
                                     path=str(experiment_dir / d), message=f"Required directory missing: {d}"))

    # data_generation-specific: every results/<run_id>/ must contain annotated_sample/
    results_dir = experiment_dir / "results"
    if results_dir.is_dir():
        for run_dir in results_dir.iterdir():
            if not run_dir.is_dir():
                continue
            if not (run_dir / "annotated_sample").is_dir():
                findings.append(Finding(
                    rule="experiment_format.md§1 (data_generation-specific)",
                    severity=CRITICAL,
                    path=str(run_dir / "annotated_sample"),
                    message="annotated_sample/ missing — every annotation pass must produce a reviewable sample.",
                ))

    summary_path = experiment_dir / "summary.md"
    if summary_path.exists():
        findings.extend(_audit_summary_md(summary_path))

    tests_path = experiment_dir / "tests.py"
    if tests_path.exists():
        text = tests_path.read_text()
        for fn in REQUIRED_TESTS_FUNCTIONS:
            if f"def {fn}" not in text:
                findings.append(Finding(rule="experiment_format.md§3", severity=CRITICAL,
                                         path=str(tests_path), message=f"tests.py missing: {fn}"))
    return findings


def _audit_summary_md(summary_path: Path) -> list[Finding]:
    findings: list[Finding] = []
    text = summary_path.read_text()
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        return [Finding(rule="experiment_format.md§2", severity=CRITICAL,
                        path=str(summary_path), message="summary.md missing YAML frontmatter.")]

    fm = fm_match.group(1)
    present = {line.split(":", 1)[0].strip() for line in fm.splitlines() if ":" in line and not line.startswith(" ")}
    for k in sorted(REQUIRED_FRONTMATTER_KEYS - present):
        findings.append(Finding(rule="experiment_format.md§2", severity=CRITICAL,
                                 path=str(summary_path), message=f"Frontmatter missing required key: {k}"))

    if not re.search(r"^banned_drift_check:\s*passed\s*$", fm, re.MULTILINE):
        findings.append(Finding(rule="research_runner.md §10", severity=CRITICAL,
                                 path=str(summary_path), message="banned_drift_check is not 'passed'."))

    body = text[fm_match.end():]
    for section in REQUIRED_BODY_SECTIONS:
        m = re.search(rf"^##\s+{re.escape(section)}\s*$", body, re.MULTILINE)
        if not m:
            sev = WARN if section in {"Runs", "Results discussion", "Follow-ups"} else CRITICAL
            findings.append(Finding(rule="experiment_format.md§2", severity=sev,
                                     path=str(summary_path), message=f"Body section missing: ## {section}"))

    pred_block = re.search(r"^predictions:\n((?:\s+-\s+.+\n)+)", fm, re.MULTILINE)
    if pred_block:
        for line in pred_block.group(1).splitlines():
            pred = line.strip()
            if not pred.startswith("-"):
                continue
            pred_text = pred[1:].strip().strip("\"'")
            if not PREDICTION_GRAMMAR.match(pred_text):
                findings.append(Finding(rule="experiment_format.md§2", severity=CRITICAL,
                                         path=str(summary_path),
                                         message=f"Prediction not parseable: {pred_text!r}"))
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
    experiment_dir = Path(argv[1])
    if not experiment_dir.is_dir():
        print(f"ERROR: {experiment_dir} not a directory", file=sys.stderr)
        return 2
    try:
        findings = audit(experiment_dir)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    out = [asdict(f) for f in findings]
    print(json.dumps({"audit": "data_generation/experiment_format", "target": str(experiment_dir),
                      "critical_count": sum(1 for f in findings if f.severity == CRITICAL),
                      "warn_count": sum(1 for f in findings if f.severity == WARN),
                      "findings": out}, indent=2))
    return 1 if any(f.severity == CRITICAL for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
