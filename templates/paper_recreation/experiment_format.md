---
name: experiment_format-paper_recreation
description: Per-project experiment contract for paper_recreation projects. Each experiment is one fidelity stage closing a documented gap to the paper's reported numbers.
tags: [format, experiment, paper-recreation]
project_type: paper_recreation
format_version: v1
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# experiment_format (paper_recreation)

> Paired audit: [[experiment_format-audit|experiment_format-audit.py]] (Principle #9 of [[research_runner]]).

## 1. Mandatory directory layout

Same as workspace baseline: `summary.md`, `inputs/`, `results/<run_id>/{heartbeat.json,stdout.log,stderr.log,metrics.json}`, `tests.py`.

paper_recreation-specific addition: `inputs/reference_extract.md` — the relevant excerpt from the paper (figures, tables, equations) that this stage is matching against. Wikilinks to the canonical paper page.

## 2. summary.md schema

Standard frontmatter plus paper_recreation fields:

```yaml
---
id: "<hash9>"
slug: <kebab-slug>
project: <PROJECT_SLUG>
project_type: paper_recreation
format_version: v1
parent_experiments: []
papers: [[[<hash9>-<slug>]]]          # MUST include the project's reference_paper
tags: [#experiment-spec, #paper-recreation]
created: <YYYY-MM-DD>
status: proposed
hypothesis: "<stage-N change> closes ≥<X>% of the remaining gap to <metric>."
success_criteria:
  - "gap_to_paper_<metric> <= <threshold>"
predictions:
  - "gap_to_paper_<metric> <= <expected_value>"
prediction_rationale: "<one paragraph reasoning>"
banned_drift_check: pending
# Optional (v1+): extra pip packages to install into the project venv before this
# experiment runs. The Runner installs these via <project>/<venv>/bin/pip install
# before dispatch (idempotent — pip skips already-installed). Leave empty if the
# project's base requirements.txt is sufficient.
additional_requirements: []
supersedes: null
superseded_by: null
# paper_recreation-specific (these are MEANINGFUL for follow-ups, not placeholders):
fidelity_stage: <1-4>                 # 1=architectural refit (gap reduction is the hypothesis); 2=training-loop reorg; 3=data/feature change expected to close most of residual; 4=expected to hit tolerance
gap_closed_target_pct: <0-100>        # = (parent_gap - predicted_gap_post_fix) / parent_gap × 100; what fraction of the parent's residual gap THIS experiment is predicted to close
prior_gap: <number>                   # parent_run's gap (the residual we're inheriting). For first attempt against the paper, this equals the paper-target distance from naive baseline (or just the paper value as placeholder).
predicted_gap_post_fix: <number>      # the implementer's honest estimate of where THIS attempt will land. MUST be reasoned in prediction_rationale, not pulled from the air. Analyze mode of this run will check whether the predicted reduction landed.
parent_gap: <number>                  # = parent_run's gap (alias for prior_gap; included separately for follow-up clarity). For root experiments (no parent), set to null.
---
```

## 3. tests.py interface

Same as baseline. Sanity must include a single forward+backward step matching the paper's batch shape.

## 4. Body sections

Standard plus:

- **Reference excerpt** (after Literature, before Method) — wikilinks to `inputs/reference_extract.md`. Cite specific section/table/figure in the paper being matched.
- **Deviation accounting** (after Method, before Predictions) — list every known deviation from the paper, with one-line rationale. The Auditor (Phase 2) checks this is honest.

## 5. Banned patterns (inherits workspace, paper_recreation-specific)

**No exception valve.** Workspace bans inherited. paper_recreation-specific:

- **No iterating on the same experiment branch by tweaking code between Runs.** Multiple Runs on one branch capture stochastic variation (seeds, hardware noise, transient runner-failure retries) for the SAME implementation. Different implementation = different experiment = different branch with its own pre-registered `predicted_gap_post_fix`. This is the core anti-drift rule for paper_recreation: gap_to_paper IS the loss, and you minimize it by branching with predictions, not by silent code edits.
- No modification of `target_metrics.json` from any experiment branch.
- No "improvements" — only fidelity. If your experiment makes the model better than the paper, you're in the wrong project type.
- No skipping the staged hypothesis structure (architecture → loop → data → final).
- No undocumented deviations — every difference from the paper must be in the Deviation accounting section.

## 6. Audit rules summary

Phase 1 ([[experiment_format-audit|experiment_format-audit.py]]) checks: standard layout + frontmatter, `papers:` includes the project `reference_paper`, `inputs/reference_extract.md` exists, `fidelity_stage` ∈ {1,2,3,4}, `gap_closed_target_pct` ∈ [0,100], no diff against `target_metrics.json` on the experiment branch.

Phase 2 (LLM Auditor swarm) checks: hypothesis stage matches `fidelity_stage`, deviation accounting honestly engages with Method, predictions are realistic given prior gap.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[../../roles/auditor]] v2 generic harness). Concrete content checks complementing Phase 1's structure checks.

