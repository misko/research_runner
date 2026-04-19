---
name: project_format
description: Contract for a research project repo. Every project that research_runner manages must conform to this spec.
format_version: v1
created: 2026-04-17
---

# project_format

> This file is a derived artifact of `research_runner.md`. If the two disagree, `research_runner.md` is the source of truth — regenerate this file.

A **project** is one research thread, living in its own git repository. One workspace can manage multiple projects. Each project has its own preferred backends, resource needs, and banned-experiment list.

## 1. Mandatory layout

```
<project_repo>/
├── project.md                   # required, see §2
├── current_frontier.md          # required, updated by Analyzer; see §3
├── library/                     # required, holds reference papers; see §4
├── eval/                        # READ-ONLY by experiments; see §5
├── src/                         # the framework code experiments build on
├── experiments/                 # one subdir per experiment, conforming to experiment_format.md
├── proposals/                   # optional; idea backlog before promotion to experiments
├── gates/                       # human-approval files written by Analyzers when depth cap exceeded
├── requirements.txt             # required (v2), base deps installed into the project venv; see §2.1
└── .venv/                       # created by the Runner per project.md::runtime.setup_command (gitignored)
```

## 2. project.md frontmatter (required)

```yaml
---
name: nanogpt-speedrun
format_version: v1
repo: git@github.com:user/nanogpt-speedrun
default_branch: main
created: 2026-04-17
goals:
  - "Reach val_loss 3.05 in <8min on H100"
  - "Reproduce on consumer GPU with 24GB"
backends:
  preferred: [local]
  acceptable: [local, slurm]
resource_requirements:
  min_gpu_mem_gb: 24
  min_ram_gb: 32
# Runtime contract — REQUIRED for v2. Tells the Runner how to set up and invoke
# the project's Python environment so dispatched runs don't crash on missing
# imports. ALL experiments in a project share the same venv (one venv per project).
runtime:
  python_version: "3.10+"           # minimum interpreter version
  venv_path: ".venv"                 # relative to project root; runner uses <venv_path>/bin/python
  requirements_file: "requirements.txt"  # MUST exist at project root
  setup_command: "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  python_executable: ".venv/bin/python"  # what the runner substitutes for `python3` / `python`
read_only_paths:
  - eval/
  - src/launcher/
modifiable_paths:
  - src/model/
  - src/optim/
  - src/data/
  - src/train.py
banned_experiments:
  - seed_sweeps
  - lr_tuning
  - batch_size_sweeps
  - warmup_tuning
  - dropout_tuning
  - noise_level_tuning
  - "any single-knob hyperparameter variant without a distinct architectural hypothesis"
  - "any experiment that modifies eval/"
---
```

### 2.1 Runtime contract details

Every project MUST satisfy:

1. **`runtime:` block in frontmatter** with all fields above. Audit emits CRITICAL if missing or incomplete on `format_version >= v2`.
2. **`requirements.txt` (or whatever `runtime.requirements_file` names) at the project root.** Lists base dependencies. MUST be checked into git. CRITICAL if missing.
3. **`<venv_path>/` may or may not exist on disk.** The Runner is responsible for ensuring it exists before dispatch:
   - If `<venv_path>/bin/python` exists: use it.
   - Otherwise: run `runtime.setup_command` (with a 5-minute timeout). If that fails: refuse to dispatch the experiment with `kill_reason: "venv_setup_failed"` and the captured stderr in the queue completion notice.
4. **One venv per project, shared across experiments.** Don't make a separate venv per experiment branch — that wastes disk and breaks reproducibility across experiments.
5. **The runner substitutes `runtime.python_executable` for `python` / `python3` in the dispatched command.** Authors write `python3 train.py ...`; the runner rewrites to `.venv/bin/python train.py ...`. Authors don't have to think about it.

If a project genuinely doesn't need a Python venv (e.g. a pure-shell pipeline, a Rust binary), set `runtime.python_executable: null` and `runtime.setup_command: null` — but the audit will WARN that this is unusual and require a justification comment in `project.md::Resource notes`.

### project.md body (required sections)

1. **Overview** — one paragraph: what this project is trying to accomplish.
2. **Architecture** — how `src/` is organized; what an experiment typically modifies.
3. **Headline metric** — the single number that defines progress (e.g., `val_loss at step 4500`). Used by `metrics.json::headline.name`.
4. **Baseline** — the current reference number on `default_branch` and how to reproduce it.
5. **Resource notes** — GPU memory budget, expected run time, anything special the Runner needs to know.

## 3. current_frontier.md (required, owned by Analyzer)

A living document. Updated by the Analyzer after every result that changes the frontier. Must contain:

- **Current best result** — headline metric value and the experiment id that produced it.
- **Top 3 open questions** — what we don't yet know, in priority order.
- **Top 3 next-best experiments** — short description with rationale, ready to be picked up by the Engineer.
- **Confirmed dead ends** — list of `(experiment_id, one-line conclusion)` pairs. Prevents re-trying things that failed.
- **Last updated** — UTC timestamp and the run_id that triggered the update.

A fresh Engineer reading only `project.md` and `current_frontier.md` should be able to choose a sensible next experiment. If it can't, this file is incomplete.

