#!/usr/bin/env python3
"""
research_runner Audit driver — Phase 1 (deterministic) implementation.

Walks the workspace, invokes paired *_format-audit.py scripts (per Principle #9),
aggregates findings into audits/<YYYY-MM-DD>/deterministic.json. Phase 2 (LLM
Auditor swarm) is a stub for future Claude API integration; this driver writes
a placeholder marker file in audits/<date>/semantic/PHASE2_PENDING.md.

Usage:
    python tools/audit.py --all                          # workspace-wide periodic audit
    python tools/audit.py --paper PATH                   # one paper
    python tools/audit.py --project PATH                 # one project repo
    python tools/audit.py --experiment PATH              # one experiment (pre-dispatch)
    python tools/audit.py --format FORMAT_MD             # format-change audit (Principle #10)
    python tools/audit.py --refuse-list                  # print experiment_ids with open CRITICALs

Exit codes:
    0 — no CRITICAL findings
    1 — at least one CRITICAL finding (Runner refuses to dispatch affected experiments)
    2 — driver error (missing paired audit script, missing format file, etc.)

Per Principle #9: any *_format.md WITHOUT a paired *_format-audit.py is treated
as untrusted; the driver refuses to act on it (exit 2 with explanation).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

CRITICAL = "CRITICAL"
WARN = "WARN"

# ===== Helpers ================================================================


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} audit: {msg}", file=sys.stderr, flush=True)


def find_paired_audit(format_md: Path) -> Path | None:
    """Given path to a *_format.md, return path to paired *_format-audit.py or None."""
    if not format_md.name.endswith("_format.md"):
        return None
    audit = format_md.with_name(format_md.stem + "-audit.py")
    return audit if audit.exists() else None


def run_audit_script(script: Path, target: Path) -> dict:
    """Invoke a paired audit script with one target arg; parse its JSON output."""
    try:
        result = subprocess.run(
            [sys.executable, str(script), str(target)],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        return {
            "audit": str(script.name),
            "target": str(target),
            "critical_count": 1,
            "warn_count": 0,
            "findings": [{
                "rule": "audit-driver",
                "severity": CRITICAL,
                "path": str(script),
                "message": f"Audit script timed out (60s) on {target}",
                "suggested_fix": "Reduce script complexity or skip this target.",
            }],
        }

    if not result.stdout.strip():
        return {
            "audit": str(script.name),
            "target": str(target),
            "critical_count": 1,
            "warn_count": 0,
            "findings": [{
                "rule": "audit-driver",
                "severity": CRITICAL,
                "path": str(script),
                "message": f"Audit script produced no JSON output (exit={result.returncode}). stderr: {result.stderr[:300]}",
                "suggested_fix": "Check script for crashes.",
            }],
        }

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return {
            "audit": str(script.name),
            "target": str(target),
            "critical_count": 1,
            "warn_count": 0,
            "findings": [{
                "rule": "audit-driver",
                "severity": CRITICAL,
                "path": str(script),
                "message": f"Audit script output is not JSON: {e}. First 300 chars: {result.stdout[:300]!r}",
                "suggested_fix": "Fix the audit script to emit valid JSON.",
            }],
        }


# ===== Discovery ==============================================================


HASH9_DIR_RE = re.compile(r"^[a-f0-9]{9}-[a-z0-9][a-z0-9\-]{0,79}$")


def discover_papers(workspace: Path) -> list[Path]:
    papers_root = workspace / "papers"
    if not papers_root.exists():
        return []
    return sorted(d for d in papers_root.iterdir() if d.is_dir() and HASH9_DIR_RE.match(d.name))


def discover_projects(workspace: Path) -> list[Path]:
    proj_root = workspace / "projects"
    if not proj_root.exists():
        return []
    out = []
    for d in proj_root.iterdir():
        if not d.is_dir():
            continue
        # A project repo must contain project.md
        if (d / "project.md").exists():
            out.append(d)
    return sorted(out)


def discover_experiments(project_repo: Path) -> list[Path]:
    exp_root = project_repo / "experiments"
    if not exp_root.exists():
        return []
    return sorted(d for d in exp_root.iterdir() if d.is_dir() and HASH9_DIR_RE.match(d.name))


def discover_features(project_repo: Path) -> list[Path]:
    feat_root = project_repo / "features"
    if not feat_root.exists():
        return []
    return sorted(d for d in feat_root.iterdir() if d.is_dir() and HASH9_DIR_RE.match(d.name))


def project_audit_script(project_repo: Path) -> Path | None:
    """Find the project's per-type experiment_format-audit.py (copied from templates/<type>/ at init)."""
    candidate = project_repo / "experiment_format-audit.py"
    return candidate if candidate.exists() else None


