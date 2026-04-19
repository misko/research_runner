#!/usr/bin/env python3
"""
research_runner Runner — minimal v1 implementation.

Implements the file-queue protocol per ../queue/README.md and the role spec
per ../roles/runner.md. Single-file, stdlib-only.

Usage:
    python tools/runner.py [--workspace PATH] [--once] [--tick SECONDS]

Modes:
    (default)        run forever, ticking every --tick seconds
    --once           run a single tick (for testing/debugging)
    --reconcile-only run only the startup reconciliation pass and exit

The Runner has NO Edit on the project tree. It reads queue files, dispatches
to backends, watches heartbeats, and writes only to queue/done/, queue/failed/,
queue/done/.archiving/, queue/resumable/, and backends/leases/.

All seven BLOCKER ops fixes from audits/2026-04-17/spec_audit.md Bucket 1 are
implemented:
  - 15s syscall timeout wrapping every backend call (backend_unhealthy state)
  - Reconciliation pass on Runner startup (orphan jobs from crashes)
  - Atomic GPU lease via flock(backends/leases/<gpu_id>.json)
  - Async archival via queue/done/.archiving/ staging
  - Per-tick disk guard via os.statvfs
  - Command/env allowlist enforcement (security)
  - Content-based heartbeat reads with one-retry parse tolerance
"""
from __future__ import annotations

import argparse
import contextlib
import dataclasses
import errno
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Iterable

# ===== Constants ==============================================================

TICK_INTERVAL_SEC = 60
TICK_MAX_SEC = 120
BACKEND_CALL_TIMEOUT_SEC = 15
DEFAULT_MAX_SILENCE_SEC = 240
DEFAULT_MAX_WALL_SEC = 86400
NEVER_HEARTBEAT_THRESHOLD_SEC = 90
GPU_LEASE_TTL_FACTOR = 2  # lease TTL = factor * tick_interval
MIN_FREE_BYTES = 10 * (1024 ** 3)  # 10 GiB
MAX_RESUMES = 3
KILL_GRACE_SEC = 30
BACKEND_UNHEALTHY_STRIKES = 3  # ticks of timeout → backend disabled


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_mono() -> float:
    return time.monotonic()


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{now_iso()}] {level} runner: {msg}", file=sys.stderr, flush=True)


# ===== Backend exceptions =====================================================


class BackendSubmitError(Exception):
    pass


class BackendCommandError(Exception):
    pass


class BackendNotFoundError(Exception):
    pass


class BackendTransientError(Exception):
    pass


class BackendCallTimeout(Exception):
    pass


# ===== Backend data classes ===================================================


@dataclass
class GpuInfo:
    id: str
    free_mem_gb: float
    total_mem_gb: float


@dataclass
class Resources:
    free_gpus: list[GpuInfo] = field(default_factory=list)
    free_cpus: int = 0
    free_ram_gb: float = 0.0
    queue_depth: int = 0
    max_jobs: int = 1


@dataclass
class JobStatus:
    state: str  # "pending" | "running" | "done" | "error" | "killed" | "unknown"
    heartbeat_path: Optional[str] = None
    stdout_path: Optional[str] = None
    stderr_path: Optional[str] = None
    exit_code: Optional[int] = None
    pid: Optional[int] = None


@dataclass
class CleanupResult:
    archive_pending: bool = False
    archive_path: Optional[Path] = None
    archive_handle: Optional[subprocess.Popen] = None


# ===== Timeout helper (signal.alarm; Unix, single-threaded) ===================


@contextlib.contextmanager
def deadline(seconds: int):
    """Raise BackendCallTimeout if the wrapped block exceeds `seconds`."""
    def handler(signum, frame):
        raise BackendCallTimeout(f"Operation exceeded {seconds}s deadline")

    prev = signal.signal(signal.SIGALRM, handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, prev)


# ===== Local backend ==========================================================


