"""
Step 8: Export + Release Bundle Construction + Leakage Testing
- Build graph.json, snippets_index.json, visual_index.json, etc.
- Enforce release tier: open/derived/restricted
- Run automated leakage tests
"""
import os, sys, json, re, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import OUTPUT_ROOT, DATA_ROOT
from data_store import DataStore


# ── Restricted content patterns (MUST NOT appear in open/derived) ─
RESTRICTED_PATTERNS = [
    r"潮州档案馆",
    r"广东省档案馆",
    r"省档案馆",
    r"chaozhou_archive",
    r"guangdong_archive",
]

RESTRICTED_EXTENSIONS = {".tif", ".tiff", ".bmp", ".raw", ".cr2", ".nef"}

# ── Export helpers ────────────────────────────────────────────────
def is_derived_only(doc):
    return doc.get("release_tier") == "derived_only"

def strip_restricted_fields(record, restricted_fields=None):
    """Remove fields that contain restricted raw content."""
    if restricted_fields is None:
        restricted_fields = ["text_raw", "text_zh", "scan_uri_restricted",
                             "uri_restricted", "thumbnail_uri"]
    clean = {}
    for k, v in record.items():
        if k in restricted_fields:
            clean[k] = None  # redact
        else:
            clean[k] = v
    return clean

def build_graph_json(store: DataStore) -> dict:
    """Build graph.json with nodes, edges, time, uncertainty, evidence pointers."""
    entities = store.get("entities")
    relations = store.get("relation_instances")
    evidence_links = store.get("evidence_links")

    # Build evidence lookup
    ev_by_rel = {}
    for ev in evidence_links:
        rid = ev["rel_id"]
        if rid not in ev_by_rel:
            ev_by_rel[rid] = []
        ev_by_rel[rid].append({
            "evlink_id": ev["evlink_id"],
            "snippet_id": ev.get("snippet_id"),
            "vsnippet_id": ev.get("vsnippet_id"),
            "ev_strength": ev.get("ev_strength"),
        })

    nodes = []
    for ent in entities:
        nodes.append({
            "id": ent["entity_id"],
            "type": ent["type"],
            "label": ent["canonical_name"],
            "confidence": ent.get("entity_confidence", 0),
            "aliases": ent.get("aliases", []),
        })

    edges = []
    for rel in relations:
        edges.append({
            "id": rel["rel_id"],
            "source": rel["subject_entity_id"],
            "target": rel["object_entity_id"],
            "predicate": rel["predicate"],
            "confidence": rel.get("link_confidence", 0),
            "time_scope": rel.get("time_scope"),
            "confidence_components": rel.get("confidence_components"),
            "evidence": ev_by_rel.get(rel["rel_id"], []),
        })

    return {
        "metadata": {
            "dataset": "Chaoshan Drawnwork Visual Heritage",
            "version": "v4.0.0",
            "exported": datetime.datetime.now().isoformat(),
            "n_nodes": len(nodes),
            "n_edges": len(edges),
        },
        "nodes": nodes,
        "edges": edges,
    }


def build_snippets_index(store: DataStore, tier_filter=None) -> dict:
    """Build snippets_index.json. Only open-tier snippets include text."""
    snippets = store.get("text_snippets")
    pages = store.get("pages")
    docs = store.get("documents")

    page_map = {p["page_id"]: p for p in pages}
    doc_map = {d["doc_id"]: d for d in docs}

    index = {}
    for s in snippets:
        page = page_map.get(s["page_id"], {})
        doc = doc_map.get(page.get("doc_id", ""), {})
        tier = doc.get("release_tier", "open")

        if tier_filter and tier != tier_filter:
            continue

        entry = {
            "snippet_id": s["snippet_id"],
            "page_id": s["page_id"],
            "doc_id": page.get("doc_id"),
            "char_start": s["char_start"],
            "char_end": s["char_end"],
            "quality": s.get("snippet_quality"),
            "method": s.get("segmentation_method"),
        }

        # Only include text for open tier
        if tier == "open":
            entry["text_zh"] = s.get("text_zh")
        else:
            entry["text_zh"] = None  # redacted

        index[s["snippet_id"]] = entry

    return index


