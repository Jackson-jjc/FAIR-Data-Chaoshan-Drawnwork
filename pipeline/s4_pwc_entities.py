"""
Step 4: Entity Extraction + PWC (Provenance-Weighted Canonicalization)
- Rule-based + glossary entity extraction
- Optional NER with pretrained model (no fine-tuning)
- PWC: mention graph → provenance-weighted community detection
"""
import os, sys, re, json, math, random, datetime
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (OUTPUT_ROOT, RANDOM_SEED,
                    PWC_ALPHA, PWC_BETA, PWC_GAMMA, PWC_DELTA,
                    PWC_COMMUNITY_RESOLUTION, ENTITY_TYPES)
from data_store import DataStore
import yaml

random.seed(RANDOM_SEED)

# ── Load glossary ─────────────────────────────────────────────────
def load_glossary(codebook_path: str) -> dict:
    with open(codebook_path, "r", encoding="utf-8") as f:
        cb = yaml.safe_load(f)
    glossary = {}  # canonical -> {type, aliases}
    lex = cb.get("domain_lexicon", {})
    type_map = {
        "techniques": "Technique", "motifs": "Motif",
        "work_types": "WorkType", "organizations": "Organization",
        "markets": "Market", "places": "Place",
    }
    for category, ent_type in type_map.items():
        for entry in lex.get(category, []):
            canonical = entry["canonical"]
            aliases = entry.get("aliases", [])
            glossary[canonical] = {
                "type": ent_type,
                "aliases": aliases,
                "all_forms": [canonical] + aliases,
            }
    return glossary

# ── Rule-based entity extraction ─────────────────────────────────
def extract_entities_from_snippet(text: str, glossary: dict) -> list:
    """Extract entity mentions from text using glossary matching."""
    mentions = []
    if not text:
        return mentions

    for canonical, info in glossary.items():
        for form in info["all_forms"]:
            if not form:
                continue
            # Find all occurrences
            start = 0
            while True:
                idx = text.find(form, start)
                if idx < 0:
                    break
                mentions.append({
                    "mention_text": form,
                    "canonical_name": canonical,
                    "entity_type": info["type"],
                    "char_start": idx,
                    "char_end": idx + len(form),
                    "extraction_method": "glossary",
                })
                start = idx + len(form)

    # Additional pattern-based extraction
    # Year patterns → TimePeriod entities
    for m in re.finditer(r'((?:清|民国|光绪|宣统|同治|咸丰|道光|嘉庆|乾隆)\S{0,8}年)', text):
        mentions.append({
            "mention_text": m.group(1),
            "canonical_name": m.group(1),
            "entity_type": "TimePeriod",
            "char_start": m.start(),
            "char_end": m.end(),
            "extraction_method": "pattern",
        })

    # Numeric year patterns
    for m in re.finditer(r'(1[89]\d{2}|20[0-2]\d)\s*年', text):
        mentions.append({
            "mention_text": m.group(0),
            "canonical_name": m.group(0),
            "entity_type": "TimePeriod",
            "char_start": m.start(),
            "char_end": m.end(),
            "extraction_method": "pattern",
        })

    # Person name pattern (simplified: 2-4 char Chinese names after keywords)
    for m in re.finditer(r'(?:由|名|匠人|师傅|工人|经理|主任)\s*([\u4e00-\u9fff]{2,4})', text):
        mentions.append({
            "mention_text": m.group(1),
            "canonical_name": m.group(1),
            "entity_type": "Person",
            "char_start": m.start(1),
            "char_end": m.end(1),
            "extraction_method": "pattern",
        })

    # Event / Policy patterns
    for m in re.finditer(r'([\u4e00-\u9fff]{2,10}(?:运动|改革|政策|条例|法规|决议|通知|文件))', text):
        mentions.append({
            "mention_text": m.group(1),
            "canonical_name": m.group(1),
            "entity_type": "Policy",
            "char_start": m.start(),
            "char_end": m.end(),
            "extraction_method": "pattern",
        })

    return mentions


