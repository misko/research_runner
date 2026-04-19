---
name: project-type-templates
description: Map of Content for project-type templates. Pick the type that matches your research mode at project init.
tags: [templates, moc]
created: 2026-04-17
updated: 2026-04-17
derived_from_spec_hash: "a83fdb6c0bd3797f"
---

# Project Type Templates

This directory ships one template per project type. To start a new project:

```
research_runner init-project <slug> --type <type>
```

The init copies `templates/<type>/` into a new project repo, then asks you to fill in `project.md` body.

## v1 types

- [[ml_training/README|ml_training]] — train models. Experiment unit = a hypothesis on architecture/optim/data. Headline = val_loss / accuracy.
- [[data_generation/README|data_generation]] — produce annotated datasets. Experiment unit = an annotation pass or dataset release. Headline = dataset size × quality.
- [[paper_recreation/README|paper_recreation]] — reproduce a published method. Experiment unit = a fidelity stage. Headline = gap-to-paper-number.
- [[benchmark_comparison/README|benchmark_comparison]] — compare N models × M datasets. Experiment unit = adapter or sweep run. Headline = aggregate score.

## What's in each template

Required per template (per [[research_runner]] §3.6):

- `README.md` — when to pick this type
- `project.md.template` — frontmatter scaffold
- `project_format.md` — type-specific extension of workspace [[project_format]]
- `experiment_format.md` — type-specific (project copies this at init)
- `experiment_format-audit.py` — paired deterministic audit (Principle #9)
- `skeleton/` — framework files the project gets at init

## Adding a new project type

A new type is a workspace-level change (Principle #10): create `templates/<new_type>/` with all required files including `experiment_format-audit.py`. A fresh-context Auditor runs against the new template before any project may instantiate it.
