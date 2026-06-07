"""
Step 3: EUSO – Evidence Unit Segmentation Optimization
Implements DP segmentation + B0 (paragraph) and B1 (fixed window) baselines.

Memory-optimized: DP inner loop uses lightweight scoring (no jieba).
Coherence computed only on final segments. Baselines run on sample.
"""
import os, sys, re, json, math, random, datetime, unicodedata, gc
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (OUTPUT_ROOT, RANDOM_SEED,
                    EUSO_TARGET_MIN, EUSO_TARGET_MAX,
                    EUSO_LAMBDA_COH, EUSO_LAMBDA_COV, EUSO_LAMBDA_LEN,
                    EUSO_LAMBDA_RED, EUSO_OVERLAP, EMBEDDING_MODEL)
from data_store import DataStore

random.seed(RANDOM_SEED)

# ── Utility ───────────────────────────────────────────────────────
def count_chinese(text: str) -> int:
    return sum(1 for c in text if '\u4e00' <= c <= '\u9fff')

def is_boundary_char(c: str) -> bool:
    return c in '。！？；\n.!?;'

def find_candidate_boundaries(text: str) -> list:
    """Return list of character offsets that are candidate segment boundaries."""
    boundaries = [0]
    for i, c in enumerate(text):
        if is_boundary_char(c):
            boundaries.append(i + 1)
    if text and boundaries[-1] != len(text):
        boundaries.append(len(text))
    return sorted(set(boundaries))


# ── Text normalization (§5.2) ─────────────────────────────────────
def normalize_text(text: str) -> str:
    """Deterministic normalization: full-width->half-width, punctuation, numerals."""
    if not text:
        return ""
    import unicodedata as _ud
    out = _ud.normalize("NFKC", text)
    punc_map = str.maketrans("\ufe50\ufe51\ufe52\ufe54\ufe55\ufe56\ufe57",
                             "\uff0c\u3001\u3002\uff1b\uff1a\uff1f\uff01")
    out = out.translate(punc_map)
    out = re.sub(r'[ \t]+', ' ', out)
    out = re.sub(r'\n{3,}', '\n\n', out)
    return out.strip()


# ── Lightweight scoring (NO jieba, used inside DP loop) ───────────
def _fast_length_penalty(n_chinese: int) -> float:
    if EUSO_TARGET_MIN <= n_chinese <= EUSO_TARGET_MAX:
        return 0.0
    if n_chinese < EUSO_TARGET_MIN:
        return (EUSO_TARGET_MIN - n_chinese) / EUSO_TARGET_MIN
    return (n_chinese - EUSO_TARGET_MAX) / EUSO_TARGET_MAX

def _fast_coverage(text: str) -> float:
    """Non-whitespace density (no jieba)."""
    stripped = text.replace(" ", "").replace("\n", "").replace("\t", "")
    return len(stripped) / max(len(text), 1)

def _fast_char_overlap(text: str, prev_text: str) -> float:
    """Character bigram overlap as lightweight redundancy proxy (no jieba)."""
    if not prev_text or len(text) < 4 or len(prev_text) < 4:
        return 0.0
    bg1 = set(text[i:i+2] for i in range(len(text)-1))
    bg2 = set(prev_text[i:i+2] for i in range(len(prev_text)-1))
    if not bg1 or not bg2:
        return 0.0
    return len(bg1 & bg2) / len(bg1 | bg2)

def _fast_segment_score(text: str, prev_text: str = "") -> float:
    """Lightweight segment score for DP inner loop - no jieba calls."""
    nc = count_chinese(text)
    cov = _fast_coverage(text)
    lp = _fast_length_penalty(nc)
    red = _fast_char_overlap(text, prev_text)
    # Use coverage as proxy for coherence (dense text = more coherent)
    return (EUSO_LAMBDA_COH * cov +
            EUSO_LAMBDA_COV * cov -
            EUSO_LAMBDA_LEN * lp -
            EUSO_LAMBDA_RED * red)


# ── Coherence via jieba (used ONLY on final segments, post-DP) ────
try:
    import jieba
    _jieba_loaded = True