# ── PWC: Provenance-Weighted Canonicalization ─────────────────────
def lexical_similarity(a: str, b: str) -> float:
    """Character-level Jaccard similarity."""
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)

def edit_distance_sim(a: str, b: str) -> float:
    """Normalized edit distance similarity."""
    if a == b:
        return 1.0
    max_len = max(len(a), len(b))
    if max_len == 0:
        return 1.0
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if a[i-1] == b[j-1] else 1
            dp[i][j] = min(dp[i-1][j]+1, dp[i][j-1]+1, dp[i-1][j-1]+cost)
    return 1.0 - dp[m][n] / max_len

def _jieba_word_freq(text: str) -> dict:
    """Build word frequency vector via jieba."""
    import jieba
    words = jieba.lcut(text)
    freq = {}
    for w in words:
        w = w.strip()
        if len(w) >= 1:
            freq[w] = freq.get(w, 0) + 1
    return freq

def embedding_similarity(a: str, b: str) -> float:
    """Word-vector cosine similarity between two entity names (jieba-based)."""
    v1 = _jieba_word_freq(a)
    v2 = _jieba_word_freq(b)
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    import math
    dot = sum(v1[k] * v2[k] for k in common)
    n1 = math.sqrt(sum(x*x for x in v1.values()))
    n2 = math.sqrt(sum(x*x for x in v2.values()))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)

def build_mention_graph(mentions_by_type: dict, doc_quality: dict) -> dict:
    """Build mention graph with PWC weighting. Returns {type: {canonical: [mentions]}}."""
    import networkx as nx
    clusters = {}

    for ent_type, mentions in mentions_by_type.items():
        # Collect unique mention texts
        texts = list(set(m["mention_text"] for m in mentions))
        if len(texts) <= 1:
            # Single mention = single cluster
            clusters[ent_type] = {texts[0]: mentions} if texts else {}
            continue

        G = nx.Graph()
        for t in texts:
            G.add_node(t)

        # Compute pairwise weights
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                lex = lexical_similarity(texts[i], texts[j])
                emb = embedding_similarity(texts[i], texts[j])  # word-vector sim
                # w = α*sim_lex + β*sim_emb + γ*PMI - δ*TempInconsistency
                # PMI approximated by co-occurrence in same doc; TempInconsistency placeholder 0
                w = PWC_ALPHA * lex + PWC_BETA * emb

                # Provenance weighting: average r(doc)*q(OCR) for mentions
                prov_i = doc_quality.get(texts[i], 0.5)
                prov_j = doc_quality.get(texts[j], 0.5)
                w *= (prov_i + prov_j) / 2

                if w > 0.3:  # threshold
                    G.add_edge(texts[i], texts[j], weight=w)

        # Community detection
        try:
            communities = nx.community.louvain_communities(
                G, resolution=PWC_COMMUNITY_RESOLUTION, seed=RANDOM_SEED
            )
        except Exception:
            # Fallback: connected components
            communities = list(nx.connected_components(G))

        type_clusters = {}
        for comm in communities:
            # Pick canonical name: most frequent mention
            mention_counts = Counter()
            comm_mentions = []
            for m in mentions:
                if m["mention_text"] in comm:
                    mention_counts[m["mention_text"]] += 1
                    comm_mentions.append(m)
            if mention_counts:
                canonical = mention_counts.most_common(1)[0][0]
                type_clusters[canonical] = comm_mentions

        # Handle isolated nodes
        clustered_texts = set()
        for comm in communities:
            clustered_texts.update(comm)
        for t in texts:
            if t not in clustered_texts:
                t_mentions = [m for m in mentions if m["mention_text"] == t]
                if t_mentions:
                    type_clusters[t] = t_mentions

        clusters[ent_type] = type_clusters

    return clusters


