---
description: Ingest (or re-ingest) a paper. Always re-reads the PDF. On re-ingest, enriches the existing summary rather than refusing.
argument-hint: <url-or-path-or-paper-id> [--projects <slug1>,<slug2>] [--keywords <kw1>,<kw2>] [--re-ingest] [--lens <free-text>]
---

You are ingesting a paper into the workspace's shared paper library. Per [[research_runner]] §3.7 + [[papers/paper_format]]. Per Principle #1 (fresh context), this invocation has no memory.

User invoked: `/rr-ingest-paper $ARGUMENTS`

Parse arguments as:
- `<url-or-path-or-paper-id>` — an arxiv URL, a DOI, a local PDF path, OR an existing `<hash9>-<slug>` paper id (the latter implies re-ingest of an already-ingested paper).
- `--projects <comma-list>` — workspace projects this paper is relevant to.
- `--keywords <comma-list>`.
- `--re-ingest` — explicit re-ingest flag. Implied automatically when the first arg is an existing paper id, or when the paper directory already exists for the URL/PDF being ingested.
- `--lens <free-text>` — when re-ingesting, focus the second-pass PDF re-read on a specific question (e.g. `--lens "extract trained-model details for PR-* / FE-*"`). The lens is logged to summary.md::Notes so future readers know what context drove the re-read.

## Mandatory rule: ALWAYS re-read the PDF

Whether this is a first-time ingest OR a re-ingest, you MUST open `papers/<paper_id>/paper.pdf` (or the source PDF if first-time) with the Read tool and extract real content from it. Do NOT generate summary.md frontmatter or body text from URL/title/abstract alone — that produces shallow summaries that don't survive contact with the actual paper. For re-ingest specifically, re-reading the PDF is the entire point: the user is asking precisely because they want richer/different content than what's already there.

## What to read first

