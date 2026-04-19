---
name: queue-protocol
description: Source of truth for the file-based queue protocol. State of a job = which subdirectory holds its file. All transitions wrapped in flock(queue/.lock).
tags: [queue, protocol]
format_version: v1
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# Queue Protocol

> Source of truth for the queue protocol. Per Phase 0 of v1 rev 5, [[../research_runner]] §6 is an index pointing here.

## Layout

```
queue/
├── README.md          # this file
├── .lock              # flock target — touch once at setup; never delete
├── pending/           # job submitted, awaiting dispatch
├── running/           # dispatched to a backend, currently executing or queued there
├── done/              # finished successfully (final_status == "done")
│   └── .archiving/    # transient: jobs being async-archived (BLOCKER fix)
├── failed/            # finished with error, killed, or silent timeout
└── resumable/         # killed but have a valid checkpoint for resume (resume protocol)
```

State of a job = which subdirectory currently holds its file. There is no separate state column.

## Filename

```
<experiment_id>__<run_id>.json
```

where:
- `<experiment_id>` = `<hash9>-<slug>` per [[../research_runner]] §3.9 (`hash9 = sha256(project + slug + creation_ts_ns + random)[:9]`).
- `<run_id>` = `<YYYYMMDDTHHMMSSZ>-<hash6>` (`hash6 = random[:6]` to break per-second collisions).
- Separator is double underscore `__`.

A given filename is **unique across the entire queue** (collision probability ~7×10⁻⁶ at 1000 jobs per the §3.9 analysis). A job moves between subdirs but never coexists in two.

## Job spec contents

Defined normatively in each project's `experiment_format.md` §"Queue submission schema". At minimum (v1):

```json
{
  "experiment_id": "<hash9>-<slug>",
  "run_id": "<YYYYMMDDTHHMMSSZ>-<hash6>",
  "branch": "exp/<hash9>-<slug>",
  "project": "<project-slug>",
  "project_path": "/abs/path/to/project_repo",
  "command": ["python", "train.py", "--exp", "<id>"],
  "env": {"CUDA_VISIBLE_DEVICES": "auto"},
  "resource_requirements": {"gpu": 1, "gpu_mem_gb": 40, "cpu": 4, "ram_gb": 32},
  "max_silence_seconds": 240,
  "max_wall_seconds": 86400,
  "parent_run": null,
  "depth": 0,
  "source": "engineer | analyzer",
  "submitted_by": "<agent-or-user-tag>",
  "submitted_at": "<ISO-8601>"
}
```

After Runner dispatch, the file gains `backend_job_id`, `backend_name`, `dispatched_at`.

After Runner finalize, the file gains `ended_at`, `final_status` (`done | error | killed`), `kill_reason` (if killed), `output_archive` (path).

For resumable jobs (resume protocol below), the file gains `resume_count` and `resume_from` (checkpoint path).

## Locking

All state transitions (`mv` between subdirs OR in-place edits to add backend metadata) MUST be wrapped in `flock(queue/.lock)`:

```python
import fcntl, os
with open("queue/.lock", "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    os.replace("queue/pending/<file>.json",
               "queue/running/<file>.json")
```

**Reads** do not require the lock. Readers may see a momentarily inconsistent global view; this is acceptable because all transitions are atomic at the file level (rename(2) on same FS).

The `.lock` file is created once at setup. **Never delete it.**

**Note on FS assumptions** (v1 = local single-host POSIX): `flock(2)` is released by the kernel on FD close. NFS/multi-host queue is deferred to [[../backlog]].

## Allowed transitions

```
(none) -> pending           # Engineer or Analyzer creates new job
pending -> running          # Runner dispatches to a backend
running -> done             # Runner finalizes successfully
running -> failed           # Runner finalizes with error/kill/timeout
running -> resumable        # Runner kills, but final heartbeat had last_checkpoint_path
resumable -> running        # Runner re-submits with resume_from (max 3 resumes)
resumable -> failed         # After 3 resumes, give up
running -> done/.archiving  # Transient during async cleanup
done/.archiving -> done     # Async archive completes
done/.archiving -> failed   # Async archive errors
```

These are the **only** transitions. In particular:

- `pending -> done` is forbidden. A job must run.
- `pending -> failed` is forbidden. A job must be attempted.
- `running -> pending` is forbidden. There is no requeue. A failure produces a `failed/` entry; a follow-up is a new job created by the Analyzer.
- Backwards moves are forbidden. State only progresses (except `resumable -> running` which is the explicit resume protocol).

A user may manually delete a `pending/` file to cancel a job before dispatch. The Runner treats a missing file as "withdrawn."

## Who can write where

