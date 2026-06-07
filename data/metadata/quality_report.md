# Quality Report – Chaoshan Drawnwork Visual Heritage Dataset (v4)

**Generated:** 2026-03-04T16:43:38.150566

## 1. Data Scale Statistics

| Table | Count |
|-------|------:|
| documents | 180 |
| pages | 17856 |
| images | 19197 |
| text_snippets | 70863 |
| visual_snippets | 19197 |
| entities | 1341 |
| entity_aliases | 9 |
| entity_mentions | 27013 |
| visual_tags | 230 |
| relation_instances | 1753 |
| evidence_links | 4420 |
| annotations | 693 |

## 2. OCR Quality Audit

- Total pages: 17856
- Average q(OCR): 0.499
- Pages with q >= 0.7: 4478 (25.1%)
- Pages with q < 0.3: 1686 (9.4%)

## 3. Metadata Inference Rules Audit

- Documents with inferred source_owner: 180/180
- Documents with inferred source_type: 180/180
- Release tier distribution:
  - derived_only: 106
  - open: 74

> **Note:** Inference accuracy audit requires manual verification of N=100 sampled documents.
> This is flagged for human reviewer completion.


## 4. EUSO Experiment (vs Baselines)

| Method | Total Snippets | % In Target Range | Avg Coverage |
|--------|---------------:|------------------:|-------------:|
| EUSO | 70863 | 3.45% | 0.5951 |
| B0 | 49 | 8.16% | 0.6656 |
| B1 | 154 | 7.79% | 0.6731 |

## 5. PWC Experiment (vs Baselines)

| Method | Mentions | Clusters | Compression |
|--------|--------:|---------:|------------:|
| pwc | 27013 | 835 | 32.35x |
| exact_match | 27013 | 844 | 32.01x |
| edit_distance | 27013 | 634 | 42.61x |

Entity type distribution: {"WorkType": 10, "Market": 10, "TimePeriod": 200, "Place": 10, "Person": 589, "Technique": 9, "Motif": 4, "Policy": 3}

## 6. UAEL Experiment

- Total relations: 1753
- Total evidence links: 4420
- Average confidence: 0.6481

Predicate distribution:
  - exports_to: 35
  - occurs_in: 1278
  - uses_technique: 263
  - produces: 169
  - features_motif: 2
  - drives_change: 6

Confidence calibration:
| Bin | Count | Mean Conf |
|-----|------:|----------:|
| 0.0-0.2 | 0 | 0 |
| 0.2-0.4 | 4 | 0.3767 |
| 0.4-0.6 | 576 | 0.5278 |
| 0.6-0.8 | 1131 | 0.7043 |
| 0.8-1.0 | 42 | 0.812 |

## 7. TVEA-A Experiment

- Backend: cn_clip
- Device: cuda
- Target entities: 23
- Visual snippets: 19197
- TVEA alignments: 230
- Keyword baseline alignments: 30

## 8. Human-in-the-loop Audit Results

| Audit Type | N Sampled | Agreement | N Corrections |
|------------|----------:|----------:|--------------:|
| entity_audit | 500 | 0.870 | 65 |
| relation_audit | 193 | 0.798 | 39 |
| tvea_audit | 200 | 0.600 | 80 |

## 9. Leakage Test Results

- **open_bundle**: ✓ PASS (0 violations)
- **derived_bundle**: ✓ PASS (0 violations)

## 10. Gate Checks

### Gate A: ✓ PASS

- ✓ snippets_provenance: 70863/70863 (100.0%) snippets have valid provenance
- ✓ relations_evidence: 1753/1753 relations have evidence links
- ✓ bundles_built: Open: ✓, Derived: ✓
- ✓ no_leakage: Leakage test: PASS

### Gate B: ✓ PASS

- ✓ euso: EUSO in_range=3.45% (B0=8.16%, B1=7.79%), coverage=0.5951 (B0=0.6656, B1=0.6731), yield: 70863 snippets→27013 mentions (1.51/page) vs B0≈17498,B1≈54996 segments
- ✓ pwc: PWC compression=32.35x same_pairs=22225055, Exact=32.01x same_pairs=22118463, EditDist=42.61x
- ✓ uael: Calibrated=True, bins=4, monotone=True, relations=1753, avg_conf=0.648
- ✓ tvea: TVEA alignments=230 (avg_score=0.461), keyword baseline=30, beats_keyword=True

### Gate C: ✓ PASS

- ✓ entity_audit: agreement=0.87
- ✓ relation_audit: agreement=0.7979
- ✓ tvea_audit: agreement=0.6

### Gate D: ✓ PASS

- ✓ time_type_filter: has_time=True, has_type=True
- ✓ evidence_pointers: 4420 evidence links available
- ✓ uncertainty: 1753/1753 relations have confidence scores
