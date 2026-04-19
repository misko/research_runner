---
name: paper_recreation-template
description: Project type for reproducing a published method. Experiment unit = a fidelity stage. Headline = gap-to-paper-number.
tags: [templates, project-type, paper-recreation]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# paper_recreation

## When to pick this type

You're trying to reproduce the headline result of a specific published paper. The deliverable is a working implementation that hits (or transparently fails to hit) the paper's reported number.

Distinguishing feature vs `[[../ml_training/README|ml_training]]`: the *target* is fixed by an external paper, not by your own hypothesis. Each "experiment" is a fidelity stage moving you closer to the paper's reported number — not exploring a new architectural idea.

**Examples**: re-implement the original Transformer (Vaswani et al. 2017) and match perplexity; reproduce a recent SOTA RL result on a benchmark; recreate the Chinchilla scaling law fits from data.

**Don't pick this** if you're trying to *improve* on a published method (use `[[../ml_training/README|ml_training]]` with the paper as a baseline) or compare multiple published methods (`[[../benchmark_comparison/README|benchmark_comparison]]`).

## What you get

```
<your_project>/
├── project.md                       # filled from project.md.template
├── experiment_format.md             # copied from this directory
├── experiment_format-audit.py       # paired
├── log.md
├── current_frontier.md
├── train.py                         # framework — model & loop reproduce paper's recipe
├── eval.py                          # framework — eval matches paper's
├── target_metrics.json              # the paper's reported numbers (immutable reference)
├── tests.py                         # smoke test
├── reference_paper.md               # link to [[<hash9>-<slug>]] in workspace papers/, plus our extraction notes
├── src/                             # your re-implementation
└── experiments/                     # one subdir per fidelity stage
```

`target_metrics.json` is **immutable** — it captures the paper's reported numbers and never changes. Audit refuses any modification to it.

## Reference paper (mandatory)

`project.md::reference_paper` must wikilink to a paper in the workspace `[[../../papers/index|papers/]]`. The Auditor refuses to dispatch if the wikilink doesn't resolve.

## Headline metric

`project.md::headline_metric` is `gap_to_paper_<metric>` — the absolute or relative gap between your number and the paper's. Computed by `eval.py` using `target_metrics.json` as the reference.

Example: `headline_metric: gap_to_paper_perplexity`, with goal `gap_to_paper_perplexity <= 0.1` (i.e., within 0.1 perplexity of the paper).

## Fidelity stages (the experiment lifecycle)

paper_recreation experiments form a sequence of stages, each closing one source of discrepancy:

1. **Architecture match** — your model has the right shape (param count, layer count, hidden dim).
2. **Training-loop match** — same optimizer, schedule, batch size, total tokens.
3. **Data match** — same dataset, tokenization, ordering (or documented deviation).
4. **Final-number match** — gap-to-paper within a project-defined threshold.

Each stage is one experiment. The hypothesis is "stage N change closes ≥X% of the remaining gap." Failing to close gap is a *legitimate negative result* — it identifies a deviation the paper didn't document, which is itself valuable.

## What experiments may modify

Per `project.md::experiment_module`:

- **Typical `overridable_methods`**: `forward`, `init_weights`, `tokenize`, `data_loader`, `optimizer_config`.
- **Typical `frozen_methods`**: `evaluate`, `compare_to_paper`, `gap_metric` (so reported numbers are comparable across stages).

## Banned patterns (workspace + paper_recreation-specific)

Workspace bans inherited (no exception valve). paper_recreation-specific:

- No modification of `target_metrics.json` (it captures the paper's reported numbers).
- No "improving on the paper" experiments here — those belong in a `[[../ml_training/README|ml_training]]` project that uses this recreation as a baseline.
- No skipping fidelity stages — even if you guess the final answer, the staged hypotheses are how you build understanding.
