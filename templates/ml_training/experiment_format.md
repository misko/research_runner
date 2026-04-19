---
name: experiment_format-ml_training
description: Per-project experiment contract for ml_training projects. Inherits all workspace-level invariants; adds ml_training-specific fields and rules.
tags: [format, experiment, ml-training]
project_type: ml_training
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# experiment_format (ml_training)

> Paired audit: [[experiment_format-audit|experiment_format-audit.py]] (Principle #9 of [[research_runner]]).

This file is **copied** into each `ml_training` project at init. The project may customize it freely — a per-project format is still a contract, just project-scoped. The Auditor audits each experiment against THIS file (the project's copy), not the workspace template.

## 1. Mandatory directory layout (per experiment)

```
experiments/<hash9>-<slug>/
├── summary.md                       # required
├── inputs/                          # required, may be empty; reference papers as wikilinks
├── results/                         # populated by runs
│   └── <run_id>/                    # <YYYYMMDDTHHMMSSZ>-<hash6>
│       ├── heartbeat.json
│       ├── stdout.log
│       ├── stderr.log
│       └── metrics.json
└── tests.py                         # required, sanity tests per §3
```

ID scheme per [[research_runner]] §3.9: `<hash9> = sha256(project + slug + creation_ts_ns + random)[:9]`.

## 2. summary.md schema

### Frontmatter (required)

```yaml
---
id: "<hash9>"
slug: <kebab-slug>
project: <PROJECT_SLUG>
project_type: ml_training
format_version: v1
parent_experiments: []                # wikilinks
papers: []                            # wikilinks to [[../../../papers/<hash9>-<slug>]]
tags: [#experiment-spec, #ml-training]
created: <YYYY-MM-DD>
status: proposed                      # proposed | running | analyzed | abandoned | superseded
hypothesis: "<one falsifiable sentence>"
success_criteria:
  - "<metric> <op> <value> [at <condition>]"
predictions:
  - "<metric> <op> <value> [vs <ref>] [at <condition>]"
prediction_rationale: "<one paragraph reasoning>"
banned_drift_check: pending
# Optional (v1+): extra pip packages to install into the project venv before this
# experiment runs. The Runner installs these via <project>/<venv>/bin/pip install
# before dispatch (idempotent — pip skips already-installed). Leave empty if the
# project's base requirements.txt is sufficient.
additional_requirements: []           # set to 'passed' only after walking project banned_experiments
supersedes: null
superseded_by: null
---
```

### Body sections (required, in order)

1. **Context** — why this experiment; wikilink parent experiments and frontier.
2. **Literature** — wikilinks to papers in [[../../papers/index]] with key quotes/implications.
3. **Method** — what changes vs baseline. List modified files. Pseudocode if non-trivial.
4. **Predictions** — pre-registered, parseable per [[research_runner]] §3.5.
5. **Runs** — auto-appended by Analyzer.
6. **Results discussion** — written by Analyzer post-completion.
7. **Follow-ups** — child experiment wikilinks.

## 3. tests.py interface

- `def sanity_fast() -> None` — <60s smoke test (mandatory).
- `def sanity_full() -> None` — <600s full sanity (optional, gated by `project.md::slow_sanity_allowed`).
- `def validate_outputs(run_dir: pathlib.Path) -> list[str]` — post-run validation; empty list = OK.

## 4. Heartbeat schema

See [[research_runner]] §7. Heartbeat written every ≤60s; Runner kills on `now - mtime > max_silence_seconds` (default 240).

## 5. metrics.json schema

See [[research_runner]] §6 (queue spec) and the workspace template. Required fields: `run_id`, `experiment_id`, `started_at`, `ended_at`, `wall_seconds`, `final_status`, `headline: {name, value}`, `all_metrics: {...}`.

`headline.name` must equal `project.md::headline_metric`.

## 6. Queue submission schema

See [[research_runner]] §6. `command` MUST template from `project.md::allowed_train_flags`; `branch = exp/<hash9>-<slug>`; `run_id = <YYYYMMDDTHHMMSSZ>-<hash6>`.

## 7. Banned patterns (inherits workspace, ml_training-specific extensions)

Workspace bans inherited from [[../../project_format]]. **No exception valve.** Project may extend (never shorten) by editing `project.md::banned_experiments` — change triggers fresh-context audit per [[research_runner]] §9 case 3.

ml_training-specific suggested extensions:

- No curriculum that simply re-orders the same data without an explicit hypothesis about ordering effects.
- No "different LR for different parts of the model" without an architectural rationale.

## 8. Audit rules summary

Phase 1 ([[experiment_format-audit|experiment_format-audit.py]]) checks: file/dir presence, frontmatter schema, predictions parseability, body section presence and order, `headline.name == project.md::headline_metric`, `banned_drift_check: passed`, branch diff against `default_branch` respects `read_only_paths` and `experiment_module` allowlist.

Phase 2 (LLM Auditor swarm) checks: hypothesis falsifiability, prediction-metric alignment, banned-pattern semantic match, summary-discussion honesty.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[../../roles/auditor]] v2 generic harness). For most checks the ml_training contract follows the same pattern as paper_recreation. (see [[../paper_recreation/experiment_format#semantic-audit-checks]] for the full set; same applies here, with these type-specific additions: hypothesis must reference val_loss/accuracy/etc. — the project's actual headline metric; banned-pattern semantic match is critical for ml_training since seed sweeps and HP wiggles are common drift modes)

Type-ml_training-specific items the Auditor evaluates beyond the shared set:

- **hypothesis-uses-project-headline-metric** — the experiment's `predictions` reference the project's `headline_metric`, not an unrelated one.
- **banned-pattern-semantic-match** — Phase 1 checks the structurally-obvious cases (e.g. seed-only diffs); Phase 2 catches disguised banned patterns (e.g. "we call it a 'curriculum' but it's really an LR schedule sweep"). CRITICAL elevation per [[../../roles/auditor]] severity policy.
- **predictions-cover-success-criteria** — every entry in `success_criteria` is reflected in `predictions` with a falsifiable threshold; the implementer can't pre-register a vague criterion and then add a specific prediction post-hoc.

## CHANGELOG

- **v1** (2026-04-17) — initial copy from workspace template.
- **v1.1** (2026-04-18) — added optional `additional_requirements: [pkg]` frontmatter field; runner installs these into the project venv pre-dispatch.
