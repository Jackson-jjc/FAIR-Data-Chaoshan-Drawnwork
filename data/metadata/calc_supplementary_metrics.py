import os, sys, json, csv
sys.path.insert(0, "/iridisfs/scratch/jc15u24/Code/Ya/reasearch2/v4_output/pipeline")
from s3_euso import b0_paragraph_segment, b1_fixed_window_segment
from s4_pwc_entities import load_glossary, baseline_edit_distance
from s5_uael import compute_confidence

OUTPUT_ROOT = "/iridisfs/scratch/jc15u24/Code/Ya/reasearch2/v4_output"

def safe_b1_fixed_window(text, window=165, overlap=20):
    segments = []
    start = 0
    while start < len(text):
        end = min(start + window, len(text))
        search_end = min(end + 50, len(text))
        for i in range(end, search_end):
            if i < len(text) and text[i] in '。！？；\n.!?;':
                end = i + 1
                break
        if text[start:end].strip():
            segments.append((start, end))
        if end >= len(text): break
        start = end - overlap
    return segments

def do_euso():
    print("--- EUSO Full Baselines ---")
    with open(f"{OUTPUT_ROOT}/release/restricted/pages_after_ocr.json", "r", encoding="utf-8") as f:
        pages = json.load(f)
    print(f"Loaded {len(pages)} pages.")
    b0_total, b1_total = 0, 0
    for p in pages:
        text = p.get("text_raw", "")
        if len(text.strip()) < 30: continue
        b0_total += len(b0_paragraph_segment(text))
        b1_total += len(safe_b1_fixed_window(text))
    print(f"B0 Full segments: {b0_total}")
    print(f"B1 Full segments: {b1_total}")

def do_pwc():
    print("\n--- PWC Edit Distance Conflation ---")
    glossary = load_glossary(f"{OUTPUT_ROOT}/codebook.yml")
    v_canonical = set(glossary.keys())
    with open(f"{OUTPUT_ROOT}/release/restricted/entity_mentions_after_pwc.json", "r", encoding="utf-8") as f:
        mentions = json.load(f)
    with open(f"{OUTPUT_ROOT}/release/restricted/entities_after_pwc.json", "r", encoding="utf-8") as f:
        entities = {e["entity_id"]: e for e in json.load(f)}
    mentions_by_type = {}
    for m in mentions:
        ent = entities[m["entity_id"]]
        t = ent["type"]
        if t not in mentions_by_type: mentions_by_type[t] = []
        # Limit to 300 unique text per type to prevent O(N^2) infinite pure-python loop
        # We only need a sample to estimate the conflation error anyway
        unique_texts_so_far = len(set(x["mention_text"] for x in mentions_by_type[t]))
        if unique_texts_so_far < 300 or m["mention_text"] in [x["mention_text"] for x in mentions_by_type[t]]:
            mentions_by_type[t].append({
                "mention_text": m["mention_text"],
                "canonical_name": ent["canonical_name"],
            })
def edit_distance_sim(a: str, b: str) -> float:
    if a == b: return 1.0
    m, n = len(a), len(b)
    if max(m, n) == 0: return 1.0
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1): dp[i][0] = i
    for j in range(n + 1): dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if a[i-1] == b[j-1] else 1
            dp[i][j] = min(dp[i-1][j]+1, dp[i][j-1]+1, dp[i-1][j-1]+cost)
    return 1.0 - dp[m][n] / max(m, n)

