# research_runner

A meta-orchestrator for long autonomous Claude experiment loops without filesystem / context / process drift.

```
                                       the autonomous experiment loop
                                       ──────────────────────────────


  inputs                                                                                  outputs
  ──────                                                                                  ───────
                       ╔══════════════════╗   queue/pending/   ╔══════════════════╗
  • paper URL ───────► ║                  ║ ─────────────────► ║                  ║ ───────► subprocess.Popen
  • idea / brief       ║                  ║   <experiment>__   ║                  ║          (.venv/bin/python
  • frontier  ───────► ║       RE         ║   <run>.json       ║      Runner      ║           train.py …)
                       ║   (LLM agent,    ║                    ║   (long-running  ║
  • prior run        ╔─╣  fresh-context   ║                    ║   Python daemon, ╠─╗ ──────► metrics.json
    completion ────► ║ ║   per call)      ║                    ║   no Edit tool)  ║ ║         heartbeat.json
                     ║ ║                  ║                    ║                  ║ ║         results/<run>/
                     ║ ║   ┌─────────┐    ║                    ║   reads project  ║ ║          → tarball
                     ║ ║   │ Create  │    ║                    ║   runtime, subs  ║ ║
                     ║ ║   │  mode   │    ║ ◄───────────────── ║   .venv/bin/     ║ ║ ──────► queue/done/
                     ║ ║   ├─────────┤    ║   queue/done/      ║   python for     ║ ║         <experiment>__
                     ║ ║   │ Analyze │    ║   <experiment>__   ║   python3 in     ║ ║         <run>.json
                     ║ ║   │  mode   │    ║   <run>.json       ║   the dispatched ║ ║          │
                     ║ ║   └─────────┘    ║                    ║   command        ║ ║          │
                     ║ ╚══════════════════╝                    ╚══════════════════╝ ║          │
                     ║      │   ▲                                                   ║          │
                     ║      │   │ writes:                                           ║          │
                     ║      │   │  Run entry in <exp>/summary.md                    ║          │
                     ║      │   │  current_frontier.md update                       ║          │
                     ║      │   │  proposals/<followup>.md                          ║          │
                     ║      │   │  paper.summary.md::reproductions[]                ║          │
                     ║      │   │  log.md append                                    ║          │
                     ║      │   │  git commit + merge --no-ff to default_branch     ║          │
                     ║      ▼   │                                                   ║          │
                     ║   disk state (the only persistent memory the system has)     ║          │
                     ║                                                              ║          │
                     ║   tools/scheduler.py (separate Python daemon, runs in        ║          │
                     ║   its own terminal — NOT inside any Claude session) watches  ║          │
                     ╚═══queue/done/, spawns fresh `claude -p '/rr-analyze-run' ◄═══╝          │
                                                                                               │
                                                                                  loop  ◄──────┘


  Audit (orthogonal — invokable any time, non-blocking unless --fix actually writes):

      /rr-audit                  Phase 1 deterministic only (free, fast)
      /rr-audit --semantic       + Phase 2 LLM Auditor swarm (one Auditor subagent / artifact)
      /rr-audit --fix            + apply migration-tagged fixes (parallel Fixer subagents)
```

Every handoff is via files on disk, never in-memory state. Every agent is fresh-context. The format files + frontier file ARE the state.

---

## Quick start: reproduce a paper end-to-end

The system was designed and proven against [OCx24](https://arxiv.org/abs/2411.11783) — Open Catalyst Experiments 2024. To reproduce the four trained models in that paper from a clean workspace:

```bash
# 1. Ingest the paper. RE in create mode reads the PDF (3 passes:
#    metadata, reproduction-essentials, feature-dependencies), writes
#    papers/<hash9>-<slug>/summary.md per paper_format.md v3.
/rr-ingest-paper https://arxiv.org/abs/2411.11783

# 2. Initialize the recreation project. RE in create mode:
#      - reads paper.summary.md::models[] → 4 models
#      - reads paper.summary.md::feature_dependencies → 1 dataset
#      - inits projects/reproduce-ocx24/ from templates/paper_recreation/
#      - scaffolds features/<hash9>-<slug>/ + auto-fetches the dataset
#      - writes train.py + src/<model_id>.py implementations
#      - creates one experiment per model, submits to queue/pending/
/rr-reproduce-metrics d82afb989-open-catalyst-experiments-2024-ocx24

