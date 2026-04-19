---
name: experiment_format-data_generation
description: Per-project experiment contract for data_generation projects. Experiments here are annotation passes or dataset releases.
tags: [format, experiment, data-generation]
project_type: data_generation
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# experiment_format (data_generation)

> Paired audit: [[experiment_format-audit|experiment_format-audit.py]] (Principle #9 of [[research_runner]]).

This file is **copied** into each `data_generation` project at init. The project may customize it freely.

## 1. Mandatory directory layout (per experiment)

```
experiments/<hash9>-<slug>/
├── summary.md                       # required
├── inputs/                          # required, may be empty
├── results/<run_id>/
│   ├── heartbeat.json
│   ├── stdout.log
│   ├── stderr.log
│   ├── metrics.json
│   └── annotated_sample/            # required for data_generation: sample of N items annotated for review
└── tests.py                         # required
```

Note vs ml_training: `results/<run_id>/annotated_sample/` is a data_generation-specific addition — every annotation pass produces a reviewable sample so quality can be inspected without loading the full dataset.

## 2. summary.md schema

Same frontmatter as workspace baseline plus data_generation-specific fields:

```yaml
---
id: "<hash9>"
slug: <kebab-slug>
project: <PROJECT_SLUG>
project_type: data_generation
format_version: v1
parent_experiments: []
papers: []
tags: [#experiment-spec, #data-generation]
created: <YYYY-MM-DD>
status: proposed
hypothesis: "<change to annotation policy or source set + expected effect on quality/size>"
success_criteria:
  - "mean_annotation_quality >= <value>"
  - "annotated_count >= <value>"
predictions:
  - "mean_annotation_quality >= <value>"
prediction_rationale: "<one paragraph reasoning>"
banned_drift_check: pending
# Optional (v1+): extra pip packages to install into the project venv before this
# experiment runs. The Runner installs these via <project>/<venv>/bin/pip install
# before dispatch (idempotent — pip skips already-installed). Leave empty if the
# project's base requirements.txt is sufficient.
additional_requirements: []
supersedes: null
superseded_by: null
# data_generation-specific:
annotation_policy_change: "<one-line description of what's different from parent>"
estimated_release_target: <vYYYYMMDD | null>   # if this experiment is intended to produce a release
parent_release: <vYYYYMMDD | null>
---
```

## 3. tests.py interface

- `def sanity_fast() -> None` — <60s end-to-end smoke (scrape 1, annotate 1, eval 1).
- `def validate_outputs(run_dir) -> list[str]` — checks `annotated_sample/` non-empty, `metrics.json` parses, sample size matches manifest.

## 4. Body sections

Same as workspace baseline. For data_generation, the **Method** section MUST describe the policy change vs parent (cite the parent's `summary.md`); the **Results discussion** MUST include a delta-from-parent quality table.

## 5. Releases (data_generation-specific)

If `estimated_release_target` is non-null, the Analyzer (after the Auditor passes) may invoke `releases/freeze.py` to cut the release. Pre-conditions:

- All success criteria met.
- `validate_outputs` returns empty.
- `manifest.json::changes_vs_parent` is non-empty.

Releases are tagged `release/<vYYYYMMDD>`. Branches archived per [[research_runner]] §3.7 audit recommendations.

## 6. Banned patterns (inherits workspace, data_generation-specific extensions)

Workspace bans inherited. **No exception valve.** data_generation-specific:

- No mutation of a tagged release (`release/*` branches are read-only).
- No quality metric computed by the same model used for annotation.
- No release without a `manifest.json::changes_vs_parent` delta.

## 7. Audit rules summary

Phase 1 ([[experiment_format-audit|experiment_format-audit.py]]) checks: file/dir presence (including `annotated_sample/`), frontmatter schema, predictions parseability, body sections, branch diff respects `read_only_paths`, no writes to `releases/`.

Phase 2 (LLM Auditor swarm) checks: hypothesis falsifiability, annotation_policy_change is substantive, quality eval is independent of annotator.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[../../roles/auditor]] v2 generic harness). For most checks the data_generation contract follows the same pattern as paper_recreation. (see [[../paper_recreation/experiment_format#semantic-audit-checks]] for the falsifiability/honesty checks; type-specific additions: each `releases/<v>/` write must include a Quality section that's not generic; annotation pass logs should report disagreement rates honestly)

Type-data_generation-specific items the Auditor evaluates beyond the shared set:

- **hypothesis-uses-project-headline-metric** — the experiment's `predictions` reference the project's `headline_metric`, not an unrelated one.
- **banned-pattern-semantic-match** — Phase 1 checks the structurally-obvious cases (e.g. seed-only diffs); Phase 2 catches disguised banned patterns (e.g. "we call it a 'curriculum' but it's really an LR schedule sweep"). CRITICAL elevation per [[../../roles/auditor]] severity policy.
- **predictions-cover-success-criteria** — every entry in `success_criteria` is reflected in `predictions` with a falsifiable threshold; the implementer can't pre-register a vague criterion and then add a specific prediction post-hoc.

## CHANGELOG

- **v1** (2026-04-17) — initial copy from workspace template.
- **v1.1** (2026-04-18) — added optional `additional_requirements: [pkg]` frontmatter field; runner installs these into the project venv pre-dispatch.
