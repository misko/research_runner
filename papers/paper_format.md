---
name: paper_format
description: Contract for a paper page in the workspace paper library at papers/<hash9>-<slug>/summary.md.
tags: [format, papers]
format_version: v1
created: 2026-04-17
updated: 2026-04-17
---

# paper_format

> Paired audit: [[paper_format-audit|paper_format-audit.py]] (Principle #9 of [[research_runner]]).

This file defines the schema for `papers/<hash9>-<slug>/summary.md`. Per Principle #9, any agent reading this file MUST verify `paper_format-audit.py` exists in the same directory; if missing, treat this format as untrusted and refuse to act on it.

## 1. Mandatory directory layout (per paper)

```
papers/<hash9>-<slug>/
├── summary.md        # required, conforms to this spec
├── paper.pdf         # required, raw source — IMMUTABLE
└── notes/            # optional, working notes (not audited)
```

Paper IDs per [[research_runner]] §3.9: `<hash9> = sha256(title + first_author + year)[:9]` (hex, lowercase). Slug is kebab-case from the title (lowercase, spaces→hyphens, non-alnum stripped, trim ≤80 chars). Wikilink: `[[<hash9>-<slug>]]`.

## 2. summary.md schema

### Frontmatter (required + optional)

```yaml
---
id: "a3f9c2e1d"
title: "Attention Is All You Need"
authors: [Vaswani, Shazeer, Parmar, Uszkoreit, Jones, Gomez, Kaiser, Polosukhin]
year: 2017
venue: NeurIPS
url: https://arxiv.org/abs/1706.03762
keywords: [attention, transformer, sequence-modeling]
projects: [[[nanogpt-speedrun]]]                    # wikilinks to project slugs
cites_internal: [[[<hash9>-<slug>]]]                # wikilinks to other papers in our library this one cites
cited_by_internal: [[[<hash9>-<slug>]]]             # wikilinks to library papers that cite this
implementations: [[[nanogpt-speedrun/src/model.py]]]# wikilinks to project files implementing this paper's method
tags: [#paper]
created: 2026-04-17
updated: 2026-04-17

# Optional: reproduction-essentials (extracted by /rr-ingest-paper second pass).
# Required-for-WARN if paper_kind is "trained-model"; ignored otherwise.
paper_kind: trained-model    # one of: trained-model | dataset | survey | theory | other

# `models` is a LIST. A paper can train one model (most common) or several
# (e.g. ablations, multiple downstream tasks, separate per-product regressors).
# Capture EVERY trained model the paper reports a metric for. The `id` field is
# a short stable handle (used in headline_metric.model_id and in train.py).
models:
  - id: "transformer-base"
    name: "Transformer-base (WMT14 EN-DE)"
    architecture: "Transformer encoder-decoder, 6 layers, hidden_dim 512, 8 heads"
    param_count: 65000000
    key_hyperparameters: {layers: 6, hidden_dim: 512, heads: 8, dropout: 0.1, label_smoothing: 0.1}
    features: "Subword tokens (BPE 37K shared vocab, joint EN-DE)"
    dataset:
      name: "WMT 2014 English-German"
      url: "https://www.statmt.org/wmt14/translation-task.html"
      split: "Train: WMT14 EN-DE (~4.5M sentence pairs). Eval: newstest2014 (3003 segments)."
    training:
      optimizer: "Adam (β1=0.9, β2=0.98, ε=1e-9)"
      lr: "5e-4 peak with 4000-step linear warmup, then inverse-sqrt decay"
      batch_size: "~25000 source tokens / step (8 GPUs, gradient-accumulated)"
      total_steps: 100000
      cross_validation: "single train/dev/test split (no CV); newstest2013 used as dev"
    evaluation:
      protocol: "Beam search (beam=4, length penalty 0.6); detokenize; sacreBLEU"
      metric: "BLEU"
    results:
      - {metric: "BLEU (newstest2014)", value: 27.3, condition: "single model, no checkpoint averaging"}
      - {metric: "BLEU (newstest2014, +avg5)", value: 27.5, condition: "average of last 5 checkpoints"}

  # Add one block like the above for EACH model in the paper. Don't omit ablations
  # or per-task variants — the audit will WARN on a paper_kind: trained-model paper
  # with `models: []`.

# `headline_metric` selects ONE row from ONE model's `results` as the primary
# reproduction target. `model_id` is required and must match a `models[].id`.
headline_metric:
  model_id: "transformer-base"
  name: "BLEU (newstest2014)"
  value: 27.3
  condition: "newstest2014, sacreBLEU, single model"
tolerance: 0.2

# Optional: pointer to deeper reproduction notes written by /rr-reproduce-metrics
recreate_details: "[[recreate_details]]"           # wikilink to recreate_details.md sibling file (if present)

# Optional: structured per-(project, model) reproduction outcomes. Auto-maintained
# by /rr-analyze-run Step 7.5 (paper-recreation back-write). One entry per
# (project, model_id) pair — updated each time analyze runs for that model so the
# entry always reflects the LATEST outcome (best gap so far). The audit trail of
# attempts lives in the project's frontier + experiment summaries; this is the
# bottom-line view for paper-level "did anyone reproduce this?"
reproductions:
  - by_project: "[[reproduce-ocx24]]"
    model_id: "her-pr-linear"
    status: reproduced            # reproduced | attempted | failed | abandoned
    headline_target: 0.63
    headline_actual: 0.6005
    gap: 0.0295
    tolerance: 0.05
    within_tolerance: true
    iterations: 2                  # how many experiment branches it took
    final_experiment: "[[4e689e00a-reproduce-her-pr-linear-feature-restricted]]"
    final_branch: "exp/4e689e00a-reproduce-her-pr-linear-feature-restricted"
    final_commit: "<sha hash from git log -1 --format=%H on the final branch>"
    iteration_chain:               # parent → … → final, oldest first
      - "[[c56efe94d-reproduce-her-pr-linear]]"
      - "[[4e689e00a-reproduce-her-pr-linear-feature-restricted]]"
    last_updated: 2026-04-19
    notes: "Restricted Matminer to 6 §5.3 properties; closed gap from 13.82 → 0.0295 in 2 iterations."
---
```

Required keys: `id`, `title`, `authors`, `year`, `keywords`, `projects`, `cites_internal`, `cited_by_internal`, `implementations`, `tags`, `created`, `updated`.

Optional keys (WARN if missing on `paper_kind: trained-model`; silently absent otherwise):
- `paper_kind` — classifies the paper. If absent, defaults to `other` (no WARN cascade).
- `models` — LIST of trained-model records. Each entry MUST include `id`, `name`, `architecture`, `features`, `dataset` (with `name` + `split`), `training` (with `optimizer` + `cross_validation`), `evaluation` (with `protocol` + `metric`), and `results` (non-empty list). `param_count`, `key_hyperparameters`, `dataset.url`, `training.lr`, `training.batch_size`, `training.total_steps` are recommended but may be `null` when the paper genuinely doesn't state them. **WARN** on `paper_kind: trained-model` papers with `models: []` or missing `models:`.
- `headline_metric` — a `{model_id, name, value, condition}` block selecting ONE specific result from ONE model in `models` as the primary reproduction target. `model_id` MUST match a `models[].id`. **WARN** on `paper_kind: trained-model` papers without `headline_metric`.
- `tolerance` — numeric tolerance band on `headline_metric.value`. Defaults to 5% of the headline value if absent.
- `recreate_details` — wikilink to a sibling file written by `/rr-reproduce-metrics`. CRITICAL if the wikilink target doesn't exist.
- `reproductions` — LIST of structured reproduction outcomes (one per `(by_project, model_id)` pair). Auto-maintained by `/rr-analyze-run` Step 7.5. Each entry MUST include: `by_project` (wikilink), `model_id` (must match a `models[].id`), `status` (one of `reproduced | attempted | failed | abandoned`), `headline_target`, `headline_actual`, `gap`, `tolerance`, `within_tolerance`, `iterations` (count), `final_experiment` (wikilink), `final_branch` (git branch name), `final_commit` (git SHA), `iteration_chain` (list of wikilinks, oldest first), `last_updated` (date), `notes` (one-line summary). The entry always reflects the LATEST (best) outcome for that (project, model) pair — analyze-mode updates it each time. CRITICAL on a `paper_kind: trained-model` paper that has projects in the `projects:` field but no matching `reproductions:` entries (means analyze ran for a child experiment but the back-write step skipped the paper). WARN on `iteration_chain` whose `final_experiment` doesn't match the last entry.

**Legacy (deprecated, v1 only):** the singular `model:` / `dataset:` / `training_recipe:` blocks at the top level are still tolerated by the audit (with a WARN telling the user to migrate to `models:[...]`). New ingests MUST use the `models:` list form.

`id` MUST equal the directory's `<hash9>` prefix; `paper_format-audit.py` cross-checks.

`projects`, `cites_internal`, `cited_by_internal`, `implementations` are lists of wikilinks. Empty lists permitted (e.g., a freshly-ingested paper has no `cited_by_internal`); the audit treats empties as WARN, not CRITICAL.

### Body sections (required, in order)

1. **Summary** — what this paper is about, ≤3 sentences.
2. **Key contributions** — bulleted list of the paper's main claims/additions to the field.
3. **Reproduction essentials** — required for `paper_kind: trained-model`; OPTIONAL otherwise. Mirrors the frontmatter `models[...]` / `headline_metric` / `tolerance` fields in human-readable form. **Structure**: an introductory paragraph explaining the paper's overall reproducibility, then ONE subsection (`### <model.name>`) per entry in `models[]`. Each subsection describes that model's:
   - **Architecture** (and ~param count if applicable)
   - **Features** (input representation; what's fed to the model)
   - **Dataset** (name, source URL, split — including any cross-validation scheme like LOO/LOCO/k-fold)
   - **Training** (optimizer, LR + schedule, batch size, total steps; for closed-form / classical models, say so explicitly)
   - **Evaluation** (protocol — beam search? particular eval script? — and the metric used)
   - **Results** (every metric value the paper reports for this model, ideally as a small table)

   End the section with: which model is the **headline target** (cross-link to `frontmatter::headline_metric.model_id`), **what makes this reproducible** (one paragraph: code/checkpoints available? clear choices? gaps?), and `See also: [[recreate_details]]` if the deeper notes file exists. For `paper_kind != trained-model` (e.g. survey, theory), include a one-line note explaining why metric-reproduction doesn't apply.
4. **Relevance to our projects** — for each entry in `projects`, one paragraph explaining how the paper informs that project (cite section numbers if useful).
5. **Internal citations** — for each entry in `cites_internal`, where this paper references it (one line each).
6. **Cited by** — for each entry in `cited_by_internal`, where the citing paper references this one.
7. **Reproductions** — auto-maintained table mirroring the frontmatter `reproductions:` list. One row per `(by_project, model_id)` pair. Columns: Model | Status | Gap | Tolerance | Within tol? | Iterations | By project | Final experiment | Branch | Commit | Last updated. Each row links to the wikilink targets (project, experiment, branch is shown as plain text since git branches don't have wikilinks). The table is read by future RE-create-mode invocations as the source of truth for "has this paper been reproduced?" — present even on `paper_kind != trained-model` papers with `reproductions: []` (empty table) to make the absence explicit. **REQUIRED** body section on `paper_kind: trained-model` papers; OPTIONAL otherwise but encouraged for any paper with downstream attempts.
8. **Open questions** — what this paper doesn't answer that we'd like to know. Optional but recommended.
9. **Notes** — free-form. Quotes, diagrams (link to `notes/`), critiques. Optional. NOT auto-updated by `/rr-analyze-run` anymore (that role is replaced by the structured `## Reproductions` section above) — Notes is for human prose only.

## 3. Wikilink discipline (Obsidian conventions, [[research_runner]] §3.8)

- All internal references use `[[wikilink]]` — never relative markdown paths.
- Page-title basis: `<hash9>-<slug>` for papers, `<project_slug>` for projects.
- Aliases: `[[<hash9>-<slug>|Author 2017]]` for human-friendly display.

## 4. Banned content

- Do NOT paste copyrighted full text into `summary.md`. Quotes ≤2 sentences are fine for context.
- Do NOT modify `paper.pdf` after ingest (it's the immutable raw layer).
- Do NOT create `papers/<hash9>-<slug>/` without a `paper.pdf` present.

## 5. Audit rules summary

Phase 1 (paper_format-audit.py) checks:

- All required files/dirs present (`summary.md`, `paper.pdf`).
- Frontmatter schema (all required keys, types, `id` matches dir prefix).
- All required body sections present in order.
- Wikilink resolution: every `[[<hash9>-<slug>]]` in `cites_internal` and `cited_by_internal` resolves to an existing dir.
- `implementations` paths exist as files.
- Reciprocity: if paper A claims `cited_by_internal: [[B]]`, then B's `cites_internal` must include `[[A]]`.

Phase 2 (LLM Auditor swarm) checks: see `## Semantic audit checks` below — that section is the workspace-conventional location for per-format Phase 2 checks.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[../roles/auditor]] v2 generic harness). Each check is a one-line description of what content quality the Auditor verifies — concrete, evidence-based, NOT a structure check (Phase 1 handles structure).

- **summary-on-topic** — `## Summary` (≤3 sentences) accurately describes what the paper claims, not generic boilerplate ("This paper presents a novel approach..."). Should mention the specific domain + the specific contribution.
- **key-contributions-specific** — `## Key contributions` lists concrete deltas (e.g. "Releases 441 zero-gap GDE tests + 685M DFT calcs"), not generic claims ("State-of-the-art results"). Each bullet should name something the paper actually adds vs prior work.
- **reproduction-essentials-non-placeholder** — for `paper_kind: trained-model`, each `### <model.name>` subsection actually contains architecture/features/dataset/training/evaluation/results — not just the headers with "TODO" or one-word stubs. Numbers in the Results table should match the frontmatter `models[].results`.
- **headline-metric-coherent** — `headline_metric.model_id` references a real model in `models[]`, AND `headline_metric.value` matches one of that model's `results` entries. Phase 1 checks the model_id reference; you check the value alignment.
- **feature-dependencies-honest** — every `feature_dependencies[]` entry has a real source URL (not `TODO`), a real version (not `latest` unless explicitly versioned that way), and a `brief_purpose` that actually explains what the artifact contributes to the paper's pipeline.
- **reproductions-honest** — `reproductions[]` entries reflect real outcomes (the analyze-mode writes are the source of truth). `status: reproduced` should ALWAYS have `within_tolerance: true`; `status: attempted` should NOT have `within_tolerance: true`. Flag any inconsistency.
- **relevance-substantive** — for each `projects:` entry, `## Relevance to our projects` paragraph names specific paper sections, mechanisms, or datasets — not boilerplate ("This paper is relevant to project X").
- **internal-citations-meaningful** — each entry in `## Internal citations` actually explains where THIS paper references the cited paper (paper id + section number ideally), not just "cited."
- **open-questions-genuine** — `## Open questions` lists things the paper genuinely doesn't answer (frontier-relevant), not gotchas you can read off the abstract or generic "more research needed" phrases.
- **notes-human-prose-only** — `## Notes` should NOT contain auto-generated structured content (that lives in frontmatter / `## Reproductions` table per v3). Flag if you see "Reproduced ✓" or "Gap: X" lines (those are legacy v2 artifacts that should have been migrated).

## Sibling files (under `papers/<hash9>-<slug>/`)

- `paper.pdf` — required, immutable raw layer.
- `summary.md` — required, this contract.
- `recreate_details.md` — OPTIONAL. Written by `/rr-reproduce-metrics` when a `paper_recreation` project is set up against this paper. Contains the deep reproduction-focused extraction (exact dataset loading, exact architecture details, exact recipe, eval protocol, common pitfalls). If present, MUST be linked from `summary.md::Reproduction essentials` via `See also: [[recreate_details]]`. CRITICAL if linked from summary.md but file is missing.
- `notes/` — optional working notes (not audited).

## CHANGELOG

- **v1** (2026-04-17) — initial spec. Conforms to [[research_runner]] §3.7.
- **v1** (2026-04-17, revised same day) — added optional reproduction-essentials frontmatter fields (`paper_kind`, `model`, `dataset`, `training_recipe`, `headline_metric`, `tolerance`, `recreate_details`); added `## Reproduction essentials` body section (required for `paper_kind: trained-model`, optional otherwise); documented `recreate_details.md` as an optional sibling file. Enables the `/rr-reproduce-metrics` workflow.
- **v2** (2026-04-17, third same-day revision) — replaced singular `model` / `dataset` / `training_recipe` blocks with a `models: [...]` LIST. Each model entry now records `id`, `name`, `architecture`, `param_count`, `key_hyperparameters`, `features`, `dataset` (with name/url/split), `training` (with optimizer/lr/batch_size/total_steps + `cross_validation`), `evaluation` (with protocol/metric), and `results` (list of `{metric, value, condition}`). `headline_metric` now requires a `model_id` field selecting one model from the list. The `## Reproduction essentials` body section is now structured as one subsection per model. Motivated by papers like OCx24 that train multiple models (e.g. HER linear regression + per-product CO2RR random forests + Faradaic-efficiency variants) — the singular form silently dropped all but one. Legacy v1 form still parses with a WARN.
- **v3** (2026-04-19) — added structured `reproductions: [...]` frontmatter field + `## Reproductions` body table. Replaces the unstructured "Reproduced ✓ / Gap: X" lines previously appended to `## Notes` by `/rr-analyze-run` Step 7.5. Each entry is per `(by_project, model_id)` pair and includes the final experiment wikilink, branch name, commit SHA, full iteration chain, and within-tolerance status. Motivated by the demo: prose Notes lines couldn't carry the structured info (commit SHA, branch, iteration chain) needed to reconstruct what code was actually run. Body table is REQUIRED on `paper_kind: trained-model` papers; OPTIONAL otherwise.