1. `papers/paper_format.md` — the schema you must satisfy
2. **Verify** `papers/paper_format-audit.py` exists (Principle #9). If missing, refuse and report.
3. `papers/index.md` — to know what's already in the library (avoid duplicate ingest)

## Process

### 1. Fetch metadata
- If URL is arxiv: derive `https://arxiv.org/abs/<id>` and WebFetch it for title, authors, year, abstract.
- If URL is a DOI: WebFetch it.
- If local PDF: assume the user provides title/authors via subsequent prompt (or extract via PDF reader if available).

Required minimum: `title`, `first_author` (last name only is fine), `year`.

### 2. Compute hash9 + slug

Via Bash:
```bash
python3 -c "import hashlib; print(hashlib.sha256(f'<title>::<first_author>::<year>'.encode()).hexdigest()[:9])"
```

Slug: kebab-case from the title (lowercase, spaces→hyphens, drop punctuation, trim ≤80 chars). Example: "Attention Is All You Need" → `attention-is-all-you-need`.

`paper_id = <hash9>-<slug>`

### 3. Duplicate check → branch into first-ingest vs re-ingest

If `papers/<paper_id>/` already exists:
- If `--re-ingest` was passed (or first arg was an existing paper id): proceed in **re-ingest mode** (see Step 3.5 below). Do NOT refuse, do NOT recompute hash9, do NOT redownload paper.pdf.
- Otherwise: REFUSE with: `paper already ingested: papers/<paper_id>/. Pass --re-ingest to enrich the existing summary, or use the paper id directly as the first arg.` Show the existing summary.md head.

If `papers/<paper_id>/` does NOT exist: proceed in **first-ingest mode** with Steps 4–10 below as written.

### 3.5. Re-ingest mode (paper already exists, --re-ingest passed)

Skip Steps 4 (mkdir — already exists) and 5 (download — paper.pdf already exists; if it's missing, download it now and flag a WARN that the original ingest didn't save the PDF).

Then perform the **enrichment** flow:

1. **Read existing `papers/<paper_id>/summary.md`** in full so you know what's already documented.
2. **Re-read `papers/<paper_id>/paper.pdf`** in full (or all relevant sections) — apply the `--lens` if given, otherwise re-read with a generic "what's missing or shallow in the existing summary" lens.
3. **Update summary.md** by enrichment, not replacement:
   - Set frontmatter `updated: <today>`.
   - Frontmatter fields that are `null` / missing / clearly wrong → fill in / correct from the PDF.
   - In particular, re-evaluate `paper_kind` — first-pass ingests sometimes misclassify (e.g. a paper that releases a dataset AND trains models on it should be `trained-model`, not `dataset`). If you change `paper_kind`, also populate the reproduction-essentials block per Step 6.5 of first-ingest.
   - Body sections: extend, don't truncate. Add new bullets / paragraphs to existing sections rather than rewriting them. Preserve existing wikilinks and projects-back-references.
   - Append to `## Notes`:
     ```
     - Re-ingested <YYYY-MM-DD> with lens: <lens text or "general enrichment">. Changes: <one-line summary of what was added/corrected>.
     ```
4. **Re-run paper audit** (Step 9 below).
5. **Append to workspace log** (Step 10 below) with verb `paper-reingest` instead of `paper-ingest`:
   ```
   ## [YYYY-MM-DD] paper-reingest | <title> (<Author> <Year>)
   Re-ingested [[<paper_id>]] with lens: <lens text>. Changes: <summary>.
   ```
6. Skip Step 7 (index update — paper is already in the index; only update the index entry text if the title/summary materially changed).

Print on completion:
```
re-ingested papers/<paper_id>/
title: <title>
lens: <lens text or "general enrichment">
changes: <one-line summary>
audit: <N> CRITICAL, <M> WARN
```

Then STOP. Do not run Steps 4–10 again.

### 4. Create paper dir

```bash
mkdir -p papers/<paper_id>/notes
```

### 5. Save the raw source (paper.pdf)

If URL is arxiv: download `https://arxiv.org/pdf/<id>` to `papers/<paper_id>/paper.pdf`. Use Bash + `curl -L -o` (timeout 30s).
If URL is direct PDF: same.
If local PDF: copy.
If WebFetch was the only access (arxiv html): fall back to writing a `paper.url` file with the URL and skip paper.pdf — but flag a WARN in the summary that the PDF is missing and the librarian should download manually. NEVER fabricate a paper.pdf.

### 6. Write summary.md per paper_format.md §2

#### First-pass content (basics, from WebFetch)

Required frontmatter keys (see paper_format.md §2):
- id (the hash9), title, authors (list), year, venue, url, keywords (list)
- projects (wikilinks; empty list if none specified)
- cites_internal (wikilinks to other papers in our library this one cites; populate by scanning the abstract/intro for arxiv IDs and checking `papers/index.md`)
- cited_by_internal (wikilinks; usually empty at ingest)
- implementations (wikilinks to project files; usually empty at ingest)
- tags: [#paper] (plus per-keyword tags if useful)
- created, updated (today)

Body sections (in this order):
1. **Summary** — 1-3 sentences, what the paper is about
2. **Key contributions** — bulleted; what this paper adds to the field
3. **Reproduction essentials** — see Step 6.5 below
4. **Relevance to our projects** — for each `projects:` entry, one paragraph
5. **Internal citations** — for each `cites_internal:` entry, where it's referenced
6. **Cited by** — empty at ingest
7. **Open questions** — what the paper doesn't answer (your read)
8. **Notes** — free-form quotes (≤2 sentences each, no copyrighted full text), diagrams, critiques

### 6.5. Second-pass extraction (reproduction essentials, from paper.pdf)

After writing the basic summary, **re-read the paper PDF** with a reproduction lens. Use the Read tool on `papers/<paper_id>/paper.pdf` (Claude Code reads PDFs natively).

**Classify the paper** by setting `paper_kind` in the frontmatter:
- `trained-model` — the paper trains a model and reports a headline metric (most ML papers)
- `dataset` — the deliverable is a corpus / benchmark (OCx24, ImageNet release, etc.)
- `survey` — the paper surveys an area; nothing to reproduce
- `theory` — the paper proves theorems; nothing to train
- `other` — anything else

If `paper_kind != trained-model`: skip the rest of this step. Add a one-line `## Reproduction essentials` body section explaining why metric-reproduction doesn't apply (e.g. "OCx24 is a dataset paper; reproduction-of-trained-model is not in scope.").

If `paper_kind == trained-model`: extract the following from the paper (Methods + Experiments sections).

**Identify EVERY trained model in the paper.** This includes ablations, baselines that the authors trained themselves, per-task variants (e.g. one classifier per class), and per-target variants (e.g. one regressor per output product). Do NOT collapse multiple models into one entry just because they share an architecture — if the paper trained N separate models and reports N sets of results, capture N entries. Skip models that are only cited from prior work and not re-trained in this paper.

**Frontmatter additions** (v2 schema — `models` is a LIST):
```yaml
paper_kind: trained-model
models:
  - id: "<short stable handle, e.g. her-linear, co2rr-h2-rf, transformer-base>"
    name: "<human-readable name>"
    architecture: "<short architecture description; if classical/non-NN say so explicitly>"
    param_count: <approx number, or null if not applicable / not stated>
    key_hyperparameters: {layers: N, ...}                      # 3-5 most important; {} if classical
    features: "<input representation — what's fed to the model>"
    dataset:
      name: "<dataset name>"
      url: "<source URL if given, else null>"
      split: "<train/dev/test split details, including any CV scheme like LOO/LOCO/k-fold>"
    training:
      optimizer: "<Adam/SGD/closed-form OLS/sklearn defaults/...>"
      lr: "<peak LR + schedule, or 'n/a' if no gradient training>"
      batch_size: "<value with units, or 'full-batch' for classical>"
      total_steps: <number, or null if closed-form>
      cross_validation: "<LOO/LOCO/k-fold/single-split/...>"
    evaluation:
      protocol: "<beam search? specific eval script? what de-tokenization?>"
      metric: "<metric name reported on this model>"
    results:
      - {metric: "<metric, e.g. BLEU, R²>", value: <number>, condition: "<eval set / sub-condition>"}
      # … one row per metric the paper reports for this model
  # … one block per trained model in the paper

headline_metric:
  model_id: "<must match one of the models[].id above>"
  name: "<metric name>"
  value: <paper-reported value as a number>
  condition: "<eval set / protocol>"
tolerance: <number>     # explicit error bar from paper if reported, else 5% of headline value
```

**Choosing the headline_metric**: pick the result the paper itself foregrounds (usually called out in the abstract or first result table). If multiple compete (e.g. different datasets or different models all called "main"), prefer the one with (a) the most challenging eval condition, (b) the most-cited metric in the field, (c) the most-reported value across the paper. Note your choice rationale in the body section.

**Body section `## Reproduction essentials`** (human-readable mirror of the frontmatter):
```markdown
## Reproduction essentials

<one-paragraph overview: how many models the paper trains, on what data, what's the headline>

### <model.name> [headline]   ← mark the headline target

- **Architecture**: <…>
- **Features**: <…>
- **Dataset**: <name, source, split, CV scheme>
- **Training**: <optimizer, LR + schedule, batch size, total steps, CV>
- **Evaluation**: <protocol, metric>
- **Results**:
  | Metric | Value | Condition |
  | --- | --- | --- |
  | … | … | … |

### <next model.name>
… (repeat per model)

**Headline target**: <model.name> on <metric>=<value> (<condition>). Tolerance: ±<value> (paper-reported / default ±5%).

What makes this reproducible: <one paragraph — does the paper give code/checkpoints? are key choices clearly stated? are there obvious gaps?>

(Deeper reproduction notes — exact data loading, eval protocol, common pitfalls — go into [[recreate_details]] when /rr-reproduce-metrics runs.)
```

If something is genuinely not stated in the paper, write `null` (frontmatter) or "not stated in paper" (body). Do not invent values.

### 6.6. Third-pass extraction (feature dependencies, from paper.pdf)

After the reproduction-essentials extraction, **stay in the PDF** and identify every external artifact the paper depends on — datasets, pre-trained checkpoints, embedding tables, lookup files, anything an experiment would need to LOAD that isn't source code. These become `feature_dependencies`. The catalog they populate is documented in [[feature_format]].

Look for:

- **Datasets**: explicit dataset releases (e.g. "OCx24", "ImageNet-1k", "WMT 2014 EN-DE"), with their release URL or repository.
- **Pre-trained checkpoints**: any model weights the paper loads as initialization or for distillation (e.g. "BERT-base from huggingface", "CLIP ViT-L/14 from OpenAI").
- **Lookup tables / embeddings**: word vectors, vocabularies, tokenizers, retrieval indices.
- **Reference implementations**: if the paper points to a code repository AND that repository contains required data files (not just code), capture them as features too. The repository URL goes in `source.url` with `source.type: git`.

For each dependency, extract:

```yaml
feature_dependencies:
  - kind: dataset                                              # dataset | checkpoint | preprocessed | embedding | other
    source_url: "https://fair-chem.github.io/core/datasets/ocx24.html"
    version: "release-2024-11"                                  # release tag, commit SHA, or retrieval-date if no version
    brief_purpose: "Device-test results + DFT adsorption energies — input to PR-* / FE-* trained models"
    cited_in: "§3.2 + Methods"                                  # where in the paper it's introduced
    license: "see source"                                       # if stated
  # … one block per dependency
```

Add a top-level `feature_dependencies:` list to the paper's summary.md frontmatter. If the paper has zero feature dependencies (rare for trained-model papers; common for theory/survey papers), set `feature_dependencies: []` explicitly — the empty list signals "looked but found none," which is different from "didn't look."

**Body section `## Required features`** (human-readable mirror, after `## Reproduction essentials`):

```markdown
## Required features

<one-paragraph overview: how many features the paper depends on, where they live>

| Kind | Source | Version | Purpose |
| --- | --- | --- | --- |
| dataset | https://… | release-… | … |
| checkpoint | … | … | … |

These dependencies are scaffolded into project-local feature catalogs by `/rr-reproduce-metrics` (one feature per dependency, content-addressable by hash9). For manual additions later: `/rr-add-feature <project> <source-url>`. To re-extract from this paper after ingest: `/rr-extract-features [[<paper_id>]]`.
```

For papers with `paper_kind != trained-model`, this section is OPTIONAL but encouraged for any paper that releases or relies on a public artifact (e.g. survey papers often catalog datasets — capturing them surfaces them for future projects).

### 7. Update papers/index.md

Append (or insert in a topic section) one line:
```
- [[<paper_id>]] — <one-line summary, Author Year>
```

If the paper fits a topic header that already exists, slot it under that. Otherwise add to "## Recently ingested".

### 8. (Optional) Update relevant projects' current_frontier.md or experiment summary.md::Literature

If `--projects <slug>` was passed, append a wikilink in `projects/<slug>/current_frontier.md` under "## Open papers worth ingesting" (or similar) — but DON'T overwrite project content. Only append.

### 9. Run paper audit

```bash
python3 papers/paper_format-audit.py --paper papers/<paper_id>
```

If exit code 1, REFUSE and print findings; the user fixes summary.md and re-runs.

### 10. Append to workspace log.md

```
## [YYYY-MM-DD] paper-ingest | <title> (<Author> <Year>)
Ingested as [[<paper_id>]]. URL: <url>. Relevant to: <projects or "none yet">.
```

## Output

Print exactly:
```
ingested papers/<paper_id>/
title: <title>
authors: <first_author> et al., <year>
audit: <N> CRITICAL, <M> WARN
```

If you couldn't fetch the PDF (only HTML/abstract available), append a final line:
```
WARNING: paper.pdf not saved (only abstract/HTML accessible). Re-run with a direct PDF URL or download manually to papers/<paper_id>/paper.pdf.
```

## Failure modes to avoid

- **Don't fabricate the paper.pdf** — it's the immutable raw layer. If you can't download it, save a `paper.url` and flag the WARN.
- **Don't paste copyrighted full text** into summary.md. Quotes ≤2 sentences are fine.
- **Don't skip the duplicate check** — paper IDs are content-addressable; same paper should always get the same ID.
- **Don't invent wikilink targets** for `cites_internal` — only include papers that actually exist under `papers/`. Other citations stay as plain text in the Notes section.
- **Don't modify other papers' `cited_by_internal`** as part of this ingest. (A separate `/rr-rebuild-citation-graph` command would do that, but it doesn't exist yet — flag in backlog if needed.)
