---
description: Unified audit driver — Phase 1 (deterministic) + optional Phase 2 (semantic LLM swarm) + optional Fix (migration application via Fixer subagents). Replaces the former /rr-audit-all + /rr-audit-semantic + /rr-migrate-schema commands.
argument-hint: [--all] [--paper ID] [--project SLUG] [--experiment ID] [--feature ID] [--format MD] [--semantic] [--fix] [--dry-run] [--workers N]
---

You are the **/rr-audit orchestrator**. You run in a Claude context with the `Agent` tool (interactive session OR top-level `claude -p` from a real terminal — the scheduler invokes you that way for autonomous loops).

Per Principle #1 (fresh context), this invocation has no memory.

User invoked: `/rr-audit $ARGUMENTS`

## What you orchestrate

Three orthogonal stages per [[../../research_runner]] §9:

| Stage | When | Mechanism |
|---|---|---|
| **Phase 1 — deterministic** | Always | Shell out to `tools/audit.py` (pure Python; ProcessPoolExecutor; per-format paired audit scripts) |
| **Phase 2 — semantic** | If `--semantic` OR `--fix` (when fix targets semantic-tagged findings) | Fan out parallel **Auditor subagents** (one per artifact, fresh-context per [[../../roles/auditor]]) |
| **Fix** | If `--fix` | Fan out parallel **Fixer subagents** (one per `(migration_kind, target)` recommendation, prompt from `.claude/migrations/<kind>.md`) |

## Argument flags

- `--all` — workspace-wide audit (default if no scope flag passed)
- `--paper <id>`, `--project <slug>`, `--experiment <id>`, `--feature <id>`, `--format <md>` — narrow scope to one artifact
- `--semantic` — also run Phase 2 (LLM Auditor swarm). Costs API tokens.
- `--fix` — also apply migration-tagged recommendations via Fixer subagents. Implies Phase 1; does NOT imply Phase 2 unless also passed.
- `--dry-run` — with `--fix`: print what WOULD be fixed but don't dispatch. Without `--fix`: same as bare audit.
- `--workers N` — parallelism for Phase 1 (default min(16, cpu_count); env `RR_AUDIT_WORKERS`)
- `--json` — emit machine-readable JSON instead of the human table report

## Process

### Step 1 — Phase 1 deterministic audit (always)

```bash
python3 tools/audit.py --workspace . [scope-flag] --no-write [--workers N] --migration-recommendations
```

Map slash-command flags to `tools/audit.py` flags (`--all`, `--paper PATH`, `--project PATH`, `--experiment PATH`, `--format MD`).

Parse the JSON output. Note:
- Per-artifact CRITICAL + WARN counts
- The `migration_recommendations` list (deduped `(migration_kind, target)` pairs)

### Step 2 — Phase 2 LLM Auditor swarm (if --semantic OR if --fix needs semantic tags)

Discover the affected artifacts (the same set Phase 1 audited). For each artifact, dispatch one **Auditor subagent** in parallel.

