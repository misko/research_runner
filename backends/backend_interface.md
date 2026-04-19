---
name: backend-interface
description: Source of truth for the resource backend ABC. Every backend (local, slurm, k8s, ...) implements this same interface. v1 ships only `local`.
tags: [backend, interface, abc]
format_version: v1
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# Backend Interface

> Source of truth for the backend ABC. Per Phase 0 of v1 rev 5, [[../research_runner]] §8 is an index pointing here.

A **backend** is a plugin that knows how to submit, monitor, kill, and clean up jobs on one kind of resource (local subprocess, SLURM cluster, Kubernetes, Ray, etc.). The Runner is backend-agnostic; it only calls the methods below.

**v1 ships only the `local` backend.** SLURM and other cluster schedulers are deferred to [[../backlog]] — keep them in mind during interface design but do not implement in v1. The ABC seam stays so v2 additions are mechanical.

## Required methods

```python
class Backend(Protocol):
    name: str   # e.g., "local", "slurm", "k8s"
    healthy: bool   # set False after 3 consecutive timeouts; requires operator re-enable

    def detect(self) -> Resources: ...
    def submit(self, job_spec: dict, lease_path: Path) -> str: ...   # returns backend_job_id
    def status(self, backend_job_id: str) -> JobStatus: ...
    def kill(self, backend_job_id: str) -> None: ...
    def cleanup(self, backend_job_id: str) -> CleanupResult: ...
```

