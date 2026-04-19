#!/usr/bin/env python3
# derived_from_spec_hash: 72572c24ad1fc479
"""
Deterministic audit (Phase 1) for project-local feature catalogs.

Per Principle #9 of research_runner.md: every *_format.md must have a paired *_format-audit.py.
Implements every rule from feature_format.md that can be checked deterministically.
Semantic checks (description honesty, schema correctness) are Phase 2.

Usage:
    python feature_format-audit.py <features_dir>
    # audits every <hash9>-<slug>/ subdirectory under <features_dir>

    python feature_format-audit.py --feature <features_dir>/<hash9>-<slug>/
    # audits a single feature directory

Exit code:
    0 — no CRITICAL findings
    1 — at least one CRITICAL finding
    2 — script error
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path

CRITICAL = "CRITICAL"
WARN = "WARN"

REQUIRED_FRONTMATTER_KEYS = {
    "id", "slug", "project", "feature_kind",
    "source", "provenance", "manifest_sha256",
    "tasks", "storage", "regenerate",
    "tags", "created", "updated",
}
REQUIRED_SOURCE_KEYS = {"type", "url", "version"}
REQUIRED_PROVENANCE_KEYS = {"retrieval_date"}
REQUIRED_STORAGE_KEYS = {"in_repo"}
REQUIRED_REGENERATE_KEYS = {"command"}

VALID_FEATURE_KINDS = {"dataset", "checkpoint", "preprocessed", "embedding", "other"}
VALID_SOURCE_TYPES = {"url", "git", "api", "derived", "manual"}

REQUIRED_BODY_SECTIONS = [
    "Description", "Tasks", "Provenance", "Regeneration",
    "Loading example", "Schema", "Caveats",
]

REQUIRED_FILES = ["summary.md", "manifest.json", "load_example.py", "tests.py"]
# fetch.py XOR regenerate.py — checked separately
REQUIRED_TESTS_FUNCTIONS = ["sanity_fast", "validate_outputs"]

DIR_RE = re.compile(r"^([a-f0-9]{9})-([a-z0-9][a-z0-9\-]{0,79})$")
WIKILINK_RE = re.compile(r"\[\[([^\]\|]+)(?:\|[^\]]+)?\]\]")


@dataclass
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    suggested_fix: str = ""
    migration_kind: str = ""


def audit_feature(feature_dir: Path) -> list[Finding]:
    findings: list[Finding] = []

    m = DIR_RE.match(feature_dir.name)
    if not m:
        findings.append(Finding(
            rule="feature_format.md§2",
            severity=CRITICAL,
            path=str(feature_dir),
            message="Directory name does not match <hash9>-<slug> pattern.",
            suggested_fix="Rename per research_runner.md §3.9: hash9 = sha256(source_url::version::recipe)[:9].",
        ))
        dir_hash = None
    else:
        dir_hash = m.group(1)

    for f in REQUIRED_FILES:
        if not (feature_dir / f).exists():
            findings.append(Finding(
                rule="feature_format.md§2",
                severity=CRITICAL,
                path=str(feature_dir / f),
                message=f"Required file missing: {f}",
            ))

    # fetch.py XOR regenerate.py
    has_fetch = (feature_dir / "fetch.py").exists()
    has_regen = (feature_dir / "regenerate.py").exists()
    if has_fetch and has_regen:
        findings.append(Finding(
            rule="feature_format.md§2",
            severity=CRITICAL,
            path=str(feature_dir),
            message="Both fetch.py and regenerate.py present — pick exactly one based on source.type.",
            suggested_fix="If source.type=derived, keep regenerate.py. Otherwise keep fetch.py.",
        ))
    elif not (has_fetch or has_regen):
        findings.append(Finding(
            rule="feature_format.md§2",
            severity=CRITICAL,
            path=str(feature_dir),
            message="Neither fetch.py nor regenerate.py present.",
            suggested_fix="Add fetch.py for downloaded sources, regenerate.py for derived/computed.",
        ))

    summary_path = feature_dir / "summary.md"
    if summary_path.exists():
        findings.extend(_audit_summary(summary_path, dir_hash, feature_dir))

    manifest_path = feature_dir / "manifest.json"
    if manifest_path.exists():
        findings.extend(_audit_manifest(manifest_path, summary_path, feature_dir))

    tests_path = feature_dir / "tests.py"
    if tests_path.exists():
        text = tests_path.read_text()
        for fn in REQUIRED_TESTS_FUNCTIONS:
            if f"def {fn}" not in text:
                findings.append(Finding(
                    rule="feature_format.md§7",
                    severity=CRITICAL,
                    path=str(tests_path),
                    message=f"tests.py missing required function: {fn}",
                ))
        # Try to run sanity_fast (CRITICAL if broken)
        # Skip if data/ is missing — fetch hasn't run yet, expected pre-first-fetch
        data_dir = feature_dir / "data"
        if data_dir.exists() and any(data_dir.iterdir()):
            # Use the project's venv python if available (runtime contract per project_format.md §2.1)
            project_dir = feature_dir.parent.parent  # features/<id>/.. = project root
            venv_py = project_dir / ".venv" / "bin" / "python"
            python_exec = str(venv_py) if venv_py.exists() else sys.executable
            try:
                proc = subprocess.run(
                    [python_exec, "-c",
                     f"import sys; sys.path.insert(0, {str(feature_dir)!r}); "
                     "import tests; tests.sanity_fast()"],
                    capture_output=True, text=True, timeout=30,
                )
                if proc.returncode != 0:
                    findings.append(Finding(
                        rule="feature_format.md§10 (sanity_fast must pass)",
                        severity=CRITICAL,
                        path=str(tests_path),
                        message=f"tests.py::sanity_fast() failed (exit {proc.returncode})",
                        suggested_fix=f"Inspect stderr: {proc.stderr[-300:]!r}",
                    ))
            except subprocess.TimeoutExpired:
                findings.append(Finding(
                    rule="feature_format.md§7 (sanity_fast must be ≤5s)",
                    severity=WARN,
                    path=str(tests_path),
                    message="tests.py::sanity_fast() exceeded 30s — it should complete in ≤5s per spec.",
                ))

    return findings


def _audit_summary(summary_path: Path, dir_hash: str | None, feature_dir: Path) -> list[Finding]:
    findings: list[Finding] = []
    text = summary_path.read_text()
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        return [Finding(rule="feature_format.md§3", severity=CRITICAL,
                        path=str(summary_path), message="summary.md missing YAML frontmatter.")]

    fm = fm_match.group(1)
    present_top = {line.split(":", 1)[0].strip() for line in fm.splitlines()
                   if ":" in line and not line.startswith(" ") and not line.startswith("\t")}
    for k in sorted(REQUIRED_FRONTMATTER_KEYS - present_top):
        findings.append(Finding(
            rule="feature_format.md§3",
            severity=CRITICAL,
            path=str(summary_path),
            message=f"Frontmatter missing required key: {k}",
        ))

    # id matches dir hash
    id_match = re.search(r'^id:\s*"?([^"\s]+)"?\s*$', fm, re.MULTILINE)
    if id_match:
        if not re.fullmatch(r"[a-f0-9]{9}", id_match.group(1)):
            findings.append(Finding(
                rule="feature_format.md§3 / research_runner.md §3.9",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"id={id_match.group(1)!r} not a valid hash9.",
            ))
        elif dir_hash and id_match.group(1) != dir_hash:
            findings.append(Finding(
                rule="feature_format.md§3",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"frontmatter id={id_match.group(1)} != dir hash {dir_hash}.",
            ))

    # feature_kind validity
    fk_match = re.search(r"^feature_kind:\s*(\S+)\s*$", fm, re.MULTILINE)
    if fk_match and fk_match.group(1) not in VALID_FEATURE_KINDS:
        findings.append(Finding(
            rule="feature_format.md§3",
            severity=CRITICAL,
            path=str(summary_path),
            message=f"feature_kind={fk_match.group(1)!r} not in {sorted(VALID_FEATURE_KINDS)}",
        ))

    # source sub-keys
    src_block = re.search(r"^source:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
    if src_block:
        src_keys = set(re.findall(r"^[ \t]+([a-z_]+):", src_block.group(1), re.MULTILINE))
        for k in sorted(REQUIRED_SOURCE_KEYS - src_keys):
            findings.append(Finding(
                rule="feature_format.md§3 (source.*)",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"source missing required sub-key: {k}",
            ))
        # source.type validity
        st_match = re.search(r"^[ \t]+type:\s*(\S+)", src_block.group(1), re.MULTILINE)
        if st_match and st_match.group(1) not in VALID_SOURCE_TYPES:
            findings.append(Finding(
                rule="feature_format.md§3 (source.type)",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"source.type={st_match.group(1)!r} not in {sorted(VALID_SOURCE_TYPES)}",
            ))

    # provenance, storage, regenerate sub-keys
    for top, required, label in (
        ("provenance", REQUIRED_PROVENANCE_KEYS, "provenance"),
        ("storage", REQUIRED_STORAGE_KEYS, "storage"),
        ("regenerate", REQUIRED_REGENERATE_KEYS, "regenerate"),
    ):
        block = re.search(rf"^{top}:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
        if block:
            keys = set(re.findall(r"^[ \t]+([a-z_]+):", block.group(1), re.MULTILINE))
            for k in sorted(required - keys):
                findings.append(Finding(
                    rule=f"feature_format.md§3 ({label}.*)",
                    severity=CRITICAL,
                    path=str(summary_path),
                    message=f"{label} missing required sub-key: {k}",
                ))

    # Body sections
    body = text[fm_match.end():]
    for section in REQUIRED_BODY_SECTIONS:
        if not re.search(rf"^##\s+{re.escape(section)}\s*$", body, re.MULTILINE):
            findings.append(Finding(
                rule="feature_format.md§3 (body sections)",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"Body section missing: ## {section}",
            ))

    return findings


def _audit_manifest(manifest_path: Path, summary_path: Path, feature_dir: Path) -> list[Finding]:
    findings: list[Finding] = []
    try:
        manifest = json.loads(manifest_path.read_text())
    except json.JSONDecodeError as e:
        findings.append(Finding(
            rule="feature_format.md§4",
            severity=CRITICAL,
            path=str(manifest_path),
            message=f"manifest.json is not valid JSON: {e}",
        ))
        return findings

    for k in ("feature_id", "manifest_version", "files", "manifest_sha256"):
        if k not in manifest:
            findings.append(Finding(
                rule="feature_format.md§4",
                severity=CRITICAL,
                path=str(manifest_path),
                message=f"manifest.json missing required key: {k}",
            ))

    # Cross-check manifest_sha256 between summary.md frontmatter and manifest.json
    if summary_path.exists():
        text = summary_path.read_text()
        ms_match = re.search(r'^manifest_sha256:\s*"?([a-f0-9]+)"?\s*$', text, re.MULTILINE)
        if ms_match and "manifest_sha256" in manifest:
            if ms_match.group(1) != manifest["manifest_sha256"]:
                findings.append(Finding(
                    rule="feature_format.md§4 (manifest_sha256 cross-check)",
                    severity=CRITICAL,
                    path=str(manifest_path),
                    message=(
                        f"summary.md::manifest_sha256={ms_match.group(1)!r} != "
                        f"manifest.json::manifest_sha256={manifest['manifest_sha256']!r}. "
                        "Re-run fetch.py / regenerate.py to refresh both."
                    ),
                ))

    # Verify file SHAs match disk (only if data/ has files)
    files = manifest.get("files", [])
    for entry in files:
        rel = entry.get("path")
        if not rel:
            continue
        fp = feature_dir / rel
        if not fp.exists():
            findings.append(Finding(
                rule="feature_format.md§4 (manifest file missing on disk)",
                severity=WARN,
                path=str(fp),
                message=f"manifest declares {rel} but file is not on disk (data/ may be gitignored or fetch hasn't run).",
                suggested_fix="Run regenerate.command to materialize the data.",
            ))
            continue
        if "sha256" in entry:
            actual = hashlib.sha256(fp.read_bytes()).hexdigest()
            if actual != entry["sha256"]:
                findings.append(Finding(
                    rule="feature_format.md§4 (file SHA mismatch)",
                    severity=CRITICAL,
                    path=str(fp),
                    message=f"File SHA mismatch: manifest says {entry['sha256']}, disk has {actual}.",
                    suggested_fix="Re-run fetch.py — file may be partial or tampered.",
                ))

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2

    if argv[1] == "--feature":
        feature_dir = Path(argv[2])
        feature_dirs = [feature_dir]
    else:
        features_root = Path(argv[1])
        if not features_root.is_dir():
            print(f"ERROR: {features_root} is not a directory", file=sys.stderr)
            return 2
        feature_dirs = sorted(d for d in features_root.iterdir() if d.is_dir() and DIR_RE.match(d.name))

    all_findings = []
    critical = warn = 0
    for d in feature_dirs:
        findings = audit_feature(d)
        for f in findings:
            all_findings.append(asdict(f))
            if f.severity == CRITICAL:
                critical += 1
            elif f.severity == WARN:
                warn += 1

    print(json.dumps({
        "audit": "feature_format",
        "features_audited": len(feature_dirs),
        "critical_count": critical,
        "warn_count": warn,
        "findings": all_findings,
    }, indent=2))

    return 1 if critical > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
