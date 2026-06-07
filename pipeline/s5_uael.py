"""
Step 5: UAEL – Uncertainty-Aware Evidence Linking
Extract relations with confidence model: Conf = σ(w1*p_RE + w2*audit + w3*r(doc) + w4*q(OCR) - w5*ambiguity)
"""
import os, sys, re, json, math, random, datetime
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (OUTPUT_ROOT, RANDOM_SEED, PREDICATES,
                    UAEL_W1, UAEL_W2, UAEL_W3, UAEL_W4, UAEL_W5)
from data_store import DataStore

random.seed(RANDOM_SEED)

def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-max(min(x, 20), -20)))

# ── Relation extraction patterns ─────────────────────────────────
# Each pattern: (regex, predicate, subject_group_idx, object_group_idx, subject_type, object_type)

RELATION_PATTERNS = [
    # uses_technique
    (r'([\u4e00-\u9fff]{2,10}(?:公司|厂|社|组|匠人|工人|师傅|手工))\s*(?:采用|使用|运用|擅长|从事)\s*([\u4e00-\u9fff]{2,8}(?:绣|纱|针|花边|钩|织|缝|工艺|技术|技法))',
     "uses_technique", 1, 2, "Organization", "Technique"),
    (r'([\u4e00-\u9fff]{2,8}(?:绣|纱|针|花边|钩|织|缝|工艺|技术|技法))\s*(?:由|在)\s*([\u4e00-\u9fff]{2,10})',
     "uses_technique", 2, 1, "Organization", "Technique"),

    # features_motif
    (r'([\u4e00-\u9fff]{2,8}(?:品|产品|作品|台布|手帕|枕套|被面))\s*(?:以|绣有|饰以|图案为)\s*([\u4e00-\u9fff]{2,8}(?:纹|图案|花|龙|凤|鸟|鱼))',
     "features_motif", 1, 2, "WorkType", "Motif"),

    # produces
    (r'([\u4e00-\u9fff]{2,10}(?:公司|厂|社|工场|作坊))\s*(?:生产|制作|加工|出品|产)\s*([\u4e00-\u9fff]{2,8}(?:品|产品|台布|手帕|花边|绣品|抽纱))',
     "produces", 1, 2, "Organization", "WorkType"),

    # exports_to
    (r'([\u4e00-\u9fff]{2,8}(?:产品|抽纱|绣品|花边))\s*(?:出口|销往|远销|输往|运往)\s*([\u4e00-\u9fff]{2,10}|[A-Za-z]+)',
     "exports_to", 1, 2, "WorkType", "Market"),
    (r'(?:出口|外销|销往|远销)\s*([\u4e00-\u9fff]{2,10}|[A-Za-z]+)',
     "exports_to", None, 1, None, "Market"),

    # occurs_in
    (r'([\u4e00-\u9fff]{2,12}(?:运动|改革|事件|战争|革命|起义))\s*(?:发生|爆发|在|于)\s*([\u4e00-\u9fff]{2,8})',
     "occurs_in", 1, 2, "Event", "Place"),
    (r'(1[89]\d{2}|20[0-2]\d)\s*年\s*[，,]?\s*([\u4e00-\u9fff]{2,15})',
     "occurs_in", 2, 1, "Event", "TimePeriod"),

    # drives_change
    (r'([\u4e00-\u9fff]{2,12}(?:政策|改革|运动|革命|战争))\s*(?:导致|使得|促进|推动|影响)\s*([\u4e00-\u9fff]{2,10}(?:变化|发展|衰落|兴起|改变|转型))',
     "drives_change", 1, 2, "Policy", "Technique"),
]


