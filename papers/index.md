---
name: papers-index
description: Hierarchical Map of Content for the workspace paper library. By topic, then chronological backstop.
tags: [papers, moc]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "70459c106dfb3b95"
---

# Papers

Workspace-level shared paper library. Per [[research_runner]] §3.7, papers are first-class workspace entities, content-addressable by `<hash9>-<slug>` where `hash9 = sha256(title + first_author + year)[:9]`.

## How papers are organized

This index is hierarchical by topic. Within each topic, papers are listed in roughly chronological order (year). The wikilink `[[<hash9>-<slug>]]` is the canonical reference; the slug is human-friendly.

## Topics

### Catalysis & ML-for-Science
- [[d82afb989-open-catalyst-experiments-2024-ocx24]] (Abed et al. 2024) — paired ~685M DFT calcs + 441 zero-gap electrolysis tests for CO₂R/HER; Pt independently rediscovered via computational Sabatier volcano

## Recently ingested

- 2026-04-17 — [[d82afb989-open-catalyst-experiments-2024-ocx24]] (Abed et al. 2024)

<!-- Top 10 by `created` date in frontmatter. Auto-maintained by the RE-ResearchEngineer on ingest. -->

## Orphans (no inbound references)

_None._

<!-- Papers with no project or paper referencing back. WARN-level audit finding (orphans are normal early in a topic). -->

## Format

See [[paper_format]] for the schema every `papers/<hash9>-<slug>/summary.md` must satisfy. Paired deterministic audit: [[paper_format-audit|paper_format-audit.py]].

## Ingesting a paper

See [[research_runner]] §3.7 "Ingesting a paper" for the procedure.
