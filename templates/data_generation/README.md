---
name: data_generation-template
description: Project type for producing annotated datasets. Experiment unit = an annotation pass or dataset release. Headline = dataset size × quality.
tags: [templates, project-type, data-generation]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# data_generation

## When to pick this type

You're producing an annotated dataset for purpose X. The deliverable is a versioned release of `(input, annotation, quality_signal)` triples. Each "experiment" is either an annotation pass over new sources, a re-annotation with a better policy, or a dataset release.

Distinguishing feature vs `[[../ml_training/README|ml_training]]`: there is no model being trained as the goal. There may be models *involved* (e.g., LLM-as-annotator), but they are *tools*, not the artifact being measured.

**Examples**: scraping arXiv for ML papers + annotating each with topic tags; building a benchmark of LLM hallucinations from public threads; curating a dataset of (instruction, response, rating) for RLHF.

**Don't pick this** if the deliverable is a trained model (use `[[../ml_training/README|ml_training]]`) or a comparison across pre-existing models (`[[../benchmark_comparison/README|benchmark_comparison]]`).

## What you get

```
<your_project>/
├── project.md                       # filled from project.md.template
├── experiment_format.md             # copied from this directory
├── experiment_format-audit.py       # paired
├── log.md
├── current_frontier.md
├── scrape.py                        # source ingestion (web, API, file)
├── annotate.py                      # the annotation policy (may invoke models)
├── eval.py                          # quality metrics on a held-out sample
├── tests.py                         # smoke test: scrape→annotate→eval on tiny input
├── releases/                        # versioned dataset releases (immutable once tagged)
│   └── <vYYYYMMDD>/
│       ├── data/                    # the actual dataset
│       ├── manifest.json            # what's in it, how it was made
│       └── eval_report.json
└── experiments/                     # one subdir per annotation iteration / policy change
```

## Headline metric

`project.md::headline_metric` is a composite: typically `dataset_size_quality_score = log(N) * mean_quality`, or some project-defined balance. Must be a scalar in `eval.py::metrics.json::all_metrics`.

## What experiments may modify

Per `project.md::experiment_module`:

- **Typical `overridable_methods`** (on `annotate.py`): `policy`, `prompt_template`, `parse_response`, `quality_filter`.
- **Typical `frozen_methods`**: `load_sources`, `write_release`, `compute_quality_metric` (so quality is comparable across iterations).

## Releases

A release is a tag, not a branch. To cut release `vYYYYMMDD`:

1. The current `experiments/<exp_id>/` is "good enough" by frontier criteria.
2. Run `releases/freeze.py` (skeleton ships with the project) which copies the experiment's output into `releases/<vYYYYMMDD>/`.
3. The release dir is **immutable**. Future re-annotations form a new release; old ones stay readable.
4. Append `## [YYYY-MM-DD] release-cut | vYYYYMMDD` to project `log.md`.

Lineage: each release manifest names its parent release (or `null` for the first). `current_frontier.md` tracks the latest release.

## Banned patterns (workspace + data_generation-specific)

Workspace bans inherited (no exception valve). data_generation-specific suggested:

- No silent in-place mutation of a tagged release (releases are immutable).
- No quality metric that is itself produced by the same model used for annotation (eval contamination).
- No releases without a delta-from-parent report (`manifest.json::changes_vs_parent`).