**All methods MUST complete within a hard 15s wall-clock timeout** (BLOCKER ops fix per `[[../audits/2026-04-17/spec_audit]]` Bucket 1). The Runner wraps each call with `subprocess.run(timeout=15)` (or asyncio equivalent). On timeout: backend marked `unhealthy` for the current tick; **kills are suppressed** that tick (don't trust liveness when the oracle is broken). Three consecutive unhealthy ticks → `backend.healthy = False`, requires operator re-enable via setup.

### `detect() -> Resources`

Returns currently free capacity. The Runner calls this every tick.

```python
@dataclass
class Resources:
    free_gpus: list[GpuInfo]   # may be empty
    free_cpus: int
    free_ram_gb: float
    queue_depth: int           # for remote schedulers; 0 for local
    max_jobs: int              # max concurrent jobs this backend will accept

@dataclass
class GpuInfo:
    id: str                    # backend-specific, opaque to Runner (used as lease key)
    free_mem_gb: float
    total_mem_gb: float
```

`detect()` MUST be cheap (≤2s typical, ≤15s hard limit) and side-effect-free. It MUST exclude resources currently leased via `backends/leases/<gpu_id>.json` files (TTL = `2 * tick_period`; stale leases are treated as released).

### `submit(job_spec, lease_path) -> backend_job_id`

Synchronously enqueues the job. Returns an opaque string identifying the job within this backend (e.g., a SLURM job id, or a local PID + UUID).

The `lease_path` argument is the file the Runner already wrote (under `flock`) reserving the assigned GPU(s) before calling `submit`. The backend MUST tie the spawned process's lifetime to deletion of this lease file (e.g., a wrapper script that `rm`s the lease on exit).

`job_spec` is the full queue file (see [[../queue/README]]). The backend is responsible for:
- **Command/env enforcement**: rejecting any `command[0]` not in the project's `allowed_train_flags` whitelist, any `env` key not in `allowed_env`. Re-validates even though the Runner pre-validates (defense in depth).
- Setting `CUDA_VISIBLE_DEVICES` (or equivalent) based on the lease file.
- Capturing stdout to `experiments/<hash9>-<slug>/results/<run_id>/stdout.log`.
- Capturing stderr to `experiments/<hash9>-<slug>/results/<run_id>/stderr.log`.
- Setting working directory to the project repo root, on the experiment's branch.
- **Returning quickly** (≤5s typical, ≤15s hard); do not block on the job actually starting.

If submission fails (no resources, scheduler down), raise `BackendSubmitError`. The Runner releases the lease and leaves the job in `pending/` with annotation.

If the spec violates command/env allowlist, raise `BackendCommandError`; the Runner moves the job to `queue/failed/` with `kill_reason: command_not_allowlisted`.

### `status(backend_job_id) -> JobStatus`

```python
@dataclass
class JobStatus:
    state: Literal["pending", "running", "done", "error", "killed", "unknown"]
    heartbeat_path: str        # absolute path to the experiment's heartbeat.json
    stdout_path: str
    stderr_path: str
    exit_code: int | None
    pid: int | None            # for local backend; None for remote
```

MUST be idempotent and cheap. The Runner calls this on every tick for every running job, plus during the startup reconciliation pass (where `state == "unknown"` is the orphan signal).

For `local` backend: `status` must additionally cross-check `kill -0 <pid>` to detect zombie/dead PIDs that the OS hasn't reaped, and return `state == "error"` with `exit_code` if the process is gone. For SLURM: use `sacct` not `squeue` (preserves terminated-job records).

### `kill(backend_job_id) -> None`

Synchronously terminates the job. SIGTERM first; SIGKILL after a backend-defined grace period (default 30s for local, scheduler-defined for remote). **Must not raise if the job is already dead.** Releases the GPU lease as a side effect.

### `cleanup(backend_job_id) -> CleanupResult`

```python
@dataclass
class CleanupResult:
    archive_pending: bool             # True if cleanup is async (the usual case for large run dirs)
    archive_path: Path | None         # if archive_pending=False, the final archive path; else None
    archive_handle: object | None     # opaque handle the Runner can poll for completion
```

Called once after the job has reached a terminal state. Responsibilities:
- Tar+compress the run directory `experiments/<hash9>-<slug>/results/<run_id>/` to `experiments/<hash9>-<slug>/results/<run_id>.tar.zst` (use `pigz` or `zstd -T0` for parallelism — synchronous gzip on multi-GB dirs blows the loop budget per BLOCKER fix).
- (For remote backends) fetch any logs not yet local.
- Free any backend-specific reservation.
- **Return immediately with `archive_pending=True`** if the archive is large; spawn detached process to actually do the work; the Runner's `done/.archiving/` staging holds the job until the handle reports done.

The original `results/<run_id>/` directory is preserved on disk after archiving. The archive is for the Analyzer's input bundle and for long-term storage.

## Errors

Backends raise:

- `BackendSubmitError` — submission failed (insufficient resources, scheduler unavailable). Runner releases lease, leaves job in `pending/`.
- `BackendCommandError` — `command`/`env` violates allowlist. Runner moves job to `failed/` with reason.
- `BackendNotFoundError` — `backend_job_id` is unknown (stale ID). Runner treats as `state == "unknown"` (orphan signal).
- `BackendTransientError` — temporary issue, Runner should retry next tick.
- `TimeoutError` (any of the above method calls) — Runner marks backend unhealthy this tick, suppresses kills, retries next tick.

The Runner treats unknown exceptions as fatal for that backend and excludes it from this tick's `detect()` round.

## Registration

Backends register themselves in `backends/registry.json`:

```json
{
  "backends": [
    {
      "name": "local",
      "module": "tools.backends.local",
      "config": {"max_concurrent": 1, "kill_grace_seconds": 30}
    }
  ]
}
```

This file is created at setup time by an interactive `research_runner setup` step that probes for `local` (always available as fallback). The Runner refuses to start without a confirmed registry.

**v1 has only `local`. SLURM is deferred** to [[../backlog]].

## Auto-detection (setup)

`research_runner setup` runs each known backend's detection probe:

- `local` — always present. Minimum check: `nvidia-smi --query-gpu=memory.free --format=csv` succeeds (or the host has at least 4 CPU cores if no GPU).
- (Future) `slurm`, `k8s`, etc. — present iff their respective clients are configured. Each has a probe defined in its own `backends/<name>.md` spec.

The probe results are printed. The user confirms or edits. The confirmed list is written to `backends/registry.json`.

## Implementing a new backend (forward-compat note for v2)

To add a backend `foo`:

1. Write `backends/foo.md` describing the backend, its `detect()` semantics, its quirks (e.g., "fair-share queueing means dispatch latency is variable"), and any required config.
2. Implement the `Backend` interface in `tools/backends/foo.py`.
3. Add a probe to `research_runner setup`.
4. Run setup and confirm.
5. **Per Principle #9**: if the backend introduces format invariants (e.g., a new field in queue specs for SLURM partition), pair the format change with a `*_format-audit.py` script.

The Runner needs no changes.

## CHANGELOG

- **v1** (2026-04-17) — initial backend interface.
- **v1** (2026-04-17, refresh) — v1 ships `local` only declaration; SLURM removed from initial-backends list and moved to [[../backlog]]; ABC expanded with the BLOCKER ops fixes from `[[../audits/2026-04-17/spec_audit]]` Bucket 1: hard 15s timeout on every method, `healthy` flag with 3-strikes operator-reset, `lease_path` argument to `submit` (atomic GPU reservation per detect/submit TOCTOU race fix), `BackendCommandError` for command/env allowlist violations, async `CleanupResult.archive_pending` for non-blocking large-dir tar+zstd, `status` cross-check via `kill -0` (local) and `sacct` (SLURM forward-compat), `pid` field for zombie detection.