## 4. library/ rules

- Each paper as `library/<short_name>.pdf`, with an optional `library/<short_name>.md` containing a 5–10 line summary and the canonical citation.
- Experiments link into the library by relative path from `inputs/` (a symlink, or a small `inputs/refs.md` listing relative paths).
- The library is append-only by default. Replacing a paper requires updating the corresponding `.md` summary.

## 5. eval/ is read-only

- Experiments **must not** modify any file under `eval/`. Audit enforces this by diffing the experiment branch against `default_branch` and rejecting any change to `read_only_paths`.
- A change to `eval/` requires a separate branch named `eval-update/<slug>`, reviewed by a human, and is **not** owned by the Engineer agent.
- This prevents the most insidious drift mode: an experiment that "improves results" by changing the metric.

## 6. modifiable_paths and read_only_paths

- `modifiable_paths` lists where experiments may make changes.
- `read_only_paths` lists where they may not.
- Anything not listed in either is **implicitly read-only** for safety. To unlock new code areas, edit `project.md` (a project change, not an experiment).

## 7. Banned experiments checklist

Every project's `banned_experiments` list MUST include all default banned patterns from `research_runner.md` §10. Projects may extend, may not shorten.

The Engineer must explicitly affirm `banned_drift_check: passed` in the experiment's `summary.md` frontmatter, after walking this list. The Auditor cross-checks the experiment's diff and config against the list.

If you find yourself wanting to add an exception ("just this once, a seed rerun is justified because..."), do not edit the banned list silently. Either:

- (a) write a `proposals/<id>-exception.md` arguing the case and requiring human approval, or
- (b) reformulate the experiment so it has a distinct architectural hypothesis, not just a hyperparameter change.

## 8. Resource binding

The Runner uses `project.md::backends` and `resource_requirements` to filter which backends are valid for a project's jobs. Jobs whose `resource_requirements` exceed any acceptable backend's capacity are flagged in the queue (kept in `pending/` with a `blocked: insufficient_resources` annotation) and reported to the user.

## 9. gates/ directory

When an Analyzer wants to schedule a follow-up beyond depth `N=2`, it writes `gates/<experiment_id>-<reason>.md` describing the proposed follow-up, the rationale, and the parent run id. The file is **not** a queue submission. A human (or higher-privileged orchestrator) reviews and either:

- Promotes it by writing the corresponding `queue/pending/<id>.json`, or
- Closes it with a note in the file.

## 10. Project bootstrap

The first time the workspace sees a new project (i.e., `projects/<name>/` does not exist):

1. The user (or the Engineer agent, prompted) provides the project's git URL and clones into `projects/<name>/` (as a worktree or a regular clone).
2. The Engineer creates `project.md`, `current_frontier.md`, and the directory skeleton if missing, conforming to this spec.
3. `project.md` and `current_frontier.md` are committed on `default_branch`.
4. From this point on, **no agent writes to `default_branch`** — only experiment branches.

## 11. Format change policy

Same as `experiment_format.md`. Bump version, add CHANGELOG entry, decide migration, run audit.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[roles/auditor]] v2 generic harness). Concrete content checks complementing Phase 1's structure checks.

- **goal-meaningful** — each `goals[]` entry actually advances the project's stated description, not a vanity metric. Phase 1 verifies the goal grammar parses; you verify the choice of metric is real.
- **headline-metric-non-vanity** — `headline_metric` is the metric most associated with project progress, not the easiest one to nudge. For paper_recreation: should be `gap_to_paper_<id>` (not e.g. wall-clock).
- **banned-list-considered** — `banned_experiments` includes the workspace defaults plus type-specific items appropriate to the project (e.g. paper_recreation projects should ban "modifying target_metrics.json on experiment branches").
- **runtime-block-real** — `runtime.setup_command` actually runs to completion in <5 min and produces `runtime.python_executable` on disk. (Verifiable but expensive — Phase 2 reads `setup_command` and judges plausibility, doesn't execute.)
- **default-branch-set** — `default_branch` is `master` or `main` (or some explicit choice), not a placeholder. Phase 1 verifies presence; you verify it's not garbage.
- **reference-paper-bidirectional** — for paper_recreation projects, `reference_paper` wikilink points to a real paper AND that paper's `projects:` field includes this project (bidirectional integrity).
- **goals-cover-headline** — the project's goals list includes at least one goal whose metric is the `headline_metric` (Phase 1 already enforces; you verify the goal's threshold is reasonable, not trivially-satisfiable).

## CHANGELOG

- **v1** (2026-04-17) — initial spec.
- **v2** (2026-04-18) — added required `runtime:` frontmatter block (python_version, venv_path, requirements_file, setup_command, python_executable) and required `requirements.txt` at project root. Motivation: dispatched runs were crashing on missing imports because the runner had no contract for which Python to invoke. Each project now declares one venv shared across all its experiments; the runner ensures it exists (running setup_command if needed) and substitutes `runtime.python_executable` for `python`/`python3` in the dispatched command. Legacy v1 projects without runtime block get a CRITICAL with `migration_kind: project_v1_to_v2_runtime`.
