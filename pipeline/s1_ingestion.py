"""
Step 1: Ingestion – scan DATA_ROOT, register documents, apply metadata inference rules.
"""
import os, sys, re, json, yaml, hashlib, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import DATA_ROOT, OUTPUT_ROOT, RANDOM_SEED, PERIOD_MAP
from data_store import DataStore

# ── Load rules ────────────────────────────────────────────────────
def load_rules(rules_path: str) -> list:
    with open(rules_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    rules = sorted(raw["rules"], key=lambda r: -r["priority"])
    return rules

def apply_rules(source_path: str, rules: list) -> dict:
    """Return inferred fields + audit trail for a given source_path."""
    inferred = {}
    for rule in rules:
        trigger = rule["trigger"]
        patterns = trigger.get("contains_any", [])
        matched = False
        match_evidence = None
        for pat in patterns:
            if pat == "":  # wildcard fallback
                matched = True
                match_evidence = "(fallback)"
                break
            if pat in source_path:
                matched = True
                match_evidence = pat
                break
        if matched:
            for field, value in rule["outputs"].items():
                if field not in inferred:  # first (highest priority) wins
                    inferred[field] = {
                        "value": value,
                        "inferred": True,
                        "rule_id": rule["rule_id"],
                        "rule_evidence": match_evidence,
                    }
    return inferred

def infer_period_from_filename(filename: str) -> dict:
    """Try to guess period from year numbers in filename."""
    years = re.findall(r'(1[89]\d{2}|20[0-2]\d)', filename)
    if years:
        y = int(years[0])
        for period, (lo, hi) in PERIOD_MAP.items():
            if lo <= y <= hi:
                return {"value": period, "inferred": True,
                        "rule_id": "R_YEAR", "rule_evidence": str(y)}
    return {"value": "unknown", "inferred": True,
            "rule_id": "R99", "rule_evidence": "(no year found)"}

def compute_source_reliability(source_group: str, source_type: str) -> float:
    """Heuristic reliability prior r(doc)."""
    base = 0.5
    if source_group in ("chaozhou_archive", "guangdong_archive"):
        base = 0.85  # archival sources get high prior
    elif "gazette" in source_type:
        base = 0.80
    elif "compiled" in source_type:
        base = 0.60
    elif source_type == "newspaper":
        base = 0.55
    elif source_type in ("craft_monograph", "wenshi_ziliao"):
        base = 0.70
    return base

# ── File discovery ────────────────────────────────────────────────
SUPPORTED_EXT = {".pdf", ".docx", ".txt", ".doc"}

def discover_files(data_root: str) -> list:
    """Walk data_root and collect supported files."""
    files = []
    for dirpath, dirnames, filenames in os.walk(data_root):
        # Skip output dir and pipeline dir
        rel = os.path.relpath(dirpath, data_root)
        if rel.startswith("reasearch2") or rel.startswith("research1"):
            continue
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext in SUPPORTED_EXT:
                full = os.path.join(dirpath, fn)
                files.append(full)
    return sorted(files)


def run_ingestion(store: DataStore, decisions_log):
    rules_path = os.path.join(OUTPUT_ROOT, "rules.yaml")
    rules = load_rules(rules_path)
    print(f"[Step 1] Loaded {len(rules)} inference rules from rules.yaml")

    files = discover_files(DATA_ROOT)
    print(f"[Step 1] Discovered {len(files)} documents under {DATA_ROOT}")

    for fpath in files:
        doc_id = store.next_id("DOC")
        rel_path = os.path.relpath(fpath, DATA_ROOT)
        basename = os.path.basename(fpath)

        # Apply metadata inference rules
        inf = apply_rules(rel_path, rules)

        source_owner_info = inf.get("source_owner",
            {"value": "unknown", "inferred": True, "rule_id": "R99", "rule_evidence": "(fallback)"})
        source_group_info = inf.get("source_group",
            {"value": "open_sources", "inferred": True, "rule_id": "R99", "rule_evidence": "(fallback)"})
        release_tier_info = inf.get("release_tier",
            {"value": "open", "inferred": True, "rule_id": "R99", "rule_evidence": "(fallback)"})
        source_type_info = inf.get("source_type",
            {"value": "unknown", "inferred": True, "rule_id": "R99", "rule_evidence": "(fallback)"})
        period_info = infer_period_from_filename(basename)

        r_doc = compute_source_reliability(
            source_group_info["value"], source_type_info["value"]
        )

        doc_rec = {
            "doc_id": doc_id,
            "title_zh": os.path.splitext(basename)[0],
            "year": None,
            "period": period_info["value"],
            "source_type": source_type_info["value"],
            "source_owner": source_owner_info["value"],
            "source_path": rel_path,
            "source_group": source_group_info["value"],
            "release_tier": release_tier_info["value"],
            "license_status": "derived_only" if release_tier_info["value"] == "derived_only" else "open",
            "source_reliability_prior": r_doc,
            # Inference audit trail
            "source_owner_inferred": source_owner_info["inferred"],
            "source_owner_rule_id": source_owner_info["rule_id"],
            "source_owner_rule_evidence": source_owner_info["rule_evidence"],
            "source_type_inferred": source_type_info["inferred"],
            "source_type_rule_id": source_type_info["rule_id"],
            "source_type_rule_evidence": source_type_info["rule_evidence"],
            "period_inferred": period_info["inferred"],
            "period_rule_id": period_info["rule_id"],
            "period_rule_evidence": period_info["rule_evidence"],
            "num_pages": 0,  # filled by OCR step
            "file_ext": os.path.splitext(fpath)[1].lower(),
            "file_size_bytes": os.path.getsize(fpath) if os.path.exists(fpath) else 0,
        }

        # Extract year from filename if possible
        years = re.findall(r'(1[89]\d{2}|20[0-2]\d)', basename)
        if years:
            doc_rec["year"] = int(years[0])

        store.add("documents", doc_rec)

    # Log decisions
    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [INGESTION] "
        f"Ingested {len(files)} documents. Rules applied: {len(rules)}. "
        f"Derived-only: {sum(1 for d in store.get('documents') if d['release_tier']=='derived_only')}. "
        f"Open: {sum(1 for d in store.get('documents') if d['release_tier']=='open')}.\n"
    )

    # Print summary
    groups = {}
    for d in store.get("documents"):
        g = d["source_group"]
        groups[g] = groups.get(g, 0) + 1
    print(f"[Step 1] Ingestion complete:")
    for g, c in sorted(groups.items()):
        print(f"    {g}: {c} docs")

    return store


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        run_ingestion(store, log)
    store.save("after_ingestion")
    print(store.stats())
