---
description: Manually add a feature (dataset / checkpoint / etc.) to a project's local feature catalog. Use for features discovered after paper ingest, or for features with no upstream paper.
argument-hint: <project-path> <source-url-or-spec> [--kind dataset|checkpoint|...] [--version VERSION] [--no-fetch] [--regenerate]
---

You are adding a single feature to a project's local feature catalog. Per [[feature_format]] §2. Per Principle #1 (fresh context), this invocation has no memory.

User invoked: `/rr-add-feature $ARGUMENTS`

Parse arguments:
- `<project-path>` — path to the project repo (e.g. `projects/reproduce-ocx24`).
- `<source-url-or-spec>` — for `source.type=url`/`git`/`api`: the URL. For `source.type=derived`: a wikilink to the upstream feature(s) (comma-separated, like `[[a3f9c2e1d-input-1]],[[b8e7d2419-input-2]]`).
- `--kind <kind>` — one of `dataset | checkpoint | preprocessed | embedding | other`. If omitted, infer from URL (e.g. `.csv`/`.json` → dataset, `huggingface.co/...` → checkpoint, `*.npy` → embedding).
- `--version <version>` — release tag, commit SHA, or `YYYY-MM-DD` retrieval date if no version.
- `--no-fetch` — scaffold but don't run `fetch.py`. Default: auto-fetch.
- `--regenerate` — emit `regenerate.py` instead of `fetch.py` (use when you'll write the code yourself; default infers from `source.type`).

## Inputs you must read

1. `<project-path>/project.md` — to confirm the project exists and grab its slug.
2. `feature_format.md` (workspace root) — the schema you must satisfy.
3. **Verify** `feature_format-audit.py` exists alongside (Principle #9). Refuse if missing.
4. (If derived) the upstream features' summary.md to validate the wikilinks resolve.

## Process

### 1. Resolve the source

If `<source-url-or-spec>` is a URL:
- WebFetch the URL to grab the page title + a short description (used for `summary.md::Description` first-pass).
- Detect the source.type: `git+https://`, `https://github.com/...` → `git`; `https://huggingface.co/...` → `git` with HF clone; raw http(s) URLs → `url`; everything else → `manual` with a TODO.

If `<source-url-or-spec>` starts with `[[`: parse as comma-separated wikilinks → `source.type=derived`. Pre-populate `provenance.derived_from` with these wikilinks.

### 2. Compute hash9 + slug

```bash
python3 -c "import hashlib; print(hashlib.sha256(f'{source_url}::{version}::{recipe}'.encode()).hexdigest()[:9])"
```

For `source.type != derived`: recipe = `default`.
For `source.type == derived`: recipe = a kebab-case description of the transform (e.g. `boltzmann-weighted-eads-v1`).

Slug: kebab-case from the page title or a 2-3 word brief_purpose. ≤40 chars.

`feature_id = <hash9>-<slug>`

### 3. Refuse if duplicate

If `<project-path>/features/<feature_id>/` already exists: REFUSE with `feature already exists: <project-path>/features/<feature_id>/`. Show the existing summary.md head. If user wants to update, instruct: `manually edit summary.md and re-run fetch.py / regenerate.py`.

### 4. Scaffold the feature dir

Create:
- `<project-path>/features/<feature_id>/`
- `data/` (subdir; gitignored if `storage.in_repo=false`, which is the default for `kind=dataset` ≥1MB)
- `summary.md` per [[feature_format]] §3 — populate from extraction
- `manifest.json` initial empty state
- `fetch.py` (default) OR `regenerate.py` (`--regenerate` or `source.type=derived`) — implement per [[feature_format]] §5
- `load_example.py` per [[feature_format]] §6
- `tests.py` per [[feature_format]] §7
- Per-feature `.gitignore` line `data/` if `storage.in_repo=false`

### 5. Update feature_index.md

Slot the new feature under the right `### <Kind>` heading. Append to "Recently added".

### 6. Auto-fetch (default)

Unless `--no-fetch`:
```bash
<project-path>/.venv/bin/python <project-path>/features/<feature_id>/fetch.py
```
On success: re-run feature audit to confirm manifest SHAs land. On failure: print the error, leave `data/` empty, mark TODO in `summary.md::Caveats`.

### 7. Run feature audit

```bash
python3 feature_format-audit.py --feature <project-path>/features/<feature_id>/
```

If CRITICAL: refuse to claim success; print findings.

### 8. Append to project log

```
## [YYYY-MM-DD] feature-add | <feature_id> | <kind> from <source_url> | <fetched|scaffold-only>
```

## Output

```
added <project-path>/features/<feature_id>/
kind: <kind>
source: <source_url>  version: <version>
fetched: <true|false>
audit: <N> CRITICAL, <M> WARN
```

## Failure modes to avoid

- **Don't fabricate the page description** — if WebFetch fails, leave `summary.md::Description` as `# TODO:` and flag in Caveats. Don't hallucinate schema.
- **Don't auto-fetch features with `source.type=manual`** — those require human steps (login, captcha, paid API). Print the manual instructions instead.
- **Don't reuse a hash9 across different versions** — version goes into the hash, so v2024-05 and v2024-11 of the same dataset get different IDs. That's correct: they are different features.
- **Don't write feature data into `data/` without populating manifest.json** — the audit will CRITICAL on the SHA mismatch and the user has to re-run fetch.
