---
name: experiment_format-benchmark_comparison
description: Per-project experiment contract for benchmark_comparison projects. Each experiment adds a model, adds a dataset, runs the sweep, or improves the harness.
tags: [format, experiment, benchmark-comparison]
project_type: benchmark_comparison
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# experiment_format (benchmark_comparison)

> Paired audit: [[experiment_format-audit|experiment_format-audit.py]] (Principle #9 of [[research_runner]]).

## 1. Mandatory directory layout

Standard: `summary.md`, `inputs/`, `results/<run_id>/`, `tests.py`. Plus benchmark_comparison-specific:

`results/<run_id>/scores.json` — per-`(model, dataset)` score grid produced by `benchmark.py`. Required for sweep experiments; optional for adapter-add experiments (which only produce scores for the new model × all datasets).

## 2. summary.md schema

Standard frontmatter plus benchmark_comparison fields:

```yaml
---
id: "<hash9>"
slug: <kebab-slug>
project: <PROJECT_SLUG>
project_type: benchmark_comparison
format_version: v1
parent_experiments: []
papers: []
tags: [#experiment-spec, #benchmark-comparison]
created: <YYYY-MM-DD>
status: proposed
hypothesis: "<adding model X / dataset Y / running sweep Z will move aggregate_score by Δ>"
success_criteria:
  - "aggregate_score >= <value>"
predictions:
  - "aggregate_score >= <value>"
prediction_rationale: "<one paragraph>"
banned_drift_check: pending
# Optional (v1+): extra pip packages to install into the project venv before this
# experiment runs. The Runner installs these via <project>/<venv>/bin/pip install
# before dispatch (idempotent — pip skips already-installed). Leave empty if the
# project's base requirements.txt is sufficient.
additional_requirements: []
supersedes: null
superseded_by: null
# benchmark_comparison-specific:
experiment_kind: <model-add | dataset-add | sweep-run | harness-improvement>
adds_models: [<name>, ...]            # for model-add
adds_datasets: [<name>, ...]          # for dataset-add
runs_grid: <"NxM" | "subset:..." | null>  # for sweep-run
---
```

## 3. tests.py interface

- `def sanity_fast() -> None` — <60s. For model-add: load the new adapter, run predict on 1 item from 1 dataset. For dataset-add: load the dataset, score 1 item with 1 existing model. For sweep-run: run on 1 model × 1 dataset.
- `def validate_outputs(run_dir) -> list[str]` — checks `scores.json` exists with expected keys.

## 4. Body sections

Standard plus:

- **Adapter notes** (after Method, model-add only) — how this model is loaded, any quirks, license.
- **Dataset notes** (after Method, dataset-add only) — source, size, sampling, license.
- **Score table** (in Results discussion) — the new scores in markdown table form.

## 5. Banned patterns (inherits workspace, benchmark_comparison-specific)

**No exception valve.** Workspace bans inherited. benchmark_comparison-specific:

- No modification of other `models/<*>/` from a model-add experiment.
- No modification of other `datasets/<*>/` from a dataset-add experiment.
- No silent change to `benchmark.py::aggregate` (use `iface-update/<slug>`).
- No fine-tuning models — the project is *pre-existing* model comparison.

## 6. Audit rules summary

Phase 1 ([[experiment_format-audit|experiment_format-audit.py]]) checks: standard layout, `experiment_kind` ∈ valid set, branch diff respects per-kind modifiable paths (model-add only touches `models/<new>/`, dataset-add only touches `datasets/<new>/`), `scores.json` schema for sweep-runs.

Phase 2 (LLM Auditor swarm) checks: adapter actually implements the ABC, model is genuinely new (not a renamed copy of an existing one), dataset is well-formed.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[../../roles/auditor]] v2 generic harness). For most checks the benchmark_comparison contract follows the same pattern as paper_recreation. (see [[../paper_recreation/experiment_format#semantic-audit-checks]] for the falsifiability/honesty checks; type-specific additions: when adding a model adapter, hypothesis must commit to a predicted ranking on the N×M grid — not just 'we add this model'; aggregate-score selection must be defended against cherry-picking)

Type-benchmark_comparison-specific items the Auditor evaluates beyond the shared set:

- **hypothesis-uses-project-headline-metric** — the experiment's `predictions` reference the project's `headline_metric`, not an unrelated one.
- **banned-pattern-semantic-match** — Phase 1 checks the structurally-obvious cases (e.g. seed-only diffs); Phase 2 catches disguised banned patterns (e.g. "we call it a 'curriculum' but it's really an LR schedule sweep"). CRITICAL elevation per [[../../roles/auditor]] severity policy.
- **predictions-cover-success-criteria** — every entry in `success_criteria` is reflected in `predictions` with a falsifiable threshold; the implementer can't pre-register a vague criterion and then add a specific prediction post-hoc.

## CHANGELOG

- **v1** (2026-04-17) — initial copy from workspace template.
- **v1.1** (2026-04-18) — added optional `additional_requirements: [pkg]` frontmatter field; runner installs these into the project venv pre-dispatch.
