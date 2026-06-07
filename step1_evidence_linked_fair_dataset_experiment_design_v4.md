# Step 1 (v4 – Final): Evidence‑Linked FAIR Dataset Experiment Design  
**Chaoshan Drawnwork (潮汕抽纱) Visual Heritage Dataset – Provenance‑First, Multi‑evidence (Text + Visual)**

**Context:** ACM JOCCH Special Issue “Visual Heritage” (with GCH 2026 linkage).  
**Step 1 goal:** Deliver a *publishable* provenance‑first dataset that **directly powers Step 2 (Visual Analytics System)**.

This v4 “final” version consolidates:
- **EvidenceSnippet + VisualSnippet hub** (ER model)
- **Algorithmic innovations:** EUSO + PWC + UAEL + **TVEA‑A (Option A only, no training)**
- **Confirmed release policy:** *archives = derived‑only; others = open*
- **Metadata inference rules** from folder structure (auditable, overrideable, reproducible)
- **Human‑in‑the‑loop audit loop** (heritage trust requirement)
- **Bundle‑aware export** to prevent license leakage

---

## 0) Pass criteria (what must be true at end of Step 1)

### A. FAIR + Provenance (license‑aware)
1) Every structured relation instance is backed by ≥1 evidence unit with resolvable provenance:
   - **TextEvidenceSnippet:** `doc_id/page_id/offsets`
   - **VisualSnippet:** `image_id/bbox`
2) You can release **Open + Derived** bundles:
   - **Open** (raw permitted sources only)
   - **Derived** (all sources, including archives, but no raw archive content)
3) Your release is **auditable**:
   - all records have `release_tier` and export filters enforce it (no leakage)

### B. Measurable computing innovation (must beat baselines)
You must implement and evaluate **at least two** (recommended: all four):
- **EUSO** — Evidence Unit Segmentation Optimization
- **PWC** — Provenance‑Weighted Canonicalization
- **UAEL** — Uncertainty‑Aware Evidence Linking
- **TVEA‑A** — Text–Visual Evidence Alignment via **Chinese‑CLIP** embeddings + cosine Top‑k retrieval (**no training**)

### C. Step 2 readiness
You export a queryable **time‑indexed evidence‑linked graph** with:
- nodes + edges + uncertainty + evidence back‑links
- snippet indices and visual snippet indices that Step 2 can query quickly

---

## 1) Dataset scope and units

### 1.1 Corpus scope
- Craft focus: **Chaoshan drawnwork (潮汕抽纱)** and its production / market / policy discourse  
- Time span: **1886–2000**, segmented into P1/P2/P3
- Modalities:
  - **Text evidence**: Chinese historical documents, archives, publications
  - **Visual evidence**: artifact photos / plates / pattern images
    - archive raw visuals may be restricted; **embeddings + bbox geometry remain releasable** as derived assets

### 1.2 Dataset item definitions (what “an item” is)
- **TextEvidenceSnippet**: minimal citable text span anchored to page + offsets
- **VisualSnippet**: bbox‑anchored visual region (crop), stored as bbox geometry + embedding (thumbnail optional)

> “Small dataset” is acceptable; what matters is **evidence density, traceability, and reuse**.

---

## 2) Core ER (Entity–Relation–Evidence) data model

### 2.1 ER diagram (Mermaid)
> In the paper, this becomes a key figure. `TEXT_SNIPPET` / `VISUAL_SNIPPET` should be visually highlighted.

```mermaid
erDiagram
  DOCUMENT ||--o{ PAGE : contains
  PAGE ||--o{ TEXT_SNIPPET : yields
  IMAGE ||--o{ VISUAL_SNIPPET : yields

  TEXT_SNIPPET ||--o{ ANNOTATION : labeled_by
  VISUAL_SNIPPET ||--o{ ANNOTATION : labeled_by

  TEXT_SNIPPET ||--o{ ENTITY_MENTION : mentions
  VISUAL_SNIPPET ||--o{ VISUAL_TAG : depicts

  ENTITY ||--o{ ENTITY_ALIAS : has
  ENTITY ||--o{ ENTITY_MENTION : grounded_by

  RELATION_INSTANCE }o--|| ENTITY : subject
  RELATION_INSTANCE }o--|| ENTITY : object
  RELATION_INSTANCE ||--o{ EVIDENCE_LINK : supported_by
  EVIDENCE_LINK }o--|| TEXT_SNIPPET : text_evidence
  EVIDENCE_LINK }o--|| VISUAL_SNIPPET : visual_evidence

  DOCUMENT {
    string doc_id
    string title_zh
    int year_optional
    string period
    string source_type
    string source_owner
    string source_path
    string source_group
    string release_tier
    string license_status
    float source_reliability_prior

    bool source_owner_inferred
    string source_owner_rule_id
    string source_owner_rule_evidence

    bool source_type_inferred
    string source_type_rule_id
    string source_type_rule_evidence

    bool period_inferred
    string period_rule_id
    string period_rule_evidence
  }

  PAGE {
    string page_id
    string doc_id
    int page_no
    string scan_uri_restricted
    float ocr_quality
  }

  IMAGE {
    string image_id
    string source_owner
    string license_status
    string uri_restricted
  }

  TEXT_SNIPPET {
    string snippet_id
    string page_id
    int char_start
    int char_end
    string text_zh_optional
    string text_en_optional
    float snippet_quality
  }

  VISUAL_SNIPPET {
    string vsnippet_id
    string image_id
    float x
    float y
    float w
    float h
    string thumbnail_uri_optional
    float vsnippet_quality
    vector embedding
  }

  ENTITY {
    string entity_id
    string type
    string canonical_name
    float entity_confidence
  }

  RELATION_INSTANCE {
    string rel_id
    string predicate
    string subject_entity_id
    string object_entity_id
    float link_confidence
    string time_scope
  }

  EVIDENCE_LINK {
    string evlink_id
    string rel_id
    string snippet_id_optional
    string vsnippet_id_optional
    float ev_strength
  }
```

