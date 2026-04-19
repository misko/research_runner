#!/usr/bin/env python3
"""
research_runner submit — convenience for creating queue specs.

The Runner reads queue/pending/<experiment_id>__<run_id>.json files. Writing
those by hand is annoying. This tool computes hash IDs per research_runner.md
§3.9, validates against the project's allowed_train_flags + allowed_env (defense
in depth before the Runner re-validates), and writes a properly-formed spec.

Usage:
    python tools/submit.py SLUG \\
        --project PATH \\
        [--command "python3 train.py --exp X"] \\
        [--gpu N] [--cpu N] [--ram-gb N] \\
        [--max-silence SEC] [--max-wall SEC] \\
        [--parent-run RUN_ID] [--depth N] \\
        [--source engineer|analyzer]

Process:
    1. Validate slug (kebab-case).
    2. Verify project repo has project.md and experiment_format-audit.py
       (Principle #9).
    3. Compute experiment_id = sha256(project + slug + ts + nonce)[:9]-slug.
    4. Compute run_id = <YYYYMMDDTHHMMSSZ>-<6 hex>.
    5. Validate command tokens against project.md::allowed_train_flags.
    6. Validate env keys against project.md::allowed_env.
    7. Verify the experiment dir exists in the project (the RE was supposed
       to create it before submission).
    8. Run pre-dispatch audit on the experiment dir.
    9. Write queue/pending/<exp_id>__<run_id>.json.

Exit codes:
    0 — submitted; print queue spec path on stdout
    1 — validation failed (allowlist violation, missing experiment dir, etc.)
    2 — driver error (missing project, bad slug)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,79}$")

VALID_SOURCES = {"engineer", "analyzer"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} submit: {msg}", file=sys.stderr, flush=True)


def make_experiment_id(project: str, slug: str) -> str:
    """hash9 = sha256(project + slug + creation_ts_ns + random_suffix)[:9]"""
    nonce = secrets.token_hex(8)
    h = hashlib.sha256(f"{project}::{slug}::{time.time_ns()}::{nonce}".encode()).hexdigest()
    return f"{h[:9]}-{slug}"


def make_run_id() -> str:
    """<YYYYMMDDTHHMMSSZ>-<hash6>"""
    return f"{now_compact()}-{secrets.token_hex(3)}"


def parse_frontmatter(md_path: Path) -> dict:
    """Lightweight YAML frontmatter parser (handles flow lists, scalars)."""
    text = md_path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not m:
        raise ValueError(f"{md_path} missing YAML frontmatter")
    fm: dict = {}
    for line in m.group(1).splitlines():
        if not line or line.startswith(" ") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        # Flow list?
        if val.startswith("[") and val.endswith("]"):
            fm[key] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
        elif val:
            fm[key] = val.strip("'\"")
        else:
            fm[key] = ""
    return fm


def validate_command(command: list[str], allowed_flags: set[str]) -> None:
    if not command or command[0] not in {"python", "python3", "sbatch"}:
        raise ValueError(f"command[0] must be python/python3/sbatch, got {command[0] if command else None!r}")
    for tok in command[2:]:
        if tok.startswith("-") and tok not in allowed_flags:
            raise ValueError(f"flag {tok!r} not in project's allowed_train_flags ({sorted(allowed_flags)})")


def validate_env(env: dict, allowed_env: set[str]) -> None:
    for k in env.keys():
        if k not in allowed_env:
            raise ValueError(f"env key {k!r} not in project's allowed_env ({sorted(allowed_env)})")


def parse_kv(items: list[str]) -> dict:
    out = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"--env expects KEY=VALUE, got {item!r}")
        k, v = item.split("=", 1)
        out[k] = v
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Submit an experiment to the research_runner queue")
    parser.add_argument("slug", help="Experiment slug (kebab-case)")
    parser.add_argument("--project", type=Path, required=True, help="Project repo path")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root (default: cwd)")
    parser.add_argument("--command", required=True,
                        help="Command to run as a single shell-quoted string (e.g. 'python3 train.py --exp ID')")
    parser.add_argument("--env", action="append", default=[], help="env KEY=VALUE (repeatable)")
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--ram-gb", type=float, default=2.0)
    parser.add_argument("--gpu-mem-gb", type=float, default=0.0)
    parser.add_argument("--max-silence", type=int, default=240, help="max_silence_seconds")
    parser.add_argument("--max-wall", type=int, default=86400, help="max_wall_seconds")
    parser.add_argument("--parent-run", default=None)
    parser.add_argument("--depth", type=int, default=0)
    parser.add_argument("--source", choices=sorted(VALID_SOURCES), default="engineer")
    parser.add_argument("--require-exp-dir", action="store_true",
                        help="Refuse to submit if experiment dir doesn't already exist (the RE should create it first)")
    parser.add_argument("--no-audit", action="store_true", help="Skip pre-dispatch audit")
    parser.add_argument("--print-only", action="store_true", help="Print spec to stdout; don't write to queue")
    parser.add_argument("--experiment-id", default=None,
                        help="Use this experiment_id (e.g. <hash9>-<slug>) instead of generating one. "
                             "Use when the experiment dir already exists with a known hash9 (e.g. agent.py re --apply).")
    args = parser.parse_args(argv)

    workspace = args.workspace.resolve()
    project = args.project.resolve()

    if not SLUG_RE.match(args.slug):
        log(f"invalid slug {args.slug!r}: must be kebab-case", level="ERROR")
        return 2

    project_md = project / "project.md"
    if not project_md.exists():
        log(f"project.md missing at {project_md}", level="ERROR")
        return 2

    paired_audit = project / "experiment_format-audit.py"
    if not paired_audit.exists():
        log(f"PRINCIPLE #9 VIOLATION: project's experiment_format.md has no paired audit at {paired_audit}", level="ERROR")
        log("Refusing to submit against an untrusted format.", level="ERROR")
        return 2

    try:
        fm = parse_frontmatter(project_md)
    except ValueError as e:
        log(str(e), level="ERROR")
        return 2

    project_name = fm.get("name", project.name)
    allowed_flags = set(fm.get("allowed_train_flags", []) or [])
    allowed_env = set(fm.get("allowed_env", []) or [])

    # Build env dict
    try:
        env = parse_kv(args.env)
    except ValueError as e:
        log(str(e), level="ERROR")
        return 1

    # Parse command as shell tokens
    try:
        command = shlex.split(args.command)
    except ValueError as e:
        log(f"command shell-parse failed: {e}", level="ERROR")
        return 1

    # Validate command + env (defense in depth — Runner re-validates)
    try:
        validate_command(command, allowed_flags)
        validate_env(env, allowed_env)
    except ValueError as e:
        log(f"validation failed: {e}", level="ERROR")
        return 1

    # Compute IDs (or use the user-provided experiment_id)
    if args.experiment_id:
        if not re.match(r"^[a-f0-9]{9}-[a-z0-9][a-z0-9-]+$", args.experiment_id):
            log(f"--experiment-id must match <hash9>-<slug>; got {args.experiment_id!r}", level="ERROR")
            return 2
        experiment_id = args.experiment_id
    else:
        experiment_id = make_experiment_id(project_name, args.slug)
    run_id = make_run_id()
    branch = f"exp/{experiment_id}"

    # Optional: check experiment dir exists
    exp_dir = project / "experiments" / experiment_id
    if args.require_exp_dir and not exp_dir.exists():
        log(f"experiment dir missing: {exp_dir} (RE was supposed to create it before submitting)", level="ERROR")
        log("Use --no-require-exp-dir to skip; otherwise create the dir per experiment_format.md.", level="ERROR")
        return 1

    # Build the spec
    spec = {
        "experiment_id": experiment_id,
        "run_id": run_id,
        "branch": branch,
        "project": project_name,
        "project_path": str(project),
        "command": command,
        "env": env,
        "resource_requirements": {
            "gpu": args.gpu,
            "gpu_mem_gb": args.gpu_mem_gb,
            "cpu": args.cpu,
            "ram_gb": args.ram_gb,
        },
        "max_silence_seconds": args.max_silence,
        "max_wall_seconds": args.max_wall,
        "parent_run": args.parent_run,
        "depth": args.depth,
        "source": args.source,
        "submitted_by": os.environ.get("USER", "unknown"),
        "submitted_at": now_iso(),
    }

    # Pre-dispatch audit (if exp dir exists)
    if not args.no_audit and exp_dir.exists():
        audit_script = workspace / "tools" / "audit.py"
        if audit_script.exists():
            try:
                result = subprocess.run(
                    [sys.executable, str(audit_script), "--workspace", str(workspace),
                     "--experiment", str(exp_dir), "--no-write"],
                    capture_output=True, text=True, timeout=30,
                )
                if result.returncode == 1:
                    log("pre-dispatch audit found CRITICAL findings; refuse to submit", level="ERROR")
                    print(result.stdout, file=sys.stderr)
                    log("Fix the findings, then re-submit.", level="ERROR")
                    return 1
            except subprocess.TimeoutExpired:
                log("pre-dispatch audit timed out; submitting anyway", level="WARN")

    if args.print_only:
        print(json.dumps(spec, indent=2))
        return 0

    # Write to queue/pending/
    pending_dir = workspace / "queue" / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    spec_path = pending_dir / f"{experiment_id}__{run_id}.json"
    spec_path.write_text(json.dumps(spec, indent=2))
    log(f"submitted: {spec_path}")
    log(f"  experiment_id: {experiment_id}")
    log(f"  run_id: {run_id}")
    log(f"  branch: {branch}")
    print(spec_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
