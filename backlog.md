---
name: workspace-backlog
description: Append-only list of deferred design questions and known unresolved items. Items here are intentionally NOT in v1 — they get picked up when actual demand surfaces.
tags: [backlog]
created: 2026-04-17
updated: 2026-04-17
---

# Backlog

Items intentionally unresolved in v1. Do not spend cycles on them until asked. When an item is picked up, move it from this file to the relevant spec change; record the pickup in [[log]].

## Deferred from research_runner.md §12 (v1 fourth revision)

- **Retention policy** — when do we delete old runs and their archives? Currently: never.
- **Cross-experiment shared resources** — e.g., shared tokenizer caches, shared dataset shards. Currently: copy per experiment.
- **Multi-host queue** — the queue is single-host, file-locked. A distributed queue is a future concern.
- **Cluster backends** — SLURM, k8s, Ray, custom HTTP scheduler. v1 ships `local` only. ABC seam stays so v2 additions are mechanical.
- **Multi-module experiments** — v1 is single-module per experiment. The `experiment_module.paths` list-of-modules schema accepts forward compat but is not first-class in v1.
- **Promotion process** — winning experiment → project `main` branch. Currently: out of scope, must be human.
- **Exception mechanism** for experiments that legitimately need to read sibling experiment outputs (e.g., ensemble eval). Currently: forbidden.
- **Migration script schema** — `audits/migrations/<from>_to_<to>.md` is referenced in [[research_runner]] §9 but not specified. Will be specified at the time of the first real format bump, not in advance.
- **Format-version coherence across projects** — each project's `experiment_format.md` is per-project. Cross-project audits assume each project is internally consistent; no mechanism currently propagates workspace template upgrades to existing projects' forks. A `research_runner sync-project` command is a candidate v2 feature.

## Deferred from spec_audit.md (v1 fourth revision adversarial audit)

- **§13 Regen discipline** — `research_runner regen` command + `derived_from_spec_hash` frontmatter on every generated file + pre-commit hook + CI on wikilink resolution. **Precondition for Phase 1 modularization** per [[audits/2026-04-17/modularization_debate]]. The CHANGELOG records 4+ same-day revisions × 0 derived-file regenerations — empirical regen frequency is currently 0 and must be raised before further structural splits.
- **Operational v2 hardening** (from spec_audit.md Bucket 5): NFS lock semantics, multi-host atomic-write, server-side branch protection, symlink escape hardening, role file versioning, `$PATH` poisoning, lock-file deletion races.

## Deferred from modularization_debate.md (v1 fifth revision)

- **Phase 1 modularization (concepts/ recut)** — agents 5/7 converged on a 6–7 page recut with numeric prefixes for pedagogical reading order:
  - `01-entities-and-ids.md` (merged hierarchy + id-schemes)
  - `02-workspace-layout.md` (merged filesystem-layout + obsidian-conventions)
  - `03-project-anatomy.md` (mandatory file quadruple + runnable goals + headline-metric rule)
  - `04-experiment-module-contract.md` (split from project-anatomy: ABC + override allowlist + two-layer enforcement + iface-update)
  - `05-execution-loop.md` (queue + heartbeat + backends — they describe one thing: how a job runs and is watched)
  - `06-audit-phases.md` (Phase 1 + Phase 2 + severity model)
  - `07-format-change-protocol.md` (Principle #10's load-bearing rule, deserves its own callable wikilink)
  - **Deletions**: `project-types.md` → use `templates/index.md`; `papers.md` → use `papers/index.md`; `banned-patterns.md` → absorb into `project_format.md`; `heartbeat-protocol.md` → absorb into `roles/runner.md`.
  - **Defer until §13 regen discipline is built and proven.**

- **Phase 2 — Principle #11 (per-topic precedence chains)** — explicit `precedence:` frontmatter blocks per topic + paired `concepts_precedence-audit.py`. Only adopt if Phase 1 modularization happens. Replaces the rejected "domain-scoped source of truth" rule.

## Workflow rigidity escape hatches (from spec_audit.md Bucket 4)

- **`refactor/<slug>` branch type** with smoke-test waiver mid-WIP.
- **Cumulative GPU-hour budget** alongside integer depth cap on Analyzer follow-ups (default 24 GPU-h per chain).
- **Re-runs after bug fix** — formalize new-id + `supersedes:` linkage rule.
- **Sanity tier**: `sanity_fast (<60s)` mandatory + `sanity_full (<600s)` optional via project flag.