| Role | pending/ | running/ | done/ | done/.archiving/ | failed/ | resumable/ |
|------|----------|----------|-------|------------------|---------|------------|
| RE-ResearchEngineer | create | — | — | — | — | — |
| Analyzer | create | — | — | — | — | — |
| Runner | read | mv in/out, edit metadata | mv in | mv in/out (transient) | mv in | mv in/out |
| Auditor | read | read | read | read | read | read |

Editing a job file in place is forbidden except by the Runner during dispatch (adds `backend_job_id`/`dispatched_at`) and finalize (adds `ended_at`/`final_status`/`output_archive`). Engineers and Analyzers create new files only.

## Annotations on blocked pending jobs

When the Runner cannot dispatch a pending job (no backend has the required resources, or the experiment is on the audit refuse-list, or `command` violates allowlist), it edits the pending file in place to add:

```json
{
  "blocked": {
    "reason": "insufficient_resources | audit_refuse_list | command_not_allowlisted | disk_pressure",
    "since": "<ISO-8601>",
    "details": "<human-readable>"
  }
}
```

This annotation is overwritten on each tick. When the block clears, the annotation is removed and dispatch proceeds normally.

## Reconciliation pass on Runner startup (BLOCKER fix)

**Before entering the normal loop**, the Runner walks `queue/running/` and resolves orphans:

```
for each queue/running/<file>.json:
    job = read(file)
    try:
        st = backend.status(job.backend_job_id)  # 15s timeout
    except TimeoutError:
        flag backend unhealthy; defer this job to next tick
        continue

    if st.state == "unknown":
        # backend doesn't know this job — orphaned across Runner restart
        flock(queue/.lock):
            mv queue/running/<file> queue/failed/<file>
            update file with kill_reason: "orphaned_runner_restart"
    elif st.state in {done, error}:
        finalize(job)
    else:
        # alive — resume monitoring
        pass
```

The Runner refuses to schedule new jobs until reconciliation completes. Same for `queue/done/.archiving/` — any leftover from a crashed Runner is finalized or moved to `failed/` with `kill_reason: "incomplete_archive_recovery"`.

## Resume protocol (queue/resumable/)

Killed jobs whose final `heartbeat.json` carries a non-null `last_checkpoint_path` move to `queue/resumable/` (not `failed/`). The Runner re-submits each on the next tick with:

```json
{
  ...,
  "resume_from": "<path from last heartbeat>",
  "resume_count": <previous + 1>,
  "kill_reason": null  // cleared on resume attempt
}
```

Maximum 3 resumes per `experiment_id`. After 3, the job moves to `failed/` with `kill_reason: "max_resumes_exceeded"`.

## Command security (BLOCKER fix)

`command` field is **NOT free-form argv**. It MUST template from `project.md::allowed_train_flags`. Specifically:
- `command[0]` must be exactly `"python"` (or `"sbatch"` for SLURM in v2).
- `command[1]` must be the project's declared entry point (typically `train.py` for ml_training).
- Subsequent elements must each be one of:
  - A flag listed in `project.md::allowed_train_flags`
  - A value following such a flag

Any other shape → Runner rejects with annotation `blocked: command_not_allowlisted`. Same for `env` keys: must all appear in `project.md::allowed_env`.

**Analyzer-sourced specs additional check**: if `source: "analyzer"`, the Runner additionally rejects if any `command` element is a string not present in the project's templated allowlist (closes prompt-injection-from-experiment-outputs path).

## Disaster recovery

Beyond the startup reconciliation pass, the Runner handles:

- **Stale lock** (`.lock` file present but no holder): `flock(2)` returns immediately on a closed-FD lock; not an issue on local POSIX.
- **Corrupted heartbeat JSON**: one-retry tolerance per BLOCKER fix; second consecutive parse failure → kill with `kill_reason: corrupted_heartbeat`.
- **Backend unhealthy**: 3 consecutive ticks of timeout → backend marked `disabled`, requires operator re-enable. Jobs assigned to a disabled backend stay in `running/` and survive the reconciliation pass on next Runner start.

## Garbage collection

Out of scope for v1. `done/`, `failed/`, `resumable/` accumulate forever. Retention policy is in [[../backlog]].

## CHANGELOG

- **v1** (2026-04-17) — initial protocol.
- **v1** (2026-04-17, refresh) — incorporates v1 rev 4-5: hash-based IDs (§3.9), `queue/resumable/` + resume protocol, `queue/done/.archiving/` async-cleanup staging, reconciliation pass on Runner startup, `source: analyzer` field with templating-only enforcement, command/env allowlists, content-based heartbeat reads with one-retry parse tolerance, disk-pressure annotation. All 7 BLOCKER ops fixes from `[[../audits/2026-04-17/spec_audit]]` Bucket 1 are now reflected in transitions, annotations, and disaster-recovery rules.
