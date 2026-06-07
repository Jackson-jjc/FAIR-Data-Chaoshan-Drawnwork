#!/usr/bin/env python3
"""
=================================================================
Step 1 (v4) – Full Pipeline Entry Point
Chaoshan Drawnwork Visual Heritage Dataset
Evidence-Linked FAIR Dataset Experiment
=================================================================
Runs all steps sequentially: Setup → Ingestion → OCR → EUSO →
PWC → UAEL → TVEA-A → Audit → Export → Gate Checks

Supports --resume-from N and --stop-after N for phased execution.
=================================================================
"""
import os, sys, json, time, datetime, traceback, gc, ctypes

# Ensure pipeline dir is on path
PIPELINE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PIPELINE_DIR)

from config import OUTPUT_ROOT, DATA_ROOT, get_run_config, RANDOM_SEED
import random, numpy as np
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ── Checkpoint tag for each step ──────────────────────────────────
# Maps step number → checkpoint tag saved AFTER that step completes
CHECKPOINT_TAGS = {
    1: "after_ingestion",
    2: "after_ocr",
    3: "after_euso",
    4: "after_pwc",
    5: "after_uael",
    6: "after_tvea",
    7: "after_audit",
    8: "final",
}


def log_msg(msg: str):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def _mem_mb():
    """Return current RSS in MB (Linux only)."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except Exception:
        pass
    return 0


def _cgroup_mem_mb():
    """Return cgroup memory usage in MB (what SLURM tracks)."""
    # Try to find the cgroup memory directory for this job
    uid = os.getuid()
    job_id = os.environ.get("SLURM_JOB_ID", "")
    search_paths = [
        f"/sys/fs/cgroup/memory/slurm/uid_{uid}/job_{job_id}",
        f"/sys/fs/cgroup/memory/system.slice/slurmstepd.scope/job_{job_id}",
        "/sys/fs/cgroup/memory",
    ]
    for base in search_paths:
        usage_file = os.path.join(base, "memory.usage_in_bytes")
        if os.path.exists(usage_file):
            try:
                with open(usage_file) as f:
                    return int(f.read().strip()) / (1024 * 1024)
            except Exception:
                continue
    # cgroup v2 fallback
    try:
        with open("/sys/fs/cgroup/memory.current") as f:
            return int(f.read().strip()) / (1024 * 1024)
    except Exception:
        pass
    return -1


def _cgroup_breakdown():
    """Return cgroup memory breakdown (cache, rss, etc.) in MB."""
    uid = os.getuid()
    job_id = os.environ.get("SLURM_JOB_ID", "")
    search_paths = [
        f"/sys/fs/cgroup/memory/slurm/uid_{uid}/job_{job_id}",
        f"/sys/fs/cgroup/memory/system.slice/slurmstepd.scope/job_{job_id}",
        "/sys/fs/cgroup/memory",
    ]
    for base in search_paths:
        stat_file = os.path.join(base, "memory.stat")
        if os.path.exists(stat_file):
            try:
                result = {}
                with open(stat_file) as f:
                    for line in f:
                        parts = line.split()
                        if len(parts) == 2 and parts[0] in (
                            "cache", "rss", "mapped_file", "dirty",
                            "writeback", "inactive_anon", "active_anon",
                            "inactive_file", "active_file", "shmem"
                        ):
                            result[parts[0]] = int(parts[1]) / (1024 * 1024)
                return result
            except Exception:
                continue
    return {}


def _malloc_trim():
    """Force glibc to return free memory to OS."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def _mem_report(label: str):
    """Print comprehensive memory report."""
    rss = _mem_mb()
    cg = _cgroup_mem_mb()
    parts = [f"RSS={rss:.0f}MB"]
    if cg >= 0:
        parts.append(f"cgroup={cg:.0f}MB({cg/1024:.1f}GB)")
    # Get breakdown
    bd = _cgroup_breakdown()
    if bd:
        cache = bd.get("cache", 0)
        cg_rss = bd.get("rss", 0)
        mapped = bd.get("mapped_file", 0)
        parts.append(f"cache={cache:.0f}MB")
        parts.append(f"cg_rss={cg_rss:.0f}MB")
        parts.append(f"mapped={mapped:.0f}MB")
    # Also log /proc/self/io read_bytes
    try:
        with open("/proc/self/io") as f:
            for line in f:
                if line.startswith("read_bytes:"):
                    rb = int(line.split()[1]) / (1024 * 1024)
                    parts.append(f"io_read={rb:.0f}MB")
                elif line.startswith("write_bytes:"):
                    wb = int(line.split()[1]) / (1024 * 1024)
                    parts.append(f"io_write={wb:.0f}MB")
    except Exception:
        pass
    log_msg(f"  [mem] {label}: {', '.join(parts)}")


