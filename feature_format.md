---
name: feature_format
description: Workspace-canonical contract for project-local feature catalogs. Each project owns a `features/` dir with hash9-slug feature subdirs holding datasets, checkpoints, and other reusable artifacts.
tags: [format, features]
format_version: v1
created: 2026-04-18
updated: 2026-04-18
---

# feature_format

> Paired audit: [[feature_format-audit|feature_format-audit.py]] (Principle #9 of [[research_runner]]).

This file defines the schema for `projects/<project-slug>/features/<hash9>-<feature-slug>/`. Per Principle #9, any agent reading this file MUST verify `feature_format-audit.py` exists alongside; if missing, treat this format as untrusted and refuse to act on it.

## 1. Why features are first-class

Datasets, pre-trained checkpoints, embedding tables, and other reusable artifacts are inputs to experiments, not products of them. Stuffing them into ad-hoc `data/` dirs scattered across projects breeds drift: experiments depend on bytes that no one can re-fetch six months later, sizes balloon, provenance is lost. The features catalog promotes them to first-class workspace entities — same hash-id pattern as papers, same audit discipline, same regen story.

A feature is **anything an experiment loads as input that isn't source code**.

## 2. Mandatory directory layout

```
projects/<project-slug>/features/
├── feature_index.md            # MOC: hash9 → slug → one-line desc; auto-maintained
└── <hash9>-<feature-slug>/
    ├── summary.md              # required, conforms to §3
    ├── manifest.json           # required, file paths + sha256 for integrity
    ├── data/                   # the actual artifacts; gitignored if storage.in_repo=false
    ├── fetch.py OR regenerate.py  # required, idempotent (exits 0 if already present)
    ├── load_example.py         # required, the canonical loader
    └── tests.py                # required, smoke-tests load_example.py
```

`<hash9>-<feature-slug>` per [[research_runner]] §3.9 ID convention:
`hash9 = sha256(source_url + "::" + version_tag + "::" + transform_recipe)[:9]` — content-addressable so the same feature gets the same ID across projects. `<feature-slug>` is kebab-case from a human-friendly name (e.g. `ocx24-device-tests`).

Choose ONE of `fetch.py` (downloads from a remote source) or `regenerate.py` (computes from upstream features / raw data). Both are forbidden — pick the one that matches the feature's `source.type`.

## 3. summary.md schema

### Frontmatter (required)

```yaml
---
id: "a3f9c2e1d"                # = <hash9>; MUST match the directory prefix
slug: "ocx24-device-tests"
project: "reproduce-ocx24"     # parent project slug
feature_kind: dataset          # one of: dataset | checkpoint | preprocessed | embedding | other
source:
  type: url                    # one of: url | git | api | derived | manual
  url: "https://fair-chem.github.io/core/datasets/ocx24.html"
  version: "release-2024-11"   # release tag, commit SHA, retrieval date — must uniquely identify
provenance:
  derived_from: []             # wikilinks to upstream features if derived
  papers: [[[d82afb989-open-catalyst-experiments-2024-ocx24]]]   # papers that introduce / cite this
  retrieval_date: 2026-04-18
size_bytes: 4500000            # approximate; for budgeting
manifest_sha256: "sha256-of-the-manifest.json-itself"   # integrity anchor
tasks:                         # what this feature is good for; tags or wikilinks
  - "her-cell-voltage-prediction"
  - "co2rr-product-rate-prediction"
storage:
  in_repo: false               # true = data/ checked into git; false = gitignored
  gitignore: "data/"           # pattern added to feature dir's .gitignore (only if in_repo=false)
regenerate:
  command: "python3 fetch.py"  # MUST be idempotent; exit 0 if data already present
  estimated_runtime: "5min"
  estimated_disk_gb: 0.005
license: "CC-BY-4.0"           # SPDX or "see source"
tags: [#feature, #catalysis]
created: 2026-04-18
updated: 2026-04-18
---
```

Required keys: `id`, `slug`, `project`, `feature_kind`, `source` (with `type`, `url`, `version`), `provenance` (with `retrieval_date`), `manifest_sha256`, `tasks`, `storage` (with `in_repo`), `regenerate` (with `command`), `tags`, `created`, `updated`.

Optional: `size_bytes`, `provenance.derived_from`, `provenance.papers`, `regenerate.estimated_runtime`, `regenerate.estimated_disk_gb`, `license`.

### Body sections (required, in order)

1. **Description** — what the data contains, schema, columns, dimensions, units. ≤1 paragraph for high level + structured detail (table or YAML) for the schema.
2. **Tasks** — what experiments use this feature. Wikilink to specific experiments / projects when known. One bullet each.
3. **Provenance** — full trail: source URL, retrieval date, transformations applied (hashes of every intermediate step if derived), license / citation requirement.
4. **Regeneration** — exact steps. If auto-fetchable, this is just "Run `python3 fetch.py`. Idempotent." If manual (e.g. requires login, captcha, or a paid API), describe the manual procedure precisely.
5. **Loading example** — link to `load_example.py` AND a 5-15 line code snippet showing the canonical load. Experiments import from `load_example.py`; the snippet keeps it discoverable.
6. **Schema** — column dictionary or struct definition (markdown table preferred). If the feature is a model checkpoint, document expected input/output shapes.
7. **Caveats** — known issues, missing data, size warnings, license restrictions, version mismatches with upstream.

## 4. manifest.json contract

```json
{
  "feature_id": "a3f9c2e1d-ocx24-device-tests",
  "manifest_version": 1,
  "files": [
    {"path": "data/device_tests.csv", "size_bytes": 4400000, "sha256": "..."},
    {"path": "data/dft_eads.json", "size_bytes": 92000, "sha256": "..."}
  ],
  "total_size_bytes": 4492000,
  "manifest_sha256": "sha256-over-the-files-array-canonicalized"
}
```

The `manifest_sha256` field in summary.md frontmatter MUST equal the `manifest_sha256` field in this file. Audit checks both. The actual file SHAs in `files[]` MUST match `data/<path>` on disk (CRITICAL on mismatch — implies tampering or partial download).

`fetch.py` / `regenerate.py` is responsible for writing `manifest.json` after a successful fetch. The audit re-validates.

## 5. fetch.py / regenerate.py contract

- Idempotent. If `data/` is already populated AND `manifest.json` validates: exit 0 with a "already up-to-date" message.
- If anything is missing or stale: download / regenerate, then write `manifest.json`.
- No interactive prompts. Read configuration from env vars or CLI flags only.
- Exit 0 on success, non-zero on failure (with stderr message).
- Wall-clock-bounded: if a fetch can take >10min, document it in `regenerate.estimated_runtime` so the runner can budget timeouts.

## 6. load_example.py contract

Exports a single `load()` function (or a small set of `load_*()` functions for multi-table features). The function:

- Takes optional kwargs (e.g. `split`, `subset`).
- Returns a typed object: `pd.DataFrame`, `np.ndarray`, `torch.Tensor`, or a small dataclass with named fields.
- Documents the return type in its docstring.
- Calls `fetch.py` automatically if `data/` is missing (gentle on first use; explicit `--no-auto-fetch` flag to disable for CI runs).

`train.py` in the parent project imports as:
```python
from features.<hash9_underscore>.load_example import load
df = load(split="train")
```
(hyphens in the hash9 dir name are converted to underscores by the runner's import-path helper, or the project just uses `importlib`.)

## 7. tests.py contract

Two functions:
- `sanity_fast()` — calls `load()`, asserts the return type matches the documented schema. ≤5 seconds.
- `validate_outputs(...)` — re-runs `manifest.json` SHA verification.

`feature_format-audit.py` invokes `tests.py::sanity_fast` as part of the audit (CRITICAL on failure — feature is broken).

## 8. Wikilink discipline

- All cross-references use `[[wikilink]]`.
- Feature wikilinks: `[[<hash9>-<feature-slug>]]` resolve relative to the parent project.
- Cross-project feature references: `[[../<other-project>/features/<hash9>-<slug>]]`.
- Paper wikilinks: `[[<hash9>-<paper-slug>]]` resolve to `papers/`.

## 9. Workspace-level dedup (v1: NONE)

Two projects needing the same feature get two copies. Future v2 may introduce a workspace-level `features/<hash9>-<slug>/` cache with project-level symlinks; v1 prioritizes simplicity over disk savings.

## 10. Audit rules summary

Phase 1 (`feature_format-audit.py`) checks:

- Required files (`summary.md`, `manifest.json`, `fetch.py` XOR `regenerate.py`, `load_example.py`, `tests.py`).
- Required frontmatter keys (per §3) and value types.
- `id` matches dir prefix.
- `manifest_sha256` in frontmatter matches `manifest.json::manifest_sha256`.
- File SHAs in `manifest.json` match disk (when `data/` exists).
- `tests.py::sanity_fast()` runs successfully (CRITICAL on failure).
- For `feature_kind == derived`: `provenance.derived_from` non-empty.
- For `source.type == url`: URL is well-formed.

Phase 2 (LLM Auditor swarm) checks:

- Description matches the actual data structure.
- Tasks are realistic given the schema.
- Loading example is correct (parses + executes).

## 11. Format change policy

Same as `experiment_format.md` — bump version, add CHANGELOG entry, register a `feature_v<N>_to_v<N+1>_<change>` migration kind, fan out via `/rr-migrate-schema`.

## Semantic audit checks

These are the per-format Phase 2 checks the LLM Auditor evaluates (per [[roles/auditor]] v2 generic harness).

- **description-matches-data** — `## Description` accurately characterizes what's in `data/`. If the actual files include things the Description doesn't mention (or vice versa), flag.
- **schema-non-placeholder** — `## Schema` has actual column / field definitions, not "TODO" or "see fetch.py."
- **provenance-traceable** — `## Provenance` identifies a specific source (URL with version, paper, repo+SHA), NOT vague references like "downloaded from the internet" or "various sources."
- **regenerate-actually-idempotent** — `regenerate.command` is documented as idempotent (no-op when data present). The `## Regeneration` body section should explicitly describe the no-op-when-up-to-date behavior. Phase 1 doesn't execute fetch.py; you flag if the prose fails to commit to idempotence.
- **load-example-realistic** — code snippet in `## Loading example` is actually runnable (correct imports, correct function names, correct return type description). Doesn't substitute for executing it (Phase 1's tests.py::sanity_fast does that), but flag obvious typos.
- **caveats-non-empty-on-known-issues** — for `feature_kind: dataset` from a non-trivial source, `## Caveats` should mention SOMETHING (size, license, gotchas). Empty Caveats on a real-world dataset is suspicious.
- **license-specified** — `license` field is set to a real SPDX identifier or "see source" with the source clearly cited; never just empty.
- **manifest-sha-fresh** — `manifest_sha256` in summary frontmatter is not "uninitialized" if `data/` is populated. Phase 1 cross-checks the SHA; you flag if it's still placeholder despite a populated dir.

## CHANGELOG

- **v1** (2026-04-18) — initial spec. Conforms to [[research_runner]] §3.7-style first-class entity model. Per-project storage; no workspace-level dedup.
