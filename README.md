# FAIR Data for Chaoshan Drawnwork Heritage

[![Paper DOI](https://img.shields.io/badge/ACM%20JOCCH-10.1145%2F3858626-0B7285)](https://doi.org/10.1145/3858626)
[![Venue](https://img.shields.io/badge/GCH%202026-Visual%20Heritage%20Track-2C6E63)](https://gch2026.virvig.eu/program/)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#running-the-pipeline)
[![Quality Gates](https://img.shields.io/badge/Gates%20A%E2%80%93D-PASS-2B6E4B)](data/metadata/quality_report.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Official code, reproducibility package, and FAIR data release for:

> **A Provenance-First Framework for Evidence-Linked FAIR Data and Visual Analytics of Chaoshan Drawnwork Heritage**
>
> **Jiajun Chen**, Ya Zhang, and Hongxin Li
>
> *ACM Journal on Computing and Cultural Heritage* (JOCCH), 2026 · Published online 20 October 2026 (Just Accepted) · SCIE & AHCI  
> Selected for the **Visual Heritage Track at [GCH 2026](https://gch2026.virvig.eu/program/)**  
> [DOI: 10.1145/3858626](https://doi.org/10.1145/3858626) · [Data Availability](DATA_AVAILABILITY.md) · [Restricted Data Notice](RESTRICTED_DATA_NOTICE.md)

## Visual Analytics System

The companion Flask prototype (`step2_visual_analytics/`) supports provenance-aware exploration across text evidence, historical timelines, entity-relation graphs, and visual-text alignments.

<table>
  <tr>
    <td width="50%">
      <img src="assets/ui-evidence-browser.png" alt="Multi-modal Evidence Browser" />
      <p align="center"><b>Multi-modal Evidence Browser</b><br/>Traceable relations linked to source snippets &amp; visual evidence</p>
    </td>
    <td width="50%">
      <img src="assets/ui-timeline.png" alt="Timeline and Period View" />
      <p align="center"><b>Timeline &amp; Period View</b><br/>Documentary year-mention density across historical eras (1800–2025)</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="assets/ui-knowledge-graph.png" alt="Evidence-Linked Knowledge Graph" />
      <p align="center"><b>Evidence-Linked Knowledge Graph</b><br/>Interactive filtering by predicate, entity type, and confidence</p>
    </td>
    <td width="50%">
      <img src="assets/ui-tvea-gallery.png" alt="TVEA Visual Evidence Gallery" />
      <p align="center"><b>TVEA Visual Evidence Gallery</b><br/>Text-to-visual alignment results linked back to archival PDF pages</p>
    </td>
  </tr>
</table>

## Framework Architecture & Provenance Schema

![Provenance-First FAIR Pipeline Architecture](assets/paper-pipeline.jpg)

![Provenance-First Data Schema](assets/paper-schema.jpg)

This repository provides the end-to-end reproducibility package: public source-document subset, ingestion/OCR/extraction pipeline (`S0–S9`), visual-text alignment, quality-gate checks, released open/derived data tables, expert audit logs, and the visual analytics prototype. The manuscript source files are intentionally not included.

## Dataset Scale & Verification Summary

![Dataset Scale and Human-in-the-Loop Audit Summary](assets/dataset-summary.svg)

All figures below are drawn directly from [`data/metadata/quality_report.md`](data/metadata/quality_report.md) (dataset v4):

| Metric | Count / Value | Notes |
| :--- | ---: | :--- |
| Source documents | **180** | `74` open · `106` derived_only |
| Pages / Images | **17,856 / 19,197** | OCR audit mean `q = 0.499` (`25.1%` with `q >= 0.7`) |
| Text / Visual snippets (EUSO) | **70,863 / 19,197** | `100.0%` valid provenance pointers |
| Canonical entities / Mentions (PWC) | **1,341 / 27,013** | `32.35×` compression across 8 entity types |
| Relations / Evidence links (UAEL) | **1,753 / 4,420** | Mean confidence `0.648` (monotone calibration) |
| Visual-text alignments (TVEA-A) | **230** | `cn_clip` backend (vs. `30` keyword baseline) |
| Expert audit agreement | **87.0% / 79.8% / 60.0%** | Entity (`N=500`) · Relation (`N=193`) · TVEA (`N=200`) |
| Leakage test & Gates A–D | **PASS** | `0` violations across open and derived bundles |

## Repository Layout

```text
.
├── assets/                          # System screenshots, paper diagrams & audit summary
├── pipeline/                        # Ingestion, OCR, EUSO, PWC, UAEL, TVEA-A, gates & export
├── step2_visual_analytics/          # Flask visual analytics prototype & front-end assets
├── public_source_documents/         # Public Shantou/Chaoshan PDFs (bilingual filenames)
├── data/
│   ├── release/open/                # Open release tables
│   ├── release/derived/             # Derived reproducibility tables
│   ├── metadata/                    # Schema, codebook, rules, and quality_report.md
│   ├── figures_tables/              # Source JSON tables for reporting
│   ├── human_audit/                 # Released expert verification logs
│   └── supplementary_experiments/   # Supplementary experiment outputs
├── PUBLIC_SOURCE_DOCUMENTS_MANIFEST.csv
├── DATA_AVAILABILITY.md
├── RESTRICTED_DATA_NOTICE.md
├── CITATION.cff
└── LICENSE                          # MIT software licence
```

## Running the Pipeline

Install the Python dependencies required by the pipeline, then run the entry point:

```bash
python -m pipeline.run_pipeline
```

To launch the interactive visual analytics prototype from `step2_visual_analytics/`:

```bash
cd step2_visual_analytics
pip install -r requirements.txt
python server.py
```

## Data Access Scope

Only the public Shantou/Chaoshan reference-document subset is redistributed here. Raw scans from restricted institutional or factory/archive sources (including Chaozhou drawnwork factory and Guangdong archive materials) are **not** included because permissions limit redistribution. Where a derived record references restricted archival evidence, the repository releases structured metadata, provenance pointers, and non-sensitive derived fields rather than restricted raw scans.

See [`DATA_AVAILABILITY.md`](DATA_AVAILABILITY.md) and [`RESTRICTED_DATA_NOTICE.md`](RESTRICTED_DATA_NOTICE.md) for details.

## Citation

```bibtex
@article{chen2026chaoshanfair,
  title   = {A Provenance-First Framework for Evidence-Linked FAIR Data and Visual Analytics of Chaoshan Drawnwork Heritage},
  author  = {Chen, Jiajun and Zhang, Ya and Li, Hongxin},
  journal = {Journal on Computing and Cultural Heritage},
  year    = {2026},
  doi     = {10.1145/3858626}
}
```

## License

The pipeline and visual analytics code in this repository are released under the [MIT License](LICENSE). Source documents and derived archival tables remain subject to the terms documented in [`DATA_AVAILABILITY.md`](DATA_AVAILABILITY.md) and [`RESTRICTED_DATA_NOTICE.md`](RESTRICTED_DATA_NOTICE.md).
