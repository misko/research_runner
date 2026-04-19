#!/usr/bin/env python3
"""
research_runner scheduler — drives slash commands via `claude -p` in a long-running loop.

This is the Option-B autonomy path. The scheduler watches for events
(new completion notices in queue/done/, periodic audit ticks) and shells
out to `claude -p` to invoke the appropriate slash command. Uses your
Claude Code subscription — no API key required.

Watches:
  - queue/done/ for new completion notices  →  /rr-analyze-run <file>
  - periodic timer (default every 4h)        →  /rr-audit-all

State (so we don't re-analyze the same completion twice):
  .scheduler_state.json — JSON map of {queue_filename: <ISO-8601 analyzed_at>}

Usage:
    python3 tools/scheduler.py [--workspace PATH]
                                [--analyzer-poll-sec SEC]   # default 30
                                [--audit-interval-sec SEC]  # default 14400
                                [--max-claude-sec SEC]      # default 600 per slash command
                                [--once]                    # one tick, exit
                                [--dry-run]                 # log what it would do

The scheduler refuses to start if `claude` is not on $PATH. To install,
follow Claude Code installation instructions; the binary is the same one
you use interactively. The scheduler authenticates as whoever last logged
into `claude` from this machine.

Per Principle #1: each `claude -p` invocation is a fresh Claude Code
session — fresh context.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ANALYZER_POLL_SEC = 30
DEFAULT_AUDIT_INTERVAL_SEC = 4 * 60 * 60  # 4 hours
DEFAULT_MAX_CLAUDE_SEC = 600  # 10 minutes per invocation
STATE_FILE_NAME = ".scheduler_state.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} scheduler: {msg}", file=sys.stderr, flush=True)


# ===== State persistence =====================================================


def load_state(workspace: Path) -> dict:
    path = workspace / STATE_FILE_NAME
    if not path.exists():
        return {"analyzed": {}, "last_audit_at": None}
    try:
        return json.loads(path.read_text())
    except Exception as e:
        log(f"state file corrupted ({e}); starting fresh", level="WARN")
        return {"analyzed": {}, "last_audit_at": None}


def save_state(workspace: Path, state: dict) -> None:
    path = workspace / STATE_FILE_NAME
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.replace(tmp, path)


# ===== Claude CLI invocation =================================================


def invoke_claude(workspace: Path, slash_command: str, max_sec: int, dry_run: bool) -> tuple[int, str, str]:
    """Run `claude -p '<slash_command>'` in workspace dir. Returns (rc, stdout, stderr).

    Passes --allow-dangerously-skip-permissions because the scheduler is the
    autonomous-loop driver — its whole point is unattended operation. The
    *slash command spec* (e.g. roles/re_researchengineer.md::Analyze mode tool
    allowlist) is what enforces the contract, not interactive permission prompts.
    Override with RR_SCHEDULER_NO_SKIP_PERMS=1 if you want prompts (interactive only).
    """
    if dry_run:
        log(f"DRY-RUN: would invoke: claude -p '{slash_command}'")
        return (0, "", "")
    if not shutil.which("claude"):
        return (2, "", "claude CLI not on PATH")
    cmd = ["claude", "-p"]
    if not os.environ.get("RR_SCHEDULER_NO_SKIP_PERMS"):
        cmd.append("--allow-dangerously-skip-permissions")
    cmd.append(slash_command)
    try:
        result = subprocess.run(
            cmd,
            cwd=str(workspace),
            capture_output=True, text=True,
            timeout=max_sec,
        )
        return (result.returncode, result.stdout, result.stderr)
    except subprocess.TimeoutExpired:
        return (124, "", f"claude invocation exceeded {max_sec}s")


def append_log(workspace: Path, op: str, title: str, details: str = "") -> None:
    log_path = workspace / "log.md"
    if not log_path.exists():
        return
    entry = f"\n## [{today_str()}] {op} | {title}\n{details}\n"
    with open(log_path, "a") as f:
        f.write(entry)


# ===== RE-analyze-mode trigger ===============================================
# Per roles/re_researchengineer.md v2: a fresh RE in analyze mode handles each
# completion. (The scheduler's variable names retain "analyzer" / "analyzed"
# for state-file back-compat — the schema didn't change, only the role label.)


def find_unanalyzed_completions(workspace: Path, state: dict) -> list[Path]:
    """Walk queue/done/ and queue/failed/; return any completion not yet handed to RE-analyze-mode."""
    out = []
    analyzed = state.get("analyzed", {})
    for subdir in ("done", "failed"):
        d = workspace / "queue" / subdir
        if not d.exists():
            continue
        for f in sorted(d.glob("*.json")):
            if f.name in analyzed:
                continue
            # Skip the .archiving staging area
            if f.parent.name.startswith("."):
                continue
            out.append(f)
    return out


_ASKING_PATTERNS = (
    "say the word",
    "please approve",
    "could you approve",
    "may i proceed",
    "shall i proceed",
    "let me know",
    "i need your approval",
    "i need permission",
    "should i go ahead",
    "ready to apply",
    "i'll apply",
    "i will apply",
    "would you like me to",
)


def trigger_analyzer(workspace: Path, completion_file: Path, max_sec: int, dry_run: bool) -> bool:
    """Spawn one fresh `claude -p '/rr-analyze-run …'` subprocess (RE in analyze mode).

    Returns True only if the subprocess exited 0 AND the output doesn't look like
    an approval request (which means the analyze-mode RE didn't actually do the writes
    despite the autonomous-execution mandate in the slash command spec).
    """
    rel = completion_file.relative_to(workspace) if str(completion_file).startswith(str(workspace)) else completion_file
    log(f"triggering RE-analyze-mode: /rr-analyze-run {rel}")
    rc, out, err = invoke_claude(workspace, f"/rr-analyze-run {rel}", max_sec, dry_run)
    if rc != 0:
        log(f"RE-analyze-mode failed (rc={rc}): {err[:300]}", level="ERROR")
        return False
    last_line = out.strip().splitlines()[-1] if out.strip() else "(no output)"
    out_lower = out.lower()
    if any(p in out_lower for p in _ASKING_PATTERNS):
        log(f"RE-analyze-mode produced approval-request output instead of doing the work — treating as FAILURE so {completion_file.name} can be retried after the slash-command spec is hardened. Output tail: {last_line[:300]}", level="ERROR")
        return False
    log(f"RE-analyze-mode done: {last_line}")
    return True


# ===== Audit trigger =========================================================


def trigger_audit_all(workspace: Path, max_sec: int, dry_run: bool) -> bool:
    log("triggering /rr-audit-all")
    rc, out, err = invoke_claude(workspace, "/rr-audit-all", max_sec, dry_run)
    if rc != 0:
        log(f"audit-all failed (rc={rc}): {err[:300]}", level="ERROR")
        return False
    log(f"audit-all done: {out.strip().splitlines()[-1] if out.strip() else '(no output)'}")
    return True


# ===== Main loop =============================================================


class Scheduler:
    def __init__(self, workspace: Path, args):
        self.workspace = workspace
        self.analyzer_poll = args.analyzer_poll_sec
        self.audit_interval = args.audit_interval_sec
        self.max_claude_sec = args.max_claude_sec
        self.dry_run = args.dry_run
        self.shutdown = False
        self.state = load_state(workspace)

        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGINT, self._on_signal)

    def _on_signal(self, signum, frame):
        log(f"received signal {signum}; shutting down after current tick")
        self.shutdown = True

    def tick(self) -> None:
        # 1. Check for unanalyzed completions
        completions = find_unanalyzed_completions(self.workspace, self.state)
        if completions:
            log(f"{len(completions)} unanalyzed completion(s)")
        for c in completions:
            if self.shutdown:
                break
            ok = trigger_analyzer(self.workspace, c, self.max_claude_sec, self.dry_run)
            if ok:
                self.state.setdefault("analyzed", {})[c.name] = now_iso()
                save_state(self.workspace, self.state)
                append_log(self.workspace, "scheduler",
                           f"RE-analyze-mode triggered for {c.name}",
                           "Via /rr-analyze-run (subscription, claude -p).")

        # 2. Periodic audit
        last = self.state.get("last_audit_at")
        if last is None:
            need_audit = True
        else:
            try:
                last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - last_dt).total_seconds()
                need_audit = age >= self.audit_interval
            except Exception:
                need_audit = True
        if need_audit and not self.shutdown:
            ok = trigger_audit_all(self.workspace, self.max_claude_sec, self.dry_run)
            if ok:
                self.state["last_audit_at"] = now_iso()
                save_state(self.workspace, self.state)
                append_log(self.workspace, "scheduler",
                           "audit-all triggered",
                           "Via /rr-audit-all (subscription).")

    def run_forever(self) -> None:
        log(f"scheduler started "
            f"(analyzer-poll={self.analyzer_poll}s, audit-interval={self.audit_interval}s, "
            f"max-claude={self.max_claude_sec}s, dry-run={self.dry_run})")
        while not self.shutdown:
            try:
                self.tick()
            except Exception as e:
                log(f"tick error: {e}", level="ERROR")
            for _ in range(int(self.analyzer_poll * 10)):
                if self.shutdown:
                    break
                time.sleep(0.1)
        log("scheduler shutting down cleanly")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="research_runner scheduler (subscription-driven autonomy)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--analyzer-poll-sec", type=int, default=DEFAULT_ANALYZER_POLL_SEC)
    parser.add_argument("--audit-interval-sec", type=int, default=DEFAULT_AUDIT_INTERVAL_SEC)
    parser.add_argument("--max-claude-sec", type=int, default=DEFAULT_MAX_CLAUDE_SEC)
    parser.add_argument("--once", action="store_true", help="One tick, then exit")
    parser.add_argument("--dry-run", action="store_true", help="Log what would be invoked; don't call claude")
    args = parser.parse_args(argv)

    workspace = args.workspace.resolve()
    if not (workspace / "queue").exists():
        log(f"workspace missing queue/: {workspace}", level="ERROR")
        return 2
    if not args.dry_run and not shutil.which("claude"):
        log("`claude` CLI not on PATH. Install Claude Code first, then retry. "
            "(Use --dry-run to test without invoking claude.)", level="ERROR")
        return 2

    sched = Scheduler(workspace, args)
    if args.once:
        sched.tick()
        return 0
    try:
        sched.run_forever()
    except KeyboardInterrupt:
        log("interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
