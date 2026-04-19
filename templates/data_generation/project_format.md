---
name: project_format-data_generation
description: Type-specific extension of workspace project_format.md for data_generation projects.
tags: [format, project-type, data-generation]
project_type: data_generation
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "4cda8fe39f98198b"
---

# project_format (data_generation)

> Type-specific rules checked by the workspace [[../../project_format-audit|project_format-audit.py]] when `project_type == data_generation`.

Extension of [[../../project_format]]. data_generation projects must satisfy:

1. **Mandatory framework files**: `scrape.py`, `annotate.py`, `eval.py`, `tests.py` at project root.
2. **Releases dir**: `releases/` must exist; releases are immutable once tagged. Audit refuses any modification to `releases/<vYYYYMMDD>/` paths after the tag exists.
3. **Headline metric**: a composite, typically `dataset_size_quality_score` (e.g., `log(N) * mean_quality`). Must appear in `goals`.
4. **Eval independence**: `eval.py`'s quality metric MUST NOT use the same model as `annotate.py`'s annotator. Audit Phase 2 checks (semantic) — Phase 1 only checks they're declared as different files.
5. **Manifest required per release**: `releases/<v>/manifest.json` must exist with at minimum `created`, `parent_release`, `annotated_count`, `mean_quality`, `changes_vs_parent`.

## data_generation-specific banned patterns

(Project may extend, never shorten. Workspace defaults inherited.)

- No silent in-place mutation of a tagged release.
- No quality metric produced by the same model used for annotation (eval contamination).
- No releases without a `changes_vs_parent` delta.

## Audit

Type-specific Phase 1 rules baked into the workspace `project_format-audit.py`. Phase 2 (LLM Auditor) checks: annotation policy change is substantive, quality eval is independent.

## CHANGELOG

- **v1** (2026-04-17) — initial type-specific extension.