### 2.2 Non‑negotiable invariants (automated checks)
- **I1:** Every `RELATION_INSTANCE` has ≥1 `EVIDENCE_LINK`
- **I2:** Every `ENTITY` has ≥1 `ENTITY_MENTION` or `VISUAL_TAG`
- **I3:** Every evidence unit has resolvable provenance pointer (doc/page/offset OR image/bbox)
- **I4:** Confidence scores are computed from explicit components (OCR quality, source prior, ambiguity, audit agreement)
- **I5:** `release_tier` controls export; no raw archive content appears in open bundle

---

## 3) Confirmed release tiers (your policy, fixed)

### 3.1 Source groups
- **Derived‑only (archives):**
  - `source_group = chaozhou_archive` (潮州档案馆 folder)
  - `source_group = guangdong_archive` (广东省档案馆 folder)
- **Open (other folders):**
  - `source_group = open_sources`

### 3.2 Data Asset & License Matrix (final)
| Source group / folder | Raw open? | Public release (must provide) | Restricted |
|---|---:|---|---|
| **Chaozhou Archives** | No | **Derived‑only:** schema, codebook, entities, relations, time attributes, uncertainty, evidence pointers (doc/page/offset; image/bbox), **embeddings**, aggregate stats; optional watermarked thumbnails *if permitted* | high‑res scans/photos, full OCR text, high‑res plates |
| **Guangdong Provincial Archives** | No | **Derived‑only:** same as above | same as above |
| **All other folders** | Yes | **Open:** raw text/images/snippets/visual crops (where permitted) + all derived assets | N/A |

### 3.3 Bundle export rule (hard constraint)
- If `release_tier = derived_only` → **export derived artifacts + pointers only** (no raw text, no high‑res images)
- If `release_tier = open` → export raw + derived

---

## 4) Metadata inference rules from folder structure (auditable + overrideable)

### 4.1 Why this exists
Your folder organization (region/institution folders) is useful for auto‑filling metadata fields.  
To be publishable, these must be **explicit rules**, not implicit assumptions.

### 4.2 Priority and logging (must implement)
**Priority:** `manual_value` > `rule_inference` > `unknown`  
For every inferred field, store:
- `*_inferred` (bool), `*_rule_id`, `*_rule_evidence` (trigger path substring)

### 4.3 Rule table (example; extend as needed)
| rule_id | Trigger condition (on `source_path`) | Output fields | Priority |
|---|---|---|---:|
| R01 | contains `广东省档案馆` OR `省档案馆` | `source_owner=guangdong_provincial_archives`, `source_group=guangdong_archive`, `release_tier=derived_only` | 100 |
| R02 | contains `潮州档案馆` | `source_owner=chaozhou_archives`, `source_group=chaozhou_archive`, `release_tier=derived_only` | 100 |
| R10 | contains `汕头` | `source_owner=shantou_*` (or `unknown` if ambiguous), `source_group=open_sources`, `release_tier=open` | 60 |
| R20 | contains `方志` OR `志书` | `source_type=gazetteer` | 50 |
| R21 | contains `报刊` OR `报纸` | `source_type=newspaper` | 50 |
| R30 | contains `整理` OR `汇编` | `source_type=compiled_secondary` | 40 |
| R99 | else | `source_owner=unknown`, `source_type=unknown` | 0 |

> Keep high‑precision triggers at higher priority (e.g., “广东省档案馆” > “省档案馆”).