# ===== Per-target audit ========================================================


def audit_paper_dir(workspace: Path, paper_dir: Path) -> dict:
    script = workspace / "papers" / "paper_format-audit.py"
    if not script.exists():
        return _missing_script_finding(workspace / "papers" / "paper_format.md", script)
    # paper script takes the papers_root, not a single paper, so we use --paper
    return _run_with_arg(script, ["--paper", str(paper_dir)])


def audit_paper_library(workspace: Path) -> dict:
    """Audit all papers in one shot via the script's batch mode."""
    script = workspace / "papers" / "paper_format-audit.py"
    if not script.exists():
        return _missing_script_finding(workspace / "papers" / "paper_format.md", script)
    return run_audit_script(script, workspace / "papers")


def audit_papers_index(workspace: Path) -> dict:
    """Audit papers/index.md against papers/index_format.md v1."""
    script = workspace / "papers" / "index_format-audit.py"
    index_md = workspace / "papers" / "index.md"
    if not script.exists():
        return _missing_script_finding(workspace / "papers" / "index_format.md", script)
    if not index_md.exists():
        return {
            "audit": "index_format",
            "target": str(index_md),
            "critical_count": 1,
            "warn_count": 0,
            "findings": [{
                "rule": "index_format.md§1",
                "severity": CRITICAL,
                "path": str(index_md),
                "message": "papers/index.md missing.",
                "migration_kind": "papers_index_v0_to_v1",
            }],
        }
    return run_audit_script(script, index_md)


def audit_project(workspace: Path, project_repo: Path) -> dict:
    script = workspace / "project_format-audit.py"
    if not script.exists():
        return _missing_script_finding(workspace / "project_format.md", script)
    return run_audit_script(script, project_repo)


def audit_experiment(project_repo: Path, experiment_dir: Path) -> dict:
    script = project_audit_script(project_repo)
    if not script:
        return _missing_script_finding(project_repo / "experiment_format.md", project_repo / "experiment_format-audit.py")
    return run_audit_script(script, experiment_dir)


def audit_feature(workspace: Path, feature_dir: Path) -> dict:
    script = workspace / "feature_format-audit.py"
    if not script.exists():
        return _missing_script_finding(workspace / "feature_format.md", script)
    return _run_with_arg(script, ["--feature", str(feature_dir)])


def audit_format_change(workspace: Path, format_md: Path) -> dict:
    """Per Principle #10: when a *_format.md changes, audit the format itself
    AND every artifact governed by it. v1: just verify the paired script
    exists and run it; full Phase-2 coherence check is LLM-only (stub)."""
    paired = find_paired_audit(format_md)
    if paired is None:
        return _missing_script_finding(format_md, format_md.with_name(format_md.stem + "-audit.py"))

    findings = [{
        "rule": "principle-9",
        "severity": "INFO",
        "path": str(format_md),
        "message": f"Paired audit script found: {paired.name}",
        "suggested_fix": "",
    }]

    # Determine artifact set governed by this format and run audit on each
    name = format_md.name
    artifacts: list[Path] = []
    if name == "paper_format.md":
        artifacts = discover_papers(workspace)
        per_artifact = lambda d: audit_paper_dir(workspace, d)
    elif name == "project_format.md" and format_md.parent == workspace:
        artifacts = discover_projects(workspace)
        per_artifact = lambda d: audit_project(workspace, d)
    else:
        # templates/<type>/experiment_format.md or per-project experiment_format.md
        artifacts = []
        for proj in discover_projects(workspace):
            if (proj / "experiment_format-audit.py").resolve() == paired.resolve():
                artifacts.extend(discover_experiments(proj))
                per_artifact = lambda d: audit_experiment(proj, d)
                break

    sub_audits = []
    workers = _default_workers()
    if artifacts and workers > 1:
        # Parallel fan-out — each per_artifact call is an independent subprocess.
        # We can't pickle the lambda, so we re-dispatch by name based on the
        # artifact-set kind we set above.
        if name == "paper_format.md":
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_worker_audit_paper, (str(workspace), str(a))) for a in artifacts]
                for fut in as_completed(futures):
                    try:
                        _, _, result = fut.result(timeout=180)
                        sub_audits.append(result)
                    except Exception as e:
                        sub_audits.append(_worker_exception_finding(e))
        elif name == "project_format.md" and format_md.parent == workspace:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_worker_audit_project, (str(workspace), str(a))) for a in artifacts]
                for fut in as_completed(futures):
                    try:
                        _, _, result = fut.result(timeout=180)
                        sub_audits.append(result)
                    except Exception as e:
                        sub_audits.append(_worker_exception_finding(e))
        else:
            # Per-project experiment_format → fan out per experiment with the matched project
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_worker_audit_experiment, (str(proj), str(a))) for a in artifacts]
                for fut in as_completed(futures):
                    try:
                        _, _, result = fut.result(timeout=180)
                        sub_audits.append(result)
                    except Exception as e:
                        sub_audits.append(_worker_exception_finding(e))
    else:
        for a in artifacts:
            sub_audits.append(per_artifact(a))

    critical = sum(s.get("critical_count", 0) for s in sub_audits)
    warn = sum(s.get("warn_count", 0) for s in sub_audits)

    return {
        "audit": "format-change",
        "target": str(format_md),
        "critical_count": critical,
        "warn_count": warn,
        "workers": workers,
        "findings": findings,
        "sub_audits": sub_audits,
    }


