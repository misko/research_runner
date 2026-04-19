---
name: project_format-paper_recreation
description: Type-specific extension of workspace project_format.md for paper_recreation projects.
tags: [format, project-type, paper-recreation]
project_type: paper_recreation
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "4cda8fe39f98198b"
---

# project_format (paper_recreation)

> Type-specific rules checked when `project_type == paper_recreation`.

Extension of [[../../project_format]]. paper_recreation projects must satisfy:

1. **Mandatory framework files**: `train.py`, `eval.py`, `target_metrics.json`, `tests.py`, `reference_paper.md` at project root.
2. **`reference_paper` field**: `project.md::reference_paper` MUST be a wikilink to a paper in the workspace `[[../../papers/index|papers/]]`. Phase 1 audit verifies the wikilink resolves.
3. **`target_metrics.json` is immutable**: any experiment branch that diffs `target_metrics.json` is CRITICAL.
4. **Headline metric naming**: `headline_metric` must start with `gap_to_paper_`.
5. **Fidelity stage tracking**: each experiment declares its `fidelity_stage` ∈ {1,2,3,4}; `current_frontier.md` tracks current stage.

## paper_recreation-specific banned patterns

- No modification of `target_metrics.json`.
- No "improvements" experiments (project type is wrong).
- No undocumented deviations from the paper.
- No skipping fidelity stages.

## Audit

Type-specific Phase 1 baked into workspace `project_format-audit.py`. Phase 2 (LLM Auditor): is the chosen reference paper actually well-defined enough to reproduce? Are the fidelity stages reasonable for this paper?

## CHANGELOG

- **v1** (2026-04-17) — initial type-specific extension.