### 4.4 Inference accuracy audit (required)
- Randomly sample **N=100** documents with inferred fields
- Manually verify `source_owner/source_type/period/release_tier`
- Report accuracy and main error patterns in the quality report  
**Gate target:** ≥95% accuracy on `release_tier` (critical); ≥85% on `source_type` acceptable with error analysis

### 4.5 Deliverable: `rules.yaml`
You must provide a machine‑readable rule file (YAML/JSON) to reproduce inference.

---

## 5) End‑to‑end pipeline (raw → evidence units → entities → relations → bundles)

### 5.1 Ingestion & OCR provenance
- Assign `doc_id` and record `source_path`
- Run metadata inference rules **only when manual metadata missing**
- OCR outputs must store `page_no` and OCR quality `q(OCR)`; raw scans stored under restricted storage when required

### 5.2 Cleaning & normalization
- Deterministic normalization (punctuation, numerals, dates)
- Store both original and normalized strings for reproducibility

---

## 6) Algorithmic Innovation 1 — EUSO (Evidence Unit Segmentation Optimization)

**Goal:** produce minimal, citable snippets optimized for:
- semantic coherence
- target length range (80–250 Chinese chars)
- downstream entity/relationship extraction yield

**Method:** dynamic programming over candidate boundaries maximizing:

\[
\max_{S} \sum_k \Big(\lambda_1 Coh(s_k) + \lambda_2 Cover(s_k) - \lambda_3 LenPenalty(s_k) - \lambda_4 Redundancy(s_k)\Big)
\]

**Baselines (required):**
- B0: paragraph segmentation
- B1: fixed window segmentation (target length ± overlap)

**Metrics (required):**
- % snippets within target range
- average coherence (intra‑snippet embedding similarity)
- downstream entity‑link F1 delta vs baselines

---

## 7) Entity extraction + Algorithmic Innovation 2 — PWC (Provenance‑Weighted Canonicalization)

### 7.1 Mention detection (hybrid)
- rules + domain lexicon (from codebook/glossary)
- optional NER model (no fine‑tuning required)

### 7.2 PWC canonicalization (innovation)
Build mention graph with weighted edges:

\[
w_{ij}= \alpha sim_{lex} + \beta sim_{emb} + \gamma PMI - \delta TempInconsistency
\]
and then apply provenance weighting:
\[
w_{ij} \leftarrow w_{ij}\cdot r(doc)\cdot q(OCR)
\]

Run constraint‑aware community detection with must‑link/cannot‑link constraints.

**Baselines (required):**
- exact match normalization
- edit‑distance clustering (no provenance weighting)

**Gold set (required):**
- 300–500 mentions manually clustered (stratified by entity type)

**Metrics:**
- pairwise F1, purity, NMI
- error taxonomy

---

## 8) Algorithmic Innovation 3 — UAEL (Uncertainty‑Aware Evidence Linking)

### 8.1 Minimal predicate set (Step 2‑friendly)
- `uses_technique(Actor, Technique)`
- `features_motif(WorkType/Artifact, Motif)`
- `produces(Actor, WorkType)`
- `exports_to(Actor/Place, Market/Place)`
- `occurs_in(Event/Policy, Place/Time)`
- `drives_change(Event/Policy, Technique/Motif/Market)`

### 8.2 Confidence model
\[
Conf(link)= \sigma\big(
w_1 p_{RE} + w_2 Agree_{audit} + w_3 r(doc) + w_4 q(OCR) - w_5 Ambiguity
\big)
\]

**Baselines (required):**
- rule‑only without uncertainty
- extractor‑only without provenance priors

**Evaluation (required):**
- verify 300–600 relations (balanced by predicate)
- report precision/recall/F1 + confidence calibration curve

---

## 9) Algorithmic Innovation 4 — TVEA‑A (Option A only, no training)

### 9.1 TVEA‑A method (locked)
- Use a pretrained multilingual CLIP variant (e.g., **Chinese‑CLIP**) to embed:
  - text queries: motif/technique canonical name + glossary prompt expansion
  - visual snippets: bbox crops → image embeddings
- L2‑normalize embeddings and compute cosine similarity
- Retrieve **Top‑k** visual snippets for each text entity

### 9.2 Baselines (required)
- Baseline‑1: keyword match over captions/filenames/metadata  
- (optional) Baseline‑2: weak visual baseline (color/texture)

### 9.3 Evaluation (required)
- labeled set: 200–400 motif↔visual snippet alignments (expert verified)
- metrics: Recall@K (1/5/10), MRR, mAP
- error analysis taxonomy (≥5 classes): degraded scans, fine‑grained motif confusion, terminology aliasing, composition/context dependence, material/technique appearance shift

### 9.4 Release‑tier compatibility
- For `derived_only` sources: release **embeddings + bbox geometry + ranked lists** (thumbnails only if permitted)