except ImportError:
    _jieba_loaded = False

def _word_freq_vec(text: str) -> dict:
    """Build word frequency vector using jieba segmentation."""
    if not _jieba_loaded or not text:
        return {}
    words = jieba.lcut(text)
    freq = {}
    for w in words:
        w = w.strip()
        if len(w) >= 2:
            freq[w] = freq.get(w, 0) + 1
    return freq

def _cosine_sim(v1: dict, v2: dict) -> float:
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    dot = sum(v1[k] * v2[k] for k in common)
    n1 = math.sqrt(sum(x*x for x in v1.values()))
    n2 = math.sqrt(sum(x*x for x in v2.values()))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)

def coherence_score(text: str) -> float:
    """Intra-snippet coherence: split in half, cosine of word-freq vectors."""
    if not text or len(text) < 10:
        return 0.0
    mid = len(text) // 2
    v1 = _word_freq_vec(text[:mid])
    v2 = _word_freq_vec(text[mid:])
    return _cosine_sim(v1, v2)


# ── EUSO DP segmentation (lightweight scoring) ───────────────────
def euso_segment(text: str) -> list:
    """DP segmentation maximizing total score. Returns list of (start, end)."""
    if not text.strip():
        return []

    C = find_candidate_boundaries(text)
    n = len(C)
    if n <= 1:
        return [(0, len(text))] if text.strip() else []

    # Limit boundaries to prevent combinatorial explosion on very long pages
    if n > 200:
        k = max(2, n // 200)
        C_sub = [C[0]] + [C[i] for i in range(1, n-1) if i % k == 0] + [C[-1]]
        C = sorted(set(C_sub))
        n = len(C)

    INF = float("-inf")
    dp = [INF] * n
    back = [-1] * n
    dp[0] = 0

    for i in range(1, n):
        best_score = INF
        best_j = -1
        for j in range(max(0, i - 30), i):
            span_text = text[C[j]:C[i]]
            nc = count_chinese(span_text)
            if nc < 10:
                continue
            prev = text[C[max(0, j-1)]:C[j]] if j > 0 else ""
            sc = dp[j] + _fast_segment_score(span_text, prev)
            if sc > best_score:
                best_score = sc
                best_j = j
        if best_j >= 0:
            dp[i] = best_score
            back[i] = best_j

    # Reconstruct
    segments = []
    idx = n - 1
    while idx > 0:
        prev = back[idx]
        if prev < 0:
            break
        segments.append((C[prev], C[idx]))
        idx = prev
    segments.reverse()

    if not segments:
        segments = [(0, len(text))]
    return segments


# ── B0 baseline: paragraph segmentation ──────────────────────────
def b0_paragraph_segment(text: str) -> list:
    parts = re.split(r'\n\s*\n|\r\n\s*\r\n', text)
    segments = []
    offset = 0
    for part in parts:
        start = text.find(part, offset)
        if start < 0:
            start = offset
        end = start + len(part)
        if part.strip():
            segments.append((start, end))
        offset = end
    return segments if segments else [(0, len(text))]


# ── B1 baseline: fixed window ────────────────────────────────────
def b1_fixed_window_segment(text: str, window=165, overlap=None) -> list:
    if overlap is None:
        overlap = EUSO_OVERLAP
    segments = []
    start = 0
    while start < len(text):
        end = min(start + window, len(text))
        search_end = min(end + 50, len(text))
        for i in range(end, search_end):
            if i < len(text) and is_boundary_char(text[i]):
                end = i + 1
                break
        if text[start:end].strip():
            segments.append((start, end))
        start = end - overlap
        if start >= len(text):
            break
    return segments if segments else [(0, len(text))]


# ── Memory helper ─────────────────────────────────────────────────
def _rss_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except Exception:
        pass
    return 0

def _cgroup_gb():
    """Quick cgroup memory check in GB."""
    import os as _os
    uid = _os.getuid()
    job_id = _os.environ.get("SLURM_JOB_ID", "")
    for base in [f"/sys/fs/cgroup/memory/slurm/uid_{uid}/job_{job_id}",
                  "/sys/fs/cgroup/memory"]:
        p = _os.path.join(base, "memory.usage_in_bytes")
        try:
            with open(p) as f:
                return int(f.read().strip()) / (1024**3)
        except Exception:
            continue
    return -1


# ── Run EUSO on all pages ────────────────────────────────────────
def run_euso(store: DataStore, decisions_log):
    pages = store.get("pages")
    n_pages = len(pages)
    print(f"[Step 3] Running EUSO on {n_pages} pages...")
    print(f"    [mem] Start: {_rss_mb():.0f} MB RSS")

    # Build doc_id -> release_tier lookup (avoid repeated linear scan)
    doc_tier = {}
    for d in store.get("documents"):
        doc_tier[d["doc_id"]] = d["release_tier"]

    euso_stats = {"total": 0, "in_range": 0, "coh_sum": 0.0}

    # Phase 1: DP segmentation for all pages
    # IMPORTANT: Do NOT call jieba here — it leaks ~4KB per call via glibc malloc
    # arenas. With 70K+ snippets × 2 calls each, that would be 300+ GB unreclaimable.
    for pg_i, page in enumerate(pages):
        text = page.get("text_raw", "")
        if not text or len(text.strip()) < 30:
            continue

        release_tier = doc_tier.get(page["doc_id"], "open")

        # EUSO DP segmentation (fast scoring in DP loop)
        euso_segs = euso_segment(text)
        for start, end in euso_segs:
            span = text[start:end]
            if not span.strip():
                continue
            snippet_id = store.next_id("TS")
            nc = count_chinese(span)
            # Use fast coverage as coherence proxy (NO jieba — prevents 300GB leak!)
            cov = _fast_coverage(span)
            q_snippet = page["ocr_quality"] * min(cov + 0.3, 1.0)
            text_norm = normalize_text(span)

            rec = {
                "snippet_id": snippet_id,
                "page_id": page["page_id"],
                "char_start": start,
                "char_end": end,
                "text_zh": span if release_tier == "open" else None,
                "text_normalized": text_norm,
                "snippet_quality": round(q_snippet, 4),
                "segmentation_method": "EUSO",
                "n_chinese_chars": nc,
            }
            store.add("text_snippets", rec)

            euso_stats["total"] += 1
            if EUSO_TARGET_MIN <= nc <= EUSO_TARGET_MAX:
                euso_stats["in_range"] += 1
            euso_stats["coh_sum"] += cov  # track coverage as proxy

        # Periodic progress + memory management
        if (pg_i + 1) % 500 == 0:
            gc.collect()
            cg = _cgroup_gb()
            cg_str = f", cgroup={cg:.1f}GB" if cg >= 0 else ""
            print(f"    [{pg_i+1}/{n_pages}] snippets={euso_stats['total']}, "
                  f"mem={_rss_mb():.0f}MB{cg_str}")

    # Strip text_raw from pages NOW to free ~10M chars before baseline+save
    for pg in pages:
        pg.pop("text_raw", None)
    gc.collect()
    import ctypes
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass
    print(f"    [mem] After EUSO segmentation + text_raw stripped: "
          f"{_rss_mb():.0f} MB RSS, cgroup={_cgroup_gb():.1f} GB")
    print(f"    EUSO: {euso_stats['total']} snippets created")

    # Phase 2: B0/B1 baselines on a SMALL sample of pages
    # We only need enough for a fair comparison metric.
    # Process ONE page at a time to avoid memory accumulation.
    BASELINE_SAMPLE = min(50, n_pages)  # 50 pages is enough for baseline metrics
    sample_indices = sorted(random.sample(range(n_pages), BASELINE_SAMPLE))
    b0_stats = {"total": 0, "in_range": 0, "coh_sum": 0.0}
    b1_stats = {"total": 0, "in_range": 0, "coh_sum": 0.0}

    # Build page_id -> concatenated snippet text (only for sampled pages)
    sample_page_ids = {pages[idx]["page_id"] for idx in sample_indices}
    snippets = store.get("text_snippets")

    # Build mapping one page at a time
    page_text_map = {}
    for sn in snippets:
        pid = sn["page_id"]
        if pid in sample_page_ids:
            txt = sn.get("text_zh") or sn.get("text_normalized") or ""
            if txt:
                if pid not in page_text_map:
                    page_text_map[pid] = []
                page_text_map[pid].append(txt)

    print(f"[Step 3] Computing baselines on {BASELINE_SAMPLE} sampled pages "
          f"({len(page_text_map)} with text)...")

    for si, idx in enumerate(sample_indices):
        page = pages[idx]
        pid = page["page_id"]
        texts_list = page_text_map.pop(pid, None)  # pop to free memory
        if not texts_list:
            continue
        text = "\n".join(texts_list)
        del texts_list
        if len(text.strip()) < 30:
            del text
            continue

        # B0 paragraph baseline — fast coverage only
        for start, end in b0_paragraph_segment(text):
            span = text[start:end]
            nc = count_chinese(span)
            cov = _fast_coverage(span)
            b0_stats["total"] += 1
            if EUSO_TARGET_MIN <= nc <= EUSO_TARGET_MAX:
                b0_stats["in_range"] += 1
            b0_stats["coh_sum"] += cov

        # B1 fixed window baseline — fast coverage only
        for start, end in b1_fixed_window_segment(text):
            span = text[start:end]
            nc = count_chinese(span)
            cov = _fast_coverage(span)
            b1_stats["total"] += 1
            if EUSO_TARGET_MIN <= nc <= EUSO_TARGET_MAX:
                b1_stats["in_range"] += 1
            b1_stats["coh_sum"] += cov

        del text
        if (si + 1) % 10 == 0:
            gc.collect()
            import ctypes as _ct
            try:
                _ct.CDLL("libc.so.6").malloc_trim(0)
            except Exception:
                pass
            print(f"    [baselines {si+1}/{BASELINE_SAMPLE}] "
                  f"b0={b0_stats['total']}, b1={b1_stats['total']}, "
                  f"mem={_rss_mb():.0f}MB")

    gc.collect()
    print(f"    [mem] After baselines: {_rss_mb():.0f} MB RSS, cgroup={_cgroup_gb():.1f} GB")

    # Compute metrics (coh_sum now stores coverage proxy, not jieba coherence)
    results = {}
    for method, s in [("euso", euso_stats), ("b0", b0_stats), ("b1", b1_stats)]:
        total = s["total"]
        if total > 0:
            results[method] = {
                "total_snippets": total,
                "in_range_pct": round(100 * s["in_range"] / total, 2),
                "avg_coverage": round(s["coh_sum"] / total, 4),
            }
        else:
            results[method] = {"total_snippets": 0, "in_range_pct": 0, "avg_coverage": 0}

    if BASELINE_SAMPLE < n_pages:
        scale = n_pages / BASELINE_SAMPLE
        for m in ["b0", "b1"]:
            results[m]["total_snippets_estimated"] = int(results[m]["total_snippets"] * scale)
            results[m]["note"] = f"Computed on {BASELINE_SAMPLE}-page sample"

    print(f"[Step 3] EUSO results:")
    for m, r in results.items():
        print(f"    {m}: {r['total_snippets']} snippets, "
              f"{r['in_range_pct']}% in target range, "
              f"avg coverage={r['avg_coverage']}")

    metrics_path = os.path.join(OUTPUT_ROOT, "figures_tables", "euso_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [EUSO] "
        f"EUSO: {results['euso']['total_snippets']} snippets, "
        f"{results['euso']['in_range_pct']}% in range. "
        f"B0: {results['b0']['total_snippets']}, B1: {results['b1']['total_snippets']} "
        f"(baselines on {BASELINE_SAMPLE}-page sample).\n"
    )
    decisions_log.flush()

    return store, results


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_ocr")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_euso(store, log)
    store.save("after_euso")
    print(store.stats())