def _worker_exception_finding(e: Exception) -> dict:
    return {
        "audit": "audit-driver",
        "critical_count": 1,
        "warn_count": 0,
        "findings": [{
            "rule": "audit-driver",
            "severity": CRITICAL,
            "path": "<parallel-worker>",
            "message": f"Parallel audit worker raised: {e!r}",
        }],
    }


def _run_with_arg(script: Path, args: list[str]) -> dict:
    try:
        result = subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True, text=True, timeout=60,
        )
        return json.loads(result.stdout) if result.stdout.strip() else {"findings": []}
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        return {
            "audit": str(script.name),
            "critical_count": 1,
            "findings": [{"rule": "audit-driver", "severity": CRITICAL, "path": str(script), "message": str(e)}],
        }


def _missing_script_finding(format_md: Path, expected_script: Path) -> dict:
    return {
        "audit": "principle-9-violation",
        "target": str(format_md),
        "critical_count": 1,
        "warn_count": 0,
        "findings": [{
            "rule": "research_runner.md Principle #9",
            "severity": CRITICAL,
            "path": str(format_md),
            "message": f"Format file has no paired audit script at {expected_script}. Per Principle #9, treat as untrusted; refuse to act.",
            "suggested_fix": f"Generate {expected_script.name} alongside {format_md.name}.",
        }],
    }


# ===== Aggregate ==============================================================


def _default_workers() -> int:
    """Pick a sane default for parallelism — bounded so we don't spawn too many subprocesses."""
    env = os.environ.get("RR_AUDIT_WORKERS")
    if env and env.isdigit():
        return max(1, int(env))
    return min(16, max(1, (os.cpu_count() or 4)))


# Top-level worker functions (must be picklable for ProcessPoolExecutor).
def _worker_audit_paper(args):
    workspace, paper_dir = args
    return ("paper", str(paper_dir), audit_paper_dir(Path(workspace), Path(paper_dir)))


def _worker_audit_project(args):
    workspace, proj = args
    return ("project", str(proj), audit_project(Path(workspace), Path(proj)))


def _worker_audit_experiment(args):
    project_repo, exp_dir = args
    return ("experiment", str(exp_dir), audit_experiment(Path(project_repo), Path(exp_dir)))


def _worker_audit_feature(args):
    workspace, feat_dir = args
    return ("feature", str(feat_dir), audit_feature(Path(workspace), Path(feat_dir)))


