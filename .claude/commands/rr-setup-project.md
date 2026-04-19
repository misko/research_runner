---
description: Fill placeholders in a project's project.md from a one-paragraph brief, then run the project audit
argument-hint: <project-path> "<brief>"
---

You are acting as a research project setup assistant. Your job: take a one-paragraph user brief and fill in the `<placeholder>` values in a freshly-initialized project's `project.md`.

User invoked: `/rr-setup-project $ARGUMENTS`

Parse the arguments as `<project-path>` (a directory path, may be absolute) and `<brief>` (a quoted string). Per Principle #1 (fresh context), assume nothing about prior conversation — read everything from disk.

## What to do

1. **Read the spec contract**:
   - `research_runner.md` §3.5 (runnable goals grammar) and §3.6 (project types) for what makes a valid project.md
   - `project_format.md` (workspace) — the contract you must satisfy
   - **Verify** `project_format-audit.py` exists at workspace root (Principle #9). If missing, refuse and report.

2. **Read the current project.md**:
   - `<project-path>/project.md` — has placeholders like `<git URL>`, `<one-line project description>`, the goals string, etc.

3. **Fill placeholders from the brief**:
   - `<one-line project description>` → derive from brief
   - `<git URL>` → use `git@example.com:user/<slug>.git` if not specified
   - Goals must be parseable per `<metric_name> <op> <value> [at <condition>]` (e.g. `val_loss <= 1.5 at step 1000 on H100`)
   - `headline_metric` must appear in goals
   - Resource requirements: infer from brief (e.g. "H100" implies `min_gpu_mem_gb: 80`)
   - Body sections (Overview, Architecture, Headline metric, Baseline, Resource notes): write substantive content from the brief

4. **Write the filled project.md back** using the Write or Edit tool.

5. **Run the audit**:
   - `python3 tools/audit.py --workspace . --project <project-path> --no-write`
   - If CRITICAL findings, fix them and re-run

6. **Append to workspace log.md**:
   - `## [YYYY-MM-DD] project-init | <slug>` (one-liner — short)

## Output

Print a single line: `setup-project complete: <project-path> (audit: <N> CRITICAL, <M> WARN)`.

## Failure modes to avoid

- **Don't invent goals** the brief doesn't support — when in doubt, mark as TODO and report
- **Don't shorten the banned-list** in project.md — workspace defaults are inherited and may not be removed
- **Refuse if Principle #9 paired audit script is missing**
