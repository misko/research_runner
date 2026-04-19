---
description: Print the current research_runner status — queue counts, next 5 pending runs, currently-running RE agents (with task), runner + scheduler daemon state, recent log events.
argument-hint: [--next-runs N] [--tail-log N] [--json]
---

You are reporting research_runner workspace status. Pure inspection — no writes, no analysis.

User invoked: `/rr-status $ARGUMENTS`

## Process

Run via Bash (the heavy lifting is in `tools/status.py` — no LLM thinking required):

```bash
python3 tools/status.py $ARGUMENTS
```

Show the full output verbatim. The script renders:

- **QUEUE** — counts of pending / running / done / failed; next 5 pending (or `--next-runs N` if user passed it) with experiment id + model_id + submitted-at; currently-running with PID + dispatched-at; most-recent N done + failed.
- **RE AGENTS** — count + per-process (`claude -p` subprocess) info: PID, slash-command, target experiment, age, RE mode (`RE-analyze-mode` for `/rr-analyze-run`, `RE-create-mode` for create-side commands).
- **DAEMONS** — runner.py + scheduler.py PIDs, ages, status (ticking / polling / not running).
- **RECENT EVENTS** — last N events from /tmp/rr-runner.log + /tmp/rr-scheduler.log filtered to dispatch/archive/RE-analyze/error/orphan lines.

If the user passed `--json`, the script emits machine-readable JSON instead of the formatted text — pass through unchanged.

## When to add commentary

Default: print the script output, period. If the script reveals something concerning (e.g. a CRITICAL audit finding suppressed elsewhere, a subprocess hung for hours, a daemon down when it should be up), add a one-line note at the bottom flagging it. Otherwise no commentary — the output speaks for itself.

## Failure modes to avoid

- Don't re-walk the queue or re-scan processes manually — `tools/status.py` already does it deterministically and atomically.
- Don't suggest fixes for things you observe — that's outside this command's scope. Just report.