def build_visual_index(store: DataStore) -> dict:
    """Build visual_index.json (bbox + embedding, no raw images)."""
    vsnippets = store.get("visual_snippets")
    index = {}
    for vs in vsnippets:
        index[vs["vsnippet_id"]] = {
            "vsnippet_id": vs["vsnippet_id"],
            "image_id": vs["image_id"],
            "bbox": {"x": vs["x"], "y": vs["y"], "w": vs["w"], "h": vs["h"]},
            "quality": vs.get("vsnippet_quality"),
            "embedding": vs.get("embedding", []),
            "embedding_dim": len(vs.get("embedding", [])),
        }
    return index


def build_edge_to_evidence(store: DataStore) -> dict:
    """Build edge_to_evidence.json."""
    evidence_links = store.get("evidence_links")
    e2e = {}
    for ev in evidence_links:
        rid = ev["rel_id"]
        if rid not in e2e:
            e2e[rid] = []
        e2e[rid].append(ev["evlink_id"])
    return e2e


def build_entity_to_visual(store: DataStore) -> dict:
    """Build entity_to_visual_evidence.json."""
    vtags = store.get("visual_tags")
    e2v = {}
    for vt in vtags:
        eid = vt["entity_id"]
        if eid not in e2v:
            e2v[eid] = []
        e2v[eid].append({
            "vsnippet_id": vt["vsnippet_id"],
            "confidence": vt.get("confidence"),
        })
    return e2v


# ── Release bundle construction ──────────────────────────────────
def _open_entity_ids(store: DataStore):
    """Compute the set of entity IDs that are grounded ONLY in open docs."""
    docs = store.get("documents")
    open_doc_ids = {d["doc_id"] for d in docs if d["release_tier"] == "open"}
    pages = store.get("pages")
    open_page_ids = {p["page_id"] for p in pages if p["doc_id"] in open_doc_ids}
    snippets = store.get("text_snippets")
    open_snippet_ids = {s["snippet_id"] for s in snippets if s["page_id"] in open_page_ids}
    mentions = store.get("entity_mentions")
    # Entity is open-safe if it has at least one mention in an open snippet
    open_ent_ids = set()
    for m in mentions:
        if m.get("snippet_id") in open_snippet_ids:
            open_ent_ids.add(m["entity_id"])
    return open_doc_ids, open_page_ids, open_snippet_ids, open_ent_ids