def aggregate(workspace: Path, workers: int | None = None, parallel_papers: bool = True) -> dict:
    """Workspace-wide periodic audit: papers + projects + each project's experiments.

    Audits per-artifact in parallel via ProcessPoolExecutor (bounded by `workers`,
    default min(16, cpu_count()), or RR_AUDIT_WORKERS env var). Each subprocess
    invocation is independent — fan-out is safe.

    Set `parallel_papers=False` to fall back to the original batch paper audit
    (one process audits all papers in one shot). Per-paper parallelism wins when
    the library is large; batch wins when it's tiny (avoids subprocess startup
    overhead).
    """
    workers = workers or _default_workers()
    audits_run: list[dict] = []

    # Build the task list
    tasks: list[tuple[callable, tuple]] = []

    if (workspace / "papers" / "paper_format.md").exists():
        if parallel_papers:
            for p in discover_papers(workspace):
                tasks.append((_worker_audit_paper, (str(workspace), str(p))))
        else:
            audits_run.append(audit_paper_library(workspace))

    # papers/index.md (workspace-level index, v1+)
    if (workspace / "papers" / "index_format.md").exists():
        audits_run.append(audit_papers_index(workspace))

    for proj in discover_projects(workspace):
        tasks.append((_worker_audit_project, (str(workspace), str(proj))))
        for exp in discover_experiments(proj):
            tasks.append((_worker_audit_experiment, (str(proj), str(exp))))
        for feat in discover_features(proj):
            tasks.append((_worker_audit_feature, (str(workspace), str(feat))))

    if tasks and workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(fn, args) for fn, args in tasks]
            for fut in as_completed(futures):
                try:
                    _, _, result = fut.result(timeout=180)
                    audits_run.append(result)
                except Exception as e:
                    audits_run.append({
                        "audit": "audit-driver",
                        "critical_count": 1,
                        "warn_count": 0,
                        "findings": [{
                            "rule": "audit-driver",
                            "severity": CRITICAL,
                            "path": "<parallel-worker>",
                            "message": f"Parallel audit worker raised: {e!r}",
                        }],
                    })
    else:
        # Sequential fallback (workers==1 or no tasks)
        for fn, args in tasks:
            try:
                _, _, result = fn(args)
                audits_run.append(result)
            except Exception as e:
                audits_run.append({
                    "audit": "audit-driver",
                    "critical_count": 1,
                    "warn_count": 0,
                    "findings": [{
                        "rule": "audit-driver",
                        "severity": CRITICAL,
                        "path": "<sequential-worker>",
                        "message": f"Sequential audit worker raised: {e!r}",
                    }],
                })

    critical = sum(a.get("critical_count", 0) for a in audits_run)
    warn = sum(a.get("warn_count", 0) for a in audits_run)

    by_kind: dict[str, dict] = {}
    for a in audits_run:
        kind = a.get("audit", "unknown")
        by_kind.setdefault(kind, {"runs": 0, "critical": 0, "warn": 0})
        by_kind[kind]["runs"] += 1
        by_kind[kind]["critical"] += a.get("critical_count", 0)
        by_kind[kind]["warn"] += a.get("warn_count", 0)

    return {
        "audit_date": today_str(),
        "audit_at": now_iso(),
        "phase": 1,
        "scope": "all",
        "workers": workers,
        "audits_run": audits_run,
        "summary": {
            "total_critical": critical,
            "total_warn": warn,
            "by_kind": by_kind,
        },
    }


# ===== Output =================================================================


def write_phase1(workspace: Path, report: dict) -> Path:
    audits_root = workspace / "audits" / today_str()
    audits_root.mkdir(parents=True, exist_ok=True)
    out_path = audits_root / "deterministic.json"
    out_path.write_text(json.dumps(report, indent=2, default=str))
    return out_path


def write_phase2_stub(workspace: Path) -> Path:
    audits_root = workspace / "audits" / today_str() / "semantic"
    audits_root.mkdir(parents=True, exist_ok=True)
    stub = audits_root / "PHASE2_PENDING.md"
    stub.write_text(
        "---\nname: phase2-pending\ndescription: Phase 2 LLM Auditor swarm not yet implemented in v1.\n---\n\n"
        "# Phase 2 Pending\n\n"
        f"Generated: {now_iso()}\n\n"
        "Phase 2 (LLM Auditor swarm for semantic checks: hypothesis falsifiability, "
        "prediction-metric alignment, banned-pattern semantic match, summary-discussion honesty) "
        "is not yet implemented. When implemented, semantic findings will land here as "
        "`<artifact_id>.json` files alongside this stub.\n\n"
        "See `roles/auditor.md` for the Phase 2 spec.\n"
    )
    return stub


def append_log(workspace: Path, op: str, title: str, details: str = "") -> None:
    log_path = workspace / "log.md"
    if not log_path.exists():
        return  # workspace doesn't use log.md
    entry = f"\n## [{today_str()}] {op} | {title}\n{details}\n"
    with open(log_path, "a") as f:
        f.write(entry)


# ===== Refuse list ============================================================


def print_refuse_list(workspace: Path) -> int:
    audits_root = workspace / "audits"
    if not audits_root.exists():
        return 0
    date_dirs = sorted(d for d in audits_root.iterdir() if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}", d.name))
    if not date_dirs:
        return 0
    latest = date_dirs[-1]
    refused: set[str] = set()
    det = latest / "deterministic.json"
    if det.exists():
        try:
            data = json.loads(det.read_text())
            for a in data.get("audits_run", []):
                for f in a.get("findings", []):
                    if f.get("severity") == CRITICAL:
                        m = re.search(r"experiments/([a-f0-9]{9}-[a-z0-9-]+)", f.get("path", ""))
                        if m:
                            refused.add(m.group(1))
        except Exception as e:
            log(f"failed to parse {det}: {e}", level="ERROR")
            return 2
    for r in sorted(refused):
        print(r)
    return 0


# ===== CLI ====================================================================