def _reload_store(store, tag, decisions_log):
    """Save, delete, gc, reload – reclaims C-level memory from previous step."""
    store.save(tag)
    _mem_report(f"After save '{tag}'")
    del store
    gc.collect()
    _malloc_trim()
    _mem_report(f"After gc+trim")
    from data_store import DataStore
    store = DataStore(OUTPUT_ROOT)
    store.load(tag)
    _mem_report(f"After reload '{tag}'")
    return store


def _should_run(step_num: int, resume_from: int, stop_after: int) -> bool:
    """Check if a step should run given resume/stop parameters."""
    return resume_from <= step_num <= stop_after


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-from", type=int, default=0,
                        help="Resume from step N (0=start, 3=skip OCR, etc.)")
    parser.add_argument("--stop-after", type=int, default=9,
                        help="Stop after step N (5=stop before TVEA, etc.)")
    args, _ = parser.parse_known_args()
    resume_from = args.resume_from
    stop_after = args.stop_after

    t0 = time.time()
    log_msg("=" * 60)
    log_msg("Step 1 (v4) Pipeline – Chaoshan Drawnwork FAIR Dataset")
    log_msg(f"DATA_ROOT:   {DATA_ROOT}")
    log_msg(f"OUTPUT_ROOT: {OUTPUT_ROOT}")
    log_msg(f"Steps: {resume_from} → {stop_after}")
    if resume_from > 0:
        log_msg(f"RESUMING from Step {resume_from}")
    if stop_after < 9:
        log_msg(f"STOPPING after Step {stop_after}")
    log_msg("=" * 60)
    _mem_report("Pipeline start")

    # ── Step 0: Setup ─────────────────────────────────────────────
    log_msg("[Step 0] Setting up output directories...")
    from s0_setup_dirs import setup
    setup()

    # Open decisions log
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    decisions_log = open(log_path, "a", encoding="utf-8")
    decisions_log.write(f"\n{'='*60}\n")
    decisions_log.write(f"Pipeline run started: {datetime.datetime.now().isoformat()}\n")
    decisions_log.write(f"Steps: {resume_from} → {stop_after}\n")
    decisions_log.write(f"{'='*60}\n\n")

    # Save run config
    cfg_path = os.path.join(OUTPUT_ROOT, "logs", "run_config.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(get_run_config(), f, ensure_ascii=False, indent=2)

    from data_store import DataStore

    # ── Load the right checkpoint for resume ──────────────────────
    if resume_from > 1:
        # Find the latest checkpoint before resume_from
        for s in range(resume_from - 1, 0, -1):
            tag = CHECKPOINT_TAGS.get(s)
            if tag:
                chk_path = os.path.join(OUTPUT_ROOT, "release", "restricted",
                                         f"pages_{tag}.json")
                if os.path.exists(chk_path):
                    log_msg(f"  Loading checkpoint '{tag}' for resume from step {resume_from}...")
                    store = DataStore(OUTPUT_ROOT)
                    store.load(tag)
                    log_msg(f"  Loaded: {json.dumps(store.stats())}")
                    _mem_report(f"After loading '{tag}'")
                    break
        else:
            log_msg("[WARN] No checkpoint found, starting with empty store")
            store = DataStore(OUTPUT_ROOT)
    else:
        store = DataStore(OUTPUT_ROOT)

    # ── Step 1: Ingestion ─────────────────────────────────────────
    if _should_run(1, resume_from, stop_after):
        log_msg("[Step 1] Ingestion + metadata inference...")
        from s1_ingestion import run_ingestion
        try:
            run_ingestion(store, decisions_log)
            store.save("after_ingestion")
        except Exception as e:
            log_msg(f"[ERROR] Ingestion failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] Ingestion: {e}\n")
    else:
        log_msg("[Step 1] Skipped")

    # ── Step 2: OCR ───────────────────────────────────────────────
    if _should_run(2, resume_from, stop_after):
        log_msg("[Step 2] OCR + quality scoring...")
        _mem_report("Before OCR")
        from s2_ocr import run_ocr
        try:
            run_ocr(store, decisions_log)
            store = _reload_store(store, "after_ocr", decisions_log)
        except Exception as e:
            log_msg(f"[ERROR] OCR failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] OCR: {e}\n")
    else:
        log_msg("[Step 2] Skipped")

    # ── Step 3: EUSO ──────────────────────────────────────────────
    if _should_run(3, resume_from, stop_after):
        log_msg("[Step 3] EUSO segmentation...")
        _mem_report("Before EUSO")
        from s3_euso import run_euso
        try:
            store_out, euso_metrics = run_euso(store, decisions_log)
            store = store_out
            # text_raw already stripped inside run_euso; strip any remaining
            for pg in store.get("pages"):
                pg.pop("text_raw", None)
            _mem_report("Before EUSO save")
            store = _reload_store(store, "after_euso", decisions_log)
        except Exception as e:
            log_msg(f"[ERROR] EUSO failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] EUSO: {e}\n")
    else:
        log_msg("[Step 3] Skipped")

    # ── Step 4: PWC Entities ──────────────────────────────────────
    if _should_run(4, resume_from, stop_after):
        log_msg("[Step 4] Entity extraction + PWC...")
        _mem_report("Before PWC")
        from s4_pwc_entities import run_entity_extraction
        try:
            store_out, pwc_metrics = run_entity_extraction(store, decisions_log)
            store = store_out
            store = _reload_store(store, "after_pwc", decisions_log)
        except Exception as e:
            log_msg(f"[ERROR] PWC failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] PWC: {e}\n")
    else:
        log_msg("[Step 4] Skipped")

    # ── Step 5: UAEL ─────────────────────────────────────────────
    if _should_run(5, resume_from, stop_after):
        log_msg("[Step 5] UAEL relation extraction...")
        _mem_report("Before UAEL")
        from s5_uael import run_uael
        try:
            store_out, uael_metrics = run_uael(store, decisions_log)
            store = store_out
            store.save("after_uael")
            gc.collect()
            _malloc_trim()
            _mem_report("After UAEL save")
        except Exception as e:
            log_msg(f"[ERROR] UAEL failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] UAEL: {e}\n")
    else:
        log_msg("[Step 5] Skipped")

    # ── Step 6: TVEA-A ───────────────────────────────────────────
    if _should_run(6, resume_from, stop_after):
        log_msg("[Step 6] TVEA-A text-visual alignment...")
        _mem_report("Before TVEA")
        from s6_tvea import run_tvea
        try:
            store_out, tvea_metrics = run_tvea(store, decisions_log)
            store = store_out
            store = _reload_store(store, "after_tvea", decisions_log)
        except Exception as e:
            log_msg(f"[ERROR] TVEA failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] TVEA: {e}\n")
    else:
        log_msg("[Step 6] Skipped")

    # ── Step 7: Audit ────────────────────────────────────────────
    if _should_run(7, resume_from, stop_after):
        log_msg("[Step 7] Human-in-the-loop audit...")
        _mem_report("Before Audit")
        from s7_audit import run_audit
        try:
            store_out, audit_metrics = run_audit(store, decisions_log)
            store = store_out
            store.save("after_audit")
            gc.collect()
            _malloc_trim()
        except Exception as e:
            log_msg(f"[ERROR] Audit failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] Audit: {e}\n")
    else:
        log_msg("[Step 7] Skipped")

    # ── Step 8: Export ───────────────────────────────────────────
    if _should_run(8, resume_from, stop_after):
        log_msg("[Step 8] Export + leakage test...")
        _mem_report("Before Export")
        from s8_export import run_export
        try:
            leakage_results = run_export(store, decisions_log)
            store.save("final")
            gc.collect()
        except Exception as e:
            log_msg(f"[ERROR] Export failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] Export: {e}\n")
    else:
        log_msg("[Step 8] Skipped")

    # ── Step 9: Gate Checks ──────────────────────────────────────
    if _should_run(9, resume_from, stop_after):
        log_msg("[Step 9] Gate checks + quality report...")
        _mem_report("Before Gates")
        from s9_gates import run_gates
        try:
            gates, all_pass = run_gates(store, decisions_log)
        except Exception as e:
            log_msg(f"[ERROR] Gates failed: {e}")
            traceback.print_exc()
            decisions_log.write(f"[ERROR] Gates: {e}\n")
            gates = {}
            all_pass = False
    else:
        log_msg("[Step 9] Skipped")
        gates = {}
        all_pass = None

    # ── Invariant Checks ─────────────────────────────────────────
    if stop_after >= 9:
        log_msg("[Final] Running invariant checks I1–I5...")
        inv_pass = store.print_invariants()
    else:
        log_msg(f"[Final] Stopped after step {stop_after}. Skipping invariant checks.")
        inv_pass = None

    # ── Summary ──────────────────────────────────────────────────
    elapsed = time.time() - t0
    log_msg("=" * 60)
    log_msg(f"Pipeline complete in {elapsed:.1f}s ({elapsed/60:.1f}min)")
    log_msg(f"Steps executed: {resume_from} → {stop_after}")
    log_msg(f"Data stats: {json.dumps(store.stats())}")
    _mem_report("Pipeline end")

    if all_pass is not None:
        log_msg(f"Gates: {'ALL PASS ✓' if all_pass else 'SOME FAILED ✗'}")
        for name in ["A", "B", "C", "D"]:
            g = gates.get(name, {})
            s = "PASS" if g.get("overall_pass") else "FAIL"
            log_msg(f"  Gate {name}: {s}")
    if inv_pass is not None:
        log_msg(f"Invariants: {'ALL PASS ✓' if inv_pass else 'SOME FAILED ✗'}")
    log_msg(f"Output: {OUTPUT_ROOT}")
    log_msg("=" * 60)

    decisions_log.write(f"\nPipeline steps {resume_from}-{stop_after} completed: {datetime.datetime.now().isoformat()}\n")
    decisions_log.write(f"Elapsed: {elapsed:.1f}s\n")
    if all_pass is not None:
        decisions_log.write(f"All gates pass: {all_pass}\n")
    decisions_log.close()

    # Generate data_dictionary.md and datasheet.md (only on full completion)
    if stop_after >= 9:
        generate_data_dictionary()
        generate_datasheet()

    return 0 if (all_pass is True or all_pass is None) else 1


def generate_data_dictionary():
    """Generate data_dictionary.md."""
    dd = """# Data Dictionary – Chaoshan Drawnwork Visual Heritage Dataset (v4)

## Tables

### DOCUMENT
| Field | Type | Description |
|-------|------|-------------|
| doc_id | string | Unique document identifier |
| title_zh | string | Chinese title |
| year | int/null | Publication year (if known) |
| period | string | Historical period (P1/P2/P3/unknown) |
| source_type | string | Document type (gazetteer, newspaper, etc.) |
| source_owner | string | Owning institution |
| source_path | string | Relative path from DATA_ROOT |
| source_group | string | Source group (chaozhou_archive, guangdong_archive, open_sources) |
| release_tier | string | open or derived_only |
| source_reliability_prior | float | Heuristic reliability r(doc) ∈ [0,1] |
| *_inferred | bool | Whether field was inferred by rules |
| *_rule_id | string | Which rule triggered inference |
| *_rule_evidence | string | Path substring that triggered the rule |

### PAGE
| Field | Type | Description |
|-------|------|-------------|
| page_id | string | Unique page identifier |
| doc_id | string | Parent document |
| page_no | int | Page number (1-indexed) |
| scan_uri_restricted | string | URI to scan (restricted access) |
| ocr_quality | float | OCR quality score q(OCR) ∈ [0,1] |
| text_raw | string | Raw OCR text (restricted; not exported to open/derived) |

### TEXT_SNIPPET
| Field | Type | Description |
|-------|------|-------------|
| snippet_id | string | Unique snippet identifier |
| page_id | string | Parent page |
| char_start | int | Start character offset in page text |
| char_end | int | End character offset in page text |
| text_zh | string/null | Chinese text (null for derived_only sources) |
| snippet_quality | float | Quality score |
| segmentation_method | string | EUSO, B0_paragraph, or B1_fixed_window |

### ENTITY
| Field | Type | Description |
|-------|------|-------------|
| entity_id | string | Unique entity identifier |
| type | string | Entity type (Person, Technique, Motif, etc.) |
| canonical_name | string | Canonical form from PWC |
| entity_confidence | float | Confidence score |
| aliases | list | Alternative surface forms |

### RELATION_INSTANCE
| Field | Type | Description |
|-------|------|-------------|
| rel_id | string | Unique relation identifier |
| predicate | string | Relation type |
| subject_entity_id | string | Subject entity |
| object_entity_id | string | Object entity |
| link_confidence | float | UAEL confidence score |
| time_scope | string | Historical period |
| confidence_components | object | Decomposed confidence (p_RE, audit, r_doc, q_ocr, ambiguity) |

### EVIDENCE_LINK
| Field | Type | Description |
|-------|------|-------------|
| evlink_id | string | Unique evidence link identifier |
| rel_id | string | Linked relation |
| snippet_id | string/null | Text evidence snippet |
| vsnippet_id | string/null | Visual evidence snippet |
| ev_strength | float | Evidence strength score |
"""
    path = os.path.join(OUTPUT_ROOT, "data_dictionary.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(dd)
    log_msg(f"  data_dictionary.md written")


def generate_datasheet():
    """Generate datasheet.md (Datasheets for Datasets format)."""
    ds = """# Datasheet – Chaoshan Drawnwork Visual Heritage Dataset (v4)

## Motivation
- **Purpose:** Evidence-linked FAIR dataset for Chaoshan drawnwork (潮汕抽纱) visual heritage research
- **Creator:** Research team, University of Southampton
- **Funding:** [To be specified]

## Composition
- **Instances:** Text evidence snippets, visual snippets, entities, relations
- **Modalities:** Chinese historical text (OCR), artifact photographs
- **Time span:** 1886–2000 (P1: 1886-1949, P2: 1949-1978, P3: 1978-2000)

## Collection Process
- **Sources:** Chaozhou Archives (潮州档案馆), Guangdong Provincial Archives (广东省档案馆), Shantou sources, compiled materials
- **OCR:** Tesseract + PyMuPDF native extraction
- **Quality:** q(OCR) per page, evidence-linked provenance

## Release Tiers & Ethics
- **Open bundle:** Raw + derived data from non-archive sources
- **Derived bundle:** Schema, entities, relations, evidence pointers, embeddings from all sources (NO raw archive content)
- **Restricted:** Raw archive scans/OCR text (internal access only)

### Access Controls
- Archive materials (潮州档案馆, 广东省档案馆) are **derived-only**: no raw text, no high-res images in public release
- Automated leakage testing ensures no restricted content in open/derived bundles

## Uses
- Visual heritage analytics (Step 2 system)
- Historical craft research
- Digital humanities knowledge graphs

## Distribution
- License: [To be specified]
- Format: JSON (graph.json, snippets_index.json, visual_index.json)

## Maintenance
- Version: v4.0.0
- Contact: [To be specified]
"""
    path = os.path.join(OUTPUT_ROOT, "datasheet.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(ds)
    log_msg(f"  datasheet.md written")


if __name__ == "__main__":
    sys.exit(main())
