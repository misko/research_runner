#!/usr/bin/env python3
# derived_from_spec_hash: 840ff6cd1aa608e1
"""
Deterministic Phase 1 audit for papers/index.md per index_format.md v1.

Per Principle #9: every *_format.md must have a paired *_format-audit.py.

Usage:
    python papers/index_format-audit.py papers/index.md

Exit codes:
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

REQUIRED_FRONTMATTER_KEYS = {"name", "description", "tags", "format_version", "created", "updated"}

REQUIRED_BODY_SECTIONS = [
    "How papers are organized",
    "Topics",
    "Reproduction status",
    "Recently ingested",
    "Orphans (no inbound references)",
    "Format",
    "Ingesting a paper",
]

WIKILINK_RE = re.compile(r"\[\[([^\]\|]+)(?:\|[^\]]+)?\]\]")
HASH9_DIR_RE = re.compile(r"^[a-f0-9]{9}-[a-z0-9][a-z0-9\-]{0,79}$")


@dataclass
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    suggested_fix: str = ""
    migration_kind: str = ""


def audit(index_path: Path) -> list[Finding]:
    findings: list[Finding] = []

    if not index_path.exists():
        return [Finding(
            rule="index_format.md§1",
            severity=CRITICAL,
            path=str(index_path),
            message="papers/index.md missing.",
        )]

    text = index_path.read_text()

    # Frontmatter
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        findings.append(Finding(
            rule="index_format.md§2",
            severity=CRITICAL,
            path=str(index_path),
            message="papers/index.md missing YAML frontmatter.",
            suggested_fix="Add frontmatter per index_format.md §2.",
            migration_kind="papers_index_v0_to_v1",
        ))
        return findings

    fm = fm_match.group(1)
    present = {line.split(":", 1)[0].strip() for line in fm.splitlines() if ":" in line and not line.startswith(" ")}
    missing = REQUIRED_FRONTMATTER_KEYS - present
    for k in sorted(missing):
        findings.append(Finding(
            rule="index_format.md§2",
            severity=CRITICAL,
            path=str(index_path),
            message=f"Frontmatter missing required key: {k}",
            migration_kind="papers_index_v0_to_v1",
        ))

    # Required body sections
    body = text[fm_match.end():]
    last_pos = -1
    for section in REQUIRED_BODY_SECTIONS:
        m = re.search(rf"^##\s+{re.escape(section)}\s*$", body, re.MULTILINE)
        if not m:
            findings.append(Finding(
                rule="index_format.md§3",
                severity=CRITICAL,
                path=str(index_path),
                message=f"Body section missing: ## {section}",
                suggested_fix=f"Add the section per index_format.md §3.",
                migration_kind="papers_index_v0_to_v1",
            ))
        else:
            if m.start() < last_pos:
                findings.append(Finding(
                    rule="index_format.md§3",
                    severity=WARN,
                    path=str(index_path),
                    message=f"Body section '## {section}' is out of declared order.",
                ))
            last_pos = m.start()

    # Cross-check Topics wikilinks resolve
    papers_root = index_path.parent
    library_dirs = {d.name for d in papers_root.iterdir() if d.is_dir() and HASH9_DIR_RE.match(d.name)}

    topics_block = re.search(r"^##\s+Topics\s*\n(.*?)(?=\n##\s+|\Z)", body, re.DOTALL | re.MULTILINE)
    if topics_block:
        for link in WIKILINK_RE.findall(topics_block.group(1)):
            target = link.strip()
            if target in {"<hash9>-<slug>", "paper_format", "paper_format-audit"}:
                continue
            if target not in library_dirs:
                findings.append(Finding(
                    rule="index_format.md§6",
                    severity=CRITICAL,
                    path=str(index_path),
                    message=f"## Topics references unknown paper: [[{target}]]",
                    suggested_fix=f"Either ingest the paper or remove the link.",
                ))

    # Cross-check Reproduction status section: each row should reference a paper that has reproductions[]
    repro_block = re.search(r"^##\s+Reproduction status\s*\n(.*?)(?=\n##\s+|\Z)", body, re.DOTALL | re.MULTILINE)
    if repro_block:
        # Skip parsing rows in detail for v1 — just verify the section header is present (above)
        # and that it doesn't contain placeholder TODO text
        if "TODO" in repro_block.group(1) or "<hash9>-<slug>" in repro_block.group(1):
            findings.append(Finding(
                rule="index_format.md§4",
                severity=WARN,
                path=str(index_path),
                message="## Reproduction status contains placeholder text (TODO or <hash9>-<slug>) — should be auto-maintained from per-paper reproductions[].",
                suggested_fix="Run /rr-audit --fix to regenerate the table from current paper data.",
                migration_kind="papers_index_v0_to_v1",
            ))

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    index_path = Path(argv[1])
    findings = audit(index_path)
    critical = sum(1 for f in findings if f.severity == CRITICAL)
    warn = sum(1 for f in findings if f.severity == WARN)
    print(json.dumps({
        "audit": "index_format",
        "target": str(index_path),
        "critical_count": critical,
        "warn_count": warn,
        "findings": [asdict(f) for f in findings],
    }, indent=2))
    return 1 if critical > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
