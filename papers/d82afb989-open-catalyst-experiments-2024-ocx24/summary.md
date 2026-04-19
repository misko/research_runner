---
id: "d82afb989"
title: "Open Catalyst Experiments 2024 (OCx24): Bridging Experiments and Computational Models"
authors: [Abed, Kim, Shuaibi, Wander, Duijf, Mahesh, Lee, Gharakhanyan, Hoogland, Irtem, Lan, Schouten, "Usha Vijayakumar", "Hattrick-Simpers", Kitchin, Ulissi, "van Vugt", Sargent, Sinton, Zitnick]
year: 2024
venue: arXiv
url: https://arxiv.org/abs/2411.11783
keywords: [catalysis, hydrogen-evolution, co2-reduction, machine-learning, dft, high-throughput-experimentation, electrochemistry, materials-discovery]
projects: [[[ocx24-pt-rediscovery]]]
cites_internal: []
cited_by_internal: []
implementations: []
tags: [#paper, #catalysis, #ml-for-science, #materials]
created: 2026-04-17
updated: 2026-04-17
paper_kind: dataset
---

# Open Catalyst Experiments 2024 (OCx24): Bridging Experiments and Computational Models

## Summary

Pairs ~685M AI-accelerated DFT calculations across ~20,000 materials with a large in-house wet-lab campaign (572 synthesized samples, 441 gas-diffusion electrodes tested under industrial-relevant high-current zero-gap electrolysis) to build a benchmark linking computational catalyst predictions to real-world performance for CO₂ reduction and hydrogen evolution. Notably, the team's Sabatier-volcano analysis independently rediscovered platinum as a leading HER candidate without any prior platinum data in their experimental loop — a real validation signal for the ML→experiment pipeline.

## Key contributions

- **Largest released paired dataset of its kind** for electrocatalysis: 572 synthesis runs + 441 device-level electrolysis tests + DFT predictions for ~20K materials, with sample-level metadata (composition, morphology, deposition, test conditions).
- **Independent rediscovery of platinum for HER** via computational Sabatier volcano without using Pt experimental data — evidence that the ML/DFT pipeline is producing useful priors, not just memorizing inputs.
- **End-to-end protocol** for connecting AI-driven materials screening to industrial-relevant zero-gap testing (a step closer to deployment than typical RDE-style benchtop experiments).
- **Open release** of data + protocols intended to enable reproducible benchmarking of the experimental↔computational gap for other research groups.

## Reproduction essentials

OCx24 is a **dataset paper** (`paper_kind: dataset`) — `/rr-reproduce-metrics` does not apply. The paper's deliverable is a corpus (~685M DFT calcs + 441 zero-gap electrolysis results), not a trained model. A `paper_recreation` project against this paper is a **downstream-analysis recreation** (e.g. the Pt-rediscovery via Sabatier volcano), not a model-metric reproduction. See [[ocx24-pt-rediscovery]] for that work.

## Relevance to our projects

- [[ocx24-pt-rediscovery]] (paper_recreation) — reproducing the Pt-rediscovery result specifically. Holds out Pt entries from the OCx24 dataset, runs the Sabatier-volcano analysis on the remainder, verifies Pt ranks in the top-2 when re-introduced. Headline metric: `gap_to_paper_pt_rank ≤ 2`.

Other plausible future relevance (no projects yet):

- A `data_generation` project could use OCx24's schema (composition + morphology + test conditions + outcome) as a model for curating electrocatalysis literature.
- A `benchmark_comparison` project comparing ML-driven materials screening systems would use OCx24 as one of the evaluation datasets.

## Internal citations

None — this is the first paper in the workspace library.

## Cited by

None at ingest.

## Open questions

- Is the synthesized-sample → tested-device yield (572 → 441) a typical attrition rate for high-throughput catalyst work, or specific to gas-diffusion-electrode preparation? Affects how much ML loop overhead is "wasted" upstream of the test.
- The Pt rediscovery is one validation point. How many other rediscovery results from the dataset would survive the same blinded protocol? The paper hints at more but the metric for "successful rediscovery" needs scrutiny.
- What's the gap between the DFT-predicted activity proxies (binding energies on Sabatier-volcano coordinates) and device-level metrics (current density at fixed overpotential, Faradaic efficiency)? OCx24 is structured to measure this gap; a follow-up benchmark could quantify it as a single "DFT-to-device R²" number across their dataset.

## Notes

- The paper is materials science, not the ML paper one would expect from "Open Catalyst" (the original OC20/OC22 datasets are ML benchmarks; OCx24 is the experimental complement).
- Affiliations span several institutions (FAIR/Meta, U Toronto, CMU, others — see paper for full list); likely the largest collaborative experimental electrocatalysis dataset to date as of late 2024.
- Authors include Zitnick (FAIR/Meta), Ulissi (CMU, lead on OC20), Kitchin (CMU) — same research group that produced the foundational OC20/OC22 datasets.
- 45MB PDF — heavy on figures (synthesis micrographs, volcano plots, current-voltage curves). Worth opening in a viewer for the figures rather than treating as text.