# 3. Start the runner (separate terminal; do NOT run from inside Claude
#    Code — it has a nested-sandbox issue with subprocess writes).
python3 tools/runner.py --workspace .

# 4. Start the scheduler (separate terminal). It watches queue/done/,
#    spawns one fresh `claude -p '/rr-analyze-run <file>'` per completion
#    (RE in analyze mode, fresh-context per spec).
python3 tools/scheduler.py --workspace .

# 5. Watch progress.
/rr-status

# 6. After everything settles, propagate updates to the workspace index.
/rr-audit --fix
```

The whole loop is autonomous from step 3 onward. The OCx24 case lands two reproductions ✓ and two attempted ✗ on the first pass; the analyze step writes follow-up proposals to `projects/reproduce-ocx24/proposals/`. Run `/rr-create-experiment reproduce-ocx24` to instantiate the next proposal in the priority list, and the loop continues.

---

## Core concepts

### Paper

A paper is a first-class workspace entity at `papers/<hash9>-<slug>/`. The `<hash9>` is content-addressable: `sha256(title + first_author + year)[:9]`. The directory contains:

- `paper.pdf` — immutable raw layer (never modified)
- `summary.md` — structured frontmatter + body sections per `papers/paper_format.md`
- `recreate_details.md` — deeper reproduction notes (written by `/rr-reproduce-metrics`)
- `notes/` — free-form working notes

Critically, `summary.md::reproductions[]` carries the structured outcome of every project that has attempted to reproduce a model from this paper, with full provenance (branch, commit, iteration_chain).

### Project

A project is a research effort at `projects/<slug>/` (its own git repo). One of four types:

- **`paper_recreation`** — reproduce a paper's trained model(s). The `headline_metric` is `gap_to_paper_<id>` (a known-floor loss; minimize toward zero). Identical discipline to `ml_training` — see Architectural Notes.
- **`ml_training`** — search for novel improvements to a known method.
- **`data_generation`** — produce a dataset / benchmark.
- **`benchmark_comparison`** — N-models × M-datasets evaluation.

Every project has:

- `project.md` — frontmatter (description, goals, runtime, headline_metric, banned_experiments) + body
- `current_frontier.md` — living document with current best result, top open questions, top next-best experiments (wikilinked to `proposals/`), confirmed dead ends, recent activity
- `experiment_format.md` + `experiment_format-audit.py` — copied from `templates/<type>/` at init; the per-project contract for experiments
- `experiments/<hash9>-<slug>/` — one per experiment
- `proposals/<hash9>-<slug>.md` — pre-registered follow-up specs (written by analyze mode, picked up by create mode)
- `features/<hash9>-<slug>/` — local feature catalog (datasets / checkpoints)
- `requirements.txt` + `.venv/` — per project venv (the runtime contract)
- `gates/<hash9>-<reason>.md` — human-review gates (depth-cap escalations, merge conflicts)

### Experiment

An experiment is one falsifiable hypothesis test at `<project>/experiments/<hash9>-<slug>/`. Lives on its own git branch `exp/<hash9>-<slug>`. Contains:

- `summary.md` — pre-registered hypothesis, success_criteria, predictions, prediction_rationale, fidelity_stage, parent_experiments (for follow-ups), parent_gap + predicted_gap_post_fix (for paper_recreation)
- `inputs/` — reference excerpts, parent context
- `tests.py` — `sanity_fast()` (≤60s smoke) + `validate_outputs(run_dir)`
- `results/<run_id>/` — populated by runner: stdout.log, stderr.log, heartbeat.json, metrics.json
- (Multiple Runs on the same branch capture stochastic variation — same implementation. Different implementation = different experiment branch.)

### Feature

A feature is anything an experiment LOADS as input that isn't source code. Lives at `<project>/features/<hash9>-<slug>/`. Includes datasets, model checkpoints, embedding tables. Each has:

- `summary.md` — description, tasks, provenance, regen recipe, schema, caveats
- `manifest.json` — file paths + SHA256 for integrity
- `data/` — the actual artifacts (gitignored if `storage.in_repo: false`)
- `fetch.py` (download) OR `regenerate.py` (compute from upstream features)
- `load_example.py` — canonical loader; `train.py` imports from here
- `tests.py` — `sanity_fast()` validates the loader

### Proposal

A proposal is a pre-registered follow-up spec at `<project>/proposals/<hash9>-<slug>.md`. Written by RE in analyze mode when an experiment misses tolerance and a clear next experiment is warranted. Each proposal pre-registers `parent_run`, `parent_gap`, `predicted_gap_post_fix`, `gap_closed_target_pct`, `fidelity_stage`, hypothesis, predictions, prediction_rationale. A future RE-create-mode invocation reads `current_frontier::Top 3 next-best` (which wikilinks proposals), picks one, instantiates the actual experiment branch.

---

## Workspace layout

```
research_runner/                         # the workspace (its own git repo)
├── research_runner.md                   # source-of-truth bootstrap document
├── README.md                            # this file
├── log.md                               # workspace event log (append-only)
├── CHANGELOG.md
├── backlog.md
│
├── project_format.md                    # workspace-canonical project contract
├── project_format-audit.py              # paired Phase 1 audit (Principle #9)
│
├── feature_format.md                    # workspace-canonical feature contract
├── feature_format-audit.py              # paired Phase 1 audit
│
├── papers/                              # workspace-shared paper library
│   ├── paper_format.md                  # paper page contract (v3)
│   ├── paper_format-audit.py
│   ├── index_format.md                  # papers/index.md contract (v1)
│   ├── index_format-audit.py
│   ├── index.md                         # MoC with auto-maintained reproduction status
│   └── <hash9>-<slug>/                  # one per paper
│       ├── paper.pdf
│       ├── summary.md
│       ├── recreate_details.md
│       └── notes/
│
├── projects/                            # one subdir per project (each is its own git repo)
│   └── <slug>/
│       ├── project.md
│       ├── current_frontier.md
│       ├── experiment_format.md         # copied from templates/<type>/
│       ├── experiment_format-audit.py
│       ├── target_metrics.json
│       ├── reference_paper.md
│       ├── train.py                     # entry point (read-only after init)
│       ├── eval.py                      # read-only
│       ├── tests.py
│       ├── requirements.txt             # base deps for the project venv
│       ├── .venv/                       # gitignored; created by runner per runtime.setup_command
│       ├── src/                         # framework code experiments build on
│       ├── experiments/<hash9>-<slug>/  # see "Experiment" above
│       ├── proposals/<hash9>-<slug>.md  # pre-registered follow-ups
│       ├── features/<hash9>-<slug>/     # see "Feature" above
│       └── gates/<hash9>-<reason>.md    # human-review escapes
│
├── templates/                           # one subdir per project type
│   ├── ml_training/
│   ├── data_generation/
│   ├── paper_recreation/
│   └── benchmark_comparison/
│       ├── README.md
│       ├── project.md.template
│       ├── project_format.md            # type-specific extension
│       ├── experiment_format.md
│       ├── experiment_format-audit.py
│       └── skeleton/                    # copied to project root at init
│           ├── train.py | benchmark.py
│           ├── eval.py
│           ├── tests.py
│           ├── requirements.txt
│           └── features/feature_index.md
│
├── roles/                               # role specs (LLM identity sources of truth)
│   ├── re_researchengineer.md           # RE: Create mode + Analyze mode
│   ├── runner.md                        # ops only; no Edit on project tree
│   └── auditor.md                       # Phase 2 LLM auditor harness
│
├── queue/                               # file-based job queue (flock-locked)
│   ├── pending/<exp-id>__<run-id>.json  # RE-create-mode submits here
│   ├── running/                         # runner.py moves here on dispatch
│   ├── done/                            # runner.py moves here on success
│   └── failed/                          # runner.py moves here on error
│
├── audits/<YYYY-MM-DD>/                 # per-day audit outputs
│   ├── deterministic.json               # Phase 1 findings
│   └── semantic/<artifact-id>.json      # Phase 2 findings (one per audited artifact)
│
├── backends/                            # GPU lease state (for distributed runner)
├── tools/                               # pure Python (no LLM in any of these)
│   ├── audit.py                         # Phase 1 driver
│   ├── runner.py                        # job dispatcher daemon
│   ├── scheduler.py                     # autonomy driver daemon
│   ├── status.py                        # /rr-status backend
│   ├── submit.py                        # write a queue spec
│   ├── init_project.py                  # scaffold a project from a template
│   └── regen.py                         # derived-file refresh
│
└── .claude/
    ├── commands/                        # slash commands (LLM-driven workflows)
    │   ├── rr-ingest-paper.md
    │   ├── rr-reproduce-metrics.md
    │   ├── rr-create-experiment.md
    │   ├── rr-analyze-run.md
    │   ├── rr-audit.md
    │   ├── rr-status.md
    │   ├── rr-add-feature.md
    │   ├── rr-extract-features.md
    │   └── rr-setup-project.md
    └── migrations/                      # per-migration LLM prompt templates
        ├── paper_v1_to_v2_models.md
        └── papers_index_v0_to_v1.md
