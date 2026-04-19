# research_runner.md — Adversarial Spec Audit

**Date**: 2026-04-17
**Target**: `research_runner.md` v1 (third revision, third same-day rev)
**Method**: Two rounds of parallel adversarial agents.

- **Round 1** — 8 perspectives in parallel: minimalist (YAGNI), operational pragmatist, agent-system skeptic, type-theorist/formalist, ML research workflow expert, security/blast-radius, maintenance/long-term, counter-minimalist/power-user.
- **Round 2** — 7 debate moderators steel-manning each side and producing per-question verdicts on contested points.

This file records the synthesized verdicts and recommended spec changes. Raw agent transcripts remain in the conversation that produced this audit.

> **Scope note**: this is a meta-audit of the spec itself, not a per-experiment audit per the standard `audits/<date>/violations.json` schema. Filed under `audits/2026-04-17/` to respect the §4 layout invariant.

---

## Round 2 verdicts (TL;DR)

| # | Debate | Verdict |
|---|--------|---------|
| D1 | Role count + Auditor as agent or script | **3 roles** (RE-ResearchEngineer, Runner, Analyzer) + Auditor as **hybrid** (deterministic script primary, LLM secondary WARN-only). Analyzer stays one-completion-at-a-time. |
| D2 | Predictions grammar + experiment kinds | **Parseable predictions: YES** (mirror §3.5 goals grammar). **Kinds enum: NO** — single typed `exception_request:` escape valve with mandatory human signature. Banned-pattern violations stay CRITICAL. |
| D3 | §3.5 module mechanism | Single-path, default-frozen with allowlist: KEEP. **Runtime check: KEEP but FIX** the loophole by loading from `default_branch` via `research_runner check_module`. Add `override_exception:` (typed, audited, downgrades CRITICAL→WARN when present and well-formed). Define "shadow" precisely. |
| D4 | Per-project `experiment_format.md` fork | **AGAINST current spec / user's prior preference**: hybrid — workspace-canonical with explicit `format_overrides` extension points in `project.md`. Forking the contract violates format-as-contract (§2.2) and breaks §9 versioning. |
| D5 | YAGNI bundle | KEEP `format_version` frontmatter, depth cap+`gates/`, ABC interface seam, `iface-update/<slug>` naming. SIMPLIFY auditor (sequential, not swarm), backends (local-only, ABC stays). DEFER multi-module to §12, migration script spec, role-file versioning. |
| D6 | Workflow rigidity | **NO** variants-in-branch (audit-diff ambiguity). Depth cap KEEP integer 2 + ADD cumulative `gpu_seconds` budget per chain. ADD `eval-update/<slug>` spec, resume protocol with `queue/resumable/`, branch lifecycle spec, fix-and-rerun via new id + `supersedes:`. Tier sanity (`sanity_fast` mandatory + `sanity_full` opt-in). Add `refactor/<slug>` branch type. |
| D7 | Ops/Security BLOCKER vs DEFER | **7 BLOCKERS** (must fix in v1): (c) backend syscall timeouts, (e) disk guard, (f) Runner reconciliation on startup, (i) `command` allowlist, (m) Analyzer-side templating, (d) detect/submit GPU lease, (g) async archival. **DEFER**: (a) NFS flock, (b) multi-host atomic-write, (h) finalize race, (j) Bash scope, (k) symlink, (l) branch protection, (n) PATH, (o) lock-file deletion. |

---

## Recommended changes — bucketed by certainty

### Bucket 1 — Convergent across debates, no controversy (recommend: APPLY)

