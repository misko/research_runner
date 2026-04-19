---
name: project_format-benchmark_comparison
description: Type-specific extension of workspace project_format.md for benchmark_comparison projects.
tags: [format, project-type, benchmark-comparison]
project_type: benchmark_comparison
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "4cda8fe39f98198b"
---

# project_format (benchmark_comparison)

> Type-specific rules checked when `project_type == benchmark_comparison`.

Extension of [[../../project_format]]. benchmark_comparison projects must satisfy:

1. **Mandatory framework files**: `benchmark.py`, `tests.py`, `adapters/adapter_iface.py` at project root.
2. **Adapter ABC**: `adapters/adapter_iface.py` defines `ModelAdapter` Protocol/ABC; every `models/<name>/adapter.py` must implement it. Phase 1 audit imports adapter and checks `getattr(name)` for required methods.
3. **Headline metric**: `aggregate_score`, computed by `benchmark.py::aggregate(scores: dict) -> float`. Must appear in `goals`.
4. **Per-model `meta.json`**: every `models/<name>/` must contain `meta.json` with `name`, `version`, `source`, `license`. Same for `datasets/<name>/meta.json`.
5. **No fine-tuning**: project is comparison of pre-existing models. Audit Phase 2 flags adapters that train weights.

## benchmark_comparison-specific banned patterns

- No modification of other models from a model-add experiment.
- No modification of other datasets from a dataset-add experiment.
- No silent change to `benchmark.py::aggregate` (changes the headline retroactively for every prior result).
- No fine-tuning model weights (use `[[../ml_training/README|ml_training]]`).

## Audit

Type-specific Phase 1 baked into workspace `project_format-audit.py`. Phase 2: adapters genuinely implement the interface, datasets are well-formed, aggregate function is monotone-sensible.

## CHANGELOG

- **v1** (2026-04-17) — initial type-specific extension.