def extract_relations_from_text(text: str, snippet_id: str, entities: dict) -> list:
    """Extract candidate relations using patterns + entity co-occurrence."""
    relations = []
    if not text:
        return relations

    # Pattern-based extraction
    for pattern, predicate, subj_g, obj_g, subj_type, obj_type in RELATION_PATTERNS:
        for m in re.finditer(pattern, text):
            subj_text = m.group(subj_g) if subj_g else None
            obj_text = m.group(obj_g) if obj_g else None
            if subj_text and obj_text:
                relations.append({
                    "predicate": predicate,
                    "subject_text": subj_text,
                    "object_text": obj_text,
                    "subject_type": subj_type,
                    "object_type": obj_type,
                    "snippet_id": snippet_id,
                    "extraction_method": "pattern",
                    "match_span": m.group(0),
                    "p_RE": 0.7,  # pattern match confidence
                })

    # Co-occurrence based relation extraction
    # Find entity mentions in text
    text_entities = []
    for eid, ent in entities.items():
        for form in [ent["canonical_name"]] + ent.get("aliases", []):
            if form and form in text:
                text_entities.append((eid, ent))
                break

    # Generate co-occurrence relations for entity pairs
    for i in range(len(text_entities)):
        for j in range(i + 1, min(i + 5, len(text_entities))):
            eid_i, ent_i = text_entities[i]
            eid_j, ent_j = text_entities[j]
            # Determine predicate by type pair
            pred = infer_predicate(ent_i["type"], ent_j["type"])
            if pred:
                relations.append({
                    "predicate": pred,
                    "subject_text": ent_i["canonical_name"],
                    "object_text": ent_j["canonical_name"],
                    "subject_type": ent_i["type"],
                    "object_type": ent_j["type"],
                    "snippet_id": snippet_id,
                    "extraction_method": "cooccurrence",
                    "match_span": None,
                    "p_RE": 0.4,  # lower confidence for co-occurrence
                    "subject_entity_id": eid_i,
                    "object_entity_id": eid_j,
                })

    return relations


def infer_predicate(type_a: str, type_b: str) -> str:
    """Infer predicate from entity type pair."""
    pair = frozenset([type_a, type_b])
    pair_map = {
        frozenset(["Organization", "Technique"]): "uses_technique",
        frozenset(["Person", "Technique"]): "uses_technique",
        frozenset(["Place", "Technique"]): "uses_technique",
        frozenset(["WorkType", "Motif"]): "features_motif",
        frozenset(["Technique", "Motif"]): "features_motif",
        frozenset(["Organization", "WorkType"]): "produces",
        frozenset(["Person", "WorkType"]): "produces",
        frozenset(["Organization", "Market"]): "exports_to",
        frozenset(["Place", "Market"]): "exports_to",
        frozenset(["Event", "Place"]): "occurs_in",
        frozenset(["Policy", "Place"]): "occurs_in",
        frozenset(["Event", "TimePeriod"]): "occurs_in",
        frozenset(["Policy", "Technique"]): "drives_change",
        frozenset(["Event", "Technique"]): "drives_change",
        frozenset(["Event", "Market"]): "drives_change",
        frozenset(["Policy", "Market"]): "drives_change",
    }
    return pair_map.get(pair)


def compute_confidence(p_RE: float, audit_agree: float,
                       r_doc: float, q_ocr: float, ambiguity: float) -> tuple:
    """UAEL confidence model."""
    raw = (UAEL_W1 * p_RE + UAEL_W2 * audit_agree +
           UAEL_W3 * r_doc + UAEL_W4 * q_ocr - UAEL_W5 * ambiguity)
    conf = sigmoid(raw * 5 - 1.5)  # scale to reasonable range
    components = {
        "p_RE": round(p_RE, 4),
        "audit_agree": round(audit_agree, 4),
        "r_doc": round(r_doc, 4),
        "q_ocr": round(q_ocr, 4),
        "ambiguity": round(ambiguity, 4),
    }
    return round(conf, 4), components


def compute_ambiguity(relation: dict, all_relations: list) -> float:
    """Estimate ambiguity based on conflicting evidence."""
    # Count how many different objects the same subject+predicate maps to
    same_sp = [r for r in all_relations
               if r["subject_text"] == relation["subject_text"]
               and r["predicate"] == relation["predicate"]]
    n_objects = len(set(r["object_text"] for r in same_sp))
    return min(0.1 * (n_objects - 1), 1.0)