Operational (D7):
- §5.2: All backend calls (`detect`/`submit`/`status`/`kill`/`cleanup`) wrapped with hard 15s timeout. Timeout → `backend_unhealthy` for the tick; **suppresses kills** that tick (don't trust liveness when oracle is broken). 3 consecutive unhealthy ticks → `disabled`, requires operator re-enable.
- §5.2: **Reconciliation pass on Runner startup**, before normal scheduling. Walk `queue/running/`, call `backend.status()` for each, move to `failed/` with `kill_reason: orphaned_runner_restart` for unknown jobs.
- §5.2: **GPU lease** — `submit()` writes `backends/leases/<gpu_id>.json` under flock before returning; `detect()` excludes leased GPUs. Lease TTL = `2 * tick_period`.
- §5.2: **Async archival** via `queue/done/.archiving/` staging dir + separate worker pool. Cleanup returns immediately with `archive_pending` marker. Use `pigz`/`zstd -T0`.
- §5.2: **Disk guard** — per-tick `os.statvfs`. Below `min_free_bytes` (default 10 GiB), Runner enters `degraded` mode: no new submissions, SIGTERM running jobs with `kill_reason: disk_pressure`, suppress silent-timeout enforcement.

Security (D7):
- §6: **`command` field allowlist** — `command` MUST template from `project.md::allowed_train_flags`; absolute paths only; no shell metacharacters. Runner rejects non-conforming specs with `kill_reason: command_not_allowlisted`.
- §5.3 Analyzer: queue specs MUST set `source: analyzer` and template `command`/`env` from `project.md` only — never copy strings from logs/`summary.md`/`metrics.json`. Closes the prompt-injection→RCE path.

Formalism / contradictions (Round 1 Formalist):
- §5.2 Runner allowlist: **expand** to include stamping of `queue/running/*.json` files (resolves the contradiction with the loop's mid-flight metadata writes).
- §5.1 step 4: ID allocation under `flock(workspace/.id-lock)`; refuse on stale dir collision.
- §6: `run_id` format `YYYYMMDDTHHMMSSZ-<8hex>` (or append nanos) to break per-second ties.
- §2 #1: Define **"fresh context"** normatively — enumerate cleared (conversation history, scratchpads) vs preserved (CLAUDE.md, role spec, on-disk artifacts, model identity).
- §5.3: **Remove "higher-privileged orchestrator"** phrase — depth-cap escapes go through human gate only.
- §3.5: Define **"shadow"** as any name in the experiment module's top-level namespace (class method, module-level function, or attribute) matching a frozen interface method name.
- §4 layout: `projects/<name>/` is **git worktree**, not symlink (pins a branch; audit-deterministic).
- §11 bootstrap: re-run to remove stale `roles/engineer.md`.

New sections:
- **§3.5.1 `eval-update/<slug>` branch spec** — touches `eval.py` and `project.md::headline_metric` only; human-gated; blocks dispatch of new experiments at the old eval version; triggers re-eval (not re-train) of in-flight experiments before promotion.
- **§3.7 Branch lifecycle** — branches live while experiment status ∈ {pending, running, done-unanalyzed}. After analysis: Auditor tags `archive/exp/<id>-<slug>` and deletes the working branch. Failed branches archive after 7 days.
- **§7.1 Resume protocol** — heartbeat carries `last_checkpoint_path`. Killed jobs with valid checkpoint move to `queue/resumable/` (not `failed/`). Runner re-submits with `resume_from`, `resume_count++`. Max 3 resumes, then `failed/`.
- **§5.1 Fix-and-rerun rule** — same id + new run_id permitted ONLY when env/seed-fix only (no code change). Code changes require new id with `supersedes: <old_id>` and `superseded_by: <new_id>` frontmatter linkage.
- **§5.1 step 9 sanity tier** — `sanity_fast (<60s)` mandatory; `sanity_full (<600s)` optional, gated by `project.md::slow_sanity_allowed: true`.

Predictions + module fix (D2 + D3):
- **§3.5 parseable predictions** — grammar mirrors goals: `<metric_name> <op> <value> [vs <baseline_ref>] [at <condition>]`. Required `predictions:` list in frontmatter; ≥1 prediction must reference `headline_metric`. Free-text rationale in companion `prediction_rationale:`. Auditor computes prediction-vs-actual at Analyzer write-up; mismatch = WARN, not CRITICAL.
- **§3.5 fix runtime check loophole** — replace "At startup, train.py introspects" with: Runner invokes `research_runner check_module --branch <exp> --against <default_branch>` BEFORE exec'ing train.py. Implementation loaded from `default_branch`, not the experiment branch. Non-zero exit aborts before GPU acquisition.
- **§10 narrow exception valve** — `exception_request: <project>/exceptions/<id>.md` requiring `human_approved_by:` signature line. Auditor blocks until signed. No agent may sign on behalf of the human.

Maintenance (Round 1 Maintenance):
- **§4 layout** — add `tools/` directory for implementation code (mirrors `roles/`, `backends/`).
- **§13 Regen discipline (new)** — `research_runner regen` command diffing spec-vs-derived files; pre-commit hook on `research_runner.md` flags stale derivatives; `derived_from_spec_hash` field in each generated file's frontmatter.

### Bucket 2 — Architectural simplification (recommend: APPLY; flag for explicit user call)

Strong consensus across D1/D5/Minimalist/Counter-minimalist that v1 is over-built. Seams stay so v2 can re-add when needed.

- **Collapse 4 roles → 3**: drop Auditor as a *role*; promote to a script + optional LLM pass for semantic rules. §5.4 becomes §9.1 *Audit tooling*. Deterministic script blocks scheduling on CRITICAL; LLM findings WARN-only in v1.
- **Defer multi-module** to §12 with one-line forward-compat note in §3.5: "v1 is single-module; the schema accepts a list in v2."
- **Defer multi-backend registry + interactive setup**: v1 ships local-only. ABC seam stays for forward compat.
- **Defer migration script spec**: write the first migration spec when the first migration is needed; not in advance.
- **Defer Auditor swarm parallelism**: sequential single-pass over all experiments in v1.

### Bucket 3 — Contrarian to user's prior stated preference (your explicit call)

- **Per-project `experiment_format.md` fork → workspace-canonical hybrid.** Replace fork with `experiment_format.md::EXTENSION_POINTS` allowlist, and per-project deviations declared in `project.md::format_overrides`. Frozen sections (queue spec, heartbeat schema, summary.md frontmatter required keys, branch naming) cannot be overridden; extensible sections (heartbeat cadence, summary.md additional body sections, `metrics` payload extensions, `inputs/` whitelist) can. **Reasoning**: forking the contract violates §2.2 (format-as-contract) and breaks §9 versioning across projects. **Counter-honored**: you explicitly asked for the fork; if you want to keep it, we add `research_runner sync-project` for template propagation.

### Bucket 4 — Workflow additions (recommend: APPLY if you want them)

- **`refactor/<slug>` branch type** — smoke-test waiver mid-WIP; smoke must pass at branch tip before merge to `default_branch`; RE-ResearchEngineer cannot dispatch experiments while a `refactor/` branch is open against the same module path.
- **Cumulative GPU-hour budget** in addition to integer depth cap — reject auto-followups where `sum(parent_chain.gpu_seconds) + estimated > project.budget_per_chain` (default 24 GPU-h).
- **`override_exception:` per-experiment frontmatter** — typed `{paths, methods, reason, parent_review}`. Audited but doesn't block; downgrades CRITICAL→WARN when well-formed. Avoids the heavyweight `iface-update/<slug>` for legitimate one-off needs.

### Bucket 5 — Acknowledged DEFER (recommend: mention in §12, no implementation)

- NFS lock semantics, multi-host atomic-write — single-host POSIX is the v1 target.
- Server-side branch protection — local repos only in v1.
- Symlink escape hardening — Audit covers minimum case; mention in §12.
- Role file versioning — roles are prose specs, drift detected by re-reading.
- `$PATH` poisoning, lock-file deletion races, finalize race — covered by other fixes or no real attack surface in single-user trusted mode.

---

## Counts

- **Bucket 1**: 21 distinct edits (operational + security + formalism + new sections + predictions + module fix + maintenance).
- **Bucket 2**: 5 architectural simplifications.
- **Bucket 3**: 1 contrarian recommendation requiring user decision.
- **Bucket 4**: 3 optional workflow additions.
- **Bucket 5**: ~8 deferred items, mentioned only.

Total expected sections of `research_runner.md` modified: ~25.
New sections to add: 5 (§3.5.1, §3.7, §7.1, §9.1, §13).
Stale derived files multiply further: `experiment_format.md`, `project_format.md`, `roles/*.md`, `queue/README.md`, `backends/backend_interface.md` all need regeneration after the spec settles.

---

## Round-1 perspective contributions (one-line credits)

- Minimalist: bootstrap bloat, defer multi-backend/swarm/versioning, 2-role collapse argument.
- Operational pragmatist: 12 operational failure modes (most adopted as Bucket 1).
- Agent-system skeptic: parseable predictions argument, runtime-check-on-experiment-branch loophole, fresh-context definition gap.
- Formalist: 5 contradictions, 6 ambiguities, 10 edge cases (most adopted in Bucket 1 formalism block).
- ML research expert: 12 real-research scenarios poorly handled, eval-update/resume/sanity-tier/refactor branch proposals (mostly Bucket 4 + Bucket 1 new sections).
- Security: 11 attack surfaces, top recommendation: `command` allowlist + Analyzer templating (both adopted Bucket 1).
- Maintenance: tools/ home, regen discipline, retention policy, role versioning (mostly Bucket 1; role versioning DEFERred per D5).
- Counter-minimalist: variants-in-branch (rejected D6), per-experiment override exceptions (adopted Bucket 4), depth-by-cost (adopted Bucket 4).
