---
migration_kind: papers_index_v0_to_v1
description: Migrate papers/index.md from free-form prose to v1 structured format. Adds frontmatter (if missing), required body sections in order, auto-maintained ## Reproduction status table, and ## Orphans section.
spec_version: papers/index_format.md v1
created: 2026-04-19
---

# Migration prompt: papers_index_v0_to_v1

> Loaded by `/rr-audit --fix` and dispatched to ONE Fixer subagent (papers/index.md is a single artifact, not per-paper). Substitution variables: `{{TARGET}}` (= `papers/index.md`), `{{FORMAT_SPEC}}` (= `papers/index_format.md`), `{{AUDIT_SCRIPT}}` (= `papers/index_format-audit.py`), `{{RULE}}`, `{{MESSAGE}}`, `{{SUGGESTED_FIX}}`.

## Your task

You are migrating `{{TARGET}}` to conform to `{{FORMAT_SPEC}}` v1. The file is currently free-form (or missing required sections). You must add the missing structured sections WITHOUT discarding existing content (preserve topic organization, paper wikilinks, recently-ingested entries).

## Inputs to read

1. `{{TARGET}}` — the existing index file (read in full)
2. `{{FORMAT_SPEC}}` — the v1 contract (read §3 for required body sections)
3. `{{AUDIT_SCRIPT}}` — the paired audit (verify it exists per Principle #9; if missing, REFUSE)
4. The audit finding that triggered this migration:
   - rule: `{{RULE}}`
   - message: `{{MESSAGE}}`
   - suggested_fix: `{{SUGGESTED_FIX}}`
5. **For each paper dir under `papers/<hash9>-<slug>/`** — read its `summary.md` to extract:
   - The `reproductions:` field (used to populate ## Reproduction status table)
   - The `projects:` field (used to identify orphans)
   - The `cited_by_internal:` field (also used for orphan detection)
   - The `created:` date (used for ## Recently ingested ordering)

## Process

### 1. Read existing `{{TARGET}}`

Note what's already present (frontmatter? Topics section? etc.). The migration MUST be enrichment, not replacement: preserve all existing topic groupings, paper wikilinks, and human-curated content.

### 2. Add/update frontmatter per index_format.md §2

If frontmatter exists with the right keys: leave it; just bump `updated:` to today and add `format_version: v1` if missing.
If frontmatter is missing or incomplete: write a new frontmatter block per the §2 example.

### 3. Ensure required body sections in order per index_format.md §3

The required order:
1. Heading + intro
2. `## How papers are organized`
3. `## Topics`
4. `## Reproduction status` (NEW in v1 — populate from per-paper data, see Step 4)
5. `## Recently ingested`
6. `## Orphans (no inbound references)` (populate from per-paper data, see Step 5)
7. `## Format`
8. `## Ingesting a paper`

If any section is missing: add it. If sections are out of order: reorder. Do NOT delete existing content — relocate it under the appropriate section if it's misfiled.

### 4. Populate `## Reproduction status` from per-paper `reproductions[]`

Walk each `papers/<hash9>-<slug>/summary.md`. For each that has a non-empty `reproductions:` list, emit one row per `(by_project, model_id)` entry. Format per index_format.md §4:

```markdown
## Reproduction status

| Paper | By project | Reproduced | Headline gap | Last updated |
| --- | --- | --- | --- | --- |
| [[<hash9>-<slug>]] | [[<by_project>]] | <reproduced_count>/<total_count> | <headline_gap> (within ±<tolerance>) ✓ | <last_updated> |
```

Where:
- `<reproduced_count>` = count of `reproductions[]` entries with `status: reproduced` for this `(paper, by_project)` pair
- `<total_count>` = total count of entries for this `(paper, by_project)` pair
- `<headline_gap>` = the `gap` from the entry whose `model_id` matches that paper's `headline_metric.model_id` (if no match: `--`)
- Symbol: `✓` if the headline entry's `within_tolerance: true`, `✗` if false, `--` if no headline entry

If a paper has NO reproductions: omit it from this table entirely.

If no papers have reproductions: the section reads `## Reproduction status\n\n_(no reproduction attempts yet)_`.

### 5. Populate `## Orphans (no inbound references)`

Walk each paper's summary.md. A paper is an orphan if BOTH:
- `projects: []` (no project references it)
- `cited_by_internal: []` (no other paper in the library cites it)

List orphans as bullet wikilinks. If none: `_None._`.

### 6. Verify `## Recently ingested` is sorted newest-first

Read each paper's `created:` field. Top 10 by date, newest first, formatted as:
```
- <YYYY-MM-DD> — [[<hash9>-<slug>]] (Author Year)
```

If the existing section already has this content roughly right, just verify; don't rewrite for cosmetic order changes.

### 7. Validate by re-running the paired audit

```bash
python3 {{AUDIT_SCRIPT}} {{TARGET}}
```

Expected: zero CRITICAL findings; zero `migration_kind: papers_index_v0_to_v1` recommendations.

### 8. Report back

Report a single JSON line as your final response:
```json
{"status": "pass" | "pass-with-warn" | "fail" | "skip", "target": "{{TARGET}}", "sections_added": <N>, "papers_in_reproduction_status": <N>, "orphans_found": <N>, "residual_warns": <N>, "residual_criticals": <N>, "note": "<one-sentence summary>"}
```

## Don't

- Don't discard human-curated content (Topics, intro paragraphs).
- Don't fabricate reproductions data — read it from the per-paper summary.md `reproductions:` field. If a paper has no entries, the row is omitted.
- Don't auto-commit. Leave the diff in the working tree.
- Don't add the `## Reproduction status` table with placeholder rows — empty section reads `_(no reproduction attempts yet)_` and that's correct.