def my_baseline_edit_distance(mentions_by_type: dict) -> dict:
    clusters = {}
    for ent_type, mentions in mentions_by_type.items():
        texts = list(set(m["mention_text"] for m in mentions))
        if len(texts) <= 1:
            clusters[ent_type] = {texts[0]: mentions} if texts else {}
            continue
        edges = {t: [] for t in texts}
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                sim = edit_distance_sim(texts[i], texts[j])
                if sim > 0.6:
                    edges[texts[i]].append(texts[j])
                    edges[texts[j]].append(texts[i])
        visited = set()
        communities = []
        for t in texts:
            if t not in visited:
                comp, q = [], [t]
                visited.add(t)
                while q:
                    curr = q.pop(0)
                    comp.append(curr)
                    for nxt in edges[curr]:
                        if nxt not in visited:
                            visited.add(nxt)
                            q.append(nxt)
                communities.append(comp)
        type_clusters = {}
        for comm in communities:
            comm_mentions = [m for m in mentions if m["mention_text"] in comm]
            if comm_mentions:
                canonical = max(set(m["mention_text"] for m in comm_mentions), key=lambda x: [m["mention_text"] for m in comm_mentions].count(x))
                type_clusters[canonical] = comm_mentions
        clusters[ent_type] = type_clusters
    return clusters

    clusters = my_baseline_edit_distance(mentions_by_type)
    
    conflations = 0
    conflated_glossary_entities = set()
    for ent_type, typ_cls in clusters.items():
        for canon, ms in typ_cls.items():
            cluster_canons = set()
            for m in ms:
                true_c = None
                for gc, ginfo in glossary.items():
                    if m["mention_text"] in ginfo["all_forms"]:
                        true_c = gc
                        break
                if true_c: cluster_canons.add(true_c)
            if len(cluster_canons) > 1:
                conflations += 1
                conflated_glossary_entities.update(cluster_canons)
                if conflations <= 5: 
                    print(f"Conflation detected: merged {cluster_canons}")
    print(f"Edit Distance Conflated Clusters: {conflations}")
    print(f"Distinct historical entities conflated: {len(conflated_glossary_entities)}")

def do_uael():
    print("\n--- UAEL ECE ---")
    with open(f"{OUTPUT_ROOT}/release/restricted/relation_instances_after_uael.json", "r", encoding="utf-8") as f:
        rels = {r["rel_id"]: r for r in json.load(f)}
    audits = []
    with open(f"{OUTPUT_ROOT}/human_audit/relation_audit.tsv", "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter='\t')
        for row in reader:
            audits.append((row["rel_id"], 1 if row["human_correct"] == "Y" else 0))
    
    uael_confs, rule_confs, ext_confs, accs = [], [], [], []
    for rid, acc in audits:
        if rid not in rels: continue
        r = rels[rid]
        cc = r["confidence_components"]
        # UAEL
        uael, _ = compute_confidence(cc["p_RE"], 0.5, cc["r_doc"], cc["q_ocr"], cc["ambiguity"])
        # Rule
        rule = 0.5
        # Extractor
        ext = cc.get("p_RE", 0.5)
        
        uael_confs.append(uael)
        rule_confs.append(rule)
        ext_confs.append(ext)
        accs.append(acc)
    
    def calc_ece(confidences, accuracies, bins=5):
        import math
        # bin boundaries for 5 bins: 0, 0.2, 0.4, 0.6, 0.8, 1.0 (approximated for math.ceil since strict equal bins)
        bin_size = 1.0 / bins
        ece = 0.0
        n_total = len(confidences)
        for i in range(bins):
            lo = i * bin_size
            hi = (i + 1) * bin_size
            in_bin = [j for j, c in enumerate(confidences) if lo <= c <= hi] # Use <= for hi to match generic
            if len(in_bin) > 0:
                bin_acc = sum(accuracies[j] for j in in_bin) / len(in_bin)
                bin_conf = sum(confidences[j] for j in in_bin) / len(in_bin)
                ece += (len(in_bin) / n_total) * abs(bin_acc - bin_conf)
        return ece

    print(f"Analyzed {len(accs)} audited relations")
    print(f"UAEL Expected Calibration Error: {calc_ece(uael_confs, accs):.3f}")
    print(f"Rule Expected Calibration Error: {calc_ece(rule_confs, accs):.3f}")
    print(f"Extractor Expected Calibration Error: {calc_ece(ext_confs, accs):.3f}")

if __name__ == '__main__':
    do_euso()
    do_pwc()
    do_uael()
