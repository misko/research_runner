---
name: research_runner-changelog
description: Append-only revision history for research_runner.md and related workspace specs. Extracted from inline CHANGELOG in v1 fifth revision.
tags: [changelog]
created: 2026-04-17
updated: 2026-04-17
---

# CHANGELOG

Append-only. Newest entries at the bottom. Each revision notes what changed and which derived files become stale.

- **v1** (2026-04-17) — initial spec.

- **v1** (2026-04-17, revised same day) — Engineer and Researcher consolidated into a single role, **RE-ResearchEngineer**. Rationale: research and implementation iterate too tightly to split (see §5 intro). The derived role file is now `roles/re_researchengineer.md`; the legacy `roles/engineer.md` from the initial revision is stale and should be removed/regenerated on the next bootstrap pass. No format_version bump because v1 has not yet been deployed against any experiment; this is a same-day in-place revision.

- **v1** (2026-04-17, second revision same day) — added §3.5 *Project anatomy and the experiment module* defining the mandatory `(train.py, baseline.py, eval.py, tests.py)` quadruple, the single-fixed-path module convention, runnable parseable goals (`metric op value [at condition]`), and the headline-must-be-a-goal-metric rule. `experiment_format.md` is now a per-project copy (forked from the workspace template at init); `project_format.md` stays workspace-canonical. Derived files `experiment_format.md` and `project_format.md` are now stale relative to this spec and must be regenerated on the next bootstrap pass.

- **v1** (2026-04-17, third revision same day) — §3.5 *The experiment module* expanded with the **interface ABC + override allowlist** pattern: `train.py` defines an ABC (or `Protocol`) listing every method it calls; `project.md::experiment_module` declares `overridable_methods` and `frozen_methods` per module path; **default for any unlisted method is frozen**; enforcement is two-layered (Auditor diff at submission time, `train.py` runtime assertion at startup). Interface extensions are a separate `iface-update/<slug>` branch reviewed by a human, not by the RE-ResearchEngineer agent. Multi-module projects use a list of `{path, interface, overridable_methods, frozen_methods}` entries. Derived files `experiment_format.md`, `project_format.md`, and `roles/auditor.md` are now further out of sync with this spec and require regeneration.

- **v1** (2026-04-17, fourth revision same day) — major expansion following adversarial audit ([[audits/2026-04-17/spec_audit]]):
  - **New Principles #9 (paired audit scripts) and #10 (format-change triggers fresh-context audit)** added to §2.
  - **§3 Hierarchy** updated: added Project Type and Paper as first-class workspace entities.
  - **§3.6 Project types**: ships four v1 types — `ml_training`, `data_generation`, `paper_recreation`, `benchmark_comparison`.
  - **§3.7 Papers**: workspace-level shared library at `papers/<hash9>-<slug>/`, content-addressable IDs, `paper_format.md` + paired audit.
  - **§3.8 Obsidian conventions**: full adoption — wikilinks, MOC pattern, append-only `log.md`, `_templates/` archetypes. Workspace = vault.
  - **§3.9 ID schemes**: hash-based for race-free concurrent allocation (papers, experiments); slug-only for projects; timestamp+hash for runs.
  - **§4 layout**: significant expansion (templates/, papers/, _templates/, log.md, tools/, queue/resumable/).
  - **§8 backends**: v1 ships `local` only; SLURM/cluster deferred to §12.
  - **§9 audit mechanism**: rewritten — two-phase (deterministic Phase 1 + LLM Auditor swarm Phase 2). Banned patterns checked by Auditor with no exception valve. Format-change fresh-context audit is load-bearing.
  - **§10 banned patterns**: confirmed hard ban; no per-experiment exception mechanism.
  - **§11 bootstrap**: expanded file list; rule that every `*_format.md` requires a paired `*_format-audit.py`.
  - **§12 deferred**: added cluster backends, multi-module, migration script schema, cross-project format coherence.
  - All previously-stale derived files are now even more out of sync. Workspace `experiment_format.md` is **removed** (each project gets its own copy from `templates/<type>/`).

- **v1** (2026-04-17, fifth revision same day) — **Phase 0 modularization** per debate synthesis ([[audits/2026-04-17/modularization_debate]]):
  - **Extracted inline CHANGELOG** to this file ([[CHANGELOG]]) at workspace root. The CHANGELOG section in `research_runner.md` becomes a one-line pointer.
  - **Moved §12 deferred items to [[backlog]]** at workspace root. §12 in `research_runner.md` becomes a one-line pointer.
  - **Collapsed §5/§6/§8 prose duplication**. Role behaviors are now normative in `[[roles/re_researchengineer]]`, `[[roles/runner]]`, `[[roles/analyzer]]`, `[[roles/auditor]]`. Queue protocol normative in `[[queue/README]]`. Backend ABC normative in `[[backends/backend_interface]]`. The corresponding spec sections become one-paragraph indexes pointing at the normative files.
  - **§4 layout updated**: allowed workspace-root files now include `CHANGELOG.md` and `backlog.md`.
  - **§11 bootstrap updated** to mention generation of `CHANGELOG.md` and `backlog.md`.
  - Spec dropped from ~50KB to ~30KB without losing content.
  - **Principle #11** ('domain-scoped source of truth') from the rejected Option B modularization proposal is **NOT** added — kept the original "research_runner.md wins" rule for what remains in this file (which now correctly reflects what's *in* this file vs what lives elsewhere).
  - **Phase 1 modularization** (concepts/ recut into 6–7 numerically-prefixed pages per the convergent audit recommendation) is deferred to [[backlog]] until §13 regen discipline is built and proven.
  - **Stale derived files affected by this revision**: the role files `roles/re_researchengineer.md`, `roles/runner.md`, `roles/analyzer.md`, `roles/auditor.md` are now load-bearing as the source of truth for role behavior — they need refresh to incorporate the v1 fourth-revision principles (#9, #10), the two-phase audit (§9), and the new file paths. `queue/README.md` and `backends/backend_interface.md` similarly need refresh to absorb operational details that were previously in research_runner.md.