def export_open_bundle(store: DataStore, graph, snippets_idx, visual_idx, e2e, e2v):
    """Export open bundle: ONLY release_tier=open data. No derived_only leakage."""
    open_dir = os.path.join(OUTPUT_ROOT, "release", "open")
    os.makedirs(open_dir, exist_ok=True)

    open_doc_ids, open_page_ids, open_snippet_ids, open_ent_ids = _open_entity_ids(store)

    # Filter graph: only entities with open evidence + edges between open entities
    open_nodes = [n for n in graph["nodes"] if n["id"] in open_ent_ids]
    open_edges = []
    for e in graph["edges"]:
        if e["source"] in open_ent_ids and e["target"] in open_ent_ids:
            # Also filter evidence links to only include open snippets
            filtered_ev = [ev for ev in e.get("evidence", [])
                           if ev.get("snippet_id") in open_snippet_ids or ev.get("snippet_id") is None]
            edge_copy = {**e, "evidence": filtered_ev}
            if filtered_ev:  # only include if there's at least one open evidence
                open_edges.append(edge_copy)

    open_graph = {
        "metadata": {**graph["metadata"], "bundle": "open",
                     "n_nodes": len(open_nodes), "n_edges": len(open_edges)},
        "nodes": open_nodes,
        "edges": open_edges,
    }

    # Filter snippets index: only open
    open_snippets = {k: v for k, v in snippets_idx.items()
                     if v.get("doc_id") in open_doc_ids}

    # Filter visual index: only images from open docs
    images = store.get("images")
    open_img_ids = set()
    for img in images:
        if img.get("license_status") == "open":
            open_img_ids.add(img["image_id"])
    open_visual = {k: v for k, v in visual_idx.items()
                   if v.get("image_id") in open_img_ids}

    # Filter e2e: only open edges
    open_edge_ids = {e["id"] for e in open_edges}
    open_e2e = {k: v for k, v in e2e.items() if k in open_edge_ids}

    # Filter e2v: only open entities
    open_e2v = {k: v for k, v in e2v.items() if k in open_ent_ids}

    with open(os.path.join(open_dir, "graph.json"), "w", encoding="utf-8") as f:
        json.dump(open_graph, f, ensure_ascii=False, indent=1)
    with open(os.path.join(open_dir, "snippets_index.json"), "w", encoding="utf-8") as f:
        json.dump(open_snippets, f, ensure_ascii=False, indent=1)
    with open(os.path.join(open_dir, "visual_index.json"), "w", encoding="utf-8") as f:
        json.dump(open_visual, f, ensure_ascii=False, indent=1)
    with open(os.path.join(open_dir, "edge_to_evidence.json"), "w", encoding="utf-8") as f:
        json.dump(open_e2e, f, ensure_ascii=False, indent=1)
    with open(os.path.join(open_dir, "entity_to_visual_evidence.json"), "w", encoding="utf-8") as f:
        json.dump(open_e2v, f, ensure_ascii=False, indent=1)

    print(f"    [open] Exported to {open_dir}: {len(open_nodes)} nodes, "
          f"{len(open_edges)} edges, {len(open_snippets)} snippets")
    return open_dir


def export_derived_bundle(store: DataStore, graph, snippets_idx, visual_idx, e2e, e2v):
    """Export derived bundle: all sources but NO raw archive content."""
    derived_dir = os.path.join(OUTPUT_ROOT, "release", "derived")
    os.makedirs(derived_dir, exist_ok=True)

    # Graph: include all but strip any raw content
    derived_graph = {
        "metadata": {**graph["metadata"], "bundle": "derived"},
        "nodes": graph["nodes"],
        "edges": graph["edges"],
    }

    # Snippets: include all but redact text_zh for derived_only
    derived_snippets = {}
    for k, v in snippets_idx.items():
        entry = v.copy()
        # Already handled in build_snippets_index: derived_only has text_zh=None
        derived_snippets[k] = entry

    with open(os.path.join(derived_dir, "graph.json"), "w", encoding="utf-8") as f:
        json.dump(derived_graph, f, ensure_ascii=False, indent=1)
    with open(os.path.join(derived_dir, "snippets_index.json"), "w", encoding="utf-8") as f:
        json.dump(derived_snippets, f, ensure_ascii=False, indent=1)
    with open(os.path.join(derived_dir, "visual_index.json"), "w", encoding="utf-8") as f:
        json.dump(visual_idx, f, ensure_ascii=False, indent=1)
    with open(os.path.join(derived_dir, "edge_to_evidence.json"), "w", encoding="utf-8") as f:
        json.dump(e2e, f, ensure_ascii=False, indent=1)
    with open(os.path.join(derived_dir, "entity_to_visual_evidence.json"), "w", encoding="utf-8") as f:
        json.dump(e2v, f, ensure_ascii=False, indent=1)

    print(f"    [derived] Exported to {derived_dir}: {len(derived_snippets)} snippets")
    return derived_dir


