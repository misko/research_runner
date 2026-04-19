# Modularization Debate — Synthesis

**Date**: 2026-04-17
**Target**: Proposed Option B modularization of `research_runner.md` (split into `concepts/` + treat `roles/`/`queue/`/`backends/` as normative source of truth + add Principle #11 "domain-scoped source of truth").
**Method**: 7 adversarial agents in parallel, each from a distinct angle. Single round (no Round 2 needed — synthesis was clear).

---

## Vote tally

| # | Angle | Verdict | Recommendation |
|---|-------|---------|----------------|
| 1 | Minimalist (YAGNI) | **REJECT** | Ship monolith; spend budget on the 7 BLOCKERs from `spec_audit.md` |
| 2 | Bootstrap-purist | **REJECT** | Monolith, OR Option C with explicit bootstrap-rule rewrite + memory update. No middle ground. |
| 3 | Maintenance/long-term | **REJECT** | Implement §13 regen discipline FIRST. CHANGELOG: 4 revisions × 0 regenerations. Empirical regen frequency = 0. |
| 4 | Karpathy-pure | **ADOPT C, NOT B** | research_runner.md = ~200-word MOC; principles become a concept page. Half-measures violate the wiki pattern. |
| 5 | Reader-first / UX | **B is 6/10** | Recut to 7 numerically-prefixed pages in pedagogical reading order. |
| 6 | Domain-ownership skeptic | **REJECT Principle #11** | "Domain-scoped + default fallback" is undefined for 5 cross-cutting concerns. Use explicit per-topic precedence chains. |
| 7 | Information-architecture formalist | **Recut to 6 pages + MOC** | Specific merges/splits/deletions; net −5 standalone files vs proposed 12. |

5 of 7 reject Option B as written. The 2 that don't (4, 7) want a *different* split.

---

## Convergent recommendations across rejecting agents

### Strong convergence (acknowledged by ≥4 agents)

1. **Drop §5/§6/§8 prose duplication unconditionally.** This is the one real duplication risk. Replace with one-paragraph + wikilinks to existing `roles/*.md`, `queue/README.md`, `backends/backend_interface.md`. No new files needed. Saves ~8KB. (Agents 1, 2, 3, 5, 7.)
2. **Extract `CHANGELOG.md`.** Pure win — current inline CHANGELOG is at 14 lines and growing. Spec frontmatter just carries `format_version`. (Agents 1, 2, 3, 5, 7.)
3. **Reject Principle #11 as written.** "Domain-scoped" + "default fallback" is undefined for cross-cutting concerns (audit, hierarchy, banned patterns, IDs all touch multiple domains). Either keep "research_runner.md wins, period" or write explicit per-topic precedence chains backed by an audit script. (Agents 2, 3, 6.)
4. **§13 regen discipline must be built and proven first.** The CHANGELOG records 4 same-day revisions × 0 derived-file regenerations. Empirical regen frequency = 0. Adding 12 more files multiplies a problem we cannot currently sustain at 5 files. (Agents 1, 2, 3.)

### Convergent recut (if/when modularization happens)

Agents 5 and 7 independently arrived at very similar smaller cuts:

- **Merge** `hierarchy` + `id-schemes` (same ontology viewed twice — IDs are the addressing of the hierarchy).
- **Merge** `filesystem-layout` + `obsidian-conventions` (both define where files go and how they're named).
- **Absorb** `banned-patterns` into `project_format.md` (the list IS the schema field).
- **Absorb** `heartbeat-protocol` into `roles/runner.md` (1KB tightly coupled to Runner liveness).
- **Delete** `project-types.md` (use `templates/index.md` MOC; types already self-document).
- **Delete** `papers.md` (use `papers/index.md`; papers/ is already a complete subsystem).
- **Move** `deferred` → `backlog.md` at workspace root (it's a backlog, not a concept).
- **Split** `audit-mechanism` into `audit-phases.md` + `format-change-protocol.md` (different readers, different lifecycles; #10 is the most-cited rule and deserves its own wikilink).
- **Split** `project-anatomy` into `project-anatomy.md` + `experiment-module-contract.md` (different lifecycle moments).

Net: **6–7 concept pages + MOC**, not 12. Numeric prefixes (`01-...`, `02-...`) preserve pedagogical reading order — agent 5's key insight that alphabetical `concepts/` destroys the teaching sequence.

---

## Cross-cutting concerns that defeat Principle #11 (per agent 6)

1. **Audit semantics** apply to every artifact; `audit-mechanism.md` and `papers/paper_format.md` both legitimately claim ownership.
2. **Hierarchy** is foundational vocabulary referenced by every role/format/concept page.
3. **Banned patterns** live in three places (workspace defaults, `project_format.md`, type-specific `templates/<type>/project_format.md`).
4. **The 10 principles** in `research_runner.md` govern every domain by design — "principles win" inverts "domain wins."
5. **ID schemes** are referenced normatively by paper, experiment, and run formats — three "domains" overlap.

A defensible Principle #11 would require explicit per-topic precedence chains + a paired `concepts_precedence-audit.py` script. That rigor is unachievable for an LLM-curated workspace at this iteration speed.

---

## Phased proposal (agreed direction)

**Phase 0 — do now, low risk, no rule changes:**
- Extract `CHANGELOG.md` at workspace root.
- Move §12 deferred items to `backlog.md` at workspace root.
- Collapse §5/§6/§8 prose duplication (one-paragraph + wikilink each).
- Update §4 layout to include the two new root files; update workspace-root-allowed list.
- Update §11 bootstrap to reference the moved files.
- **Do not** add Principle #11. **Do not** create `concepts/`. **Do not** rewrite the bootstrap rule.
- Result: spec drops ~50KB → ~30KB. No new directories. No new principle. No bootstrap-rule change.

**Phase 1 — defer until §13 regen discipline is built and proven:**
- Implement §13 (regen command + `derived_from_spec_hash` frontmatter + CI on wikilink resolution + spec-vs-derived diff).
- Run one full regen pass. Confirm the 5 currently-stale derived files actually get refreshed.
- Only then revisit modularization.

**Phase 2 — if modularization happens (later):**
- Apply the convergent recut (6–7 pages with numeric prefixes), not the original 12-page proposal.
- Replace #11 with explicit per-topic precedence (agent 6's structural fix).
- Rewrite §0 + §11 explicitly. Update saved bootstrap memory.

---

## What was decided

User chose: **Phase 0 only**, this turn.
Phase 1 (§13 regen) and Phase 2 (concepts/ recut) are deferred without commitment.
