---
description: Reproduce ALL trained models in a paper end-to-end (one experiment per model). Writes recreate_details.md, scaffolds the project, IMPLEMENTS train.py per model from the paper, submits to queue.
argument-hint: <paper-id> [--path PATH] [--scaffold-only] [--model-id ID] [--headline-only] [--lens "<text>"]
---

You are reproducing a paper's headline metric. Per Principle #1 (fresh context), this invocation has no memory.

User invoked: `/rr-reproduce-metrics $ARGUMENTS`

Parse arguments as `<paper-id>` (the `<hash9>-<slug>` of an existing paper) and optional:
- `--path PATH` — project location; default `projects/reproduce-<short-slug>/`.
- `--scaffold-only` — DON'T implement train/eval code from the paper; leave skeleton stubs for the user to fill in manually (opt-out from the default behavior).
- `--model-id ID` — reproduce ONLY the model with this `id` from `models[]`. Skips all other models; the project becomes a single-model reproduction.
- `--headline-only` — reproduce ONLY the headline model (`headline_metric.model_id`). Equivalent to `--model-id <headline_model_id>`.
- `--lens "<text>"` — focuses the mandatory PDF re-read. Logged to summary.md::Notes.

## Default scope: ALL models

If neither `--model-id` nor `--headline-only` is passed, the command reproduces **every entry in `models[]`** as a separate experiment within ONE paper_recreation project. One project, N experiments (where N = len(models)). Each experiment has its own `train.py` module (under `src/<model_id>.py`) and its own `target_metrics.json` row. The project's top-level `headline_metric` is `gap_to_paper_<headline_metric.model_id>` so the project frontier still tracks one number, but the queue gets N submissions.

Rationale: papers train multiple models for a reason (ablations, per-task variants); reproducing only the headline misses the cross-model story. The headline gives ONE number to compare; the others give a coverage check on the methodology.

If the paper has many models (≥5) the command prints the model list before fan-out and asks the user to confirm before submitting all to the queue (avoids accidental large queue floods).

**Default behavior: implement train.py from paper context.** The point of this command is to actually reproduce the paper, not to set up a folder where the user reproduces it. Plausible-but-wrong implementations are caught downstream by `gap_to_paper` — that's the design. Refusing to try is worse than trying and being wrong.

## Inputs you must read

