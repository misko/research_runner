---
name: benchmark_comparison-template
description: Project type for comparing N models across M datasets via a common adapter interface. Experiment unit = adding a model adapter, a dataset wrapper, or running the N×M sweep.
tags: [templates, project-type, benchmark-comparison]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# benchmark_comparison

## When to pick this type

You're running N models across M datasets and reporting an aggregate score. Each "experiment" is one of:

- Adding a new model (write a new `models/<name>/adapter.py`).
- Adding a new dataset (write a new `datasets/<name>/`).
- Running the full N×M sweep with current adapters.
- Improving the eval harness (`benchmark.py`).

Distinguishing feature: you're *not* training. You're inferencing/scoring pre-existing models on a fixed task suite.

**Examples**: HELM-style LLM evaluation; comparing 5 RL algorithms on 4 environments; perplexity comparison of 8 base models on 3 corpora; head-to-head agent eval on Aider/SWE-bench.

**Don't pick this** if you're *training* (use `[[../ml_training/README|ml_training]]`) or *reproducing* a single result (`[[../paper_recreation/README|paper_recreation]]`).

## What you get

```
<your_project>/
├── project.md                       # filled from project.md.template
├── experiment_format.md             # copied from this directory
├── experiment_format-audit.py       # paired
├── log.md
├── current_frontier.md
├── benchmark.py                     # the eval harness — runs each model on each dataset
├── tests.py                         # smoke test: 1 model × 1 dataset → produces score
├── adapters/
│   └── adapter_iface.py             # ABC every model adapter must implement
├── models/
│   └── <model_name>/
│       ├── adapter.py               # implements adapters/adapter_iface.py
│       └── meta.json                # name, version, source, license
├── datasets/
│   └── <dataset_name>/
│       ├── data/                    # (or pointer to external)
│       ├── eval.py                  # dataset-specific scoring
│       └── meta.json
└── experiments/                     # one subdir per experiment
```

## Headline metric

`project.md::headline_metric` is `aggregate_score` — typically a normalized average across the N×M grid. The aggregation function is project-defined in `benchmark.py::aggregate(scores: dict[(model,dataset), float]) -> float`.

## Adapter interface

`adapters/adapter_iface.py` defines the ABC every `models/<name>/adapter.py` MUST implement:

```python
class ModelAdapter(Protocol):
    name: str
    def load(self) -> None: ...
    def predict(self, item: dict) -> dict: ...   # input from dataset, output for scoring
    def cleanup(self) -> None: ...
```

The Auditor verifies every adapter satisfies the interface (Phase 1: import + getattr; Phase 2: semantic correctness).

## What experiments may modify

Per `project.md::experiment_module`:

- **Adding a model**: experiment branch creates `models/<name>/{adapter.py, meta.json}`. Other models, datasets, and benchmark.py are read-only.
- **Adding a dataset**: experiment branch creates `datasets/<name>/{data, eval.py, meta.json}`. Models and benchmark.py are read-only.
- **Modifying benchmark.py** is a `iface-update/<slug>` change (human-reviewed) — touches the eval harness and changes scores for every existing model×dataset.

## Banned patterns (workspace + benchmark_comparison-specific)

Workspace bans inherited (no exception valve). benchmark_comparison-specific:

- No modification of `models/<other_model>/` from a model-add experiment.
- No modification of `datasets/<other_dataset>/` from a dataset-add experiment.
- No silent change to `benchmark.py::aggregate` (it changes the headline retroactively).
- No fine-tuning a model "to make it look better" — the project is comparison of pre-existing models. (Fine-tuning belongs in a `[[../ml_training/README|ml_training]]` project.)
