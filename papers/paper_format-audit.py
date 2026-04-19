#!/usr/bin/env python3
# derived_from_spec_hash: e5943f1acefe292a
"""
Deterministic audit (Phase 1) for paper pages.

Per Principle #9 of research_runner.md: every *_format.md must have a paired *_format-audit.py.
Implements every rule from paper_format.md that can be checked deterministically.
Semantic checks (summary on-topic, contributions accurate) are Phase 2 (LLM Auditor swarm).

Usage:
    python paper_format-audit.py <papers_dir>
    # audits every <hash9>-<slug>/ subdirectory under <papers_dir>

    python paper_format-audit.py --paper <papers_dir>/<hash9>-<slug>/
    # audits a single paper directory

Exit code:
    0 — no CRITICAL findings
    1 — at least one CRITICAL finding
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
    "id", "title", "authors", "year", "keywords",
    "projects", "cites_internal", "cited_by_internal",
    "implementations", "tags", "created", "updated",
}

REQUIRED_BODY_SECTIONS = [
    "Summary", "Key contributions", "Relevance to our projects",
    "Internal citations", "Cited by",
]
OPTIONAL_BODY_SECTIONS = ["Reproduction essentials", "Reproductions", "Open questions", "Notes"]
# Required on paper_kind: trained-model (treated as REQUIRED in that case)
REQUIRED_BODY_SECTIONS_TRAINED_MODEL = ["Reproductions"]

REQUIRED_REPRODUCTION_KEYS = {
    "by_project", "model_id", "status", "headline_target", "headline_actual",
    "gap", "tolerance", "within_tolerance", "iterations",
    "final_experiment", "final_branch", "final_commit",
    "iteration_chain", "last_updated",
}
VALID_REPRODUCTION_STATUSES = {"reproduced", "attempted", "failed", "abandoned"}

# v2 reproduction-essentials top-level keys: WARN if missing on paper_kind=trained-model.
# `models` is the new (v2) list form; `headline_metric` selects one model.
# `tolerance` is recommended (defaults to 5% of headline value if absent).
REPRODUCTION_FRONTMATTER_KEYS_V2 = {
    "models", "headline_metric",
}

# v1 (deprecated) singular keys. If any of these appear, WARN with a migration hint.
LEGACY_REPRODUCTION_FRONTMATTER_KEYS = {
    "model", "dataset", "training_recipe",
}

# Required sub-fields per `models[]` entry. Keys must appear at indent level 2 (4 spaces)
# under a `- id:` list-item line. We do not parse YAML strictly here; we look for
# `id:` / `name:` / `architecture:` / `features:` / `dataset:` / `training:` /
# `evaluation:` / `results:` lines within each model block.
REQUIRED_MODEL_KEYS = {
    "id", "name", "architecture", "features", "dataset", "training",
    "evaluation", "results",
}
REQUIRED_MODEL_DATASET_KEYS = {"name", "split"}
REQUIRED_MODEL_TRAINING_KEYS = {"optimizer", "cross_validation"}
REQUIRED_MODEL_EVALUATION_KEYS = {"protocol", "metric"}
REQUIRED_HEADLINE_METRIC_KEYS = {"model_id", "name", "value"}

REQUIRED_FILES = ["summary.md", "paper.pdf"]

DIR_RE = re.compile(r"^([a-f0-9]{9})-([a-z0-9][a-z0-9\-]{0,79})$")
WIKILINK_RE = re.compile(r"\[\[([^\]\|]+)(?:\|[^\]]+)?\]\]")


@dataclass
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    suggested_fix: str = ""
    # Optional: when set, marks this WARN as eligible for /rr-migrate-schema fan-out.
    # The string is a stable kind identifier matched against a migration-prompt registry.
    migration_kind: str = ""


def audit_paper(paper_dir: Path, library_dirs: set[str]) -> list[Finding]:
    findings: list[Finding] = []

    # Directory name format
    m = DIR_RE.match(paper_dir.name)
    if not m:
        findings.append(Finding(
            rule="paper_format.md§1",
            severity=CRITICAL,
            path=str(paper_dir),
            message=f"Directory name does not match <hash9>-<slug> pattern (9 hex chars, dash, kebab-slug).",
            suggested_fix="Rename to <hash9>-<slug> per research_runner.md §3.9.",
        ))
        dir_hash = None
    else:
        dir_hash = m.group(1)

    # Required files
    for f in REQUIRED_FILES:
        if not (paper_dir / f).exists():
            findings.append(Finding(
                rule="paper_format.md§1",
                severity=CRITICAL,
                path=str(paper_dir / f),
                message=f"Required file missing: {f}",
            ))

    summary_path = paper_dir / "summary.md"
    if not summary_path.exists():
        return findings

    text = summary_path.read_text()

    # Frontmatter
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not fm_match:
        findings.append(Finding(
            rule="paper_format.md§2",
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
            rule="paper_format.md§2",
            severity=CRITICAL,
            path=str(summary_path),
            message=f"Frontmatter missing required key: {k}",
        ))

    # id must be 9 hex chars (hash9 per research_runner.md §3.9) AND match dir hash
    id_match = re.search(r'^id:\s*"?([^"\s]+)"?\s*$', fm, re.MULTILINE)
    if id_match:
        id_value = id_match.group(1)
        if not re.fullmatch(r"[a-f0-9]{9}", id_value):
            findings.append(Finding(
                rule="paper_format.md§2 / research_runner.md §3.9",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"Frontmatter id={id_value!r} is not a valid hash9 (must be exactly 9 lowercase hex chars).",
                suggested_fix="Compute hash9 = sha256(title + first_author + year)[:9] and use that as the id.",
            ))
        elif dir_hash and id_value != dir_hash:
            findings.append(Finding(
                rule="paper_format.md§2",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"Frontmatter id={id_value} != directory hash {dir_hash}.",
                suggested_fix="Make id match the directory <hash9> prefix.",
            ))

    # paper_kind classification (optional; default 'other')
    pk_match = re.search(r"^paper_kind:\s*(\S+)\s*$", fm, re.MULTILINE)
    paper_kind = pk_match.group(1) if pk_match else "other"

    # Reproduction-essentials check: WARN on trained-model papers missing fields
    if paper_kind == "trained-model":
        # v2: top-level required keys
        for key in sorted(REPRODUCTION_FRONTMATTER_KEYS_V2):
            if not re.search(rf"^{key}:", fm, re.MULTILINE):
                findings.append(Finding(
                    rule="paper_format.md§2 (reproduction-essentials v2)",
                    severity=WARN,
                    path=str(summary_path),
                    message=f"paper_kind=trained-model but v2 reproduction-essentials field missing: {key}",
                    suggested_fix=f"Re-run /rr-ingest-paper --re-ingest to extract {key}, or add it manually per paper_format.md v2.",
                ))

        # Legacy v1 keys → WARN with migration hint and migration_kind tag
        for key in sorted(LEGACY_REPRODUCTION_FRONTMATTER_KEYS):
            if re.search(rf"^{key}:", fm, re.MULTILINE):
                findings.append(Finding(
                    rule="paper_format.md§2 (legacy v1 reproduction-essentials)",
                    severity=WARN,
                    path=str(summary_path),
                    message=f"Legacy v1 frontmatter key '{key}' detected. Migrate to v2 'models: [...]' list form.",
                    suggested_fix="Move the contents into a single `models[]` entry; remove the top-level singular key. See paper_format.md v2 example.",
                    migration_kind="paper_v1_to_v2_models",
                ))

        # v2 models list: parse each entry and check required sub-fields
        models_block_match = re.search(r"^models:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
        if models_block_match:
            models_block = models_block_match.group(1)
            # Split on lines starting with "  - " (2-space indent + dash)
            entry_starts = [m.start() for m in re.finditer(r"^[ \t]+-\s+id:", models_block, re.MULTILINE)]
            if not entry_starts:
                findings.append(Finding(
                    rule="paper_format.md§2 (reproduction-essentials v2)",
                    severity=WARN,
                    path=str(summary_path),
                    message="`models:` is present but has no entries (need at least one `- id: ...` line).",
                    suggested_fix="Add at least one model block. paper_kind=trained-model implies the paper trained ≥1 model.",
                ))
            else:
                # Slice into per-entry chunks
                entry_starts.append(len(models_block))
                for i in range(len(entry_starts) - 1):
                    chunk = models_block[entry_starts[i]:entry_starts[i + 1]]
                    # Top-level keys per model (look for `key:` at the indent level of the entry's children)
                    present_keys = set(re.findall(r"^[ \t]{4,}([a-z_]+):", chunk, re.MULTILINE))
                    # The `- id:` line itself
                    if re.search(r"-\s+id:", chunk):
                        present_keys.add("id")
                    missing_model = REQUIRED_MODEL_KEYS - present_keys
                    if missing_model:
                        # Try to extract the model id for a friendlier message
                        id_m = re.search(r"-\s+id:\s*\"?([^\"\n]+)\"?", chunk)
                        mid = id_m.group(1).strip() if id_m else f"<model #{i+1}>"
                        for k in sorted(missing_model):
                            findings.append(Finding(
                                rule="paper_format.md§2 (reproduction-essentials v2 / models[].keys)",
                                severity=WARN,
                                path=str(summary_path),
                                message=f"models[id={mid}] missing required key: {k}",
                                suggested_fix=f"Add `{k}: ...` to that model's block per paper_format.md v2.",
                            ))

        # headline_metric must include model_id, name, value
        hm_block_match = re.search(r"^headline_metric:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
        if hm_block_match:
            hm_present = set(re.findall(r"^[ \t]+([a-z_]+):", hm_block_match.group(1), re.MULTILINE))
            for k in sorted(REQUIRED_HEADLINE_METRIC_KEYS - hm_present):
                findings.append(Finding(
                    rule="paper_format.md§2 (reproduction-essentials v2 / headline_metric)",
                    severity=WARN,
                    path=str(summary_path),
                    message=f"headline_metric missing required key: {k}",
                    suggested_fix=f"Add `{k}: ...` under headline_metric. `model_id` MUST match a `models[].id`.",
                ))
            # Cross-check: model_id must reference an actual models[].id
            mid_m = re.search(r"^[ \t]+model_id:\s*\"?([^\"\n]+)\"?", hm_block_match.group(1), re.MULTILINE)
            if mid_m and models_block_match:
                referenced = mid_m.group(1).strip()
                model_ids = re.findall(r"-\s+id:\s*\"?([^\"\n]+)\"?", models_block_match.group(1))
                model_ids = [m.strip() for m in model_ids]
                if referenced not in model_ids:
                    findings.append(Finding(
                        rule="paper_format.md§2 (reproduction-essentials v2 / headline_metric.model_id)",
                        severity=CRITICAL,
                        path=str(summary_path),
                        message=f"headline_metric.model_id='{referenced}' does not match any models[].id ({model_ids}).",
                        suggested_fix=f"Set model_id to one of: {model_ids}",
                    ))

        # v3: Reproductions section + reproductions: list field on trained-model papers
        body = text[fm_match.end():]
        if not re.search(r"^##\s+Reproductions\s*$", body, re.MULTILINE):
            findings.append(Finding(
                rule="paper_format.md§2 (reproductions v3)",
                severity=WARN,
                path=str(summary_path),
                message="paper_kind=trained-model but ## Reproductions body section missing.",
                suggested_fix="Add a ## Reproductions table per paper_format.md §body sections (auto-maintained by /rr-analyze-run Step 7.5).",
            ))

        # Validate reproductions: list entries (optional list — but if present, sub-fields are required)
        repro_block_match = re.search(
            r"^reproductions:\s*(\[\]|\n((?:[ \t]+.+\n?)+))", fm, re.MULTILINE,
        )
        if repro_block_match and repro_block_match.group(2):
            entries = re.split(r"\n(?=[ \t]+-\s+by_project:)", "\n" + repro_block_match.group(2))
            entries = [e for e in entries if e.strip()]
            for i, entry in enumerate(entries):
                keys = set(re.findall(r"^[ \t]+(?:-\s+)?([a-z_]+):", entry, re.MULTILINE))
                missing = REQUIRED_REPRODUCTION_KEYS - keys
                for k in sorted(missing):
                    findings.append(Finding(
                        rule="paper_format.md§2 (reproductions v3 / entry keys)",
                        severity=WARN,
                        path=str(summary_path),
                        message=f"reproductions[{i}] missing required key: {k}",
                        suggested_fix="See paper_format.md v3 reproductions schema. Auto-populated by /rr-analyze-run.",
                    ))
                # status enum check
                st_m = re.search(r"^[ \t]+(?:-\s+)?status:\s*(\S+)", entry, re.MULTILINE)
                if st_m and st_m.group(1) not in VALID_REPRODUCTION_STATUSES:
                    findings.append(Finding(
                        rule="paper_format.md§2 (reproductions v3 / status enum)",
                        severity=CRITICAL,
                        path=str(summary_path),
                        message=f"reproductions[{i}].status={st_m.group(1)!r} not in {sorted(VALID_REPRODUCTION_STATUSES)}",
                    ))
                # Cross-check: model_id must match a models[].id
                if models_block_match:
                    mid_m = re.search(r"^[ \t]+(?:-\s+)?model_id:\s*\"?([^\"\n]+)\"?", entry, re.MULTILINE)
                    if mid_m:
                        referenced = mid_m.group(1).strip()
                        model_ids = [m.strip() for m in re.findall(r"-\s+id:\s*\"?([^\"\n]+)\"?", models_block_match.group(1))]
                        if referenced not in model_ids:
                            findings.append(Finding(
                                rule="paper_format.md§2 (reproductions v3 / model_id cross-check)",
                                severity=CRITICAL,
                                path=str(summary_path),
                                message=f"reproductions[{i}].model_id='{referenced}' does not match any models[].id ({model_ids}).",
                            ))

        # Reproduction essentials body section should be present too
        if not re.search(r"^##\s+Reproduction essentials\s*$", text[fm_match.end():], re.MULTILINE):
            findings.append(Finding(
                rule="paper_format.md§2 (reproduction-essentials)",
                severity=WARN,
                path=str(summary_path),
                message="paper_kind=trained-model but ## Reproduction essentials body section missing.",
                suggested_fix="Add the section per paper_format.md §body sections (one ### subsection per model).",
            ))

    # feature_dependencies: optional list. If present, each entry must have kind/source_url/version.
    # Capture the whole indented block (any line starting with whitespace) until the next
    # top-level (zero-indent) key.
    fd_block = re.search(
        r"^feature_dependencies:\s*(\[\]|\n((?:[ \t]+.+\n?)+))",
        fm, re.MULTILINE,
    )
    if fd_block and fd_block.group(2):
        # Each entry begins with a `  - kind:` line; subsequent indented lines without
        # leading dash are that entry's continuation.
        entries = re.split(r"\n(?=[ \t]+-\s+kind:)", "\n" + fd_block.group(2))
        entries = [e for e in entries if e.strip()]
        for i, entry in enumerate(entries):
            # Capture top-level keys for this entry: lines with `- key:` OR plain `key:` at deeper indent
            keys = set(re.findall(r"^[ \t]+(?:-\s+)?([a-z_]+):", entry, re.MULTILINE))
            for required in ("kind", "source_url", "version"):
                if required not in keys:
                    findings.append(Finding(
                        rule="paper_format.md / feature_format.md (feature_dependencies)",
                        severity=WARN,
                        path=str(summary_path),
                        message=f"feature_dependencies[{i}] missing required key: {required}",
                        suggested_fix="Re-run /rr-extract-features <paper-id> to backfill. See feature_format.md.",
                    ))

    # recreate_details linkage check: CRITICAL if linked but file missing
    rd_match = re.search(r"^recreate_details:\s*\"?\[\[([^\]]+)\]\]\"?\s*$", fm, re.MULTILINE)
    if rd_match:
        target = rd_match.group(1).strip()
        # Also look for "See also: [[recreate_details]]" in body
        rd_file = paper_dir / "recreate_details.md"
        if not rd_file.exists():
            findings.append(Finding(
                rule="paper_format.md (sibling files)",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"summary.md frontmatter declares recreate_details: [[{target}]] but recreate_details.md does not exist.",
                suggested_fix="Either remove the recreate_details frontmatter line, or run /rr-reproduce-metrics to write the file.",
            ))

    # Required body sections in order
    body = text[fm_match.end():]
    last_pos = -1
    for section in REQUIRED_BODY_SECTIONS:
        m = re.search(rf"^##\s+{re.escape(section)}\s*$", body, re.MULTILINE)
        if not m:
            findings.append(Finding(
                rule="paper_format.md§2",
                severity=CRITICAL,
                path=str(summary_path),
                message=f"Body section missing: ## {section}",
            ))
        else:
            if m.start() < last_pos:
                findings.append(Finding(
                    rule="paper_format.md§2",
                    severity=WARN,
                    path=str(summary_path),
                    message=f"Body section '## {section}' is out of declared order.",
                ))
            last_pos = m.start()

    # Wikilink resolution for cites_internal / cited_by_internal
    for key in ("cites_internal", "cited_by_internal"):
        block = re.search(rf"^{key}:\s*(.+?)(?:\n[a-zA-Z_]|\n---)", fm, re.DOTALL | re.MULTILINE)
        if not block:
            continue
        for link in WIKILINK_RE.findall(block.group(1)):
            target = link.strip()
            if target == f"<hash9>-<slug>":  # template placeholder
                continue
            if target not in library_dirs:
                findings.append(Finding(
                    rule="paper_format.md§5",
                    severity=CRITICAL,
                    path=str(summary_path),
                    message=f"{key} wikilink does not resolve: [[{target}]]",
                    suggested_fix="Either ingest the cited paper or remove the link.",
                ))

    # Orphan check: no inbound references at all → WARN
    proj_block = re.search(r"^projects:\s*(.+?)(?:\n[a-zA-Z_]|\n---)", fm, re.DOTALL | re.MULTILINE)
    cited_block = re.search(r"^cited_by_internal:\s*(.+?)(?:\n[a-zA-Z_]|\n---)", fm, re.DOTALL | re.MULTILINE)
    proj_links = WIKILINK_RE.findall(proj_block.group(1)) if proj_block else []
    cited_links = WIKILINK_RE.findall(cited_block.group(1)) if cited_block else []
    if not proj_links and not cited_links:
        findings.append(Finding(
            rule="paper_format.md§5 (orphan)",
            severity=WARN,
            path=str(paper_dir),
            message="Orphan paper: no inbound references from any project or other paper.",
            suggested_fix="Add `projects` link to the project that motivated the ingest, or accept as orphan.",
        ))

    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2

    if argv[1] == "--paper":
        paper_dir = Path(argv[2])
        papers_root = paper_dir.parent
    else:
        papers_root = Path(argv[1])
        paper_dir = None

    if not papers_root.is_dir():
        print(f"ERROR: {papers_root} is not a directory", file=sys.stderr)
        return 2

    library_dirs = {d.name for d in papers_root.iterdir() if d.is_dir() and DIR_RE.match(d.name)}

    paper_dirs = [paper_dir] if paper_dir else sorted(d for d in papers_root.iterdir() if d.is_dir() and DIR_RE.match(d.name))

    all_findings: list[dict] = []
    critical = 0
    warn = 0
    for d in paper_dirs:
        findings = audit_paper(d, library_dirs)
        for f in findings:
            all_findings.append(asdict(f))
            if f.severity == CRITICAL:
                critical += 1
            elif f.severity == WARN:
                warn += 1

    print(json.dumps({
        "audit": "paper_format",
        "papers_root": str(papers_root),
        "papers_audited": len(paper_dirs),
        "critical_count": critical,
        "warn_count": warn,
        "findings": all_findings,
    }, indent=2))

    return 1 if critical > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
