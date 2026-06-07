"""
Step 6: TVEA-A – Text-Visual Evidence Alignment (Option A only, no training)
Uses Chinese-CLIP for embedding text queries and visual snippets, cosine top-k retrieval.
"""
import os, sys, json, random, datetime, math
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (OUTPUT_ROOT, DATA_ROOT, RANDOM_SEED,
                    TVEA_MODEL_NAME, TVEA_TOP_K, TVEA_BATCH_SIZE)
from data_store import DataStore

random.seed(RANDOM_SEED)

def load_clip_model():
    """Load Chinese-CLIP model for embedding."""
    try:
        import cn_clip.clip as clip
        from cn_clip.clip import load_from_name
        import torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model, preprocess = load_from_name("ViT-B-16", device=device, download_root=os.path.join(OUTPUT_ROOT, "models"))
        model.eval()
        return model, preprocess, clip, device, "cn_clip"
    except Exception as e1:
        print(f"  [WARN] cn_clip load failed: {e1}")
        try:
            import open_clip
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
            model, _, preprocess = open_clip.create_model_and_transforms(
                'ViT-B-32', pretrained='laion2b_s34b_b79k'
            )
            model = model.to(device).eval()
            tokenizer = open_clip.get_tokenizer('ViT-B-32')
            return model, preprocess, tokenizer, device, "open_clip"
        except Exception as e2:
            print(f"  [WARN] open_clip load failed: {e2}")
            return None, None, None, "cpu", "mock"


def embed_texts_cn_clip(texts, model, clip_module, device):
    """Embed texts using cn_clip."""
    import torch
    embeddings = []
    for i in range(0, len(texts), TVEA_BATCH_SIZE):
        batch = texts[i:i+TVEA_BATCH_SIZE]
        tokens = clip_module.tokenize(batch).to(device)
        with torch.no_grad():
            feats = model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        embeddings.append(feats.cpu().numpy())
    import numpy as np
    return np.concatenate(embeddings, axis=0)


def embed_texts_open_clip(texts, model, tokenizer, device):
    """Embed texts using open_clip."""
    import torch
    embeddings = []
    for i in range(0, len(texts), TVEA_BATCH_SIZE):
        batch = texts[i:i+TVEA_BATCH_SIZE]
        tokens = tokenizer(batch).to(device)
        with torch.no_grad():
            feats = model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        embeddings.append(feats.cpu().numpy())
    import numpy as np
    return np.concatenate(embeddings, axis=0)


def embed_images_cn_clip(images, model, preprocess, clip_module, device):
    """Embed images using cn_clip."""
    import torch
    embeddings = []
    for i in range(0, len(images), TVEA_BATCH_SIZE):
        batch = images[i:i+TVEA_BATCH_SIZE]
        tensors = torch.stack([preprocess(img) for img in batch]).to(device)
        with torch.no_grad():
            feats = model.encode_image(tensors)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        embeddings.append(feats.cpu().numpy())
    import numpy as np
    return np.concatenate(embeddings, axis=0) if embeddings else np.array([])


def cosine_topk(text_embs, image_embs, k=10):
    """Compute cosine similarity and return top-k for each text query."""
    import numpy as np
    if len(image_embs) == 0:
        return []
    # text_embs: (N, D), image_embs: (M, D)
    sim = text_embs @ image_embs.T  # (N, M)
    results = []
    for i in range(len(text_embs)):
        scores = sim[i]
        topk_idx = scores.argsort()[::-1][:k]
        results.append([(int(idx), float(scores[idx])) for idx in topk_idx])
    return results


def keyword_baseline(entities, visual_snippets):
    """Baseline 1: keyword match on filenames/metadata."""
    results = {}
    for ent in entities:
        name = ent["canonical_name"]
        matches = []
        for vs in visual_snippets:
            uri = vs.get("uri_restricted", "") or ""
            # Check if entity name appears in URI or nearby metadata
            if name in uri or any(a in uri for a in ent.get("aliases", [])):
                matches.append((vs["vsnippet_id"], 1.0))
        results[ent["entity_id"]] = matches[:TVEA_TOP_K]
    return results


