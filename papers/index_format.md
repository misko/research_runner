---
name: index_format
description: Contract for papers/index.md — workspace-level Map of Content for the paper library. Surfaces per-paper reproduction status aggregated from each paper's `reproductions[]` field.
tags: [format, papers, moc, index]
format_version: v1
created: 2026-04-19
updated: 2026-04-19
---

# index_format (papers/index.md)

> Paired audit: [[index_format-audit|index_format-audit.py]] (Principle #9 of [[../research_runner]]).

This file defines the schema for `papers/index.md`. Per Principle #9, any agent reading this file MUST verify `index_format-audit.py` exists alongside; if missing, treat this format as untrusted and refuse to act on it.

## 1. Why papers/index.md needs a format

The paper library is a workspace-shared resource. `papers/index.md` is the canonical entry point — it lists every ingested paper (organized by topic), recently-ingested papers, orphans (no inbound references), and (new in v1) **reproduction status** aggregated from each paper's `reproductions[]` field.

Without a format, the index drifts (sections rename, paper entries duplicate, orphan tracking dies). With a format + paired audit + auto-maintained reproduction-status section, the index stays consistent with the underlying papers.

## 2. Mandatory frontmatter

```yaml
---
name: papers-index
description: Hierarchical Map of Content for the workspace paper library. By topic, then chronological backstop. Reproduction status aggregated from each paper's reproductions[].
tags: [papers, moc]
format_version: v1
created: <YYYY-MM-DD>
updated: <YYYY-MM-DD>
---
```

Required keys: `name`, `description`, `tags`, `format_version`, `created`, `updated`.

`name: papers-index` is fixed (the file's identity).

## 3. Mandatory body sections (in order)

1. **Heading + intro paragraph** — explains what the paper library is + how IDs work (`<hash9>-<slug>`)
2. **`## How papers are organized`** — explains the topic + chronological organization convention
3. **`## Topics`** — hierarchical list of papers grouped by topic (`### <Topic Name>`). Each paper as one line: `- [[<hash9>-<slug>]] (Author Year) — <one-line summary>`. Topics are open-ended; add new ones as needed.
4. **`## Reproduction status`** — auto-maintained table (NEW in v1). One row per paper that has any `reproductions[]` entries. Columns: Paper | By project | Reproduced (X/Y models) | Headline gap | Last updated. The "X/Y" counts entries with `status: reproduced` over total entries for that paper; "Headline gap" is the gap from the entry whose `model_id` matches the paper's `headline_metric.model_id` (or `--` if none exists).
5. **`## Recently ingested`** — chronological list of last-N ingested papers (top 10 by `created` date). Auto-maintained on ingest.
6. **`## Orphans (no inbound references)`** — list of paper hash9-slugs with no `projects:` field entries AND no incoming `cited_by_internal:` references. Auto-maintained by the audit.
7. **`## Format`** — pointer to this format spec + the paired audit.
8. **`## Ingesting a paper`** — pointer to the procedure (in `research_runner.md §3.7`).

Sections 4 and 6 are AUTO-MAINTAINED — `/rr-audit --fix` (or `/rr-analyze-run` Step 7.5 for incremental updates) regenerates them from the underlying paper data. Sections 1, 2, 3, 5, 7, 8 are human-curated (for now; future: 5 could be auto-maintained too).

## 4. Format of the `## Reproduction status` table

```markdown
## Reproduction status

| Paper | By project | Reproduced | Headline gap | Last updated |
| --- | --- | --- | --- | --- |
| [[<hash9>-<slug>]] | [[<project-slug>]] | <X>/<Y> | <gap> (within ±<tolerance>) ✓ \| <gap> (exceeds) ✗ \| -- | <YYYY-MM-DD> |
```

For papers with NO `reproductions[]` entries: omit the row entirely (don't show empty rows).

For papers with entries but `headline_metric.model_id` doesn't match any reproduction's `model_id` (rare): "Headline gap" column = `--`.

If multiple `by_project` values exist for the same paper (multiple projects reproduced it): emit multiple rows.

## 5. Wikilink discipline

Per [[paper_format]] §3 — bare basenames (`[[<hash9>-<slug>]]` for papers, `[[<project-slug>]]` for projects). No relative paths in this index file.

## 6. Audit rules summary

Phase 1 (`index_format-audit.py`) checks:

- Required frontmatter keys present.
- All required body sections present in order.
- Each paper wikilink in `## Topics` resolves to an existing `papers/<hash9>-<slug>/` dir.
- Each paper wikilink in `## Reproduction status` resolves AND that paper has at least one `reproductions[]` entry (else the row shouldn't exist).
- Each paper in `## Orphans` has zero `projects:` entries AND zero `cited_by_internal:` entries (verified by reading the paper's summary.md).
- The `## Reproduction status` table is consistent with the per-paper `reproductions[]` data (counts match, gaps match, status symbols match within_tolerance).

Phase 1 emits `migration_kind: papers_index_v0_to_v1` for any free-form index that doesn't match the v1 structure (used by `/rr-audit --fix` to migrate).

Phase 2 (LLM Auditor swarm) — see `## Semantic audit checks` below.

## Semantic audit checks

These are the per-format Phase 2 checks (per [[../roles/auditor]] v2 generic harness):

- **topic-organization-meaningful** — `## Topics` headings reflect actual research areas (e.g. "Catalysis & ML-for-Science"), not generic categories ("Misc", "Other"). Papers should be slotted under the topic that best matches their primary contribution.
- **summaries-non-generic** — each paper's one-line summary in `## Topics` actually describes that paper, not boilerplate ("This paper introduces a method...").
- **orphan-list-current** — papers in `## Orphans` should genuinely have zero inbound references at the time the audit ran. Phase 1 checks the data; you check the section is freshly regenerated, not stale.
- **recent-list-fresh** — `## Recently ingested` is sorted newest-first and contains only papers from a reasonable recency window (e.g. last 30 days, or top 10).
- **reproduction-status-not-stale** — for each row in `## Reproduction status`, the `Last updated` date should be recent (within last few days) OR the underlying paper's `reproductions[].last_updated` should match. Stale rows suggest `/rr-analyze-run` Step 7.5 isn't regenerating the index — flag.

## 7. Format change policy

Same as other formats: bump version, add CHANGELOG entry, update paired audit script, register a `papers_index_v<N>_to_v<N+1>_<change>` migration kind, fan out via `/rr-audit --fix`.

## CHANGELOG

- **v1** (2026-04-19) — initial spec. Promotes `papers/index.md` from free-form prose to a structured Map of Content with auto-maintained `## Reproduction status` (aggregated from each paper's `reproductions[]` per `paper_format.md` v3) and `## Orphans` sections. Free-form predecessors get `migration_kind: papers_index_v0_to_v1` for migration via `/rr-audit --fix`.