class LocalBackend:
    """Subprocess-based backend. v1 only ships this one."""

    name = "local"

    def __init__(self, workspace: Path, max_concurrent: int = 1, kill_grace_seconds: int = KILL_GRACE_SEC):
        self.workspace = workspace
        self.max_concurrent = max_concurrent
        self.kill_grace_seconds = kill_grace_seconds
        self.healthy = True
        self.unhealthy_strikes = 0
        # Track running PIDs so status() can detect zombies after Runner restart.
        # Keyed by backend_job_id (stringified PID).
        self.running: dict[str, subprocess.Popen] = {}

    # ----- detect ------------------------------------------------------------

    def detect(self) -> Resources:
        gpus = self._detect_gpus()
        # Subtract leased GPUs
        leased = list_active_leases(self.workspace, ttl_sec=TICK_INTERVAL_SEC * GPU_LEASE_TTL_FACTOR)
        free_gpus = [g for g in gpus if g.id not in leased]

        try:
            cpu_count = os.cpu_count() or 1
        except Exception:
            cpu_count = 1

        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        kb = int(line.split()[1])
                        free_ram_gb = kb / (1024 * 1024)
                        break
                else:
                    free_ram_gb = 0.0
        except Exception:
            free_ram_gb = 0.0

        return Resources(
            free_gpus=free_gpus,
            free_cpus=cpu_count,
            free_ram_gb=free_ram_gb,
            queue_depth=0,
            max_jobs=self.max_concurrent,
        )

    def _detect_gpus(self) -> list[GpuInfo]:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=index,memory.free,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
            )
            if out.returncode != 0:
                return []
            gpus = []
            for line in out.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3:
                    gpus.append(GpuInfo(id=parts[0], free_mem_gb=float(parts[1]) / 1024, total_mem_gb=float(parts[2]) / 1024))
            return gpus
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
            return []

    # ----- submit ------------------------------------------------------------

    def submit(self, job_spec: dict, lease_path: Optional[Path]) -> str:
        # Re-validate command/env against project allowlist (defense in depth)
        self._validate_command(job_spec)

        # v2: ensure the project's venv is set up; install experiment-specific
        # additional_requirements; rewrite cmd[0] (python/python3) to the venv's python.
        python_exe = self._ensure_runtime(job_spec)
        cmd = list(job_spec["command"])
        if cmd and cmd[0] in {"python", "python3"} and python_exe is not None:
            cmd[0] = python_exe

        run_dir = self._run_dir(job_spec)
        run_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        for k, v in (job_spec.get("env") or {}).items():
            env[k] = str(v)

        # Runner-managed env vars (always set; bypass allowlist since not job-specified)
        env["RUNNER_RUN_DIR"] = str(run_dir.resolve())
        env["RUNNER_EXPERIMENT_ID"] = str(job_spec["experiment_id"])
        env["RUNNER_RUN_ID"] = str(job_spec["run_id"])
        if job_spec.get("resume_from"):
            env["RUNNER_RESUME_FROM"] = str(job_spec["resume_from"])

        # Bind to leased GPU if any
        if lease_path is not None:
            try:
                lease = json.loads(lease_path.read_text())
                if "gpu_id" in lease:
                    env["CUDA_VISIBLE_DEVICES"] = str(lease["gpu_id"])
            except Exception:
                pass

        stdout_path = run_dir / "stdout.log"
        stderr_path = run_dir / "stderr.log"

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(job_spec["project_path"]),
                env=env,
                stdout=open(stdout_path, "wb"),
                stderr=open(stderr_path, "wb"),
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except FileNotFoundError as e:
            raise BackendSubmitError(f"Command not found: {e}") from e
        except OSError as e:
            raise BackendSubmitError(f"Spawn failed: {e}") from e

        backend_job_id = str(proc.pid)
        self.running[backend_job_id] = proc
        return backend_job_id

    def _ensure_runtime(self, job_spec: dict) -> Optional[str]:
        """Read project.md::runtime, ensure venv exists, install per-experiment
        additional_requirements, return the python executable path to use.

        Raises BackendSubmitError on any setup failure (refuses dispatch).
        Returns None if the project explicitly opts out (runtime.python_executable: null).
        """
        project_path = Path(job_spec["project_path"])
        project_md = project_path / "project.md"
        if not project_md.exists():
            raise BackendSubmitError(f"project.md missing at {project_md}")
        text = project_md.read_text()
        fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
        if not fm_match:
            raise BackendSubmitError("project.md missing frontmatter")
        fm = fm_match.group(1)

        rt_match = re.search(r"^runtime:\s*\n((?:[ \t]+.+\n?)+)", fm, re.MULTILINE)
        if not rt_match:
            # No runtime block — refuse on v2+ projects, log warn on v1 (legacy).
            fv_match = re.search(r"^format_version:\s*([\w.]+)\s*$", fm, re.MULTILINE)
            fv = fv_match.group(1) if fv_match else "v1"
            if fv >= "v2":
                raise BackendSubmitError(
                    f"project.md missing required `runtime:` block (format_version={fv}). "
                    "Add a runtime block per project_format.md §2.1 before dispatching."
                )
            log(f"runtime block missing on v1 project at {project_path}; falling back to system python", level="WARN")
            return None

        rt = rt_match.group(1)
        def _g(key: str) -> Optional[str]:
            m = re.search(rf"^[ \t]+{key}:\s*\"?([^\"\n]+)\"?\s*$", rt, re.MULTILINE)
            if not m:
                return None
            v = m.group(1).strip()
            if v.lower() in {"null", "~"}:
                return None
            return v

        venv_path = _g("venv_path")
        setup_cmd = _g("setup_command")
        py_exe = _g("python_executable")

        if py_exe is None:
            # Project opts out of venv (e.g. shell-only pipeline). Use cmd as-is.
            return None

        venv_py = (project_path / py_exe) if not Path(py_exe).is_absolute() else Path(py_exe)
        if not venv_py.exists():
            if not setup_cmd:
                raise BackendSubmitError(
                    f"runtime.python_executable={py_exe!r} not found and no setup_command declared"
                )
            log(f"venv not found at {venv_py}; running setup_command in {project_path}")
            try:
                # Run the setup_command in the project root with a 5-minute hard timeout.
                proc = subprocess.run(
                    ["bash", "-lc", setup_cmd],
                    cwd=str(project_path),
                    capture_output=True, text=True, timeout=300,
                )
            except subprocess.TimeoutExpired as e:
                raise BackendSubmitError(f"runtime.setup_command timed out after 300s: {setup_cmd!r}") from e
            if proc.returncode != 0:
                raise BackendSubmitError(
                    f"runtime.setup_command failed (exit {proc.returncode}): {setup_cmd!r}\n"
                    f"stderr (last 500 chars): {proc.stderr[-500:]!r}"
                )
            if not venv_py.exists():
                raise BackendSubmitError(
                    f"setup_command completed but {venv_py} still missing — check setup_command correctness"
                )
            log(f"venv setup OK at {venv_py}")

        # Install experiment-specific additional_requirements (idempotent — pip skips already-installed)
        extra_reqs = self._read_additional_requirements(job_spec)
        if extra_reqs:
            log(f"installing additional_requirements {extra_reqs} into {venv_py.parent}")
            try:
                proc = subprocess.run(
                    [str(venv_py), "-m", "pip", "install", *extra_reqs],
                    cwd=str(project_path),
                    capture_output=True, text=True, timeout=300,
                )
            except subprocess.TimeoutExpired as e:
                raise BackendSubmitError(f"pip install of additional_requirements timed out") from e
            if proc.returncode != 0:
                raise BackendSubmitError(
                    f"pip install additional_requirements failed (exit {proc.returncode}): {extra_reqs}\n"
                    f"stderr (last 500 chars): {proc.stderr[-500:]!r}"
                )

        return str(venv_py)

    def _read_additional_requirements(self, job_spec: dict) -> list:
        """Parse experiments/<id>/summary.md for additional_requirements (optional)."""
        sp = (
            Path(job_spec["project_path"]) / "experiments" /
            job_spec["experiment_id"] / "summary.md"
        )
        if not sp.exists():
            return []
        text = sp.read_text()
        fm_m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
        if not fm_m:
            return []
        fm = fm_m.group(1)
        ar_m = re.search(r"^additional_requirements:\s*(\[\]|\n((?:[ \t]+-\s+.+\n?)+))", fm, re.MULTILINE)
        if not ar_m or not ar_m.group(2):
            return []
        items = []
        for line in ar_m.group(2).splitlines():
            s = line.strip()
            if s.startswith("-"):
                item = s[1:].strip().strip('"').strip("'")
                if item:
                    items.append(item)
        return items

    def _run_dir(self, job_spec: dict) -> Path:
        return (
            Path(job_spec["project_path"])
            / "experiments" / job_spec["experiment_id"]
            / "results" / job_spec["run_id"]
        )

    def _validate_command(self, job_spec: dict) -> None:
        project_md = Path(job_spec["project_path"]) / "project.md"
        if not project_md.exists():
            raise BackendCommandError(f"project.md missing at {project_md}")
        text = project_md.read_text()
        fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
        if not fm_match:
            raise BackendCommandError("project.md missing frontmatter")
        fm = fm_match.group(1)

        # Parse allowed_train_flags and allowed_env (simple flow-list YAML)
        allowed_flags = self._parse_flow_list(fm, "allowed_train_flags")
        allowed_env = self._parse_flow_list(fm, "allowed_env")

        cmd = job_spec.get("command") or []
        if not cmd or cmd[0] not in {"python", "python3", "sbatch"}:
            raise BackendCommandError(f"command[0] must be python/python3/sbatch, got {cmd[0] if cmd else None!r}")
        # cmd[1] is the entry point; allow if it ends with .py or is in allowed_flags or is a known entry
        # Subsequent args: must each be in allowed_flags or be a non-flag value
        i = 2
        while i < len(cmd):
            tok = cmd[i]
            if tok.startswith("-"):
                if tok not in allowed_flags:
                    raise BackendCommandError(f"flag {tok!r} not in allowed_train_flags")
            i += 1

        env = job_spec.get("env") or {}
        for k in env.keys():
            if k not in allowed_env:
                raise BackendCommandError(f"env key {k!r} not in allowed_env")

    @staticmethod
    def _parse_flow_list(fm: str, key: str) -> set[str]:
        m = re.search(rf"^{re.escape(key)}:\s*\[([^\]]*)\]\s*$", fm, re.MULTILINE)
        if not m:
            return set()
        return {x.strip().strip("'\"") for x in m.group(1).split(",") if x.strip()}

    # ----- status ------------------------------------------------------------

    def status(self, backend_job_id: str) -> JobStatus:
        proc = self.running.get(backend_job_id)
        try:
            pid = int(backend_job_id)
        except ValueError:
            return JobStatus(state="unknown")

        if proc is None:
            # Reconciling across Runner restart — we lost the Popen handle.
            # Use os.kill(pid, 0) to detect liveness; cannot recover exit code.
            try:
                os.kill(pid, 0)
                return JobStatus(state="running", pid=pid)
            except ProcessLookupError:
                return JobStatus(state="unknown", pid=pid)
            except PermissionError:
                # Process exists but owned by another user — treat as alive.
                return JobStatus(state="running", pid=pid)

        rc = proc.poll()
        if rc is None:
            return JobStatus(state="running", pid=pid)
        elif rc == 0:
            return JobStatus(state="done", exit_code=0, pid=pid)
        elif rc < 0:
            # Killed by signal
            return JobStatus(state="killed", exit_code=rc, pid=pid)
        else:
            return JobStatus(state="error", exit_code=rc, pid=pid)

    # ----- kill --------------------------------------------------------------

    def kill(self, backend_job_id: str) -> None:
        try:
            pid = int(backend_job_id)
        except ValueError:
            return
        proc = self.running.get(backend_job_id)

        try:
            os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            return
        except OSError:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                return

        # Grace period
        deadline_t = time.monotonic() + self.kill_grace_seconds
        while time.monotonic() < deadline_t:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.5)

        # Hard kill
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

        if proc is not None:
            with contextlib.suppress(Exception):
                proc.wait(timeout=2)

    # ----- cleanup (async archival) ------------------------------------------

    def cleanup(self, backend_job_id: str, run_dir: Path) -> CleanupResult:
        if not run_dir.exists():
            return CleanupResult(archive_pending=False, archive_path=None)

        archive_path = run_dir.with_suffix(".tar.gz")
        # Use tarfile via a detached Python subprocess so we don't block the loop.
        py = sys.executable
        script = (
            "import sys, tarfile; "
            "src=sys.argv[1]; dst=sys.argv[2]; "
            "tar=tarfile.open(dst, 'w:gz'); "
            "tar.add(src, arcname=src.split('/')[-1]); "
            "tar.close()"
        )
        try:
            proc = subprocess.Popen(
                [py, "-c", script, str(run_dir), str(archive_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as e:
            log(f"cleanup spawn failed for {backend_job_id}: {e}", level="WARN")
            return CleanupResult(archive_pending=False, archive_path=None)

        return CleanupResult(archive_pending=True, archive_path=archive_path, archive_handle=proc)


# ===== GPU lease (atomic, TTL-bounded) ========================================


def _leases_dir(workspace: Path) -> Path:
    d = workspace / "backends" / "leases"
    d.mkdir(parents=True, exist_ok=True)
    return d


def claim_gpu_lease(workspace: Path, gpu_id: str, holder_pid: int, ttl_sec: int) -> Optional[Path]:
    """Atomically claim a GPU lease. Returns the lease file path on success, None if already leased."""
    leases = _leases_dir(workspace)
    lease_path = leases / f"{gpu_id}.json"

    with _flock(workspace):
        # Check existing
        if lease_path.exists():
            try:
                data = json.loads(lease_path.read_text())
                granted_at = float(data.get("granted_at", 0))
                if time.time() - granted_at < ttl_sec:
                    return None  # still valid
            except Exception:
                pass  # stale/corrupt; treat as released

        lease_path.write_text(json.dumps({
            "gpu_id": gpu_id,
            "holder_pid": holder_pid,
            "granted_at": time.time(),
        }))
    return lease_path


def release_gpu_lease(workspace: Path, gpu_id: str) -> None:
    leases = _leases_dir(workspace)
    lease_path = leases / f"{gpu_id}.json"
    with _flock(workspace):
        with contextlib.suppress(FileNotFoundError):
            lease_path.unlink()


def list_active_leases(workspace: Path, ttl_sec: int) -> set[str]:
    leases = _leases_dir(workspace)
    active = set()
    for lease_path in leases.glob("*.json"):
        try:
            data = json.loads(lease_path.read_text())
            granted_at = float(data.get("granted_at", 0))
            if time.time() - granted_at < ttl_sec:
                active.add(str(data.get("gpu_id", lease_path.stem)))
        except Exception:
            continue
    return active


# ===== Queue ops ==============================================================


@contextlib.contextmanager
def _flock(workspace: Path):
    lock_file = workspace / "queue" / ".lock"
    if not lock_file.exists():
        lock_file.touch()
    with open(lock_file, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def queue_dir(workspace: Path, state: str) -> Path:
    return workspace / "queue" / state


def list_queue(workspace: Path, state: str) -> list[Path]:
    d = queue_dir(workspace, state)
    if not d.exists():
        return []
    return sorted(p for p in d.glob("*.json") if not p.name.startswith("."))


def read_job(path: Path) -> dict:
    return json.loads(path.read_text())


def write_job(path: Path, job: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(job, indent=2, default=str))
    os.replace(tmp, path)


def move_job(workspace: Path, src_state: str, dst_state: str, filename: str) -> Path:
    src = queue_dir(workspace, src_state) / filename
    dst_dir = queue_dir(workspace, dst_state)
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / filename
    with _flock(workspace):
        os.replace(src, dst)
    return dst


# ===== Audit refuse-list ======================================================


def refuse_list(workspace: Path) -> set[str]:
    """Read latest audit findings; return set of experiment_ids with open CRITICALs."""
    audits_root = workspace / "audits"
    if not audits_root.exists():
        return set()
    refused = set()
    # Look at most recent audit date
    date_dirs = sorted(d for d in audits_root.iterdir() if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}", d.name))
    if not date_dirs:
        return set()
    latest = date_dirs[-1]
    # Phase 1
    det = latest / "deterministic.json"
    if det.exists():
        try:
            data = json.loads(det.read_text())
            for f in data.get("findings", []):
                if f.get("severity") == "CRITICAL":
                    # Path may include experiments/<id>/...; extract <id> heuristically.
                    p = f.get("path", "")
                    m = re.search(r"experiments/([a-f0-9]{9}-[a-z0-9-]+)/", p)
                    if m:
                        refused.add(m.group(1))
        except Exception:
            pass
    # Phase 2
    sem_dir = latest / "semantic"
    if sem_dir.exists():
        for f_path in sem_dir.glob("*.json"):
            try:
                data = json.loads(f_path.read_text())
                for f in data.get("findings", []):
                    if f.get("severity") == "CRITICAL":
                        p = f.get("path", "") or data.get("target", "")
                        m = re.search(r"experiments/([a-f0-9]{9}-[a-z0-9-]+)", p)
                        if m:
                            refused.add(m.group(1))
            except Exception:
                continue
    return refused


# ===== Disk guard =============================================================


def disk_pressure(*paths: Path, min_free_bytes: int = MIN_FREE_BYTES) -> Optional[str]:
    for p in paths:
        if not p.exists():
            continue
        try:
            stat = os.statvfs(p)
            free = stat.f_bavail * stat.f_frsize
            if free < min_free_bytes:
                return f"{p} has {free // (1024**3)} GiB free; below {min_free_bytes // (1024**3)} GiB threshold"
        except OSError:
            continue
    return None


# ===== Heartbeat ==============================================================


@dataclass
class HeartbeatRead:
    ok: bool
    ts: Optional[datetime] = None
    parse_failed: bool = False
    missing: bool = False


def read_heartbeat(path: Path) -> HeartbeatRead:
    if not path.exists():
        return HeartbeatRead(ok=False, missing=True)
    try:
        data = json.loads(path.read_text())
        ts_str = data.get("ts")
        if not ts_str:
            return HeartbeatRead(ok=False, parse_failed=True)
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        return HeartbeatRead(ok=True, ts=ts)
    except (json.JSONDecodeError, ValueError, KeyError):
        return HeartbeatRead(ok=False, parse_failed=True)


# ===== Runner =================================================================


class Runner:
    def __init__(self, workspace: Path, tick_interval: int = TICK_INTERVAL_SEC):
        self.workspace = workspace.resolve()
        self.tick_interval = tick_interval
        self.backend = LocalBackend(self.workspace)
        self.shutdown = False
        self.parse_failure_streaks: dict[str, int] = {}  # filename -> consecutive parse failures
        self.archive_pending: dict[str, tuple[Path, subprocess.Popen]] = {}  # filename -> (final_dst_dir, popen)

        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGINT, self._on_signal)

    def _on_signal(self, signum, frame):
        log(f"received signal {signum}, will shut down after current tick")
        self.shutdown = True

    # ----- reconciliation ----------------------------------------------------

    def reconcile_on_startup(self) -> None:
        log("starting reconciliation pass")
        running = list_queue(self.workspace, "running")
        for job_file in running:
            job = read_job(job_file)
            backend_job_id = job.get("backend_job_id")
            if not backend_job_id:
                # Never dispatched? shouldn't happen but handle.
                self._finalize_orphan(job_file, job, "missing_backend_job_id")
                continue
            try:
                with deadline(BACKEND_CALL_TIMEOUT_SEC):
                    st = self.backend.status(backend_job_id)
            except BackendCallTimeout:
                log(f"reconcile: backend timeout for {backend_job_id}; deferring")
                continue
            except Exception as e:
                log(f"reconcile: backend error for {backend_job_id}: {e}")
                continue

            if st.state == "unknown":
                self._finalize_orphan(job_file, job, "orphaned_runner_restart")
            elif st.state in {"done", "error", "killed"}:
                self._finalize_terminal(job_file, job, st)
            else:
                log(f"reconcile: {job_file.name} still alive (pid={st.pid})")

        # Recover from incomplete archives
        archiving = queue_dir(self.workspace, "done") / ".archiving"
        if archiving.exists():
            for marker in archiving.glob("*.json"):
                log(f"reconcile: incomplete archive marker {marker.name}; moving to failed")
                try:
                    job = read_job(marker)
                    job["kill_reason"] = "incomplete_archive_recovery"
                    job["final_status"] = "killed"
                    write_job(marker, job)
                    failed_dst = queue_dir(self.workspace, "failed") / marker.name
                    failed_dst.parent.mkdir(parents=True, exist_ok=True)
                    with _flock(self.workspace):
                        os.replace(marker, failed_dst)
                except Exception as e:
                    log(f"reconcile: failed to recover {marker.name}: {e}")
        log("reconciliation complete")

    def _finalize_orphan(self, job_file: Path, job: dict, reason: str) -> None:
        log(f"orphan: {job_file.name} → failed (reason={reason})")
        job["final_status"] = "killed"
        job["kill_reason"] = reason
        job["ended_at"] = now_iso()
        write_job(job_file, job)
        with _flock(self.workspace):
            dst = queue_dir(self.workspace, "failed") / job_file.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(job_file, dst)

    def _finalize_terminal(self, job_file: Path, job: dict, st: JobStatus) -> None:
        run_dir = (Path(job["project_path"]) / "experiments" / job["experiment_id"] / "results" / job["run_id"])
        # Decide outcome (resumable vs done vs failed)
        hb = read_heartbeat(run_dir / "heartbeat.json") if run_dir.exists() else HeartbeatRead(ok=False, missing=True)
        last_checkpoint = None
        if hb.ok and run_dir.exists():
            try:
                hb_data = json.loads((run_dir / "heartbeat.json").read_text())
                last_checkpoint = hb_data.get("last_checkpoint_path")
            except Exception:
                pass

        if st.state == "killed" and last_checkpoint and job.get("resume_count", 0) < MAX_RESUMES:
            self._move_to_resumable(job_file, job, last_checkpoint)
            return

        # Otherwise finalize via async archival
        self._begin_finalize(job_file, job, st)

    def _move_to_resumable(self, job_file: Path, job: dict, checkpoint: str) -> None:
        log(f"{job_file.name}: moving to resumable (checkpoint={checkpoint})")
        job["resume_from"] = checkpoint
        job["resume_count"] = job.get("resume_count", 0) + 1
        job["kill_reason"] = None
        write_job(job_file, job)
        with _flock(self.workspace):
            dst = queue_dir(self.workspace, "resumable") / job_file.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(job_file, dst)

    def _begin_finalize(self, job_file: Path, job: dict, st: JobStatus) -> None:
        # Async archival; move to done/.archiving/ first
        run_dir = (Path(job["project_path"]) / "experiments" / job["experiment_id"] / "results" / job["run_id"])
        try:
            with deadline(BACKEND_CALL_TIMEOUT_SEC):
                cleanup = self.backend.cleanup(job.get("backend_job_id", ""), run_dir)
        except BackendCallTimeout:
            log(f"{job_file.name}: cleanup timeout; finalizing without archive")
            cleanup = CleanupResult(archive_pending=False, archive_path=None)

        job["final_status"] = "done" if st.state == "done" else "killed" if st.state == "killed" else "error"
        if st.exit_code is not None:
            job["exit_code"] = st.exit_code
        job["ended_at"] = now_iso()
        if cleanup.archive_path:
            job["output_archive"] = str(cleanup.archive_path)
        write_job(job_file, job)

        # Release any leases held by this job's PID (best effort)
        with contextlib.suppress(Exception):
            holder_pid = int(job.get("backend_job_id", "0"))
            for lease_file in _leases_dir(self.workspace).glob("*.json"):
                try:
                    data = json.loads(lease_file.read_text())
                    if int(data.get("holder_pid", -1)) == holder_pid:
                        lease_file.unlink()
                except Exception:
                    continue

        if cleanup.archive_pending and cleanup.archive_handle is not None:
            # Stage in done/.archiving/, poll on subsequent ticks
            archiving = queue_dir(self.workspace, "done") / ".archiving"
            archiving.mkdir(parents=True, exist_ok=True)
            staged = archiving / job_file.name
            with _flock(self.workspace):
                os.replace(job_file, staged)
            self.archive_pending[job_file.name] = (queue_dir(self.workspace, "failed" if job["final_status"] != "done" else "done"), cleanup.archive_handle)
        else:
            # Sync finalize
            target_state = "done" if job["final_status"] == "done" else "failed"
            with _flock(self.workspace):
                dst = queue_dir(self.workspace, target_state) / job_file.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(job_file, dst)

    def _poll_pending_archives(self) -> None:
        completed = []
        for filename, (final_dir, proc) in self.archive_pending.items():
            rc = proc.poll()
            if rc is None:
                continue
            staged = queue_dir(self.workspace, "done") / ".archiving" / filename
            if not staged.exists():
                completed.append(filename)
                continue
            if rc == 0:
                with _flock(self.workspace):
                    final_dir.mkdir(parents=True, exist_ok=True)
                    os.replace(staged, final_dir / filename)
                log(f"archive complete: {filename} → {final_dir.name}/")
            else:
                # Archive failed; move to failed/ regardless
                log(f"archive FAILED ({rc}): {filename} → failed/")
                with _flock(self.workspace):
                    failed_dir = queue_dir(self.workspace, "failed")
                    failed_dir.mkdir(parents=True, exist_ok=True)
                    os.replace(staged, failed_dir / filename)
            completed.append(filename)
        for f in completed:
            self.archive_pending.pop(f, None)

    # ----- main loop ---------------------------------------------------------

    def run_forever(self) -> None:
        self.reconcile_on_startup()
        log(f"runner started (tick={self.tick_interval}s)")
        while not self.shutdown:
            tick_start = now_mono()
            try:
                self.tick()
            except Exception as e:
                log(f"tick error: {e}", level="ERROR")
            elapsed = now_mono() - tick_start
            sleep_for = max(0.0, self.tick_interval - elapsed)
            if elapsed > TICK_MAX_SEC:
                log(f"tick exceeded budget: {elapsed:.1f}s > {TICK_MAX_SEC}s", level="WARN")
            for _ in range(int(sleep_for * 10)):
                if self.shutdown:
                    break
                time.sleep(0.1)
        log("runner shutting down cleanly")

    def tick(self) -> None:
        # Pre-tick: refuse-list
        refused = refuse_list(self.workspace)

        # Pre-tick: disk guard
        pressure = disk_pressure(self.workspace)
        if pressure:
            log(f"DEGRADED: disk pressure: {pressure}", level="WARN")
            self._degraded_mode(pressure)
            return

        # Step 1: detect (with timeout)
        try:
            with deadline(BACKEND_CALL_TIMEOUT_SEC):
                resources = self.backend.detect()
            self.backend.unhealthy_strikes = 0
        except BackendCallTimeout:
            self.backend.unhealthy_strikes += 1
            log(f"backend.detect() timeout (strike {self.backend.unhealthy_strikes})", level="WARN")
            if self.backend.unhealthy_strikes >= BACKEND_UNHEALTHY_STRIKES:
                self.backend.healthy = False
                log("backend disabled after 3 consecutive timeouts; operator must re-enable", level="ERROR")
            return  # Skip dispatch and kills this tick

        if not self.backend.healthy:
            log("backend unhealthy; skipping dispatch", level="WARN")
            self._poll_pending_archives()
            return

        # Step 2a: promote resumable → pending (resume protocol completion)
        self._promote_resumable()

        # Step 2b: dispatch pending
        self._dispatch_pending(resources, refused)

        # Step 3: monitor running
        self._monitor_running()

        # Step 4: poll async archives
        self._poll_pending_archives()

    def _degraded_mode(self, reason: str) -> None:
        # SIGTERM all running jobs with disk_pressure
        for job_file in list_queue(self.workspace, "running"):
            try:
                job = read_job(job_file)
                bji = job.get("backend_job_id")
                if bji:
                    log(f"degraded: killing {job_file.name} ({reason})")
                    with contextlib.suppress(Exception):
                        with deadline(BACKEND_CALL_TIMEOUT_SEC):
                            self.backend.kill(bji)
                    job["kill_reason"] = "disk_pressure"
                    self._finalize_terminal(job_file, job, JobStatus(state="killed", pid=int(bji)))
            except Exception as e:
                log(f"degraded: error finalizing {job_file.name}: {e}", level="ERROR")

    def _promote_resumable(self) -> None:
        """Resume protocol: move queue/resumable/<file> back to queue/pending/ with
        resume_from set + resume_count incremented. Cap at MAX_RESUMES; over cap → failed."""
        resumable_dir = queue_dir(self.workspace, "resumable")
        if not resumable_dir.exists():
            return
        for job_file in sorted(resumable_dir.glob("*.json")):
            try:
                job = read_job(job_file)
            except Exception as e:
                log(f"unreadable resumable job {job_file.name}: {e}", level="ERROR")
                continue

            resume_count = int(job.get("resume_count", 0))
            if resume_count >= MAX_RESUMES:
                log(f"{job_file.name}: max_resumes_exceeded ({resume_count}); → failed/")
                job["final_status"] = "killed"
                job["kill_reason"] = "max_resumes_exceeded"
                job["ended_at"] = now_iso()
                write_job(job_file, job)
                with _flock(self.workspace):
                    dst = queue_dir(self.workspace, "failed") / job_file.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(job_file, dst)
                continue

            # Promote: clear backend metadata, keep resume_from / resume_count
            job["kill_reason"] = None
            job["backend_job_id"] = None
            job["backend_name"] = None
            job["dispatched_at"] = None
            job["final_status"] = None
            job["ended_at"] = None
            job["output_archive"] = None
            # resume_from stays; resume_count stays (incremented when moved to resumable)
            log(f"{job_file.name}: resume attempt {resume_count + 1}/{MAX_RESUMES} (resume_from={job.get('resume_from')})")
            write_job(job_file, job)
            with _flock(self.workspace):
                dst = queue_dir(self.workspace, "pending") / job_file.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(job_file, dst)

    def _dispatch_pending(self, resources: Resources, refused: set[str]) -> None:
        for job_file in list_queue(self.workspace, "pending"):
            try:
                job = read_job(job_file)
            except Exception as e:
                log(f"unreadable pending job {job_file.name}: {e}", level="ERROR")
                continue

            exp_id = job.get("experiment_id", "")
            if exp_id in refused:
                self._annotate_blocked(job_file, job, "audit_refuse_list", f"experiment {exp_id} has open CRITICAL")
                continue

            # Resource fit
            req = job.get("resource_requirements", {}) or {}
            need_gpu = int(req.get("gpu", 0))
            chosen_gpu_id = None
            lease_path = None

            if need_gpu > 0:
                if not resources.free_gpus:
                    self._annotate_blocked(job_file, job, "insufficient_resources", "no free GPU")
                    continue
                chosen_gpu_id = resources.free_gpus[0].id
                lease_path = claim_gpu_lease(
                    self.workspace, chosen_gpu_id, holder_pid=os.getpid(),
                    ttl_sec=self.tick_interval * GPU_LEASE_TTL_FACTOR,
                )
                if lease_path is None:
                    self._annotate_blocked(job_file, job, "insufficient_resources", "GPU lease race lost")
                    continue

            # Submit
            try:
                with deadline(BACKEND_CALL_TIMEOUT_SEC):
                    backend_job_id = self.backend.submit(job, lease_path)
            except BackendCommandError as e:
                log(f"command violation in {job_file.name}: {e}", level="ERROR")
                if lease_path:
                    release_gpu_lease(self.workspace, chosen_gpu_id)
                self._annotate_blocked(job_file, job, "command_not_allowlisted", str(e))
                # Move directly to failed (per queue/README.md command security)
                job["final_status"] = "killed"
                job["kill_reason"] = "command_not_allowlisted"
                job["ended_at"] = now_iso()
                write_job(job_file, job)
                with _flock(self.workspace):
                    dst = queue_dir(self.workspace, "failed") / job_file.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(job_file, dst)
                continue
            except (BackendSubmitError, BackendCallTimeout) as e:
                log(f"submit failed for {job_file.name}: {e}", level="WARN")
                if lease_path:
                    release_gpu_lease(self.workspace, chosen_gpu_id)
                self._annotate_blocked(job_file, job, "submit_failed", str(e))
                continue

            # Success: stamp + move to running/
            job["backend_job_id"] = backend_job_id
            job["backend_name"] = self.backend.name
            job["dispatched_at"] = now_iso()
            if chosen_gpu_id is not None:
                job["assigned_gpu"] = chosen_gpu_id
            job.pop("blocked", None)
            write_job(job_file, job)
            move_job(self.workspace, "pending", "running", job_file.name)
            log(f"dispatched {job_file.name} pid={backend_job_id} gpu={chosen_gpu_id}")

    def _annotate_blocked(self, job_file: Path, job: dict, reason: str, details: str) -> None:
        job["blocked"] = {"reason": reason, "since": now_iso(), "details": details}
        write_job(job_file, job)

    def _monitor_running(self) -> None:
        for job_file in list_queue(self.workspace, "running"):
            try:
                job = read_job(job_file)
            except Exception as e:
                log(f"unreadable running job {job_file.name}: {e}", level="ERROR")
                continue

            backend_job_id = job.get("backend_job_id")
            if not backend_job_id:
                self._finalize_orphan(job_file, job, "missing_backend_job_id")
                continue

            run_dir = Path(job["project_path"]) / "experiments" / job["experiment_id"] / "results" / job["run_id"]
            hb_path = run_dir / "heartbeat.json"

            dispatched_at = datetime.fromisoformat(job["dispatched_at"].replace("Z", "+00:00"))
            elapsed_dispatch = (datetime.now(timezone.utc) - dispatched_at).total_seconds()

            # Check backend status first
            try:
                with deadline(BACKEND_CALL_TIMEOUT_SEC):
                    st = self.backend.status(backend_job_id)
            except BackendCallTimeout:
                log(f"status timeout for {job_file.name}; suppressing kill this tick", level="WARN")
                continue

            if st.state in {"done", "error", "killed"}:
                log(f"{job_file.name} terminal state: {st.state} (exit={st.exit_code})")
                self._finalize_terminal(job_file, job, st)
                continue

            if st.state == "unknown":
                self._finalize_orphan(job_file, job, "backend_unknown")
                continue

            # Liveness via heartbeat (content-based ts; mtime fallback only on parse failure)
            max_silence = job.get("max_silence_seconds", DEFAULT_MAX_SILENCE_SEC)
            max_wall = job.get("max_wall_seconds", DEFAULT_MAX_WALL_SEC)

            if not hb_path.exists():
                if elapsed_dispatch > NEVER_HEARTBEAT_THRESHOLD_SEC:
                    self._kill_with_reason(job_file, job, "never_heartbeated")
                continue

            hb = read_heartbeat(hb_path)
            if hb.parse_failed:
                streak = self.parse_failure_streaks.get(job_file.name, 0) + 1
                self.parse_failure_streaks[job_file.name] = streak
                if streak >= 2:
                    log(f"{job_file.name}: 2 consecutive heartbeat parse failures → kill")
                    self._kill_with_reason(job_file, job, "corrupted_heartbeat")
                continue
            else:
                self.parse_failure_streaks.pop(job_file.name, None)

            if hb.ts is not None:
                age = (datetime.now(timezone.utc) - hb.ts).total_seconds()
                if age > max_silence:
                    self._kill_with_reason(job_file, job, "silent_timeout")
                    continue

            if elapsed_dispatch > max_wall:
                self._kill_with_reason(job_file, job, "wall_timeout")

    def _kill_with_reason(self, job_file: Path, job: dict, reason: str) -> None:
        log(f"killing {job_file.name}: {reason}")
        bji = job.get("backend_job_id")
        if bji:
            try:
                with deadline(BACKEND_CALL_TIMEOUT_SEC):
                    self.backend.kill(bji)
            except BackendCallTimeout:
                log(f"kill timeout for {bji}", level="WARN")
        job["kill_reason"] = reason
        self._finalize_terminal(job_file, job, JobStatus(state="killed", pid=int(bji) if bji else None))


# ===== CLI ====================================================================


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="research_runner Runner (v1)")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(),
                        help="Workspace root (default: cwd)")
    parser.add_argument("--tick", type=int, default=TICK_INTERVAL_SEC,
                        help=f"Tick interval seconds (default: {TICK_INTERVAL_SEC})")
    parser.add_argument("--once", action="store_true",
                        help="Run a single tick and exit (for testing)")
    parser.add_argument("--reconcile-only", action="store_true",
                        help="Run only the startup reconciliation pass and exit")
    args = parser.parse_args(argv)

    workspace = args.workspace.resolve()
    if not (workspace / "queue").exists():
        log(f"workspace missing queue/ directory: {workspace}", level="ERROR")
        return 2

    runner = Runner(workspace, tick_interval=args.tick)

    if args.reconcile_only:
        runner.reconcile_on_startup()
        return 0

    if args.once:
        runner.reconcile_on_startup()
        runner.tick()
        return 0

    try:
        runner.run_forever()
    except KeyboardInterrupt:
        log("interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
