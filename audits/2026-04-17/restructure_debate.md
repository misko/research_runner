# 4-Component Restructure Debate — Synthesis

**Date**: 2026-04-17
**Target**: Proposed split of workspace into 4 modules (kernel/lab/library/engine) per `/tmp/restructure_proposal.md`.
**Method**: 7 adversarial agents, distinct angles, single round.

---

## Vote tally

| # | Angle | Verdict |
|---|-------|---------|
| 1 | YAGNI / don't restructure | **REJECT** entirely; build §13 regen first; this is the second restructure debate today |
| 2 | Separate repos advocate | **APPROVE** the 4 modules but as **separate repos** with semver, JSON schemas as wire format, paired audit scripts as exported APIs |
| 3 | Coupling/dependency analyst | **The unidirectional claim is a misleading simplification.** Lists 8 hidden cross-module dependencies. Either redraw with audit as 5th cross-cutting layer + 4 interface fixes (multi-week), or admit the dep graph is not a DAG |
| 4 | Naming / UX critic | **REJECT proposed names.** Adopt `spec/ projects/ papers/ runner/` (entity-nouns the spec already uses, no metaphor debt, wikilinks unchanged). Add `README.md` at workspace root. Defensible only if §13 lands first. |
| 5 | Boundary skeptic | **Inherently fuzzy on chosen axis.** Catalogs 9 leaky boundaries. Either recut by *contract layer* (schema/instance) or accept ~6 explicit coupling annotations and stop pretending the graph is a DAG |
| 6 | Structural alternative | Proposed phase-based axis (design/runtime/archive). **Verdict: hybrid leaning artifact-type.** Do Phase 0 now (already done); defer bigger cut until §13 |
| 7 | Kernel-coherence skeptic | **ELIMINATE (0) Kernel.** It's a category mistake bundling axioms + vocabulary + ledgers + runtime + scaffolding. Three modules + workspace root + `tools/` + distributed `_templates/` |

---

## Convergent findings (4+ agents)

1. **DO NOT proceed now.** Agents 1, 4, 6 explicit; agents 2, 3, 5, 7 structurally imply (each requires preconditions not yet met). The prior modularization debate concluded "Phase 0 only, defer Phase 1 until §13 regen discipline is built and proven." This proposal is *strictly larger* than the Option B that already lost — its precondition is even more relevant.

2. **Drop the (0) Kernel.** Agent 7 most strongly; agents 5 and 6 corroborate. The "kernel" bundles 5 unrelated kinds of thing (axioms, vocabulary, ledgers, runtime mechanism, scaffolding). It exists because the proposer wanted 4-fold symmetry, not because it's a coherent module. Three modules + workspace root + `tools/` is cleaner.

3. **The unidirectional dependency diagram is wrong.** Agents 3 and 5 catalog ~6–9 cross-cutting edges the diagram hides:
   - Audit driver in (0) imports/runs scripts in (1)/(2)/(3) (runtime inverts the static "everything depends on (0)" arrow).
   - (3)→(1) via queue-spec schema dependency (Runner must parse a schema (1) owns).
   - (1)→(3) via filesystem write (Analyzer/RE write into (3)'s queue tree).
   - (0)→(2) via wikilink resolver knowing (2)'s frontmatter schema.
   - (1)→(2) via paper wikilink rename fragility.
   - (3)→(1) via project-anatomy contract (`train.py` invocation convention).
   - All→(0) via `log.md` append-only writes.
   - (0)→(1)(2)(3) via audit JSON return-format contract.

4. **Naming: adopt `spec/ projects/ papers/ runner/`** (Agent 4, compatible with Agent 7's elimination of (0)). Entity-nouns already in the spec, no metaphor breakage, no `library/` collision with project-private `library/`, wikilinks unchanged because filenames don't move. `README.md` at workspace root carries the bootstrap pointer.

---

## Disagreements

- **Repos vs dirs.** 1 of 7 (Agent 2) argues for separate repos with semver + JSON schema contracts. Argument: "single repo + dirs" gets the regen-discipline causation backwards — friction is the feature. The other 6 either explicitly reject restructuring or assume dirs.
- **Cut axis.** Agent 6 proposes phase-based (design/runtime/archive); ultimately recommends hybrid leaning artifact-type. Agent 5 says the artifact-type axis is fundamentally wrong; the real seams are *contract-layer* (schema vs instance). No clear winner.
- **RE in (1) or (3)?** None of the 7 agents picked this fight directly. Agent 5 noted RE/Runner are tightly coupled (B1 leaky boundary) but didn't favor either side. The user's original (3) and my counter-proposal of (1) is essentially undebated.

---

## Convergent shape (if we ever restructure)

- **3 modules** (not 4): drop `kernel/(0)`.
- **Names**: `spec/`, `projects/`, `papers/`, `runner/` — or keep `research_runner.md` + module dirs at workspace root.
- **`research_runner.md` stays at workspace root** (or under `spec/` with a `README.md` pointer at root for discoverability).
- **`_templates/` distributes** to consumer modules (`projects/_templates/project.md.template`, etc.).
- **Audit mechanism** code goes in `tools/audit.py`; audit *spec* stays in `research_runner.md` §9; audit *output* (`audits/`) stays at workspace root.
- **Document ~6 explicit cross-module couplings** (Agent 3's catalog) instead of pretending the graph is a DAG.
- **DEFER all of this** until §13 regen discipline is built and proven, plus first real project shipped end-to-end.

---

## What was decided

User's choice TBD. The unanimous recommendation across angles: **pause the restructure**. Implement §13 regen discipline first. Run one full regen pass against the existing 5 stale derived files. Instantiate the first project. Run the first experiment end-to-end through `local` backend + queue + audit. Then re-open with empirical data on which seams have shown stress.
