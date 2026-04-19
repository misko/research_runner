---
name: project_format-ml_training
description: Type-specific extension of workspace project_format.md for ml_training projects.
tags: [format, project-type, ml-training]
project_type: ml_training
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "4cda8fe39f98198b"
---

# project_format (ml_training)

> Paired audit: implemented as part of the workspace [[../../project_format-audit|project_format-audit.py]]; type-specific rules below are checked when `project_type == ml_training`.

This file is an **extension** of the workspace [[../../project_format]]. ml_training projects must satisfy all workspace invariants PLUS:

## ml_training invariants

1. **Mandatory framework files at project root**: `train.py`, `baseline.py`, `eval.py`, `tests.py`.
2. **Module interface**: file at `project.md::experiment_module.path` (default `src/model.py`) implementing the ABC/Protocol declared at `project.md::experiment_module.interface` (default `src/model_iface.py`). Override allowlist in `experiment_module.overridable_methods`; default-frozen for any unlisted method.
3. **Headline metric**: a scalar in `eval.py`'s `metrics.json::all_metrics`. MUST appear in `project.md::goals`. Parseable per [[../../research_runner]] §3.5.
4. **Project-level smoke test (`tests.py`)**: runs `train.py` on baseline for ≤120s and verifies `metrics.json::headline` is produced. Must pass on `default_branch` at all times (waivable only on `refactor/<slug>` branches per audit recommendations; see [[../../audits/2026-04-17/spec_audit]]).
5. **Allowed train flags**: `project.md::allowed_train_flags` lists permitted CLI flags. Runner refuses queue specs whose `command` array contains unlisted flags.

## ml_training-specific suggested banned patterns

(Project may extend, never shorten.)

- Pure seed reruns (already in workspace defaults).
- Single-knob HP sweeps (LR, batch size, warmup, dropout, noise level) without an architectural reason (already in workspace defaults).
- "Different LR for different parts of the model" without an architectural rationale (ml_training-specific).
- Curriculum that simply re-orders the same data without an explicit hypothesis about ordering effects (ml_training-specific).

## Audit

Phase 1 deterministic checks for ml_training are baked into the workspace [[../../project_format-audit|project_format-audit.py]] (cross-checks the `project_type` field and applies the type-specific rules above).

Phase 2 LLM Auditor handles semantic ml_training checks: is the headline metric a sensible choice for the project's goals? Are the override allowlist methods actually research-relevant?

## CHANGELOG

- **v1** (2026-04-17) — initial type-specific extension.
