#!/usr/bin/env python3
"""
research_runner init-project — instantiate a new project from a templates/<type>/.

Per research_runner.md §3.6: copies templates/<type>/ into a new project dir,
runs placeholder substitution, runs audit (Phase 1) on the result.

Usage:
    python tools/init_project.py SLUG --type TYPE [--path PATH]

    SLUG       project slug (kebab-case, used as directory name and frontmatter `name`)
    --type     one of: ml_training, data_generation, paper_recreation, benchmark_comparison
    --path     destination dir (default: projects/<slug>/ relative to workspace)
    --workspace PATH  workspace root (default: cwd)
    --git      run `git init` in the new project dir (default: skip)
    --no-audit don't run the post-init audit

Behavior:
    1. Validate type and verify templates/<type>/experiment_format-audit.py exists (Principle #9).
    2. Refuse to overwrite an existing project dir.
    3. Copy templates/<type>/ contents into the destination.
    4. Substitute placeholders: <PROJECT_SLUG> → SLUG, <PROJECT_NAME> → SLUG,
       <YYYY-MM-DD> → today.
    5. Rename project.md.template → project.md.
    6. Initialize empty experiments/ and (per type) any required subdirs.
    7. Copy _templates/frontier.md.template → current_frontier.md (with substitution).
    8. Initialize project log.md.
    9. Optionally `git init`.
    10. Run audit (Phase 1) on the new project; report findings.

Exit codes:
    0 — project created (audit may still report findings; check the report)
    1 — project created but post-init audit found CRITICAL findings
    2 — error (invalid type, dest exists, missing template, missing paired audit)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VALID_TYPES = {"ml_training", "data_generation", "paper_recreation", "benchmark_comparison"}

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,79}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} init-project: {msg}", file=sys.stderr, flush=True)


def substitute(text: str, slug: str) -> str:
    return (text
            .replace("<PROJECT_SLUG>", slug)
            .replace("<PROJECT_NAME>", slug)
            .replace("<PROJECT>", slug)
            .replace("<YYYY-MM-DD>", today_str()))


def copy_template_tree(src_root: Path, dst_root: Path, slug: str) -> None:
    """Copy template files, substituting placeholders in .md / .py / .template files.
    skeleton/ contents are flattened to project root (so train.py etc. land at the
    project root, not inside skeleton/)."""
    for src in src_root.rglob("*"):
        rel = src.relative_to(src_root)

        # Flatten skeleton/: its contents go to project root
        if rel.parts and rel.parts[0] == "skeleton":
            if src.name == ".gitkeep":
                continue  # nothing to copy
            rel = Path(*rel.parts[1:])  # strip skeleton/
            if not rel.parts:
                continue  # was the dir itself

        dst = dst_root / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue

        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in {".md", ".py", ".template"} or src.name.endswith(".md.template"):
            try:
                content = src.read_text()
                dst.write_text(substitute(content, slug))
            except UnicodeDecodeError:
                shutil.copy2(src, dst)
        else:
            shutil.copy2(src, dst)


def setup_frontier(workspace: Path, project_repo: Path, slug: str) -> None:
    archetype = workspace / "_templates" / "frontier.md.template"
    if not archetype.exists():
        return
    out = project_repo / "current_frontier.md"
    out.write_text(substitute(archetype.read_text(), slug))


def setup_log(project_repo: Path, slug: str) -> None:
    log_path = project_repo / "log.md"
    log_path.write_text(
        f"---\n"
        f"name: {slug}-log\n"
        f"description: Append-only chronological log for project {slug}.\n"
        f"tags: [log, project]\n"
        f"created: {today_str()}\n"
        f"updated: {today_str()}\n"
        f"---\n\n"
        f"# {slug} Log\n\n"
        f"Append-only. Newest entries at the bottom. Format: `## [YYYY-MM-DD] <op> | <title>`.\n\n"
        f"---\n\n"
        f"## [{today_str()}] project-init | {slug}\n"
        f"Project initialized via tools/init_project.py.\n"
    )


def append_workspace_log(workspace: Path, slug: str, type_: str) -> None:
    log_path = workspace / "log.md"
    if not log_path.exists():
        return
    entry = f"\n## [{today_str()}] project-init | {slug}\nInitialized {type_} project at projects/{slug}/.\n"
    with open(log_path, "a") as f:
        f.write(entry)


def maybe_rename_template(src: Path) -> Path | None:
    """templates/<type>/project.md.template → project.md (after copy + substitution)."""
    if src.name == "project.md.template":
        new = src.with_name("project.md")
        src.rename(new)
        return new
    return None


def post_init_rename(project_repo: Path) -> None:
    """Rename .template files to their final names."""
    for tmpl in project_repo.rglob("*.template"):
        # Skip the workspace-level _templates/ (shouldn't be in project but defensive)
        if "_templates" in tmpl.parts:
            continue
        # project.md.template → project.md
        if tmpl.name == "project.md.template":
            tmpl.rename(tmpl.with_name("project.md"))


def ensure_dirs(project_repo: Path, type_: str) -> None:
    """Create empty subdirs the project type expects."""
    (project_repo / "experiments").mkdir(parents=True, exist_ok=True)
    (project_repo / "src").mkdir(parents=True, exist_ok=True)
    if type_ == "data_generation":
        (project_repo / "releases").mkdir(parents=True, exist_ok=True)
    if type_ == "benchmark_comparison":
        (project_repo / "models").mkdir(parents=True, exist_ok=True)
        (project_repo / "datasets").mkdir(parents=True, exist_ok=True)
        (project_repo / "adapters").mkdir(parents=True, exist_ok=True)


def run_post_init_audit(workspace: Path, project_repo: Path) -> tuple[int, dict]:
    """Run the audit driver on the new project; return (exit_code, parsed_report)."""
    audit_script = workspace / "tools" / "audit.py"
    if not audit_script.exists():
        log("tools/audit.py not present; skipping post-init audit", level="WARN")
        return 0, {}
    try:
        result = subprocess.run(
            [sys.executable, str(audit_script), "--workspace", str(workspace),
             "--project", str(project_repo), "--no-write"],
            capture_output=True, text=True, timeout=60,
        )
        report = json.loads(result.stdout) if result.stdout.strip() else {}
        return result.returncode, report
    except subprocess.TimeoutExpired:
        log("post-init audit timed out", level="ERROR")
        return 2, {}
    except json.JSONDecodeError:
        log("post-init audit produced invalid JSON", level="ERROR")
        return 2, {}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Instantiate a new research_runner project.")
    parser.add_argument("slug", help="Project slug (kebab-case)")
    parser.add_argument("--type", required=True, choices=sorted(VALID_TYPES))
    parser.add_argument("--path", type=Path, help="Destination directory (default: projects/<slug>/ in workspace)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--git", action="store_true", help="Run `git init` in the new project")
    parser.add_argument("--no-audit", action="store_true", help="Skip the post-init audit")
    args = parser.parse_args(argv)

    if not SLUG_RE.match(args.slug):
        log(f"invalid slug {args.slug!r}: must be kebab-case [a-z0-9][a-z0-9-]*", level="ERROR")
        return 2

    workspace = args.workspace.resolve()
    template_dir = workspace / "templates" / args.type
    if not template_dir.exists():
        log(f"template dir missing: {template_dir}", level="ERROR")
        return 2

    # Principle #9 check: paired audit script must exist
    paired_audit = template_dir / "experiment_format-audit.py"
    if not paired_audit.exists():
        log(f"PRINCIPLE #9 VIOLATION: {template_dir / 'experiment_format.md'} has no paired audit script at {paired_audit}", level="ERROR")
        log("Refusing to instantiate project from an untrusted format.", level="ERROR")
        return 2

    dest = args.path.resolve() if args.path else (workspace / "projects" / args.slug).resolve()
    if dest.exists():
        log(f"destination already exists: {dest}", level="ERROR")
        log("Refuse to overwrite. Remove the dir manually if you want to re-init.", level="ERROR")
        return 2

    log(f"creating project '{args.slug}' (type={args.type}) at {dest}")
    dest.mkdir(parents=True)

    # Copy template tree with substitution
    copy_template_tree(template_dir, dest, args.slug)

    # Rename .template → final names
    post_init_rename(dest)

    # Frontier + log
    setup_frontier(workspace, dest, args.slug)
    setup_log(dest, args.slug)

    # Type-specific dirs
    ensure_dirs(dest, args.type)

    # Optional git init
    if args.git:
        try:
            subprocess.run(["git", "init", str(dest)], capture_output=True, check=True)
            log(f"git init in {dest}")
        except subprocess.CalledProcessError as e:
            log(f"git init failed: {e}", level="WARN")

    # Append to workspace log
    append_workspace_log(workspace, args.slug, args.type)

    log(f"project created: {dest}")

    # Post-init audit
    if args.no_audit:
        log("post-init audit skipped (--no-audit)")
        return 0

    rc, report = run_post_init_audit(workspace, dest)
    if not report:
        return rc

    summary = report.get("summary", {})
    total_critical = summary.get("total_critical", 0)
    total_warn = summary.get("total_warn", 0)
    log(f"post-init audit: {total_critical} CRITICAL, {total_warn} WARN")

    if total_critical > 0:
        log("New project has CRITICAL audit findings. Fill in the placeholder fields in:", level="WARN")
        log(f"  {dest / 'project.md'}", level="WARN")
        log("Then re-run: python3 tools/audit.py --project " + str(dest), level="WARN")
        # Print the first few CRITICAL findings to guide the user
        for a in report.get("audits_run", []):
            for f in a.get("findings", [])[:5]:
                if f.get("severity") == "CRITICAL":
                    print(f"  CRITICAL: {f.get('message')}", file=sys.stderr)

    return 1 if total_critical > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