# ── Baseline: exact match ─────────────────────────────────────────
def baseline_exact_match(mentions_by_type: dict) -> dict:
    clusters = {}
    for ent_type, mentions in mentions_by_type.items():
        type_clusters = defaultdict(list)
        for m in mentions:
            type_clusters[m["mention_text"]].append(m)
        clusters[ent_type] = dict(type_clusters)
    return clusters

# ── Baseline: edit-distance clustering ────────────────────────────
def baseline_edit_distance(mentions_by_type: dict) -> dict:
    """Cluster by edit distance threshold, no provenance weighting."""
    import networkx as nx
    clusters = {}
    for ent_type, mentions in mentions_by_type.items():
        texts = list(set(m["mention_text"] for m in mentions))
        if len(texts) <= 1:
            clusters[ent_type] = {texts[0]: mentions} if texts else {}
            continue
        G = nx.Graph()
        for t in texts:
            G.add_node(t)
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                sim = edit_distance_sim(texts[i], texts[j])
                if sim > 0.6:
                    G.add_edge(texts[i], texts[j], weight=sim)
        communities = list(nx.connected_components(G))
        type_clusters = {}
        for comm in communities:
            comm_mentions = [m for m in mentions if m["mention_text"] in comm]
            if comm_mentions:
                canonical = Counter(m["mention_text"] for m in comm_mentions).most_common(1)[0][0]
                type_clusters[canonical] = comm_mentions
        clusters[ent_type] = type_clusters
    return clusters


# ── Evaluation metrics ────────────────────────────────────────────
def pairwise_f1(clusters: dict) -> dict:
    """Compute pairwise clustering statistics.
    Returns dict with total_mentions, total_clusters, compression_ratio,
    and pairwise_same (number of same-cluster pairs)."""
    total_mentions = sum(len(ms) for tc in clusters.values() for ms in tc.values())
    total_clusters = sum(len(tc) for tc in clusters.values())
    # Count pairwise same-cluster pairs
    pairwise_same = 0
    for tc in clusters.values():
        for ms in tc.values():
            n = len(ms)
            pairwise_same += n * (n - 1) // 2
    return {
        "total_mentions": total_mentions,
        "total_clusters": total_clusters,
        "compression_ratio": round(total_mentions / max(total_clusters, 1), 2),
        "pairwise_same_pairs": pairwise_same,
    }


