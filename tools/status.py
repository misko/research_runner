#!/usr/bin/env python3
"""research_runner status reporter — pure Python, no LLM tokens.

Walks the workspace queue, scans `ps` for `claude -p` subprocesses (the RE agents),
locates the runner + scheduler daemons, and tails recent log events. Designed to
be invoked manually OR via the `/rr-status` slash command.

Usage:
    python3 tools/status.py                        # default workspace = cwd
    python3 tools/status.py --workspace PATH
    python3 tools/status.py --json                 # machine-readable
    python3 tools/status.py --next-runs 10         # show top-N pending instead of 5
    python3 tools/status.py --tail-log 10          # show last N runner+scheduler events
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_RED = "\033[31m"
ANSI_CYAN = "\033[36m"
ANSI_RESET = "\033[0m"


def _supports_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


def _c(text: str, color: str) -> str:
    if not _supports_color():
        return text
    return f"{color}{text}{ANSI_RESET}"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(s: str) -> datetime | None:
    try:
        return datetime.strptime(s.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z")
    except Exception:
        return None


def humanize_age(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"
    if seconds < 3600:
        return f"{int(seconds / 60)}m"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


# ---- Queue scan -----------------------------------------------------------

def scan_queue(workspace: Path, next_runs: int = 5) -> dict:
    queue_root = workspace / "queue"
    out = {"pending": [], "running": [], "done_recent": [], "failed_recent": []}
    if not queue_root.exists():
        return out

    def _read_specs(subdir: str) -> list[dict]:
        d = queue_root / subdir
        if not d.exists():
            return []
        files = sorted(d.glob("*.json"))
        specs = []
        for f in files:
            try:
                spec = json.loads(f.read_text())
                spec["_filename"] = f.name
                spec["_filepath"] = str(f)
                specs.append(spec)
            except Exception:
                specs.append({"_filename": f.name, "_filepath": str(f), "_parse_error": True})
        return specs

    pending = _read_specs("pending")
    pending.sort(key=lambda s: s.get("submitted_at", ""))
    out["pending"] = pending[:next_runs]
    out["pending_total"] = len(pending)

    running = _read_specs("running")
    running.sort(key=lambda s: s.get("dispatched_at", ""))
    out["running"] = running

    done = _read_specs("done")
    done.sort(key=lambda s: s.get("ended_at", s.get("dispatched_at", "")), reverse=True)
    out["done_recent"] = done[:next_runs]
    out["done_total"] = len(done)

    failed = _read_specs("failed")
    failed.sort(key=lambda s: s.get("ended_at", s.get("dispatched_at", "")), reverse=True)
    out["failed_recent"] = failed[:next_runs]
    out["failed_total"] = len(failed)

    return out


# ---- Process scan ---------------------------------------------------------

def scan_processes() -> dict:
    """Find runner.py, scheduler.py, and `claude -p` subprocesses via ps."""
    out = {"runner": None, "scheduler": None, "claude_subprocesses": []}
    try:
        proc = subprocess.run(
            ["ps", "-eo", "pid,etimes,cmd"],
            capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return out

    for line in proc.stdout.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        pid, etimes, cmd = parts[0], parts[1], parts[2]
        try:
            pid_i = int(pid)
            age_s = int(etimes)
        except ValueError:
            continue

        if "tools/runner.py" in cmd or cmd.endswith("runner.py") or " runner.py" in cmd:
            out["runner"] = {"pid": pid_i, "age_seconds": age_s, "cmd": cmd}
        elif "tools/scheduler.py" in cmd or cmd.endswith("scheduler.py") or " scheduler.py" in cmd:
            out["scheduler"] = {"pid": pid_i, "age_seconds": age_s, "cmd": cmd}
        elif re.search(r"\bclaude\b\s+-p\b", cmd):
            slash_match = re.search(r"(/rr-\S+)", cmd)
            arg_match = re.search(r"/rr-\S+\s+(\S+)", cmd)
            out["claude_subprocesses"].append({
                "pid": pid_i,
                "age_seconds": age_s,
                "slash_command": slash_match.group(1) if slash_match else "(unknown)",
                "argument": arg_match.group(1) if arg_match else "",
                "cmd_preview": cmd[:120],
            })

    out["claude_subprocesses"].sort(key=lambda p: p["age_seconds"], reverse=True)
    return out


# ---- Log tail -------------------------------------------------------------

def tail_log(path: Path, n: int) -> list[str]:
    if not path.exists():
        return []
    try:
        lines = path.read_text(errors="replace").splitlines()
        return lines[-n:]
    except Exception:
        return []


def tail_recent_events(workspace: Path, n: int = 5) -> list[str]:
    """Tail runner + scheduler logs from /tmp + scheduler-default state."""
    candidates = [
        Path("/tmp/rr-runner.log"),
        Path("/tmp/rr-scheduler.log"),
    ]
    events = []
    for c in candidates:
        for line in tail_log(c, n):
            if any(k in line for k in ("dispatched", "archive", "RE-analyze", "triggering", "ERROR", "orphan", "approval-request")):
                events.append((c.name, line))
    events.sort(key=lambda x: x[1][:24] if len(x[1]) >= 24 else "")
    return [f"[{src}] {ln}" for src, ln in events[-n:]]


# ---- Renderers ------------------------------------------------------------

def _short_id(spec: dict) -> str:
    eid = spec.get("experiment_id", spec.get("_filename", "<?>"))
    if len(eid) > 50:
        return eid[:47] + "…"
    return eid


def _short_cmd(spec: dict) -> str:
    cmd = spec.get("command", [])
    if isinstance(cmd, list):
        cmd = " ".join(cmd)
    return cmd[:80] + ("…" if len(cmd) > 80 else "")


def _model_id_from(spec: dict) -> str:
    cmd = spec.get("command", [])
    if isinstance(cmd, list):
        for i, t in enumerate(cmd):
            if t == "--model-id" and i + 1 < len(cmd):
                return cmd[i + 1]
    return ""


def render_text(workspace: Path, q: dict, p: dict, events: list[str]) -> str:
    lines = []
    lines.append(_c(f"=== research_runner status @ {now_iso()} ===", ANSI_BOLD))
    lines.append(_c(f"workspace: {workspace}", ANSI_DIM))
    lines.append("")

    # Queue
    lines.append(_c("QUEUE", ANSI_BOLD))
    lines.append(f"  pending:  {q.get('pending_total', 0)} jobs")
    if q["pending"]:
        for i, s in enumerate(q["pending"], 1):
            mid = _model_id_from(s)
            mid_str = f" ({mid})" if mid else ""
            sub_at = s.get("submitted_at", "?")
            lines.append(f"    [{i}] {_short_id(s)}{mid_str}  submitted {sub_at}")
    lines.append(f"  running:  {len(q['running'])} job(s)")
    for s in q["running"]:
        mid = _model_id_from(s)
        mid_str = f" model={mid}" if mid else ""
        pid = s.get("backend_job_id", "?")
        disp = s.get("dispatched_at", "?")
        lines.append(f"    pid {pid}  {_short_id(s)}{mid_str}  dispatched {disp}")
    lines.append(f"  done:     {q.get('done_total', 0)} total" + (f" (most recent first):" if q["done_recent"] else ""))
    for s in q["done_recent"]:
        mid = _model_id_from(s)
        mid_str = f" ({mid})" if mid else ""
        status = s.get("final_status", "?")
        ended = s.get("ended_at", "?")
        col = ANSI_GREEN if status == "done" else ANSI_YELLOW
        lines.append(f"    {_c(status.ljust(6), col)} {_short_id(s)}{mid_str}  ended {ended}")
    lines.append(f"  failed:   {q.get('failed_total', 0)} total" + (f" (most recent first):" if q["failed_recent"] else ""))
    for s in q["failed_recent"]:
        mid = _model_id_from(s)
        mid_str = f" ({mid})" if mid else ""
        status = s.get("final_status", "?")
        ended = s.get("ended_at", "?")
        lines.append(f"    {_c(status.ljust(6), ANSI_RED)} {_short_id(s)}{mid_str}  ended {ended}")
    lines.append("")

    # RE agents
    n_subs = len(p["claude_subprocesses"])
    lines.append(_c(f"RE AGENTS (claude -p subprocesses)", ANSI_BOLD))
    lines.append(f"  count: {_c(str(n_subs), ANSI_CYAN if n_subs > 0 else ANSI_DIM)} active")
    for i, sub in enumerate(p["claude_subprocesses"], 1):
        slash = sub["slash_command"]
        arg = sub["argument"]
        # Extract experiment id from arg if possible
        exp_match = re.search(r"([a-f0-9]{9}-[a-z0-9-]+)", arg)
        target = exp_match.group(1) if exp_match else (arg[-50:] if arg else "")
        # Map slash to RE mode
        mode = ""
        if slash == "/rr-analyze-run":
            mode = " → RE-analyze-mode"
        elif slash in ("/rr-create-experiment", "/rr-reproduce-metrics", "/rr-ingest-paper",
                       "/rr-add-feature", "/rr-extract-features"):
            mode = " → RE-create-mode"
        elif slash == "/rr-audit-semantic" or slash == "/rr-audit-all":
            mode = " → Auditor"
        elif slash == "/rr-migrate-schema":
            mode = " → migration driver"
        lines.append(f"  {i}. pid {sub['pid']}  {slash} {target}  age {humanize_age(sub['age_seconds'])}{mode}")
    lines.append("")

    # Daemons
    lines.append(_c("DAEMONS", ANSI_BOLD))
    if p["runner"]:
        lines.append(f"  runner:    pid {p['runner']['pid']}  age {humanize_age(p['runner']['age_seconds'])} {_c('(ticking)', ANSI_GREEN)}")
    else:
        lines.append(f"  runner:    {_c('not running', ANSI_RED)}")
    if p["scheduler"]:
        lines.append(f"  scheduler: pid {p['scheduler']['pid']}  age {humanize_age(p['scheduler']['age_seconds'])} {_c('(polling)', ANSI_GREEN)}")
    else:
        lines.append(f"  scheduler: {_c('not running', ANSI_RED)}")
    lines.append("")

    # Recent events
    if events:
        lines.append(_c("RECENT EVENTS", ANSI_BOLD))
        for ev in events:
            lines.append(f"  {ev}")
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="research_runner status reporter")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--next-runs", type=int, default=5, help="How many pending/done/failed to show (default 5)")
    parser.add_argument("--tail-log", type=int, default=5, help="How many recent log events to show (default 5)")
    parser.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    args = parser.parse_args(argv)

    workspace = args.workspace.resolve()
    q = scan_queue(workspace, next_runs=args.next_runs)
    p = scan_processes()
    events = tail_recent_events(workspace, n=args.tail_log)

    if args.json:
        print(json.dumps({
            "ts": now_iso(),
            "workspace": str(workspace),
            "queue": q,
            "processes": p,
            "recent_events": events,
        }, indent=2, default=str))
    else:
        print(render_text(workspace, q, p, events))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