Each Auditor subagent invocation (use the `Agent` tool with `subagent_type: general-purpose`):
- `description`: `"audit <artifact-id>"` (≤5 words)
- `prompt`: built per [[../../roles/auditor]] v2 generic-harness procedure. Inject:
  - The artifact's path
  - The format spec path (e.g. `papers/paper_format.md` for a paper)
  - The Phase 1 findings JSON for this artifact (so the Auditor doesn't duplicate)
  - Instructions to write findings to `audits/<YYYY-MM-DD>/semantic/<artifact-id>.json`

Send all Auditor subagents in ONE multi-call message for true parallelism.

Aggregate the per-artifact semantic findings. Note any with `migration_kind` set (those become Fix candidates).

### Step 3 — Fix (if --fix)

Combine migration-tagged recommendations from Phase 1 + Phase 2. For each unique `(migration_kind, target)`:

1. Verify `.claude/migrations/<migration_kind>.md` exists. If not: REFUSE this specific fix with `"missing migration prompt template: .claude/migrations/<migration_kind>.md"`. Continue with the rest.
2. Build a Fixer subagent prompt by reading the template and substituting `{{TARGET}}`, `{{FORMAT_SPEC}}`, `{{AUDIT_SCRIPT}}`, `{{RULE}}`, `{{MESSAGE}}`, `{{SUGGESTED_FIX}}`.

If `--dry-run`: print the planned dispatches and stop.

Otherwise: fan out all Fixer subagents in ONE multi-call message (true parallelism).

Each Fixer subagent reports back a structured status: `pass | pass-with-warn | fail | skip`.

### Step 4 — Re-audit (if --fix actually fixed anything)

Re-run Phase 1 (and Phase 2 if `--semantic`). Compare deltas:
- Migrations resolved (recommendation in Step 1 NOT in re-audit recommendations)
- Migrations attempted but failed (still present)
- New issues introduced (new CRITICAL/WARN that wasn't there before — flag prominently)

### Step 5 — Final report (always)

Print a table to stdout. Default format (no `--json`):

```
=== Audit Report — <ISO timestamp> ===
scope: <all | one-artifact-spec>
audited: <N> artifacts in <wall-time>s

Phase 1 (deterministic):
  ✓ <kind1>     <X>/<Y> clean
  ✗ <kind2>     <Z>/<Y> with findings
  Total: <C> CRITICAL, <W> WARN

Phase 2 (semantic):                  # only if --semantic
  <N> Auditor subagents dispatched
  ✓ <X>/<N> artifacts clean
  ✗ <Y>/<N> with findings
  Total: <C> CRITICAL, <W> WARN

Migration recommendations:
  <none | <N> across <K> kinds:>
    <kind1>: <count> targets
    <kind2>: <count> targets

Fix stage (if --fix):                # only if --fix
  Dispatched <N> Fixer subagents in parallel.
  ✓ <P> passed
  ⚠ <W> pass-with-warn
  ✗ <F> failed
  ⊘ <S> skipped

Re-audit (after --fix):              # only if --fix
  Migrations resolved: <R> / <N>
  Unresolved (require manual): <U>
  New issues introduced: <I>         (flagged prominently if > 0)

Status: <clean | needs-attention: <summary>>
```

### Step 6 — Append to workspace log (only on --fix or --semantic)

```bash
cat >> log.md <<EOF

## [<YYYY-MM-DD>] audit | scope=<scope>, phases=<phase1[,phase2[,fix]]>
total: <CRITICAL> CRITICAL, <WARN> WARN.
fix-stage (if applicable): <P> passed, <F> failed, <U> unresolved.
EOF
```

Bare `--all` (no `--semantic`, no `--fix`) does NOT append to log — it's read-only and frequently invoked.

## Forbidden

- Don't run `tools/audit.py --fix` — that flag doesn't exist; the slash command IS the fix orchestrator (pure Python can't dispatch LLM subagents).
- Don't shell out to `claude -p` for fix dispatch — use the in-session `Agent` tool. Nested-sandbox blocks writes from `claude -p` subprocesses.
- Don't fan out fixers without verifying their migration prompt template exists (refuse early on missing prompts).
- Don't fan out Auditor or Fixer subagents serially — use one multi-call message for true parallelism.
- Don't claim "fixes applied" without re-auditing in Step 4 to verify.
- Don't auto-commit. Leave the diff in the working tree for the user to review.
- Don't promote semantic findings from WARN to CRITICAL on your own — `project.md::audit_severity_overrides` is the only path (per [[../../roles/auditor]] severity policy).

## Failure modes to avoid

- **`tools/audit.py` JSON parse failure** → emit one CRITICAL finding "Phase 1 driver failed to produce valid JSON" + exit non-zero. Don't try to proceed.
- **Auditor subagent timeout** → record as `failed: timeout` in the per-artifact result; continue with the rest. Don't retry automatically.
- **Fixer subagent introduces a new CRITICAL** → flag in Step 5 "New issues introduced" prominently. The user investigates; do NOT auto-revert.
- **Migration prompt template missing for a recommended fix** → skip THAT fix with a clear error message; continue with others.
