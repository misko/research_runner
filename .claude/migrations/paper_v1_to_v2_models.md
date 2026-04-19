---
migration_kind: paper_v1_to_v2_models
description: Migrate a paper summary.md from v1 (singular `model:` / `dataset:` / `training_recipe:` blocks) to v2 (`models: [...]` list). One model entry per actually-trained model in the paper.
spec_version: paper_format.md v2
created: 2026-04-17
---

# Migration prompt: paper_v1_to_v2_models

> Loaded by `/rr-migrate-schema` and dispatched to one Agent per affected paper. Substitution variables: `{{TARGET}}`, `{{FORMAT_SPEC}}`, `{{AUDIT_SCRIPT}}`, `{{RULE}}`, `{{MESSAGE}}`, `{{SUGGESTED_FIX}}`.

## Your task

You are migrating a single paper's `summary.md` from the v1 reproduction-essentials schema to v2. The v1 form has top-level singular keys (`model:`, `dataset:`, `training_recipe:`); v2 replaces them with a `models: [...]` LIST so papers that train multiple models can record each one.

## Inputs

- **Target file**: `{{TARGET}}` (the paper's `summary.md`)
- **Format spec (v2)**: `{{FORMAT_SPEC}}` — read its §2 frontmatter example for the exact v2 layout.
- **Paired audit script**: `{{AUDIT_SCRIPT}}` — re-run on `{{TARGET}}`'s parent dir to verify your fix.
- **The audit finding that triggered this migration**:
  - rule: `{{RULE}}`
  - message: `{{MESSAGE}}`
  - suggested_fix: `{{SUGGESTED_FIX}}`

## Process

### 1. Read the target file

Read `{{TARGET}}` in full. Note:
- Existing v1 keys present (any of `model`, `dataset`, `training_recipe`).
- Existing `headline_metric` block (still valid in v2 but now requires `model_id`).
- Existing `paper_kind` (must be `trained-model` for migration to apply; if it's something else, REPORT `skip` with reason).
- The `## Reproduction essentials` body section (will need restructuring to one subsection per model).

### 2. Read the paper PDF for ground truth on number-of-models

Read the sibling `paper.pdf` (use the Read tool — it handles PDFs natively). Identify EVERY trained model the paper reports a metric for. This includes:
- Ablations the authors trained themselves
- Per-task or per-output variants (e.g. one regressor per product class)
- Baselines that the authors *re-trained* (skip baselines they only cite)

If the paper has a single trained model: produce a `models:` list with one entry. If multiple: one entry per model.

**Do NOT collapse multiple models into one entry just because they share an architecture.** The point of v2 is to record them separately.

### 3. Construct the v2 frontmatter

For each model, populate:
```yaml
- id: "<short stable handle, kebab-case>"
  name: "<human-readable>"
  architecture: "<short description; if classical, say so>"
  param_count: <number or null>
  key_hyperparameters: {…}
  features: "<input representation>"
  dataset:
    name: "…"
    url: "…"  # null if not given
    split: "…"  # include any CV scheme
  training:
    optimizer: "…"
    lr: "…"  # 'n/a' for closed-form
    batch_size: "…"
    total_steps: <number or null>
    cross_validation: "…"
  evaluation:
    protocol: "…"
    metric: "…"
  results:
    - {metric: "…", value: <num>, condition: "…"}
```

Then add (or update) the `headline_metric` block with a required `model_id` field that references one of the `models[].id` values. If the existing v1 `headline_metric` was tied to a particular model, point `model_id` at that model.

### 4. Restructure the body `## Reproduction essentials` section

Replace any single-block "Model / Dataset / Training recipe" bullet list with one subsection per model:
```markdown
### <model.name> — `<model.id>` [HEADLINE if applicable]

- **Architecture**: …
- **Features**: …
- **Dataset**: …
- **Training**: …
- **Evaluation**: …
- **Results**:
  | Metric | Value | Condition |
  | --- | --- | --- |
  | … | … | … |
```

End with a "**Headline target**: …" line, "What makes this reproducible: …" paragraph, and a `See also: [[recreate_details]]` link if the file exists.

### 5. Append a re-ingest note to `## Notes`

```
- Re-ingested <YYYY-MM-DD> via /rr-migrate-schema (paper_v1_to_v2_models). Changes: migrated singular reproduction-essentials block to v2 `models[]` list with <N> model entries.
```

Bump the frontmatter `updated:` field to today.

### 6. Validate by running the paired audit

```bash
python3 {{AUDIT_SCRIPT}} --paper $(dirname {{TARGET}})
```

Parse the JSON output. Check `critical_count` and the per-finding `migration_kind` list. Expected outcome: zero `migration_kind: paper_v1_to_v2_models` entries remaining; ideally zero CRITICALs (the only acceptable residual CRITICAL is `recreate_details: [[...]] but recreate_details.md does not exist` — that's separate work).

### 7. Report back

Report a single JSON line as your final response:
```json
{"status": "pass" | "pass-with-warn" | "fail" | "skip", "target": "{{TARGET}}", "models_added": <N>, "residual_warns": <N>, "residual_criticals": <N>, "note": "<one-sentence summary>"}
```

Status definitions:
- `pass`: audit clean (zero CRITICAL, zero `paper_v1_to_v2_models` WARN)
- `pass-with-warn`: zero CRITICAL but other (non-migration) WARNs remain — acceptable for this migration
- `fail`: a CRITICAL appeared (or remained) that wasn't there before — STOP, do not commit
- `skip`: target didn't actually need migration (e.g. paper_kind != trained-model, or v1 keys absent) — explain in `note`

## Don't

- Don't change anything outside the reproduction-essentials migration scope. The Summary, Key contributions, Internal citations, etc. sections stay byte-identical (except for the `## Notes` re-ingest line and `updated:` bump).
- Don't fabricate model details. If the paper genuinely doesn't state a value, write `null` (frontmatter) or "not stated in paper" (body). The whole point of reading the PDF is to ground the migration in actual evidence.
- Don't auto-commit. Leave the diff in the working tree.
- Don't re-run the migration if `models:` is already present in the v2 form — report `skip`.
