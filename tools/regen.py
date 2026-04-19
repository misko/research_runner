#!/usr/bin/env python3
"""
research_runner regen — §13 regen discipline (per audits/2026-04-17/spec_audit.md Bucket 1).

Detects stale derived files and orphan wikilinks. v1 reports stale; the actual
regeneration of derived content is a Claude task (read the source, write the
derived file). This tool ensures we know WHEN regeneration is needed.

Usage:
    python tools/regen.py check                     # report stale derived files
    python tools/regen.py wikilinks [--fix-broken]  # walk all .md files, find unresolved [[wikilinks]]
    python tools/regen.py stamp DERIVED_PATH        # update derived_from_spec_hash for one file
    python tools/regen.py stamp-all                 # stamp every derived file as up-to-date

The "derived from" map lives in tools/regen_manifest.json. Each derived file
carries `derived_from_spec_hash: <sha256[:16]>` in its frontmatter (or as a
header comment for .py files) where the hash is sha256 of the concatenated
source files' content.

Per the spec_audit recommendation, this tool is the foundation that the prior
modularization debate set as a precondition for further restructuring (the
empirical regen-frequency-of-zero problem).

Exit codes:
    0 — no stale files / no broken wikilinks
    1 — stale files or broken wikilinks found
    2 — driver error
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MANIFEST_PATH = "tools/regen_manifest.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} regen: {msg}", file=sys.stderr, flush=True)


def load_manifest(workspace: Path) -> list[dict]:
    path = workspace / MANIFEST_PATH
    if not path.exists():
        log(f"manifest missing at {path}", level="ERROR")
        sys.exit(2)
    return json.loads(path.read_text()).get("derivations", [])


def hash_sources(workspace: Path, source_paths: list[str]) -> str:
    """sha256 of concatenated source file contents, truncated to 16 hex chars."""
    h = hashlib.sha256()
    for src_rel in source_paths:
        src = workspace / src_rel
        if not src.exists():
            return "MISSING_SOURCE"
        h.update(f"<<<{src_rel}>>>\n".encode())
        h.update(src.read_bytes())
    return h.hexdigest()[:16]


def read_existing_hash(derived: Path) -> str | None:
    """Extract derived_from_spec_hash from frontmatter (.md/.template) or header comment (.py)."""
    if not derived.exists():
        return None
    text = derived.read_text(errors="replace")
    # Frontmatter (allows leading HTML comments / shebangs)
    fm_match = re.search(r"^---\n(.*?)\n---\n", text[:4096], re.DOTALL | re.MULTILINE)
    if fm_match:
        m = re.search(r"^derived_from_spec_hash:\s*\"?([a-f0-9]{16})\"?\s*$", fm_match.group(1), re.MULTILINE)
        if m:
            return m.group(1)
    # Python header comment: # derived_from_spec_hash: ABCDEF...
    m = re.search(r"^#\s*derived_from_spec_hash:\s*([a-f0-9]{16})\s*$", text, re.MULTILINE)
    return m.group(1) if m else None


def stamp_file(derived: Path, new_hash: str) -> bool:
    """Write/update derived_from_spec_hash. Returns True on change."""
    if not derived.exists():
        return False
    text = derived.read_text(errors="replace")
    suffix = derived.suffix

    # Detect frontmatter: --- ... --- in first 4KB (allows leading HTML comments).
    fm_match = re.search(r"^---\n(.*?)\n---\n", text[:4096], re.DOTALL | re.MULTILINE)
    if fm_match:
        # Markdown / template with frontmatter: insert/update inside frontmatter
        if re.search(r"^derived_from_spec_hash:", text, re.MULTILINE):
            new_text = re.sub(r"^derived_from_spec_hash:.*$",
                              f'derived_from_spec_hash: "{new_hash}"', text, count=1, flags=re.MULTILINE)
        else:
            # Insert before closing --- (anchored at the matched location)
            fm_start = fm_match.start()
            fm_end = fm_match.end()  # right after the closing ---\n
            # Build: original up to closing ---\n, but insert the line before it
            inner_end = text.rfind("\n---\n", fm_start, fm_end)
            new_text = text[:inner_end] + f'\nderived_from_spec_hash: "{new_hash}"' + text[inner_end:]
        if new_text != text:
            derived.write_text(new_text)
            return True
        return False

    if suffix == ".py":
        # Header comment: insert after shebang or at top
        existing = re.search(r"^#\s*derived_from_spec_hash:.*$", text, re.MULTILINE)
        if existing:
            new_text = re.sub(r"^#\s*derived_from_spec_hash:.*$",
                              f"# derived_from_spec_hash: {new_hash}", text, count=1, flags=re.MULTILINE)
        else:
            lines = text.splitlines(keepends=True)
            insert_at = 1 if lines and lines[0].startswith("#!") else 0
            lines.insert(insert_at, f"# derived_from_spec_hash: {new_hash}\n")
            new_text = "".join(lines)
        if new_text != text:
            derived.write_text(new_text)
            return True
        return False

    if suffix == ".template" or suffix == ".json":
        # Skip stamping these — they're consumed verbatim. Hash check still
        # detects staleness but no in-file marker.
        return False

    return False


# ===== check ==================================================================


@dataclass
class StaleEntry:
    derived: str
    expected_hash: str
    actual_hash: str | None
    sources: list[str]
    reason: str  # "missing_hash" | "hash_mismatch" | "missing_source" | "missing_derived"


def check(workspace: Path) -> list[StaleEntry]:
    manifest = load_manifest(workspace)
    stale: list[StaleEntry] = []
    for entry in manifest:
        derived_rel = entry["derived"]
        sources = entry["sources"]
        derived = workspace / derived_rel

        if not derived.exists():
            stale.append(StaleEntry(derived_rel, "n/a", None, sources, "missing_derived"))
            continue

        expected = hash_sources(workspace, sources)
        if expected == "MISSING_SOURCE":
            stale.append(StaleEntry(derived_rel, "n/a", None, sources, "missing_source"))
            continue

        actual = read_existing_hash(derived)
        if actual is None:
            stale.append(StaleEntry(derived_rel, expected, None, sources, "missing_hash"))
        elif actual != expected:
            stale.append(StaleEntry(derived_rel, expected, actual, sources, "hash_mismatch"))

    return stale


def cmd_check(workspace: Path) -> int:
    stale = check(workspace)
    if not stale:
        log("all derived files up to date")
        return 0
    log(f"{len(stale)} stale derived file(s):", level="WARN")
    for e in stale:
        sources = ", ".join(e.sources)
        if e.reason == "missing_hash":
            log(f"  STALE [missing_hash] {e.derived} (no derived_from_spec_hash; sources: {sources})", level="WARN")
            log(f"      → run: python3 tools/regen.py stamp {e.derived}", level="WARN")
        elif e.reason == "hash_mismatch":
            log(f"  STALE [hash_mismatch] {e.derived}", level="WARN")
            log(f"      expected={e.expected_hash} actual={e.actual_hash} sources: {sources}", level="WARN")
            log(f"      → review {e.derived} against {sources}, then: python3 tools/regen.py stamp {e.derived}", level="WARN")
        elif e.reason == "missing_source":
            log(f"  STALE [missing_source] {e.derived} sources: {sources}", level="ERROR")
        elif e.reason == "missing_derived":
            log(f"  MISSING {e.derived} (declared in manifest, not on disk; sources: {sources})", level="ERROR")
    return 1


# ===== stamp ==================================================================


def cmd_stamp(workspace: Path, derived_rel: str) -> int:
    manifest = load_manifest(workspace)
    entry = next((e for e in manifest if e["derived"] == derived_rel), None)
    if entry is None:
        log(f"derived path {derived_rel!r} not in manifest", level="ERROR")
        return 2
    derived = workspace / derived_rel
    if not derived.exists():
        log(f"derived file missing on disk: {derived}", level="ERROR")
        return 2
    new_hash = hash_sources(workspace, entry["sources"])
    if new_hash == "MISSING_SOURCE":
        log(f"one or more sources missing for {derived_rel}", level="ERROR")
        return 2
    changed = stamp_file(derived, new_hash)
    if changed:
        log(f"stamped {derived_rel} = {new_hash}")
    else:
        log(f"{derived_rel} already at {new_hash} (or unstampable file type)")
    return 0


def cmd_stamp_all(workspace: Path) -> int:
    """Iterate until fixed point: stamping a source mutates it, which can change hashes
    of files depending on that source. Loop until no more changes (max 5 passes)."""
    manifest = load_manifest(workspace)
    total_stamped = 0
    for pass_num in range(1, 6):
        n_stamped = 0
        for entry in manifest:
            derived = workspace / entry["derived"]
            if not derived.exists():
                if pass_num == 1:
                    log(f"skip (missing): {entry['derived']}", level="WARN")
                continue
            new_hash = hash_sources(workspace, entry["sources"])
            if new_hash == "MISSING_SOURCE":
                if pass_num == 1:
                    log(f"skip (missing source): {entry['derived']}", level="WARN")
                continue
            if stamp_file(derived, new_hash):
                n_stamped += 1
        total_stamped += n_stamped
        log(f"pass {pass_num}: stamped {n_stamped} file(s)")
        if n_stamped == 0:
            break
    log(f"converged after {pass_num} pass(es); total stamps applied: {total_stamped}")
    return 0


# ===== wikilinks ==============================================================


WIKILINK_RE = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|[^\]]+)?\]\]")


def collect_wikilink_targets(workspace: Path) -> set[str]:
    """Build the set of valid wikilink targets (filenames without extension, basename only)."""
    targets: set[str] = set()
    for ext in ("md", "py", "template"):
        for p in workspace.rglob(f"*.{ext}"):
            if any(part.startswith(".") for part in p.parts):
                continue
            stem = p.stem
            # For .md.template, strip .md too
            if p.name.endswith(".md.template"):
                stem = p.name[:-len(".md.template")]
            targets.add(stem)
            # Also add path-form (some links use templates/<type>/README)
            rel = p.relative_to(workspace)
            targets.add(str(rel.with_suffix("")))
            if p.name.endswith(".md.template"):
                targets.add(str(rel.with_suffix("").with_suffix("")))
    return targets


def cmd_wikilinks(workspace: Path) -> int:
    targets = collect_wikilink_targets(workspace)
    broken: list[tuple[Path, int, str]] = []
    placeholder_re = re.compile(r"^<[^\]]*>$|^[A-Z]{4,}.*$")  # <hash9>-<slug>, HASH9, etc.
    for md in workspace.rglob("*.md"):
        if any(part.startswith(".") for part in md.parts):
            continue
        try:
            text = md.read_text(errors="replace")
        except Exception:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in WIKILINK_RE.finditer(line):
                target = m.group(1).strip()
                # Skip obvious placeholders / templates
                if "<" in target or target.startswith("#"):
                    continue
                # Skip example/illustrative wikilinks (heuristics)
                if target in {"hash9-slug", "<hash9>-<slug>"}:
                    continue
                # Resolve: try basename, basename-without-extension, and as path
                if target in targets:
                    continue
                # Try to match as relative path (e.g. ../papers/index resolves)
                resolved = (md.parent / target).resolve()
                rr = resolved.relative_to(workspace) if str(resolved).startswith(str(workspace)) else None
                if rr and (workspace / rr).exists():
                    continue
                if rr and any((workspace / (str(rr) + ext)).exists()
                              for ext in (".md", ".py", ".md.template", ".template")):
                    continue
                # Skip obvious example/illustrative wikilinks (single uppercase letter, or "wikilink" / "...")
                if target in {"wikilink", "...", "A", "B", "C", "X", "Y", "Z"} or re.fullmatch(r"\.\.\.", target):
                    continue
                broken.append((md, lineno, target))

    if not broken:
        log(f"no broken wikilinks found across {sum(1 for _ in workspace.rglob('*.md') if not any(p.startswith('.') for p in _.parts))} .md files")
        return 0
    log(f"{len(broken)} unresolved wikilink(s):", level="WARN")
    for src, lineno, target in broken[:50]:
        rel = src.relative_to(workspace)
        log(f"  {rel}:{lineno}  [[{target}]]", level="WARN")
    if len(broken) > 50:
        log(f"  ... and {len(broken) - 50} more", level="WARN")
    return 1


# ===== CLI ====================================================================


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="research_runner regen discipline (§13)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="Report stale derived files (no edits)")
    sub.add_parser("wikilinks", help="Walk .md files; report unresolved [[wikilinks]]")
    p_stamp = sub.add_parser("stamp", help="Update derived_from_spec_hash for one file")
    p_stamp.add_argument("derived", help="Path relative to workspace")
    sub.add_parser("stamp-all", help="Stamp every derived file as up-to-date (initial baseline)")

    args = parser.parse_args(argv)
    workspace = args.workspace.resolve()

    if args.cmd == "check":
        return cmd_check(workspace)
    if args.cmd == "wikilinks":
        return cmd_wikilinks(workspace)
    if args.cmd == "stamp":
        return cmd_stamp(workspace, args.derived)
    if args.cmd == "stamp-all":
        return cmd_stamp_all(workspace)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