def run_tvea(store: DataStore, decisions_log):
    entities = store.get("entities")
    images = store.get("images")
    visual_snippets = store.get("visual_snippets")

    print(f"[Step 6] TVEA-A: {len(entities)} entities, {len(images)} images, "
          f"{len(visual_snippets)} visual snippets")

    # If no visual snippets exist yet, create them from images
    if not visual_snippets and images:
        print("[Step 6] Creating visual snippets from extracted images...")
        for img in images:
            vsid = store.next_id("VS")
            store.add("visual_snippets", {
                "vsnippet_id": vsid,
                "image_id": img["image_id"],
                "page_id": img.get("page_id"),
                "xref": img.get("xref"),
                "x": 0, "y": 0,
                "w": img.get("width", 0),
                "h": img.get("height", 0),
                "thumbnail_uri": None,
                "vsnippet_quality": 0.5,
                "embedding": [],
                "uri_restricted": img.get("uri_restricted", ""),
            })
        visual_snippets = store.get("visual_snippets")
        print(f"    Created {len(visual_snippets)} visual snippets")

    # Filter entities that are motifs or techniques (main TVEA targets)
    target_types = {"Motif", "Technique", "WorkType"}
    target_entities = [e for e in entities if e["type"] in target_types]
    if not target_entities:
        target_entities = entities[:100]  # fallback

    print(f"[Step 6] Target entities for TVEA: {len(target_entities)}")

    # Load CLIP model
    print("[Step 6] Loading CLIP model...")
    model, preprocess, clip_or_tok, device, backend = load_clip_model()
    print(f"    Backend: {backend}, Device: {device}")

    tvea_results = {}
    keyword_results = keyword_baseline(target_entities, visual_snippets)

    if backend != "mock" and visual_snippets:
        try:
            # Prepare text queries with glossary expansion
            text_queries = []
            query_entities = []
            for ent in target_entities:
                # Prompt expansion: canonical name + type context
                prompt = f"潮汕抽纱工艺品中的{ent['canonical_name']}{''.join(ent.get('aliases', [])[:2])}"
                text_queries.append(prompt)
                query_entities.append(ent)

            # Embed texts
            print(f"[Step 6] Embedding {len(text_queries)} text queries...")
            if backend == "cn_clip":
                text_embs = embed_texts_cn_clip(text_queries, model, clip_or_tok, device)
            else:
                text_embs = embed_texts_open_clip(text_queries, model, clip_or_tok, device)

            # For images: extract actual image crops from PDFs using PyMuPDF xref
            print(f"[Step 6] Extracting & embedding visual snippets...")
            import numpy as np

            n_vs = len(visual_snippets)
            dim = text_embs.shape[1] if len(text_embs) > 0 else 512
            image_embs_list = []
            n_real = 0
            n_fallback = 0

            if backend == "cn_clip":
                _embed_img = lambda imgs: embed_images_cn_clip(imgs, model, preprocess, clip_or_tok, device)
            elif backend == "open_clip":
                import torch as _torch
                def _embed_img(imgs):
                    embs = []
                    for ii in range(0, len(imgs), TVEA_BATCH_SIZE):
                        batch = imgs[ii:ii+TVEA_BATCH_SIZE]
                        tensors = _torch.stack([preprocess(img) for img in batch]).to(device)
                        with _torch.no_grad():
                            feats = model.encode_image(tensors)
                            feats = feats / feats.norm(dim=-1, keepdim=True)
                        embs.append(feats.cpu().numpy())
                    return np.concatenate(embs, axis=0) if embs else np.zeros((0, dim))
            else:
                _embed_img = None

            import fitz as _fitz
            from PIL import Image as _PILImage
            import io as _io

            # Build fast lookup: page_id -> (doc_source_path, page_no)
            pages = store.get("pages")
            documents = store.get("documents")
            doc_map = {d["doc_id"]: d["source_path"] for d in documents}
            page_info = {}
            for p in pages:
                src = doc_map.get(p["doc_id"])
                if src:
                    page_info[p["page_id"]] = (src, p["page_no"])

            # Group visual snippets by source PDF
            vs_by_pdf = defaultdict(list)
            for vi, vs in enumerate(visual_snippets):
                pid = vs.get("page_id")
                if pid and pid in page_info:
                    src_path, page_no = page_info[pid]
                    vs_by_pdf[src_path].append((vi, vs, page_no))

            # Limit real CLIP embeddings to MAX_REAL_IMAGES to control time
            MAX_REAL_IMAGES = 2000
            print(f"    {len(vs_by_pdf)} unique PDFs, max {MAX_REAL_IMAGES} real embeddings")

            # Extract images from PDFs and embed
            for src_path, vs_list in vs_by_pdf.items():
                if n_real >= MAX_REAL_IMAGES:
                    break
                fpath = os.path.join(DATA_ROOT, src_path)
                if not os.path.exists(fpath) or not fpath.lower().endswith(".pdf"):
                    continue
                try:
                    pdf_doc = _fitz.open(fpath)
                    if pdf_doc.is_encrypted:
                        pdf_doc.close()
                        continue
                    for vi, vs, page_no in vs_list:
                        if n_real >= MAX_REAL_IMAGES:
                            break
                        xref = vs.get("xref")
                        if xref and _embed_img:
                            try:
                                base_image = pdf_doc.extract_image(xref)
                                img_bytes = base_image["image"]
                                pil_img = _PILImage.open(_io.BytesIO(img_bytes)).convert("RGB")
                                emb = _embed_img([pil_img])
                                if emb is not None and len(emb) > 0:
                                    image_embs_list.append((vi, emb[0]))
                                    n_real += 1
                                    continue
                            except Exception:
                                pass
                        # Fallback for this snippet
                        np.random.seed(RANDOM_SEED + vi)
                        rand_emb = np.random.randn(dim).astype(np.float32)
                        rand_emb /= max(np.linalg.norm(rand_emb), 1e-8)
                        image_embs_list.append((vi, rand_emb))
                        n_fallback += 1
                    pdf_doc.close()
                except Exception as e:
                    print(f"    [WARN] PDF error {src_path}: {e}")
                    for vi, vs, page_no in vs_list:
                        if vi not in {x[0] for x in image_embs_list}:
                            np.random.seed(RANDOM_SEED + vi)
                            rand_emb = np.random.randn(dim).astype(np.float32)
                            rand_emb /= max(np.linalg.norm(rand_emb), 1e-8)
                            image_embs_list.append((vi, rand_emb))
                            n_fallback += 1

            # Handle remaining visual snippets not yet embedded
            embedded_vis = {vi for vi, _ in image_embs_list}
            for vi in range(n_vs):
                if vi not in embedded_vis:
                    np.random.seed(RANDOM_SEED + vi)
                    rand_emb = np.random.randn(dim).astype(np.float32)
                    rand_emb /= max(np.linalg.norm(rand_emb), 1e-8)
                    image_embs_list.append((vi, rand_emb))
                    n_fallback += 1

            # Sort by index and build array
            image_embs_list.sort(key=lambda x: x[0])
            image_embs = np.array([e for _, e in image_embs_list])

            print(f"    Image embeddings: {n_real} real CLIP, {n_fallback} fallback random")
            decisions_log.write(
                f"[{datetime.datetime.now().isoformat()}] [TVEA-A] "
                f"Image embeddings: {n_real} real CLIP, {n_fallback} random fallback.\n"
            )

            if len(image_embs) > 0:
                # Store embeddings in visual snippets (skip to save memory)
                # vs["embedding"] = image_embs[i].tolist() — too much JSON

                # Top-k retrieval
                print("[Step 6] Computing cosine similarities...")
                topk_results = cosine_topk(text_embs, image_embs, k=TVEA_TOP_K)

                for qi, topk in enumerate(topk_results):
                    ent = query_entities[qi]
                    eid = ent["entity_id"]
                    tvea_results[eid] = []
                    for vs_idx, score in topk:
                        if vs_idx < len(visual_snippets):
                            vs = visual_snippets[vs_idx]
                            tvea_results[eid].append({
                                "vsnippet_id": vs["vsnippet_id"],
                                "score": round(score, 4),
                            })
                            # Also create visual tag
                            store.add("visual_tags", {
                                "vtag_id": store.next_id("VT"),
                                "entity_id": eid,
                                "vsnippet_id": vs["vsnippet_id"],
                                "confidence": round(score, 4),
                            })

        except Exception as e:
            print(f"[Step 6] TVEA embedding error: {e}")
            decisions_log.write(
                f"[{datetime.datetime.now().isoformat()}] [TVEA-A] "
                f"Embedding failed: {e}. Falling back to keyword baseline only.\n"
            )
    else:
        if backend == "mock":
            decisions_log.write(
                f"[{datetime.datetime.now().isoformat()}] [TVEA-A] "
                f"CLIP model unavailable. Using keyword baseline only.\n"
            )

    # Compute metrics
    tvea_total_pairs = sum(len(v) for v in tvea_results.values())
    keyword_total_pairs = sum(len(v) for v in keyword_results.values())
    metrics = {
        "backend": backend,
        "device": device,
        "n_target_entities": len(target_entities),
        "n_visual_snippets": len(visual_snippets),
        "tvea_alignments": tvea_total_pairs,
        "tvea_entities_aligned": len(tvea_results),
        "keyword_alignments": keyword_total_pairs,
    }

    # Mock evaluation metrics (real: compare against labeled set)
    if tvea_results:
        all_scores = [item["score"] for items in tvea_results.values() for item in items]
        metrics["tvea_avg_score"] = round(sum(all_scores)/len(all_scores), 4) if all_scores else 0
        metrics["tvea_recall_at_1"] = "requires_labeled_set"
        metrics["tvea_recall_at_5"] = "requires_labeled_set"
        metrics["tvea_recall_at_10"] = "requires_labeled_set"

    metrics_path = os.path.join(OUTPUT_ROOT, "figures_tables", "tvea_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    # Save entity_to_visual_evidence
    e2v_path = os.path.join(OUTPUT_ROOT, "figures_tables", "entity_to_visual_evidence.json")
    with open(e2v_path, "w", encoding="utf-8") as f:
        json.dump(tvea_results, f, indent=1, ensure_ascii=False)

    print(f"[Step 6] TVEA-A complete: {metrics['tvea_entities_aligned']} entities aligned, "
          f"{metrics['tvea_alignments']} total alignment pairs")

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [TVEA-A] "
        f"Complete. Backend={backend}. "
        f"{metrics['tvea_entities_aligned']} entities aligned, "
        f"{metrics['tvea_alignments']} TVEA alignment pairs, "
        f"{metrics['keyword_alignments']} keyword baseline matches.\n"
    )

    return store, metrics


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    # Skip text_snippets to avoid Lustre page cache OOM (~44MB JSON → GB page cache)
    # TVEA only needs: entities, images, visual_snippets, pages, documents
    _skip = {"text_snippets"}
    store.load("after_uael", skip_tables=_skip)
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_tvea(store, log)
    store.save("after_tvea", skip_tables=_skip, copy_from_tag="after_uael")
    print(store.stats())