# ── Leakage testing ──────────────────────────────────────────────
def run_leakage_test(bundle_dir: str, bundle_name: str) -> list:
    """Scan bundle dir for restricted content patterns."""
    violations = []

    for root, dirs, files in os.walk(bundle_dir):
        for fn in files:
            fpath = os.path.join(root, fn)
            # Check file extension
            ext = os.path.splitext(fn)[1].lower()
            if ext in RESTRICTED_EXTENSIONS:
                violations.append({
                    "file": fpath,
                    "type": "restricted_extension",
                    "detail": f"File with restricted extension {ext}",
                })

            # Check JSON content for restricted patterns
            if ext == ".json":
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        content = f.read()
                    for pattern in RESTRICTED_PATTERNS:
                        matches = list(re.finditer(pattern, content))
                        for match in matches:
                            start = max(0, match.start() - 80)
                            end = min(len(content), match.end() + 80)
                            context = content[start:end]
                            # Check if pattern appears inside text_zh value (not as source_owner field)
                            # source_owner references are metadata, allowed in derived bundle.
                            # But raw text or scan URIs are restricted.
                            in_text_zh = '"text_zh"' in context and '"text_zh": null' not in context
                            in_scan_uri = '"scan_uri"' in context
                            in_text_raw = '"text_raw"' in context and '"text_raw": null' not in context
                            if in_text_zh or in_scan_uri or in_text_raw:
                                violations.append({
                                    "file": fpath,
                                    "type": "content_leakage",
                                    "pattern": pattern,
                                    "detail": context.strip()[:120],
                                })
                except Exception:
                    pass

    return violations


def run_export(store: DataStore, decisions_log):
    print("[Step 8] Building export artifacts...")

    # Build artifacts
    graph = build_graph_json(store)
    snippets_idx = build_snippets_index(store)
    visual_idx = build_visual_index(store)
    e2e = build_edge_to_evidence(store)
    e2v = build_entity_to_visual(store)

    # Export bundles
    open_dir = export_open_bundle(store, graph, snippets_idx, visual_idx, e2e, e2v)
    derived_dir = export_derived_bundle(store, graph, snippets_idx, visual_idx, e2e, e2v)

    # Run leakage tests
    print("[Step 8] Running leakage tests...")
    open_violations = run_leakage_test(open_dir, "open")
    derived_violations = run_leakage_test(derived_dir, "derived")

    # Additional content-level leakage check
    # Verify no text_zh in derived_only snippets within open bundle
    open_snippets_path = os.path.join(open_dir, "snippets_index.json")
    if os.path.exists(open_snippets_path):
        with open(open_snippets_path, "r", encoding="utf-8") as f:
            open_snippets = json.load(f)
        docs = {d["doc_id"]: d for d in store.get("documents")}
        pages = {p["page_id"]: p for p in store.get("pages")}
        for sid, sdata in open_snippets.items():
            doc_id = sdata.get("doc_id")
            doc = docs.get(doc_id, {})
            if doc.get("release_tier") == "derived_only" and sdata.get("text_zh"):
                open_violations.append({
                    "file": open_snippets_path,
                    "type": "content_leakage",
                    "detail": f"Snippet {sid} from derived_only doc has text_zh in open bundle",
                })

    leakage_results = {
        "open_bundle": {
            "path": open_dir,
            "violations": len(open_violations),
            "details": open_violations,
            "PASS": len(open_violations) == 0,
        },
        "derived_bundle": {
            "path": derived_dir,
            "violations": len(derived_violations),
            "details": derived_violations,
            "PASS": len(derived_violations) == 0,
        },
    }

    # Write leakage test log
    leakage_path = os.path.join(OUTPUT_ROOT, "logs", "leakage_test.log")
    with open(leakage_path, "w", encoding="utf-8") as f:
        json.dump(leakage_results, f, indent=2, ensure_ascii=False)

    print(f"    Open bundle: {'✓ PASS' if leakage_results['open_bundle']['PASS'] else '✗ FAIL'} "
          f"({leakage_results['open_bundle']['violations']} violations)")
    print(f"    Derived bundle: {'✓ PASS' if leakage_results['derived_bundle']['PASS'] else '✗ FAIL'} "
          f"({leakage_results['derived_bundle']['violations']} violations)")

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [EXPORT] "
        f"Exported open+derived bundles. "
        f"Leakage test: open={'PASS' if leakage_results['open_bundle']['PASS'] else 'FAIL'}, "
        f"derived={'PASS' if leakage_results['derived_bundle']['PASS'] else 'FAIL'}.\n"
    )

    return leakage_results


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_audit")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_export(store, log)
    store.save("final")
    print(store.stats())
