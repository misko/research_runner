---
name: ml_training-template
description: Project type for training ML models. Experiment unit = a hypothesis on architecture, optimizer, or data. Headline = val_loss or accuracy.
tags: [templates, project-type, ml-training]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# ml_training

## When to pick this type

You're training models. Each experiment changes the model, optimizer, or data pipeline and you measure how the change affects a quantitative metric (val_loss, accuracy, reward).

This is the canonical research_runner project type — the original `(train.py, baseline.py, eval.py, tests.py)` quadruple from §3.5 of [[research_runner]].

**Examples**: nanoGPT speedrun, ablations over a transformer variant, scaling laws, RL on a fixed environment, fine-tuning experiments.

**Don't pick this** if you're producing a dataset (use `[[../data_generation/README|data_generation]]`), reproducing a published number (`[[../paper_recreation/README|paper_recreation]]`), or comparing N models on M datasets (`[[../benchmark_comparison/README|benchmark_comparison]]`).

## What you get

```
<your_project>/
├── project.md                       # filled from project.md.template
├── experiment_format.md             # copied from this directory
├── experiment_format-audit.py       # paired (Principle #9 of [[research_runner]])
├── log.md
├── current_frontier.md
├── train.py                         # framework — DO NOT MODIFY in experiments
├── baseline.py                      # the default experiment module
├── eval.py                          # framework — DO NOT MODIFY in experiments
├── tests.py                         # project-level smoke test (<120s)
├── src/                             # your framework code
└── experiments/                     # one subdir per experiment
```

## Headline metric

`project.md::headline_metric` is one of: `val_loss`, `accuracy`, or any scalar in `eval.py`'s `metrics.json::all_metrics`. Must appear in `project.md::goals` (parseable per [[research_runner]] §3.5: `<metric> <op> <value>`).

## What experiments may modify

Per `project.md::experiment_module`:

- **Typical `overridable_methods`**: `forward`, `grad_step`, `schedule`, `data_loader`, `init_weights`
- **Typical `frozen_methods`**: `save_checkpoint`, `log`, `eval_step`

Frozen methods can only change via an `iface-update/<slug>` branch (human-reviewed). No per-experiment exception mechanism.

## Banned patterns (inherited from workspace)

See [[../../project_format]]`::banned_experiments_default`. The hard bans (no seed sweeps, no single-knob HP tuning) apply. **No exception valve.** If you find yourself wanting one, reformulate as a distinct architectural hypothesis or extend `project.md::banned_experiments` (which triggers a fresh-context audit per Principle #10).