1. `roles/re_researchengineer.md` — your role spec for project setup
2. `papers/<paper-id>/summary.md` — the paper's metadata + ingest-time reproduction essentials
3. `papers/<paper-id>/paper.pdf` — for the deeper second pass
4. `papers/paper_format.md` — to understand the recreate_details linkage rule
5. `templates/paper_recreation/` — the project type you're instantiating
6. **Verify** `papers/paper_format-audit.py` and `templates/paper_recreation/experiment_format-audit.py` both exist (Principle #9). Refuse if either is missing.

## Mandatory rule: ALWAYS re-read the PDF (with a reproduction lens)

Regardless of whether `summary.md` already has reproduction-essentials populated, you MUST open `papers/<paper-id>/paper.pdf` with the Read tool and re-read it through a **reproduction lens** before doing anything else. The summary.md may have been written for a different purpose (general overview, citation stub, etc.) and may be shallow, mis-classified, or missing the model details that matter for re-training. Do not trust the existing summary as ground truth — the PDF is ground truth.

If the re-read changes your understanding of `paper_kind`, `headline_metric`, `model`, `dataset`, or `training_recipe`: **back-write the corrections to `summary.md` first** (call this an in-line re-ingest — same enrichment rules as `/rr-ingest-paper --re-ingest`: append to Notes, set `updated:` to today, do not truncate existing content). Then proceed with the rest of this command using the corrected values.

## Refuse-list

- If `summary.md::paper_kind != trained-model` AFTER your re-read+back-write step above: REFUSE with: `"This paper is paper_kind=<X> (confirmed by PDF re-read). /rr-reproduce-metrics only applies to trained-model papers. For dataset/survey/theory papers, set up the project manually or use a different workflow."` — but FIRST make sure the re-read genuinely confirms this; many papers that look like "datasets" actually train models on those datasets and report metrics, which makes them trained-model.
- If `summary.md::headline_metric` is missing or `null` AFTER re-read+back-write: REFUSE with: `"Paper has no extractable headline_metric even after PDF re-read. Set it manually in summary.md before reproducing."`
- If `papers/<paper-id>/recreate_details.md` already exists: WARN that it will be overwritten; ask user to confirm or pass a new flag (for v1: just proceed with overwrite).

## Step A — Write papers/<paper-id>/recreate_details.md

Re-read `papers/<paper-id>/paper.pdf` focused on REPRODUCTION specifics (deeper than the ingest-time first pass). Write `papers/<paper-id>/recreate_details.md`:

```markdown
---
paper: [[<paper-id>]]
created: <YYYY-MM-DD>
written_by: /rr-reproduce-metrics
---

# Reproduction details — <paper title>

## Exact dataset loading
<which file/URL exactly; tokenization scheme; preprocessing steps; how splits are made; what gets filtered>

## Exact architecture
<weight init scheme; layer norm placement; positional encoding choice; activation; masking; tied embeddings y/n; etc. Cite paper §s where these are stated, and FLAG anywhere the paper is silent>

## Exact training recipe
<optimizer state (β1, β2, ε); warmup curve formula; LR schedule formula (give the equation if possible); gradient clipping; batch size in tokens vs sequences; gradient accumulation; seed handling; mixed precision; dropout placement>

## Exact eval protocol
<which eval set file (path/URL); metric formula (BLEU implementation? sacreBLEU vs nltk?); de-tokenization; BPE handling; max length; beam search params if any>

## Common pitfalls in reproductions of this paper
<things prior reproduction attempts have gotten wrong; subtle choices that matter; ambiguities in the paper>

## What's NOT in the paper
<important reproduction-relevant choices the paper omits; what we'd have to assume>

## Confidence
<your one-sentence judgment: "high" / "moderate" / "low" reproducibility, with reasoning>
```

This file is opinionated and detailed. It's where the actual reproduction knowledge lives. The paper's `summary.md::Reproduction essentials` is the index; this file is the body.

## Step B — Update summary.md to link recreate_details.md

In `papers/<paper-id>/summary.md`:

1. Add to frontmatter (or update if present): `recreate_details: "[[recreate_details]]"`.
2. Update the `## Reproduction essentials` body section to end with: `See also: [[recreate_details]] (deep reproduction notes — exact dataset loading, architecture, recipe, eval protocol, pitfalls).`

## Step C — Init the project

Slug: `reproduce-<short-paper-slug>` where `<short-paper-slug>` is a 2-3-word handle from the paper title (e.g. `attention-is-all-you-need` → `reproduce-attention`). Confirm slug isn't already used by an existing project.

Path: `--path` if given, else `projects/<slug>/`.

Run via Bash:
```bash
python3 tools/init_project.py <slug> --type paper_recreation --path <path> --git --no-audit
```

## Step C.1 — Scaffold features from paper.feature_dependencies (default: auto-fetch)

Read `papers/<paper-id>/summary.md::feature_dependencies`. For EACH dependency:

1. Compute the feature hash9 deterministically:
   ```bash
   python3 -c "import hashlib; print(hashlib.sha256(f'{source_url}::{version}::default'.encode()).hexdigest()[:9])"
   ```
   The third element ("default") is the transform recipe; for direct downloads it's literally `default`. For derived features computed by the project, name the recipe (e.g. `boltzmann-weighted-eads-v1`).

2. Pick a slug from `brief_purpose` — kebab-case, ≤40 chars (e.g. `ocx24-device-tests`).

3. `feature_id = <hash9>-<slug>`

4. Create `<path>/features/<feature_id>/` with the following scaffold (match [[feature_format]] §2 exactly):
   - `summary.md` — populated from the dependency's frontmatter block (kind, source_url, version, brief_purpose). Body sections: Description (from brief_purpose, padded), Tasks (link back to project + experiments-to-be), Provenance (cite the paper), Regeneration (one line), Loading example (stub showing `from features.<id_underscored>.load_example import load`), Schema (TODO if unknown), Caveats (none yet).
   - `manifest.json` — empty initial state: `{"feature_id": "<feature_id>", "manifest_version": 1, "files": [], "manifest_sha256": "uninitialized"}`. The fetch.py overwrites with real values after fetch.
   - `fetch.py` (or `regenerate.py` if `source.type == derived`) — implement based on `source.type`:
     - `url`: download via `urllib.request.urlretrieve` to `data/`. Compute SHA per file. Write manifest.json. Idempotent: skip if files exist + SHAs match.
     - `git`: `git clone --depth 1 -b <version> <source_url> data/_repo` then symlink the relevant files into `data/`.
     - `api`: requires per-source code; emit a stub with `# TODO: implement <api> client` and a `# ASSUMPTION:` marker.
     - `derived`: requires references to upstream features; emit a regenerate.py stub that loads from `provenance.derived_from` and applies the transform.
   - `load_example.py` — stub that calls `fetch.py` if `data/` empty, then loads. The first concrete loader function is named `load()` returning a `pd.DataFrame` (or appropriate type per `feature_kind`).
   - `tests.py` — `sanity_fast()` calls `load()`, asserts return type and rough size; `validate_outputs()` re-runs manifest SHA check.

5. Update `<path>/features/feature_index.md` — slot the new feature under the right `### <Kind>` heading + the "Recently added" list.

6. **Default behavior: auto-fetch.** Run the fetch.py immediately:
   ```bash
   <path>/.venv/bin/python <path>/features/<feature_id>/fetch.py
   ```
   (Use the project's venv, established in §3 of [[research_runner]].) If fetch fails: print the error, leave the feature dir scaffolded but `data/` empty, mark a TODO in `summary.md::Caveats`. Continue to the next dependency — don't let one bad fetch block the rest.

7. **Opt-out (`--no-fetch-features`)**: skip Step 6. Scaffolding is complete but `data/` stays empty. The first `train.py` invocation will try to fetch on demand via `load_example.py`'s auto-fetch.

8. Run feature audit:
   ```bash
   python3 feature_format-audit.py --feature <path>/features/<feature_id>/
   ```
   CRITICAL findings: print + continue (don't block other features). The audit will also re-validate after a successful fetch.

After all dependencies are processed, append a project log entry:
```
## [YYYY-MM-DD] features-scaffold | <N> features from <paper-id> → projects/<slug>/features/
```

This step runs BEFORE `train.py` is implemented (Step H), so per-model implementations can `import` from the feature catalog from the start.

## Step D — Fill the project from paper metadata

Edit `<path>/project.md` (the template has placeholders):

- `name: <slug>`
- `description: "Reproduce <paper title> headline (<metric>=<value>) within ±<tolerance>."`
- `reference_paper: [[<paper-id>]]`
- `goals:` first goal is `"gap_to_paper_<metric_name> <= <tolerance>"` (e.g. `"gap_to_paper_BLEU <= 0.2"`)
- `headline_metric: gap_to_paper_<metric_name>`
- `resource_requirements`: derive from paper's `model.param_count` and the training recipe (param count × 4 bytes × 4 for activations as a rough GPU mem estimate)

Edit `<path>/target_metrics.json`:
```json
{
  "paper": "[[<paper-id>]]",
  "headline": <paper-reported value>,
  "metric_name": "<metric name>",
  "tolerance": <tolerance>,
  "metrics": { ... full metrics dict if useful ... }
}
```

Edit `<path>/reference_paper.md`:
```markdown
# Reference Paper

- **Wikilink**: [[<paper-id>]]
- **Reproduction notes**: [[../../papers/<paper-id>/recreate_details]]
- **What we're reproducing**: <metric>=<value> on <condition>
- **Why this matters**: <derive from paper's importance / your judgment>

## Extraction summary
<bullet-list summary of recreate_details.md§s>
```

## Step E — Update paper's `projects` field

Edit `papers/<paper-id>/summary.md`:

- Frontmatter: `projects: [[[<project-slug>]]]` (insert this project's slug)
- Body section `## Relevance to our projects`: add a paragraph for the new project.

## Step F — Run project audit

```bash
python3 tools/audit.py --workspace . --project <path> --no-write
```

If CRITICAL findings, REFUSE to proceed; report findings; the user must fix.

## Step G — Commit project base

```bash
git -C <path> add -A
git -C <path> commit -m "Initial project: reproduce <paper title>"
```

## Step H — Create ONE reproduction experiment per model

Determine the **model set** to reproduce:
- If `--model-id ID` was given: only that model.
- Else if `--headline-only` was given: only `headline_metric.model_id`.
- Else: ALL entries in `models[]` (the default).

If the set has ≥5 entries: print the model list (id + name) and ask the user to confirm the full fan-out before submitting. Otherwise proceed silently.

For EACH model `M` in the set, repeat the following sub-flow (one experiment per model):

- Experiment name: `reproduce-<M.id>` (so the headline experiment for OCx24 would be `reproduce-her-pr-linear`).
- hash9 from `(<slug>::reproduce-<M.id>::ts_ns::nonce)`
- `git -C <path> checkout -b exp/<hash9>-reproduce-<M.id>` (create from main; multi-model fan-out yields N parallel experiment branches)
- Create `<path>/experiments/<hash9>-reproduce-<M.id>/` with:
  - `summary.md`:
    - `hypothesis: "Training <M.name> per the paper's recipe achieves <M.results[headline].metric>=<value> within ±<tolerance>."`
    - `success_criteria: ["gap_to_paper_<M.id> <= <tolerance>"]`
    - `predictions: ["gap_to_paper_<M.id> <= <tolerance>"]`
    - `prediction_rationale: "<one paragraph from recreate_details.md::Confidence — for non-headline models, may be a one-line projection from the headline confidence>"`
    - `fidelity_stage: 4`
    - `gap_closed_target_pct: 100`
    - `prior_gap: <paper's value as placeholder>`
    - `papers: [[[<paper-id>]]]`
    - `model_id: <M.id>` (NEW — references the model in summary.md::models[])
    - `banned_drift_check: passed`
  - body sections per the experiment_format.md spec.
  - `inputs/reference_extract.md`: excerpt from recreate_details.md focused on this model.
  - `tests.py`: `sanity_fast` + `validate_outputs`.
- **Implement `<path>/src/<M.id>.py` from paper context (default).** Per-model module under `src/`. Each module exports a `train(run_dir, target_path) -> dict` function that:
  - Loads the dataset slice for this model (e.g. HER subset for `her-pr-linear`, CO2RR-H₂ subset for `co2rr-pr-h2-rf`).
  - Builds the feature pipeline per the paper's recipe.
  - Fits the model with the paper's CV protocol.
  - Computes the metric and returns a dict including `gap_to_paper_<M.id> = |actual - paper_value|`.
- **Update `<path>/train.py` to dispatch on `--model-id`.** Single shared entrypoint that:
  - Parses `--model-id` (along with the standard `--exp`, `--stage`, etc.).
  - Imports the corresponding `src/<model_id>.py` module and calls its `train()`.
  - Writes `metrics.json` with `headline.name = "gap_to_paper_<model_id>"`, `headline.value = gap`.
  - Honors RUNNER_RUN_DIR / RUNNER_EXPERIMENT_ID / RUNNER_RUN_ID env vars.
  - Writes heartbeat.json every ≤60s.
- **Top-of-file header on each `src/<M.id>.py`**:
  ```
  # Generated by /rr-reproduce-metrics from <paper-id> + recreate_details.md (model_id=<M.id>).
  # gap_to_paper will surface implementation errors. Review this file if the gap is large.
  ```
- **Opt-out (`--scaffold-only`)**: skip the implementation; leave `src/<M.id>.py` as a stub. Note in `summary.md::Deviation accounting`: "Implementation left as stub per --scaffold-only."

Run experiment audit per experiment:
```bash
python3 <path>/experiment_format-audit.py <path>/experiments/<hash9>-reproduce-<M.id>
```
If CRITICAL on any: refuse to commit that experiment; print findings; continue to the next model (don't let one bad experiment block the rest).

Commit each experiment on its own branch:
```bash
git -C <path> checkout exp/<hash9>-reproduce-<M.id>
git -C <path> add -A
git -C <path> commit -m "exp/<hash9>: reproduce-<M.id> (<paper title>)"
```

Submit each to the queue:
```bash
python3 tools/submit.py reproduce-<M.id> \
  --workspace . \
  --project <path> \
  --experiment-id <experiment_id> \
  --command "python3 train.py --exp reproduce-<M.id> --model-id <M.id> --stage 4" \
  --no-audit
```

Append to project log (one line per experiment):
```
## [YYYY-MM-DD] experiment-create | exp/<hash9>-reproduce-<M.id> | reproduce <paper title> model=<M.id>
```

## Step I — Append to workspace log

```
## [YYYY-MM-DD] reproduce-metrics | <paper-id> → projects/<slug>/
recreate_details.md written; project initialized; first experiment exp/<hash9>-reproduce-headline submitted to queue. Stub train.py [needs replacement | drafted by --auto-implement].
```

## Output

Print:
```
reproduce-metrics complete:
  paper:      papers/<paper-id>/  (recreate_details.md written)
  project:    <path>
  experiment: exp/<hash9>-reproduce-headline (submitted to queue)
  train.py:   <implemented from paper | left as stub per --scaffold-only>
  next:       runner picks it up; scheduler triggers /rr-analyze-run on completion;
              papers/<paper-id>/summary.md::Notes will get "Reproduced ✓" or "Gap: X"
              [if implemented: review <path>/train.py if gap is large; assumptions
                              are marked with # ASSUMPTION: comments inline]
              [if --scaffold-only: REPLACE <path>/train.py before running]
```

## Failure modes to avoid

- **Don't invent reproduction-essentials values** for fields the paper doesn't state. Use `null` / "not stated".
- **Don't pretend confidence** in recreate_details.md::Confidence. If reproducibility is genuinely low (e.g. paper omits LR schedule), say so — and DO note your assumptions inline in train.py with `# ASSUMPTION:` comments so they're discoverable later.
- **Don't skip the recreate_details.md ↔ summary.md linkage** — paper_format-audit.py will CRITICAL on a dangling reference.
- **Don't overwrite an existing project at the destination path** without explicit confirmation.
- **Don't refuse to implement** because the paper is ambiguous or the domain is unfamiliar. Implement with explicit assumptions; the gap metric will surface what went wrong. Refusing = the user pays the same cost manually = the command did nothing useful.
- **Don't fabricate metrics.json**. The implementation must produce real numbers from real code execution. If you can't see how to compute the metric, say so in train.py and let the experiment fail loudly rather than silently producing fake numbers.
- **Don't pin the implementation to versions you can't verify** — use stable PyTorch / jax / numpy APIs, not bleeding-edge nightly features.
