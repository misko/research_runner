---
description: Design and instantiate a new experiment in a project from a hypothesis brief (creates branch, summary.md, tests.py, queue spec)
argument-hint: <project-path> "<hypothesis brief>"
---

You are acting as the **RE-ResearchEngineer** per `roles/re_researchengineer.md`. Read that file FIRST to load identity, tool allowlist, and process. Per Principle #1 (fresh context), this invocation has no memory — everything you need is on disk.

User invoked: `/rr-create-experiment $ARGUMENTS`

Parse the arguments as `<project-path>` and `<hypothesis brief>` (quoted).

## Inputs you must read

1. `roles/re_researchengineer.md` — your role spec (system prompt equivalent)
2. `<project-path>/project.md` — goals, banned_experiments, allowed_train_flags, allowed_env, experiment_module
3. `<project-path>/current_frontier.md` — latest result + next-best experiments
4. `<project-path>/experiment_format.md` — the contract you must satisfy
5. **Verify** `<project-path>/experiment_format-audit.py` exists (Principle #9). If missing, REFUSE and report.

## Process (abbreviated from role spec)

### 1. Walk the banned list explicitly
For each item in `project.md::banned_experiments`, check whether your proposed experiment matches it. If yes — REFORMULATE. There is no `exception_request:` valve. Document your walk in your output.

### 2. Design the experiment
- One falsifiable hypothesis sentence
- Parseable success criteria: `<metric> <op> <value> [at <condition>]`
- Parseable predictions (same grammar)
- One-paragraph rationale
- Minimal modified files (if any)

### 3. Allocate hash9 + create branch
Run via Bash:
```bash
hash9=$(python3 -c "import hashlib, time, secrets; print(hashlib.sha256(f'<project-name>::<slug>::{time.time_ns()}::{secrets.token_hex(8)}'.encode()).hexdigest()[:9])")
experiment_id="${hash9}-<slug>"
git -C <project-path> checkout -b "exp/${experiment_id}"
```

### 4. Write experiment files

Create `<project-path>/experiments/<experiment_id>/`:

- `summary.md` — full frontmatter (id, slug, project, project_type, format_version, parent_experiments, papers, tags, created, status: proposed, hypothesis, success_criteria, predictions, prediction_rationale, banned_drift_check: passed, supersedes: null, superseded_by: null) AND body sections (Context, Literature, Method, Predictions, Runs (empty), Results discussion (empty), Follow-ups (empty)).
- `tests.py` — defines `sanity_fast() -> None` and `validate_outputs(run_dir: Path) -> list[str]`.
- `inputs/` — empty directory (`mkdir -p`).
- `results/` — empty directory.

### 5. Run audit (Principle #9 enforcement)
```bash
python3 <project-path>/experiment_format-audit.py <project-path>/experiments/<experiment_id>
```
If exit code is 1, REFUSE to commit/submit. Print the findings, abort, and report.

### 6. Commit on the experiment branch
```bash
git -C <project-path> add -A
git -C <project-path> commit -m "exp/<experiment_id>: <hypothesis truncated to 60 chars>"
```

### 7. Submit to queue
Use `tools/submit.py` with `--experiment-id` to share the hash9 you already computed:
```bash
python3 tools/submit.py <slug> \
  --workspace . \
  --project <project-path> \
  --experiment-id <experiment_id> \
  --command "python3 train.py --exp <slug>" \
  --no-audit
```

(`--no-audit` because we already ran the audit in step 5; the runner will re-audit on dispatch anyway.)

### 8. Append to project log.md
```
## [YYYY-MM-DD] experiment-create | exp/<experiment_id> | <hypothesis short>
```

## Output

Print exactly:
```
instantiated exp/<hash9>-<slug>
hypothesis: "<hypothesis>"
queue: queue/pending/<experiment_id>__<run_id>.json
```

## Failure modes to avoid (per role spec)

- Skipping pre-registered predictions — write them BEFORE any code change
- Touching `eval/` or other read_only_paths — write a `proposals/<id>-eval-change.md` instead
- Setting `banned_drift_check: passed` without walking each banned item explicitly
- Bundling multiple changes in one experiment — one hypothesis = one experiment
- Constructing arbitrary `command` strings — must template from `project.md::allowed_train_flags` only
