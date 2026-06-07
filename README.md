# FAIR Data for Chaoshan Drawnwork Heritage

This repository provides the reproducibility package for the Chaoshan drawnwork heritage study. It includes the public source-document subset, processing code, visual analytics front-end code, schema/codebook files, quality reports, released open/derived data tables, and audit logs.

The manuscript files are intentionally not included in this repository.

## Repository Contents

- `public_source_documents/`: public Shantou/Chaoshan reference PDFs renamed with Chinese-English bilingual filenames.
- `pipeline/`: Python pipeline code for ingestion, OCR, evidence-unit segmentation, entity extraction, relation linking, visual-text evidence alignment, audit export, release export, and quality-gate checks.
- `step2_visual_analytics/`: Flask-based visual analytics prototype and static front-end assets.
- `data/release/open/`: open release files.
- `data/release/derived/`: derived data files produced by the pipeline.
- `data/metadata/`: schema, codebook, rules, and quality report.
- `data/figures_tables/`: table/figure source JSON files used for reporting.
- `data/human_audit/`: released expert verification logs.
- `data/supplementary_experiments/`: supplementary experiment outputs.
- `PUBLIC_SOURCE_DOCUMENTS_MANIFEST.csv`: bilingual public source-document manifest.
- `DATA_AVAILABILITY.md`: data-access statement for open and restricted materials.
- `RESTRICTED_DATA_NOTICE.md`: explanation of restricted archival materials that are not redistributed here.

## Data Access Scope

Only the public Shantou/Chaoshan reference-document subset is redistributed here. Raw materials from restricted institutional or factory/archive sources, including Chaozhou drawnwork factory materials and Guangdong archive materials, are not included because their current permissions only allow use within the paper research workflow.

Derived tables are provided to support reproducibility and review. When a derived record depends on restricted archival evidence, the repository provides structured metadata and non-sensitive derived information rather than redistributing restricted raw scans.

## Running the Pipeline

Install Python dependencies according to the environment used by the project, then run the pipeline entry point:

```bash
python -m pipeline.run_pipeline
```

The visual analytics prototype can be started from `step2_visual_analytics/`:

```bash
pip install -r requirements.txt
python server.py
```

## Notes for Reviewers

This package is designed for transparency and reproducibility. It is not a complete public archive of every source consulted in the research. The distinction between public source documents, restricted raw archives, and derived reproducibility data is documented to keep the release aligned with both FAIR principles and archive-access constraints.