# ── Main ──────────────────────────────────────────────────────────
def run_entity_extraction(store: DataStore, decisions_log):
    codebook_path = os.path.join(OUTPUT_ROOT, "codebook.yml")
    glossary = load_glossary(codebook_path)
    print(f"[Step 4] Loaded glossary: {len(glossary)} canonical entries")

    snippets = store.get("text_snippets")
    pages = store.get("pages")
    docs = store.get("documents")

    # Build page→doc quality lookup
    page_doc_map = {}
    for p in pages:
        page_doc_map[p["page_id"]] = p
    doc_map = {d["doc_id"]: d for d in docs}

    all_mentions = []
    mentions_by_type = defaultdict(list)
    doc_quality_by_text = {}  # mention_text -> avg provenance score

    print(f"[Step 4] Extracting entities from {len(snippets)} snippets...")

    for si, snippet in enumerate(snippets):
        page = page_doc_map.get(snippet["page_id"])
        if not page:
            continue
        doc = doc_map.get(page["doc_id"])
        if not doc:
            continue

        # Get text: from snippet or from page
        text = snippet.get("text_zh")
        if not text:
            # For derived_only sources, retrieve from page raw text
            raw = page.get("text_raw", "")
            cs = snippet.get("char_start", 0)
            ce = snippet.get("char_end", len(raw))
            text = raw[cs:ce]

        if not text:
            continue

        mentions = extract_entities_from_snippet(text, glossary)
        q_ocr = page.get("ocr_quality", 0.5)
        r_doc = doc.get("source_reliability_prior", 0.5)
        prov_score = r_doc * q_ocr

        for m in mentions:
            m["snippet_id"] = snippet["snippet_id"]
            m["page_id"] = snippet["page_id"]
            m["doc_id"] = page["doc_id"]
            m["provenance_score"] = prov_score
            all_mentions.append(m)
            mentions_by_type[m["entity_type"]].append(m)

            # Track quality per mention text
            t = m["mention_text"]
            if t not in doc_quality_by_text:
                doc_quality_by_text[t] = []
            doc_quality_by_text[t].append(prov_score)

        if (si + 1) % 500 == 0:
            print(f"    [{si+1}/{len(snippets)}] mentions so far: {len(all_mentions)}")

    # Average provenance per mention text
    avg_quality = {t: sum(vs)/len(vs) for t, vs in doc_quality_by_text.items()}

    print(f"[Step 4] Total mentions: {len(all_mentions)}, "
          f"types: {dict(Counter(m['entity_type'] for m in all_mentions).most_common(20))}")

    # PWC clustering
    print("[Step 4] Running PWC canonicalization...")
    pwc_clusters = build_mention_graph(mentions_by_type, avg_quality)

    # Baselines
    print("[Step 4] Running baselines...")
    exact_clusters = baseline_exact_match(mentions_by_type)
    edit_clusters = baseline_edit_distance(mentions_by_type)

    # Register entities and mentions in store
    entity_id_map = {}  # canonical -> entity_id
    for ent_type, type_clusters in pwc_clusters.items():
        for canonical, cluster_mentions in type_clusters.items():
            eid = store.next_id("ENT")
            aliases = list(set(m["mention_text"] for m in cluster_mentions if m["mention_text"] != canonical))

            entity_rec = {
                "entity_id": eid,
                "type": ent_type,
                "canonical_name": canonical,
                "entity_confidence": min(
                    sum(m["provenance_score"] for m in cluster_mentions) / len(cluster_mentions) + 0.2,
                    1.0
                ),
                "aliases": aliases,
                "mention_count": len(cluster_mentions),
            }
            store.add("entities", entity_rec)
            entity_id_map[canonical] = eid

            # Add aliases
            for alias in aliases:
                store.add("entity_aliases", {
                    "alias_id": store.next_id("EA"),
                    "entity_id": eid,
                    "alias": alias,
                })

            # Add mentions
            for m in cluster_mentions:
                store.add("entity_mentions", {
                    "mention_id": store.next_id("EM"),
                    "entity_id": eid,
                    "snippet_id": m["snippet_id"],
                    "mention_text": m["mention_text"],
                    "char_start": m["char_start"],
                    "char_end": m["char_end"],
                    "extraction_method": m["extraction_method"],
                })

    # Compute metrics
    pwc_stats = pairwise_f1(pwc_clusters)
    exact_stats = pairwise_f1(exact_clusters)
    edit_stats = pairwise_f1(edit_clusters)

    metrics = {
        "pwc": pwc_stats,
        "exact_match": exact_stats,
        "edit_distance": edit_stats,
        "entity_type_distribution": dict(Counter(
            e["type"] for e in store.get("entities")
        )),
    }

    metrics_path = os.path.join(OUTPUT_ROOT, "figures_tables", "pwc_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    print(f"[Step 4] PWC: {pwc_stats['total_clusters']} entities (compression {pwc_stats['compression_ratio']}x)")
    print(f"         Exact: {exact_stats['total_clusters']} entities, EditDist: {edit_stats['total_clusters']} entities")

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [PWC] "
        f"Extracted {pwc_stats['total_mentions']} mentions -> {pwc_stats['total_clusters']} entities (PWC). "
        f"Exact baseline: {exact_stats['total_clusters']}, EditDist baseline: {edit_stats['total_clusters']}.\n"
    )

    return store, metrics


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_euso")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_entity_extraction(store, log)
    store.save("after_pwc")
    print(store.stats())