---

## 10) Human‑in‑the‑loop audit loop (heritage trust requirement)

### 10.1 Audit targets (minimum)
- Top 500 entities by frequency (stratified by type)
- Top 300 relations by confidence (balanced)
- Top 200 TVEA alignments by confidence + sample of low confidence

### 10.2 Outputs (must include)
- agreement: Cohen’s Kappa (or agreement rate)
- correction logs:
  - must‑link/cannot‑link constraints for PWC
  - calibration updates for UAEL confidence bins
  - glossary/prompt updates for TVEA
- report **pre‑audit vs post‑audit** improvements

---

## 11) Quality & reliability experiments (must be included)

### 11.1 OCR quality audit
- sample: 30 pages per period (90 total), stratified by source type
- metric: CER on manual ground truth subset + OCR confidence distribution
- output: `q(OCR)` model used in UAEL

### 11.2 Annotation reliability
- double‑code ≥2,000 snippets or ≥8–10% (stratified)
- report Kappa for key code groups + disagreement taxonomy

### 11.3 Provenance integrity checks (100% pass required)
- no dangling IDs
- invariants I1–I5 all pass
- pipeline rerun reproduces same IDs + headline stats

### 11.4 Inference accuracy audit (from §4.4)
- report accuracy of inferred fields and failure modes

---

## 12) Export formats (Step 2 ready) + bundle logic

### 12.1 Required exports
- `graph.json` (nodes, edges, time, uncertainty, evidence pointers)
- `snippets_index.json` (snippet_id → provenance + text **open only**)
- `visual_index.json` (vsnippet_id → bbox + embedding; thumbnail optional)
- `entity_to_visual_evidence.json` (entity_id → top‑k vsnippet_id + score)
- `edge_to_evidence.json` (edge_id → evidence IDs)

### 12.2 Bundle construction (must be automatic)
- `release/open/`: only `release_tier=open` items + raw evidence
- `release/derived/`: all sources but **no raw archive content**
- `release/restricted/`: raw archive scans/high‑res images/full OCR text (internal only)

---

## 13) Strict gates (do not proceed to Step 2 unless all pass)

### Gate A: FAIR + provenance + no leakage
- [ ] ≥95% snippets have valid doc/page/offset
- [ ] 100% relations have ≥1 evidence link
- [ ] Open + Derived bundles build cleanly
- [ ] Automated test confirms **no raw archive content** in open bundle

### Gate B: innovation validated vs baselines
- [ ] EUSO improves at least one downstream metric vs paragraph/window baseline
- [ ] PWC improves canonicalization pairwise F1 by ≥10 points vs string baseline
- [ ] UAEL confidence is calibrated (precision increases with confidence bins)
- [ ] TVEA‑A beats keyword baseline on Recall@K or mAP + structured error analysis

### Gate C: audit loop
- [ ] audit complete + agreement reported + corrections applied + improvement shown

### Gate D: Step 2 readiness
- [ ] time/type filtering works on `graph.json`
- [ ] any node/edge can retrieve evidence pointers instantly
- [ ] uncertainty available for UI filtering/explanation (opacity, badges, thresholds)

---

## 14) Deliverables checklist (what reviewers will see)

- `schema.json`, `data_dictionary.md`, `codebook.yml`
- `datasheet.md` (explicit release tiers + ethics + bias)
- `rules.yaml` (metadata inference rules)
- `pipeline/` scripts (ingest → EUSO → PWC → UAEL → TVEA‑A → export)
- `quality_report.md` (OCR, annotation, inference audit, human audit, calibration, TVEA metrics)
- `release/open/` + `release/derived/` (+ internal `release/restricted/`)
- demo notebook/script reproducing main tables/figures from open+derived bundles

---

## Appendix: minimal pseudocode (for reproducibility)

### Metadata inference (overrideable)
```text
for doc in documents:
  if doc.source_owner is empty:
    apply highest-priority matching rule -> set owner; log inferred=true, rule_id, evidence_path
  if doc.source_type is empty:
    apply rules -> set type; log
  if doc.period is empty:
    infer from year/title/path -> set period; log
```

### EUSO (DP segmentation)
```text
for each page:
  C = candidate_boundaries(page)
  dp[i] = best score up to C[i]
  back[i] = best predecessor
  dp[0]=0
  for i=1..|C|:
    dp[i] = max_j dp[j] + score(span(C[j], C[i]))
  reconstruct segments via back[]
```

### TVEA‑A (CLIP retrieval)
```text
for entity in motif_or_technique_entities:
  q = clip_text_embed(prompt_expand(entity.name, glossary))
  retrieve top-k visual_snippets by cosine(q, clip_image_embed(vsnip))
  store (entity_id -> [vsnippet_id, score])
```
