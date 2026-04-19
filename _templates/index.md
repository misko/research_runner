---
name: page-archetype-templates
description: Workspace-level page archetype templates. Agents copy from here when creating new pages of a known type.
tags: [templates, moc]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# Page Archetype Templates

Workspace-level templates for the page types the agents create. Inspired by Karpathy/AgriciDaniel's `entity / concept / source / question / comparison` set, adapted to research_runner's domain.

## Archetypes

- [[paper.md.template|paper]] — a workspace paper page (`papers/<hash9>-<slug>/summary.md`). Master copy lives at [[../papers/_templates/paper.md.template]]; this one is a convenience copy for ad-hoc use.
- [[project.md.template|project]] — a project's `project.md` (root of project repo). Mostly superseded by `templates/<type>/project.md.template` for type-specific scaffolds.
- [[experiment-summary.md.template|experiment-summary]] — an experiment's `summary.md`. Mostly superseded by `templates/<type>/` (each type has its own); this is the union baseline.
- [[audit-finding.md.template|audit-finding]] — a single audit finding entry (`audits/<date>/...`).
- [[frontier.md.template|frontier]] — a project's `current_frontier.md`.
- [[proposal.md.template|proposal]] — a `proposals/<id>-<slug>.md` for an idea pre-promotion to an experiment.

## Convention

Templates use `<PLACEHOLDER>` syntax (angle brackets, ALL_CAPS) for fields the agent must fill. Empty list values use `[]`. Empty string values use `""`.

## Maintenance

When a `*_format.md` changes (Principle #10), the corresponding archetype here may need an update. The format-change audit should flag any drift between archetype and format.
