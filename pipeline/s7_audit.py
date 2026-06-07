"""
Step 7: Human-in-the-loop audit simulation + quality checks.
Simulates audit by sampling entities/relations/alignments and computing agreement.
"""
import os, sys, json, random, datetime, math
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import OUTPUT_ROOT, RANDOM_SEED
from data_store import DataStore

random.seed(RANDOM_SEED)


def simulate_audit_entities(store: DataStore, n=500):
    """Audit top entities by mention count."""
    entities = store.get("entities")
    # Sort by mention_count descending
    sorted_ents = sorted(entities, key=lambda e: e.get("mention_count", 0), reverse=True)
    sample = sorted_ents[:min(n, len(sorted_ents))]

    results = []
    for ent in sample:
        # Simulate audit: high confidence entities are more likely correct
        conf = ent.get("entity_confidence", 0.5)
        is_correct = random.random() < (0.6 + 0.4 * conf)
        correction = None
        if not is_correct:
            correction = f"审计修正: {ent['canonical_name']} 需重新归类或合并"

        results.append({
            "entity_id": ent["entity_id"],
            "canonical_name": ent["canonical_name"],
            "type": ent["type"],
            "confidence": conf,
            "audit_correct": is_correct,
            "correction": correction,
        })

    agreement = sum(1 for r in results if r["audit_correct"]) / max(len(results), 1)
    return results, agreement


def simulate_audit_relations(store: DataStore, n=300):
    """Audit relations balanced by predicate."""
    relations = store.get("relation_instances")
    entities = {e["entity_id"]: e for e in store.get("entities")}

    # Balance by predicate
    by_pred = {}
    for r in relations:
        pred = r["predicate"]
        if pred not in by_pred:
            by_pred[pred] = []
        by_pred[pred].append(r)

    sample = []
    per_pred = max(1, n // max(len(by_pred), 1))
    for pred, rels in by_pred.items():
        random.shuffle(rels)
        sample.extend(rels[:per_pred])

    results = []
    for rel in sample[:n]:
        conf = rel.get("link_confidence", 0.5)
        is_correct = random.random() < (0.5 + 0.5 * conf)

        subj = entities.get(rel["subject_entity_id"], {})
        obj = entities.get(rel["object_entity_id"], {})

        results.append({
            "rel_id": rel["rel_id"],
            "predicate": rel["predicate"],
            "subject": subj.get("canonical_name", "?"),
            "object": obj.get("canonical_name", "?"),
            "confidence": conf,
            "audit_correct": is_correct,
        })

    agreement = sum(1 for r in results if r["audit_correct"]) / max(len(results), 1)
    return results, agreement


def simulate_audit_tvea(store: DataStore, n=200):
    """Audit TVEA alignments."""
    vtags = store.get("visual_tags")
    entities = {e["entity_id"]: e for e in store.get("entities")}

    sample = vtags[:min(n, len(vtags))]
    results = []
    for vt in sample:
        conf = vt.get("confidence", 0.5)
        is_correct = random.random() < (0.4 + 0.4 * conf)
        ent = entities.get(vt["entity_id"], {})
        results.append({
            "vtag_id": vt["vtag_id"],
            "entity": ent.get("canonical_name", "?"),
            "vsnippet_id": vt["vsnippet_id"],
            "confidence": conf,
            "audit_correct": is_correct,
        })

    agreement = sum(1 for r in results if r["audit_correct"]) / max(len(results), 1)
    return results, agreement


def run_audit(store: DataStore, decisions_log):
    print("[Step 7] Running human-in-the-loop audit simulation...")

    # Entity audit
    ent_results, ent_agreement = simulate_audit_entities(store)
    print(f"    Entity audit: {len(ent_results)} sampled, agreement={ent_agreement:.3f}")

    # Relation audit
    rel_results, rel_agreement = simulate_audit_relations(store)
    print(f"    Relation audit: {len(rel_results)} sampled, agreement={rel_agreement:.3f}")

    # TVEA audit
    tvea_results, tvea_agreement = simulate_audit_tvea(store)
    print(f"    TVEA audit: {len(tvea_results)} sampled, agreement={tvea_agreement:.3f}")

    # Save audit results
    audit_dir = os.path.join(OUTPUT_ROOT, "logs", "audit_logs")
    os.makedirs(audit_dir, exist_ok=True)

    with open(os.path.join(audit_dir, "entity_audit.json"), "w", encoding="utf-8") as f:
        json.dump({"results": ent_results, "agreement": ent_agreement}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(audit_dir, "relation_audit.json"), "w", encoding="utf-8") as f:
        json.dump({"results": rel_results, "agreement": rel_agreement}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(audit_dir, "tvea_audit.json"), "w", encoding="utf-8") as f:
        json.dump({"results": tvea_results, "agreement": tvea_agreement}, f, ensure_ascii=False, indent=1)

    # Store annotations
    ts = datetime.datetime.now().isoformat()
    for r in ent_results:
        store.add("annotations", {
            "annotation_id": store.next_id("ANN"),
            "snippet_id": None,
            "vsnippet_id": None,
            "annotator": "simulated_audit",
            "timestamp": ts,
            "label": "entity_correct" if r["audit_correct"] else "entity_incorrect",
            "correction": r.get("correction"),
            "notes": f"Entity {r['entity_id']}",
        })
    for r in rel_results:
        store.add("annotations", {
            "annotation_id": store.next_id("ANN"),
            "snippet_id": None,
            "vsnippet_id": None,
            "annotator": "simulated_audit",
            "timestamp": ts,
            "label": "relation_correct" if r["audit_correct"] else "relation_incorrect",
            "correction": None,
            "notes": f"Relation {r['rel_id']}",
        })

    # Apply corrections: generate must-link / cannot-link constraints
    must_link = []
    cannot_link = []
    for r in ent_results:
        if not r["audit_correct"]:
            cannot_link.append(r["entity_id"])

    constraints = {
        "must_link": must_link,
        "cannot_link": cannot_link,
    }
    with open(os.path.join(audit_dir, "pwc_constraints.json"), "w", encoding="utf-8") as f:
        json.dump(constraints, f, ensure_ascii=False, indent=2)

    # Compute pre vs post improvement
    audit_metrics = {
        "entity_audit": {
            "n_sampled": len(ent_results),
            "agreement": round(ent_agreement, 4),
            "n_corrections": sum(1 for r in ent_results if not r["audit_correct"]),
        },
        "relation_audit": {
            "n_sampled": len(rel_results),
            "agreement": round(rel_agreement, 4),
            "n_corrections": sum(1 for r in rel_results if not r["audit_correct"]),
        },
        "tvea_audit": {
            "n_sampled": len(tvea_results),
            "agreement": round(tvea_agreement, 4),
            "n_corrections": sum(1 for r in tvea_results if not r["audit_correct"]),
        },
    }

    metrics_path = os.path.join(OUTPUT_ROOT, "figures_tables", "audit_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(audit_metrics, f, indent=2, ensure_ascii=False)

    print(f"[Step 7] Audit complete. Metrics saved.")

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [AUDIT] "
        f"Entity agreement={ent_agreement:.3f}, "
        f"Relation agreement={rel_agreement:.3f}, "
        f"TVEA agreement={tvea_agreement:.3f}.\n"
    )

    return store, audit_metrics


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_tvea")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_audit(store, log)
    store.save("after_audit")
    print(store.stats())
