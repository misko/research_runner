---
description: Re-read an already-ingested paper's PDF with a feature-extraction lens, populate `feature_dependencies` in summary.md. For papers ingested before /rr-ingest-paper Step 6.6 existed, or to backfill missed features.
argument-hint: <paper-id> [--scaffold-projects] [--lens "<text>"]
---

You are backfilling `feature_dependencies` on an existing paper. Per [[feature_format]] + [[paper_format]] v2 + Step 6.6 of [[/rr-ingest-paper]]. Per Principle #1 (fresh context), no memory.

User invoked: `/rr-extract-features $ARGUMENTS`

Parse arguments:
- `<paper-id>` — `<hash9>-<slug>` of an existing paper.
- `--scaffold-projects` — after extracting, ALSO scaffold features into every project listed in `summary.md::projects` (uses `/rr-reproduce-metrics` Step C.1 logic). Default: just extract; scaffolding happens lazily on the next reproduce.
- `--lens "<text>"` — focuses the PDF re-read (e.g. `--lens "datasets only, ignore checkpoints"`). Logged to summary.md::Notes.

## Inputs you must read

1. `papers/<paper-id>/summary.md` — the existing paper page.
2. `papers/<paper-id>/paper.pdf` — MANDATORY re-read with feature-extraction lens (Principle #1).
3. `feature_format.md` — for the dependency entry schema.
4. `papers/paper_format.md` — for the `feature_dependencies` frontmatter schema.

## Process

### 1. Mandatory PDF re-read with feature lens

Open `papers/<paper-id>/paper.pdf` with the Read tool. Walk Methods + Experiments + Datasets + Acknowledgments + References sections. Identify EVERY external artifact the paper depends on (see [[/rr-ingest-paper]] Step 6.6 for the taxonomy: datasets, checkpoints, embeddings, lookup tables, code repositories with required data).

Apply `--lens` if given.

### 2. Build `feature_dependencies` list

For each artifact:
```yaml
- kind: dataset                                              # dataset | checkpoint | preprocessed | embedding | other
  source_url: "<URL — release page, repo, paper-supplementary archive, etc.>"
  version: "<release tag, commit SHA, or YYYY-MM-DD retrieval date>"
  brief_purpose: "<one-line what's in it + why the paper needs it>"
  cited_in: "<paper section / table / figure where it's introduced>"
  license: "<SPDX or 'see source' or 'unknown'>"
```

If the paper genuinely has no external artifacts (rare for trained-model papers; plausible for theory): `feature_dependencies: []` — explicitly empty, NOT missing.

### 3. Back-write to summary.md (enrichment, not replacement)

Read existing `summary.md`. If `feature_dependencies:` already present in frontmatter:
- Compare your new list to the existing one.
- If extending: merge (dedup by `(source_url, version)` tuple). Append new entries.
- If correcting: log diff in `## Notes` re-extract entry; replace.
- Don't silently overwrite — preserve previous entries and explain in the Notes log line.

If absent: add it cleanly.

Also add/update the `## Required features` body section per [[/rr-ingest-paper]] Step 6.6.

Bump `updated:` to today. Append to `## Notes`:
```
- Feature deps re-extracted <YYYY-MM-DD> via /rr-extract-features (lens: <text or "general">). Found <N> dependencies (<added>/<updated>/<unchanged>).
```

### 4. Re-run paper audit

```bash
python3 papers/paper_format-audit.py --paper papers/<paper-id>
```

Verify the new `feature_dependencies` block parses cleanly per [[paper_format]] schema.

### 5. (Optional) Scaffold into projects

If `--scaffold-projects` was passed:

For each project in `summary.md::projects` (resolve wikilinks → project paths):
- Invoke the equivalent of `/rr-reproduce-metrics` Step C.1 inline: for each feature dep, compute hash9, scaffold if missing, auto-fetch if requested.
- Append to that project's log: `## [YYYY-MM-DD] features-backfill | <N> features from [[<paper-id>]]`.

### 6. Append to workspace log

```
## [YYYY-MM-DD] feature-extract | <paper-id> | <N> dependencies extracted | scaffolded: <project-list or "none">
```

## Output

```
extracted feature dependencies for [[<paper-id>]]:
  total:        <N>
  added:        <added>
  updated:      <updated>
  unchanged:    <unchanged>
  scaffolded:   <project-list or "none — pass --scaffold-projects to scaffold">
```

## Failure modes to avoid

- **Don't extract synthetic / paper-internal artifacts** — only EXTERNAL deps that an experiment loads. If the paper introduces a new dataset that they release alongside, that's external (capture it). If they describe a synthetic data generator that runs as part of their pipeline, that's code, not a feature.
- **Don't fabricate version strings** — if the paper doesn't say which release of a dataset they use, use `version: "as-of-paper-publication-<year>"` and flag in `cited_in`. Don't invent a version tag.
- **Don't blow away existing `feature_dependencies`** — always merge / log diff. The existing list might have been hand-curated.
- **Don't skip the audit** — Step 4 is mandatory. New `feature_dependencies` entries that don't parse cleanly will silently break `/rr-reproduce-metrics`.