# ── Baseline: rule-only (no uncertainty) ──────────────────────────
def baseline_rule_only(relations: list) -> list:
    """Assign uniform confidence = 0.5."""
    for r in relations:
        r["link_confidence"] = 0.5
    return relations

# ── Baseline: extractor-only (no provenance) ─────────────────────
def baseline_extractor_only(relations: list) -> list:
    """Use only p_RE, no provenance weighting."""
    for r in relations:
        r["link_confidence"] = r.get("p_RE", 0.5)
    return relations


# ── Main ──────────────────────────────────────────────────────────
def run_uael(store: DataStore, decisions_log):
    snippets = store.get("text_snippets")
    pages = store.get("pages")
    docs = store.get("documents")
    entities = {e["entity_id"]: e for e in store.get("entities")}

    page_map = {p["page_id"]: p for p in pages}
    doc_map = {d["doc_id"]: d for d in docs}

    print(f"[Step 5] Running UAEL on {len(snippets)} snippets, {len(entities)} entities...")

    all_candidate_relations = []

    for si, snippet in enumerate(snippets):
        page = page_map.get(snippet["page_id"])
        if not page:
            continue
        doc = doc_map.get(page["doc_id"])
        if not doc:
            continue

        text = snippet.get("text_zh")
        if not text:
            raw = page.get("text_raw", "")
            cs = snippet.get("char_start", 0)
            ce = snippet.get("char_end", len(raw))
            text = raw[cs:ce]

        if not text:
            continue

        rels = extract_relations_from_text(text, snippet["snippet_id"], entities)

        for r in rels:
            r["doc_id"] = page["doc_id"]
            r["r_doc"] = doc.get("source_reliability_prior", 0.5)
            r["q_ocr"] = page.get("ocr_quality", 0.5)
        all_candidate_relations.extend(rels)

        if (si + 1) % 500 == 0:
            print(f"    [{si+1}/{len(snippets)}] candidates: {len(all_candidate_relations)}")

    print(f"[Step 5] Total candidate relations: {len(all_candidate_relations)}")

    # Deduplicate: merge relations with same (subject, predicate, object)
    seen = {}
    for r in all_candidate_relations:
        key = (r["subject_text"], r["predicate"], r["object_text"])
        if key not in seen:
            seen[key] = r
            seen[key]["evidence_snippets"] = [r["snippet_id"]]
        else:
            seen[key]["evidence_snippets"].append(r["snippet_id"])
            # Boost p_RE with more evidence
            seen[key]["p_RE"] = min(seen[key]["p_RE"] + 0.1, 1.0)

    unique_relations = list(seen.values())
    print(f"[Step 5] Unique relations after dedup: {len(unique_relations)}")

    # Compute confidence for each relation
    for r in unique_relations:
        ambiguity = compute_ambiguity(r, unique_relations)
        conf, components = compute_confidence(
            p_RE=r.get("p_RE", 0.5),
            audit_agree=0.5,  # no audit yet
            r_doc=r.get("r_doc", 0.5),
            q_ocr=r.get("q_ocr", 0.5),
            ambiguity=ambiguity,
        )
        r["link_confidence"] = conf
        r["confidence_components"] = components

    # Resolve entity IDs for subject and object
    name_to_eid = {}
    for eid, ent in entities.items():
        name_to_eid[ent["canonical_name"]] = eid
        for alias in ent.get("aliases", []):
            name_to_eid[alias] = eid

    # Register relations in store
    for r in unique_relations:
        subj_eid = r.get("subject_entity_id") or name_to_eid.get(r["subject_text"])
        obj_eid = r.get("object_entity_id") or name_to_eid.get(r["object_text"])

        # If no entity ID found, create ad-hoc entity
        if not subj_eid:
            subj_eid = store.next_id("ENT")
            store.add("entities", {
                "entity_id": subj_eid, "type": r.get("subject_type", "unknown"),
                "canonical_name": r["subject_text"], "entity_confidence": 0.3,
                "aliases": [], "mention_count": 1,
            })
            name_to_eid[r["subject_text"]] = subj_eid

        if not obj_eid:
            obj_eid = store.next_id("ENT")
            store.add("entities", {
                "entity_id": obj_eid, "type": r.get("object_type", "unknown"),
                "canonical_name": r["object_text"], "entity_confidence": 0.3,
                "aliases": [], "mention_count": 1,
            })
            name_to_eid[r["object_text"]] = obj_eid

        # Determine time_scope from doc period
        doc = doc_map.get(r.get("doc_id"))
        time_scope = doc.get("period", "unknown") if doc else "unknown"

        rel_id = store.next_id("REL")
        store.add("relation_instances", {
            "rel_id": rel_id,
            "predicate": r["predicate"],
            "subject_entity_id": subj_eid,
            "object_entity_id": obj_eid,
            "link_confidence": r["link_confidence"],
            "time_scope": time_scope,
            "confidence_components": r["confidence_components"],
            "extraction_method": r.get("extraction_method"),
        })

        # Create evidence links (I1: every relation must have >= 1)
        for snip_id in r.get("evidence_snippets", [r.get("snippet_id")]):
            if snip_id:
                store.add("evidence_links", {
                    "evlink_id": store.next_id("EV"),
                    "rel_id": rel_id,
                    "snippet_id": snip_id,
                    "vsnippet_id": None,
                    "ev_strength": r["link_confidence"],
                })

    # Compute metrics
    pred_dist = Counter(r["predicate"] for r in store.get("relation_instances"))
    conf_values = [r["link_confidence"] for r in store.get("relation_instances")]

    # Confidence calibration bins
    bins = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    calibration = {}
    for i in range(len(bins) - 1):
        lo, hi = bins[i], bins[i+1]
        in_bin = [c for c in conf_values if lo <= c < hi]
        calibration[f"{lo:.1f}-{hi:.1f}"] = {
            "count": len(in_bin),
            "mean_conf": round(sum(in_bin)/len(in_bin), 4) if in_bin else 0,
        }

    # ── Baseline comparisons ──────────────────────────────────────
    import copy
    base_rule = baseline_rule_only(copy.deepcopy(unique_relations))
    base_ext = baseline_extractor_only(copy.deepcopy(unique_relations))
    rule_avg = sum(r["link_confidence"] for r in base_rule) / max(len(base_rule), 1)
    ext_avg = sum(r["link_confidence"] for r in base_ext) / max(len(base_ext), 1)
    uael_avg = sum(conf_values) / max(len(conf_values), 1)

    baseline_comparison = {
        "uael_avg_conf": round(uael_avg, 4),
        "rule_only_avg_conf": round(rule_avg, 4),
        "extractor_only_avg_conf": round(ext_avg, 4),
        "uael_has_variance": len(set(round(c, 2) for c in conf_values)) > 3,
    }

    metrics = {
        "total_relations": len(store.get("relation_instances")),
        "total_evidence_links": len(store.get("evidence_links")),
        "predicate_distribution": dict(pred_dist),
        "confidence_calibration": calibration,
        "avg_confidence": round(uael_avg, 4),
        "baseline_comparison": baseline_comparison,
    }

    metrics_path = os.path.join(OUTPUT_ROOT, "figures_tables", "uael_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    print(f"[Step 5] UAEL complete: {metrics['total_relations']} relations, "
          f"{metrics['total_evidence_links']} evidence links")
    print(f"    Predicate dist: {dict(pred_dist.most_common(10))}")
    print(f"    Avg confidence: {metrics['avg_confidence']}")

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [UAEL] "
        f"{metrics['total_relations']} relations, {metrics['total_evidence_links']} evidence links. "
        f"Avg conf={metrics['avg_confidence']}.\n"
    )

    return store, metrics


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_pwc")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_uael(store, log)
    store.save("after_uael")
    print(store.stats())