def collect_migration_recommendations(report: dict) -> list[dict]:
    """Walk a report and surface every WARN tagged with `migration_kind` so a
    migration command (e.g. /rr-migrate-schema) can fan out parallel fixers.

    Audit scripts that participate in migrations should add an optional
    `migration_kind: "<name>"` field to their Finding dicts. This collector
    groups them by `(migration_kind, target_path)` so each group becomes one
    parallel fix task.
    """
    recs: list[dict] = []

    def walk(audits):
        for a in audits or []:
            for f in a.get("findings", []) or []:
                mk = f.get("migration_kind")
                if mk:
                    recs.append({
                        "migration_kind": mk,
                        "target": f.get("path", a.get("target", "<unknown>")),
                        "rule": f.get("rule", ""),
                        "message": f.get("message", ""),
                        "suggested_fix": f.get("suggested_fix", ""),
                    })
            walk(a.get("sub_audits", []))

    walk(report.get("audits_run", []))

    # Dedup on (migration_kind, target)
    seen = set()
    deduped = []
    for r in recs:
        key = (r["migration_kind"], r["target"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    return deduped


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="research_runner Audit driver (Phase 1)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--all", action="store_true", help="Workspace-wide periodic audit")
    parser.add_argument("--paper", type=Path, help="Audit one paper dir")
    parser.add_argument("--project", type=Path, help="Audit one project repo")
    parser.add_argument("--experiment", type=Path, help="Audit one experiment dir (pre-dispatch)")
    parser.add_argument("--format", type=Path, dest="format_md", help="Format-change audit (Principle #10)")
    parser.add_argument("--refuse-list", action="store_true", help="Print experiment_ids with open CRITICALs (one per line) and exit")
    parser.add_argument("--no-write", action="store_true", help="Don't write audits/<date>/; just print to stdout")
    parser.add_argument("--workers", type=int, default=None, help="Parallelism for per-artifact audits (default: min(16, cpu_count) or $RR_AUDIT_WORKERS)")
    parser.add_argument("--migration-recommendations", action="store_true", help="After auditing, also print a deduped list of migration-tagged WARNs for /rr-migrate-schema fan-out")
    args = parser.parse_args(argv)

    workspace = args.workspace.resolve()

    if args.refuse_list:
        return print_refuse_list(workspace)

    # Pick scope
    if args.all:
        report = aggregate(workspace, workers=args.workers)
    elif args.paper:
        a = audit_paper_dir(workspace, args.paper.resolve())
        report = _wrap_single(a, scope="paper")
    elif args.project:
        a = audit_project(workspace, args.project.resolve())
        report = _wrap_single(a, scope="project")
    elif args.experiment:
        # Find the project repo
        exp_dir = args.experiment.resolve()
        proj = exp_dir.parent.parent  # experiments/<id>/.. = project_repo/experiments → project_repo
        if not (proj / "project.md").exists():
            log(f"can't find project_repo for experiment {exp_dir}", level="ERROR")
            return 2
        a = audit_experiment(proj, exp_dir)
        report = _wrap_single(a, scope="experiment")
    elif args.format_md:
        a = audit_format_change(workspace, args.format_md.resolve())
        report = _wrap_single(a, scope="format-change")
    else:
        parser.error("specify one of --all, --paper, --project, --experiment, --format, or --refuse-list")
        return 2

    # Optional: surface migration recommendations for /rr-migrate-schema
    if args.migration_recommendations:
        report["migration_recommendations"] = collect_migration_recommendations(report)

    # Output
    print(json.dumps(report, indent=2, default=str))
    if not args.no_write and args.all:
        out_path = write_phase1(workspace, report)
        write_phase2_stub(workspace)
        log(f"wrote phase 1 report to {out_path}")
        append_log(workspace, "audit", f"workspace audit (phase 1, {report['summary']['total_critical']} CRITICAL, {report['summary']['total_warn']} WARN)")

    total_critical = report.get("summary", {}).get("total_critical", report.get("critical_count", 0))
    return 1 if total_critical > 0 else 0


def _wrap_single(audit_result: dict, scope: str) -> dict:
    return {
        "audit_date": today_str(),
        "audit_at": now_iso(),
        "phase": 1,
        "scope": scope,
        "audits_run": [audit_result],
        "summary": {
            "total_critical": audit_result.get("critical_count", 0),
            "total_warn": audit_result.get("warn_count", 0),
            "by_kind": {audit_result.get("audit", "unknown"): {
                "runs": 1,
                "critical": audit_result.get("critical_count", 0),
                "warn": audit_result.get("warn_count", 0),
            }},
        },
    }


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