```

---

## Roles (3, not 4)

Three roles, all fresh-context per invocation (Principle #1).

### RE-ResearchEngineer (RE)

The whole experimental loop in two modes. Single role; mode selected by the slash command that fires it.

**Create mode** — invoked by `/rr-create-experiment`, `/rr-reproduce-metrics`, `/rr-ingest-paper`, `/rr-add-feature`, `/rr-extract-features`. Reads project state, designs hypothesis, implements code on a new branch, runs sanity test, audits, submits to queue.

- Tool allowlist: Read (anywhere), Write (project tree + queue/pending/), Edit (project tree), Bash (project tree, git ops, sanity), Grep / Glob, WebFetch
- Forbidden: moving queue files, touching read_only_paths, pushing to default_branch, modifying any *_format.md

**Analyze mode** — invoked by `/rr-analyze-run`. Takes ONE completed run, writes the Run entry honestly, optionally updates `current_frontier`, optionally writes follow-up proposals (depth-capped at 2), commits + merges back to default_branch.

- Tool allowlist: Read (artifact + project framework + paper if applicable), Edit (only the experiment's own summary.md + current_frontier.md + paper Notes back-write), Write (queue/pending/<followup>.json + gates/ + project log.md)
- Forbidden: editing other experiments' files, modifying pre-registered hypothesis / predictions / prediction_rationale, editing project framework code

Anti-sycophancy comes from Principle #1 (every invocation is memoryless), NOT from a separate role label.

### Runner

Ops only. Long-running daemon (`tools/runner.py`). Dispatches jobs from `queue/pending/`, monitors heartbeats, kills silent jobs, archives `queue/done/`. **No `Edit` permission on the project tree** — this is the load-bearing anti-drift constraint.

Per the venv runtime contract: reads `project.md::runtime` before dispatch, ensures `.venv/bin/python` exists (runs `runtime.setup_command` if not), substitutes `runtime.python_executable` for `python`/`python3` in the dispatched command. Refuses dispatch on setup failure with `kill_reason: venv_setup_failed`.

### Auditor (Phase 2 LLM)

A generic harness with format-spec injection. Spawned in parallel as one Auditor subagent per artifact when `/rr-audit --semantic` runs. Each Auditor reads:
- The artifact (paper / project / experiment / feature)
- The format spec (which has a `## Semantic audit checks` section listing per-format content checks)
- The Phase 1 deterministic findings (so it doesn't duplicate)

And emits findings (WARN by default; CRITICAL only via project opt-in). Findings can carry an optional `migration_kind` field tagging them for the Fix stage.

Tool allowlist: Read only. Write only to `audits/<date>/semantic/<id>.json`. Forbidden: anything that mutates artifacts or queue state.

---

## Slash commands

All slash commands run as fresh-context Claude invocations — interactively (you type `/<name>`) or via `claude -p '/...'` from a real terminal (the scheduler uses this for autonomy). Inside an existing Claude session, the parent dispatches them as `Agent` subagents (the `claude -p` path hits a nested-sandbox issue).

| Slash command | Role | Purpose |
|---|---|---|
| `/rr-ingest-paper <url-or-path>` | RE-create | Ingest a paper into the workspace library. Downloads PDF (if remote), reads it 3 times (metadata, reproduction-essentials, feature-deps), writes `papers/<hash9>-<slug>/summary.md`. Supports `--re-ingest` to enrich an existing paper, `--lens "<text>"` to focus the re-read. |
| `/rr-extract-features <paper-id>` | RE-create | Re-read an already-ingested paper's PDF with a feature-extraction lens; back-fill `feature_dependencies[]`. Used when a paper was ingested before the v3 schema added the field. |
| `/rr-add-feature <project> <url>` | RE-create | Manually add a feature (dataset / checkpoint) to a project's local feature catalog. Auto-fetches by default; `--no-fetch` to scaffold only; `--regenerate` for derived features. |
| `/rr-setup-project <slug> "<brief>"` | helper | Fill `project.md` placeholders from a brief; run project audit. (Helper, not a role.) |
| `/rr-reproduce-metrics <paper-id>` | RE-create | Reproduce a paper's trained models. Defaults to ALL models in `paper.models[]` (one experiment per model). Writes `recreate_details.md`, inits the project, scaffolds features (auto-fetches), implements `train.py` + `src/<model_id>.py`, submits to queue. Flags: `--headline-only`, `--model-id ID`, `--scaffold-only`, `--lens`. |
| `/rr-create-experiment <project> "<brief>"` | RE-create | Design + instantiate an experiment from a brief OR by picking a proposal from `current_frontier::Top 3 next-best`. Branch + summary.md + tests.py + sanity + audit + queue spec. |
| `/rr-analyze-run <queue/done-or-failed file>` | RE-analyze | Write up ONE completed run. Reads the completion notice, computes prediction-vs-actual, edits experiment's summary.md (status flip + Run entry + observations), updates current_frontier, optionally writes follow-up proposals (depth-cap 2), back-writes structured `reproductions[]` to the paper. Commits + merges branch back to default_branch on exit. |
| `/rr-status` | helper | Snapshot of queue (pending / running / done / failed counts + next 5 of each), active `claude -p` subprocesses (with slash command, target, age), runner + scheduler daemon health, recent log events. Pure Python (`tools/status.py`); negligible cost. |
| `/rr-audit` | helper / Auditor / Fixer | The unified audit driver. See "Audit workflows" below. |

---

## Audit workflows

The audit system has three orthogonal stages, all dispatched by `/rr-audit`:

| Stage | What runs | What it detects | Token cost |
|---|---|---|---|
| **Phase 1 — deterministic** | `tools/audit.py` + paired `*_format-audit.py` (pure Python, ProcessPoolExecutor parallelism) | Required keys/sections, schema types, wikilink resolution, file SHAs, enum membership, paired-script existence (Principle #9), structurally-tagged migration recommendations | Free |
| **Phase 2 — semantic** | Parallel Auditor subagents (one per artifact, fresh-context, per `roles/auditor.md` v2 generic harness) | Content quality: "summary on-topic", "Reproduction essentials non-placeholder", "prediction_rationale references parent diagnosis", "Run entry honest about failures", anything else a script can't see | One LLM context per audited artifact |
| **Fix** | Parallel Fixer subagents (one per `(migration_kind, target)` recommendation, prompt from `.claude/migrations/<kind>.md`) | n/a — applies fixes for findings tagged by Phase 1 OR Phase 2 | One LLM context per fix |

### Read-only audit (Phase 1, free)

```bash
/rr-audit                      # workspace-wide; table report; no writes
/rr-audit --paper <id>         # single paper
/rr-audit --project <slug>     # single project
/rr-audit --experiment <id>    # single experiment
/rr-audit --feature <id>       # single feature
/rr-audit --format <md>        # one format file + every artifact governed by it
/rr-audit --json               # machine-readable
/rr-audit --workers 8          # control parallelism
```

Output is a table with per-kind clean/findings counts and a list of migration recommendations.

### Audit + semantic (Phase 1 + Phase 2)

```bash
/rr-audit --semantic
/rr-audit --semantic --paper <id>
```

Adds N parallel Auditor subagents (N = number of artifacts in scope). Each evaluates the artifact against its format spec's `## Semantic audit checks` section + applies generic content-vs-spec judgment (sycophancy, generic-vs-specific, pre-registration drift). Findings land in `audits/<date>/semantic/<id>.json`.

### Audit + fix (Phase 1 + apply migrations)

```bash
/rr-audit --fix                        # audit + apply migration-tagged fixes
/rr-audit --fix --dry-run              # plan only; show what would be fixed
/rr-audit --semantic --fix             # all three stages: deterministic + semantic + apply
```

Process:
1. Phase 1 (and Phase 2 if `--semantic`) runs, identifying findings with `migration_kind` tags.
2. For each unique `(migration_kind, target)`: verify `.claude/migrations/<migration_kind>.md` exists.
3. Fan out one Fixer subagent per pair, in parallel (single multi-Agent message).
4. Each Fixer reads the migration prompt template + the target + applies the fix.
5. Re-audit. Report passed / fixed / unresolved as a table.

Fixers have full write permissions — they're subagents within the parent's session, inheriting full sandbox access.

### Format-change workflow (the audit-driven update pattern)

When a `*_format.md` changes, follow this recipe:

1. **Bump version + CHANGELOG** in the format file (vN → vN+1)
2. **Update the paired `*_format-audit.py`**:
   - Bump `derived_from_spec_hash`
   - Add validators for new fields
   - Tag *required* additions with a `migration_kind: <format>_v<N>_to_v<N+1>_<change>`
3. **Author migration prompt** at `.claude/migrations/<migration_kind>.md` with substitution variables (`{{TARGET}}`, `{{FORMAT_SPEC}}`, `{{AUDIT_SCRIPT}}`, etc.)
4. **Run** `/rr-audit --fix --format <changed-format-md>` — fans out parallel Fixer subagents per affected artifact
5. **Commit** the spec + audit + prompt + migrated artifacts as one logical change

Two migrations are registered today as worked examples:

- `.claude/migrations/paper_v1_to_v2_models.md` — migrates singular `model:` to multi-model `models[]`
- `.claude/migrations/papers_index_v0_to_v1.md` — migrates free-form `papers/index.md` to v1 schema with auto-maintained `## Reproduction status` table

---

## Tools (pure Python)

`tools/audit.py [--all|--paper PATH|--project PATH|--experiment PATH|--feature PATH|--format MD] [--workers N] [--migration-recommendations] [--no-write]`

The Phase 1 driver. ProcessPoolExecutor for parallelism. Discovers papers, projects, experiments, features, the papers/index. Calls each artifact's paired `*_format-audit.py`. Aggregates findings. Optionally surfaces migration_kind-tagged recommendations for `/rr-audit --fix`.

`tools/runner.py [--workspace PATH] [--tick SEC] [--once] [--reconcile-only]`

Long-running daemon. Watches `queue/pending/` for new specs. Pre-dispatch: reads `project.md::runtime`, ensures `.venv/bin/python` exists (runs `setup_command` if not), substitutes the venv's python for `python3` in the command. Spawns subprocess via `Popen`. Monitors heartbeats; kills silent jobs. Reaps completed children, archives `results/<run_id>/` to tarball, moves spec to `queue/done/` or `queue/failed/`.

`tools/scheduler.py [--workspace PATH] [--analyzer-poll-sec SEC] [--audit-interval-sec SEC]`

Long-running daemon. Watches `queue/done/` + `queue/failed/`. For each new completion notice, spawns `claude -p '/rr-analyze-run <file>' --allow-dangerously-skip-permissions` (a fresh RE-analyze-mode subprocess). Periodically runs `/rr-audit-all` (workspace-wide audit). Detects "I need approval"-pattern responses and treats them as failures (the Claude subprocess didn't actually do the writes).

`tools/status.py [--workspace PATH] [--next-runs N] [--tail-log N] [--json]`

The `/rr-status` backend. Walks the queue dirs, scans `ps` for runner / scheduler / `claude -p` subprocesses, tails recent log events. Pure inspection; no writes.

`tools/submit.py <slug> --project PATH --command "..." [--experiment-id ID]`

Helper: write a queue spec to `queue/pending/`. Used by `/rr-create-experiment` and `/rr-reproduce-metrics`.

`tools/init_project.py <slug> --type <type> [--path PATH] [--git]`

Helper: scaffold a new project from `templates/<type>/`. Used by `/rr-reproduce-metrics`.

---

## Key architectural notes

These are findings the demo loop surfaced and the spec absorbed.

### Nested-Claude sandbox

`claude -p` subprocesses spawned from inside a Claude Code session inherit the parent harness's permission scope and CANNOT write files even with `--allow-dangerously-skip-permissions`. This means:

- The scheduler must run from a real terminal (top-level `claude -p` works there).
- Inside a Claude session, drive multi-step LLM workflows via the `Agent` tool (subagents inherit the parent's full sandbox access).
- Slash commands like `/rr-audit --fix` use the in-session Agent tool when invoked interactively, and `claude -p` Agent dispatch when invoked by the scheduler from a terminal.

### Multi-branch state consistency

Experiment branches accumulate analyze-mode commits that must be merged back to default_branch — otherwise future create-mode invocations branching off default_branch don't see prior state (frontier updates, paper Notes, proposals). The fix: `/rr-analyze-run` Step 9 commits + `git merge --no-ff` back to default_branch as a mandatory final step. On merge conflict: `git merge --abort` + write `gates/<hash9>-merge-conflict.md` for human review + exit non-zero.

### `paper_recreation` IS `ml_training` with a known target

There are no per-project-type carve-outs in analyze mode. `paper_recreation` projects use the same branching discipline, the same pre-registration, the same anti-drift rules as `ml_training` projects. The only difference is the `headline_metric` is `gap_to_paper_<id>` (a known-floor loss). Iterate-on-fix means a NEW experiment branch with a pre-registered `predicted_gap_post_fix`, NOT tweaking code on the same branch between Runs.

### Pre-registration is the anti-drift mechanism

Every experiment commits to a falsifiable prediction BEFORE the run. Every follow-up commits to a `predicted_gap_post_fix` BEFORE the run. The analyze step writes a prediction-audit table comparing prediction-vs-actual; sycophancy and motivated reasoning have nowhere to hide.

The discipline applies in both directions — don't fish for results AND don't invent follow-ups just to look productive. If a result honestly shows the hypothesis was wrong, write that down and stop. If two implementation tweaks at depth 2 fail from a clean diagnosis, escalate to a different KIND of follow-up via `gates/` (ingest reference impl as a code-feature; declare paper unreproducible from description; request human review).

### Format-as-contract enforced by code

Per Principle #9: every `<name>_format.md` MUST be paired with `<name>_format-audit.py`. Any agent reading a format file MUST verify the paired script exists; if missing, treat the format as untrusted and refuse to act on it.

Per Principle #10: changing a format file triggers a fresh-context audit against the format itself + every artifact governed by it. The audit is mandatory; skipping it is itself a CRITICAL audit violation.

---

## When something goes wrong

```bash
/rr-status                              # snapshot of running state
/rr-audit                               # what's broken? (read-only)
/rr-audit --semantic                    # what's content-broken?
/rr-audit --fix --dry-run               # what would auto-fix?
/rr-audit --fix                         # apply
ls projects/<slug>/gates/               # human-review escalations
git -C projects/<slug> status           # uncommitted analyze writes?
```

If the runner is stuck: `tail -50 /tmp/rr-runner.log`. If the scheduler is silent: it's likely the nested-sandbox issue — start it from a real terminal.

---

## Where to read deeper

- `research_runner.md` — the source-of-truth bootstrap document. Read this first; everything else is derived.
- `roles/re_researchengineer.md` — the role spec for both Create and Analyze modes.
- `roles/auditor.md` — the Phase 2 LLM Auditor harness spec.
- `papers/paper_format.md`, `project_format.md`, `feature_format.md`, `templates/<type>/experiment_format.md` — the format contracts.
- `.claude/commands/` — slash command source code.
- `.claude/migrations/` — migration prompt templates (the per-fix LLM prompts).
