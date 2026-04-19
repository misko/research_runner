---
name: feature-index
description: Map of Content for this project's local feature catalog. Datasets, checkpoints, embeddings, and other reusable artifacts live in sibling <hash9>-<slug>/ dirs.
tags: [features, moc]
created: 2026-04-18
updated: 2026-04-18
---

# Features

Per-project catalog of inputs that aren't source code. Each feature is a `<hash9>-<slug>/` subdirectory conforming to [[../../../feature_format]].

## How features are organized

This index is hierarchical by feature_kind. Within each kind, entries are sorted by `created` (newest last). The wikilink `[[<hash9>-<slug>]]` is the canonical reference.

## By kind

### Datasets

(none yet)

### Checkpoints

(none yet)

### Preprocessed

(none yet)

### Embeddings

(none yet)

## Recently added

(none yet)

<!-- Top 10 by `created` date. Auto-maintained by /rr-add-feature and /rr-reproduce-metrics. -->

## Adding a feature

- Auto: `/rr-reproduce-metrics` scaffolds features from a paper's `feature_dependencies` field at project init.
- Manual: `/rr-add-feature <project> <source-url>` for ongoing additions.
- Backfill: `/rr-extract-features <paper-id>` re-reads an already-ingested paper to surface deps.

## Format

See [[../../../feature_format]] for the schema every `features/<hash9>-<slug>/summary.md` must satisfy. Paired audit: [[../../../feature_format-audit|feature_format-audit.py]].