- **hypothesis-falsifiable** — `hypothesis` is stated such that the run's result can clearly contradict it ("val_loss <= 3.05 by step 4500" is falsifiable; "improves quality" is not). Specific to paper_recreation: should reference `gap_to_paper_<id>` and a numeric threshold.
- **prediction-rationale-non-generic** — `prediction_rationale` references the parent run's diagnosis (when `parent_experiments` is non-empty), specific code change, or specific paper section — NOT "I think this might work" or "based on intuition."
- **predicted-gap-reasoned** — for paper_recreation follow-ups (when `parent_gap` is set), `predicted_gap_post_fix` is reasoned in `prediction_rationale` (with back-of-envelope estimate), not pulled from thin air. Flag if `predicted_gap_post_fix` and `parent_gap` are identical (no predicted change despite running a new experiment).
- **method-actually-described** — `## Method` section names the specific code files / functions changed and the change shape, not just "modified the model." For paper_recreation: should reference recreate_details.md or specific paper sections.
- **deviation-accounting-honest** — `## Deviation accounting` lists every known deviation from the paper, including assumptions documented as `# ASSUMPTION:` in code. For follow-ups to a banned-pattern-borderline proposal: explicitly engages with the borderline flag (e.g. "this is a seed sweep but reports MEAN, not MAX").
- **runs-honest-on-failures** — `### Run <id>::Observations` section honestly engages with prediction failures rather than rationalizing them. Pattern-match for sycophancy: phrases like "essentially correct," "close enough in spirit," "captures the trend if not the magnitude" without numerical justification are red flags.
- **prediction-audit-table-present-on-completion** — for analyzed runs, the `### Run` entry MUST include a `**Prediction audit**:` table comparing pre-registered predictions to actuals. Phase 1 may not enforce this; you flag if absent.
- **fidelity-stage-matches-hypothesis** — `fidelity_stage` (1=arch, 2=loop, 3=data, 4=final-number) matches what the hypothesis is actually testing. A "we predict gap reduces 50%" hypothesis is fidelity_stage 3 (close most of residual), not 4 (hit tolerance).
- **followups-not-banned-wiggles** — `## Follow-ups` (when populated) doesn't suggest experiments that violate the project's banned_experiments list. The CRITICAL banned-pattern-semantic-match elevation per `roles/auditor.md` applies here.
- **target-metrics-untouched** — for paper_recreation, the experiment branch must NOT diff `target_metrics.json`. Phase 1 may not catch (it audits the artifact in isolation); you check by reading and confirming nothing in the branch's diff hits `target_metrics.json`.

## CHANGELOG

- **v1** (2026-04-17) — initial copy from workspace template.
- **v1.1** (2026-04-18) — added optional `additional_requirements: [pkg]` frontmatter field; runner installs these into the project venv pre-dispatch.
- **v1.2** (2026-04-19) — clarified that `fidelity_stage`, `gap_closed_target_pct`, `prior_gap`, `predicted_gap_post_fix`, `parent_gap` are MEANINGFUL fields (not placeholders); added explicit ban on "iterating-on-same-branch by tweaking code between Runs" — that's drift, not iteration; aligned with `roles/re_researchengineer.md` v3 ("paper_recreation IS ml_training with a known target").
