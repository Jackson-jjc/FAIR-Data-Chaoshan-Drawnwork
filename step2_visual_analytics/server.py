"""
Step 2 Visual Analytics System – FastAPI Backend
Chaoshan Drawnwork Visual Heritage
"""
import os, json, re, datetime, math, hashlib, logging, io
from pathlib import Path
from typing import Optional, List
from collections import defaultdict

import fitz  # PyMuPDF – for PDF thumbnail extraction
from fastapi import FastAPI, Query, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

# ── Configuration ─────────────────────────────────────────────────
STEP1_OUTPUT = os.environ.get(
    "STEP1_DATA",
    os.path.join(os.path.dirname(__file__), "..", "v4_output")
)
DATA_ROOT     = os.environ.get("DATA_ROOT", os.path.join(os.path.dirname(__file__), "..", ".."))
OPEN_BUNDLE   = os.path.join(STEP1_OUTPUT, "release", "open")
DERIVED_BUNDLE = os.path.join(STEP1_OUTPUT, "release", "derived")
RESTRICTED_BUNDLE = os.path.join(STEP1_OUTPUT, "release", "restricted")
FIGURES_DIR   = os.path.join(STEP1_OUTPUT, "figures_tables")
AUDIT_LOG_DIR = os.path.join(STEP1_OUTPUT, "logs", "audit_logs")
STATIC_DIR    = os.path.join(os.path.dirname(__file__), "static")
THUMB_CACHE   = os.path.join(os.path.dirname(__file__), "thumb_cache")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("step2")

# ── FastAPI app ───────────────────────────────────────────────────
app = FastAPI(
    title="Chaoshan Drawnwork Visual Analytics",
    version="2.0.0",
    description="Evidence-linked visual heritage analytics system",
)

# ── In-memory data stores ────────────────────────────────────────
DATA = {}                         # loaded at startup

def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

@app.on_event("startup")
async def load_data():
    log.info("Loading Step 1 data from %s", STEP1_OUTPUT)
    DATA["graph"]    = _load_json(os.path.join(OPEN_BUNDLE, "graph.json"))
    DATA["snippets"] = _load_json(os.path.join(OPEN_BUNDLE, "snippets_index.json"))
    DATA["visual"]   = _load_json(os.path.join(OPEN_BUNDLE, "visual_index.json"))
    DATA["edge_ev"]  = _load_json(os.path.join(OPEN_BUNDLE, "edge_to_evidence.json"))
    DATA["ent_vis"]  = _load_json(os.path.join(OPEN_BUNDLE, "entity_to_visual_evidence.json"))

    # Derived bundle (pointers only, no raw text)
    DATA["derived_graph"] = _load_json(os.path.join(DERIVED_BUNDLE, "graph.json"))

    # Document registry (source_path → real filename mapping)
    docs_path = os.path.join(RESTRICTED_BUNDLE, "documents_after_tvea.json")
    if os.path.exists(docs_path):
        docs_list = _load_json(docs_path)
        DATA["documents"] = {d["doc_id"]: d for d in docs_list}
        log.info("Document registry loaded: %d docs", len(DATA["documents"]))
    else:
        DATA["documents"] = {}
        log.warning("No documents_after_tvea.json found")

    # Images index (for thumbnail extraction)
    imgs_path = os.path.join(RESTRICTED_BUNDLE, "images_after_euso.json")
    if os.path.exists(imgs_path):
        imgs_list = _load_json(imgs_path)
        DATA["images"] = {img["image_id"]: img for img in imgs_list}
        log.info("Images index loaded: %d images", len(DATA["images"]))
    else:
        DATA["images"] = {}
        log.warning("No images_after_euso.json found")

    # Pages index (for page-level thumbnails)
    pages_path = os.path.join(RESTRICTED_BUNDLE, "pages_after_euso.json")
    if os.path.exists(pages_path):
        pages_list = _load_json(pages_path)
        DATA["pages"] = {pg["page_id"]: pg for pg in pages_list}
        log.info("Pages index loaded: %d pages", len(DATA["pages"]))
    else:
        DATA["pages"] = {}

    # Thumbnail cache directory
    os.makedirs(THUMB_CACHE, exist_ok=True)

    # Load Step-1 metrics for paper section (§8)
    DATA["metrics"] = {}
    for fname in ["euso_metrics.json", "pwc_metrics.json", "uael_metrics.json",
                   "tvea_metrics.json", "audit_metrics.json"]:
        p = os.path.join(FIGURES_DIR, fname)
        if os.path.exists(p):
            DATA["metrics"][fname.replace("_metrics.json", "")] = _load_json(p)

    # Build indices
    _build_node_index()
    _build_search_index()
    _build_edge_index()
    _build_time_index()
    _build_doc_snippet_index()
    _build_year_index()

    log.info("Data loaded: %d nodes, %d edges, %d snippets, %d visual, %d docs",
             len(DATA["graph"]["nodes"]), len(DATA["graph"]["edges"]),
             len(DATA["snippets"]), len(DATA["visual"]),
             len(DATA["documents"]))

# ── Index builders ────────────────────────────────────────────────
def _build_node_index():
    """id → node fast lookup."""
    DATA["node_idx"] = {n["id"]: n for n in DATA["graph"]["nodes"]}

def _build_search_index():
    """Build lightweight search: just cache snippet_id → text_lower for brute-force.
    70K snippets × average ~100 chars is manageable for linear scan (<200ms)."""
    text_cache = {}
    for sid, sn in DATA["snippets"].items():
        text = (sn.get("text_zh") or "").lower()
        if text:
            text_cache[sid] = text
    DATA["text_cache"] = text_cache
    log.info("Search cache: %d snippets indexed", len(text_cache))

def _build_edge_index():
    """source/target → edges, plus predicate index."""
    src_idx = defaultdict(list)
    tgt_idx = defaultdict(list)
    pred_idx = defaultdict(list)
    for e in DATA["graph"]["edges"]:
        src_idx[e["source"]].append(e)
        tgt_idx[e["target"]].append(e)
        pred_idx[e["predicate"]].append(e)
    DATA["src_idx"] = src_idx
    DATA["tgt_idx"] = tgt_idx
    DATA["pred_idx"] = pred_idx

def _build_time_index():
    """TimePeriod entities → related edges (via produces/uses_technique etc.)."""
    time_nodes = [n for n in DATA["graph"]["nodes"] if n["type"] == "TimePeriod"]
    DATA["time_nodes"] = sorted(time_nodes, key=lambda n: n["label"])
    # Build period → connected entity ids
    period_entities = defaultdict(set)
    for e in DATA["graph"]["edges"]:
        ts = e.get("time_scope", "unknown")
        if ts != "unknown":
            period_entities[ts].add(e["source"])
            period_entities[ts].add(e["target"])
    DATA["period_entities"] = period_entities

def _build_doc_snippet_index():
    """Map doc_id → doc metadata for quick lookup from snippets."""
    DATA["doc_idx"] = DATA.get("documents", {})
    # Build page_id → doc_id lookup from pages index
    page_doc_map = {}
    for pg_id, pg in DATA.get("pages", {}).items():
        page_doc_map[pg_id] = pg.get("doc_id", "")
    DATA["page_doc_map"] = page_doc_map
    # Build doc_id → [image_ids] lookup for fast page listing
    doc_images = defaultdict(list)
    for img_id, img_meta in DATA.get("images", {}).items():
        pg_id = img_meta.get("page_id", "")
        d_id = page_doc_map.get(pg_id, "")
        if d_id:
            uri = img_meta.get("uri_restricted", "")
            page_no = 1
            for part in uri.split("#")[1:]:
                if part.startswith("page="):
                    try: page_no = int(part.split("=")[1])
                    except: pass
            doc_images[d_id].append({
                "image_id": img_id,
                "page_id": pg_id,
                "page_no": page_no,
                "width": img_meta.get("width", 0),
                "height": img_meta.get("height", 0),
            })
    for d_id in doc_images:
        doc_images[d_id].sort(key=lambda x: x["page_no"])
    DATA["doc_images"] = dict(doc_images)
    log.info("Doc index ready: %d documents, %d page_doc mappings, %d docs with images",
             len(DATA["doc_idx"]), len(page_doc_map), len(doc_images))

def _build_year_index():
    """Scan all snippets for year mentions (1800-2025) and build year → snippet index."""
    import re as _re
    year_index = {}  # str(year) → {count, snippet_ids, samples}
    for sid, sn in DATA["snippets"].items():
        text = sn.get("text_zh", "")
        years_found = set()
        for m in _re.finditer(r'\d{4}', text):
            y = int(m.group())
            if 1800 <= y <= 2025:
                years_found.add(y)
        for y in years_found:
            ys = str(y)
            if ys not in year_index:
                year_index[ys] = {"count": 0, "snippet_ids": [], "samples": []}
            year_index[ys]["count"] += 1
            year_index[ys]["snippet_ids"].append(sid)
            if len(year_index[ys]["samples"]) < 5:
                doc_id = sn.get("doc_id", "")
                doc = DATA.get("doc_idx", {}).get(doc_id, {})
                year_index[ys]["samples"].append({
                    "snippet_id": sid,
                    "text_zh": (text[:120] + "…") if len(text) > 120 else text,
                    "source_filename": os.path.basename(doc.get("source_path", "")),
                })
    DATA["year_index"] = year_index
    log.info("Year index built: %d years, %d total mentions",
             len(year_index), sum(v["count"] for v in year_index.values()))

def _extract_thumbnail(pdf_path: str, page_no: int, xref: int = None,
                       max_w: int = 400) -> bytes:
    """Extract a page render or embedded image from a PDF, return JPEG bytes."""
    doc = fitz.open(pdf_path)
    if page_no < 1 or page_no > len(doc):
        doc.close()
        raise ValueError(f"Page {page_no} out of range")
    page = doc[page_no - 1]  # 0-indexed

    # Try to extract the specific embedded image by xref if given
    if xref is not None:
        try:
            img_info = doc.extract_image(xref)
            if img_info and img_info.get("image"):
                doc.close()
                # Convert to JPEG if not already
                raw = img_info["image"]
                ext = img_info.get("ext", "jpeg")
                if ext in ("jpeg", "jpg"):
                    return raw
                # Otherwise render via pixmap
                pix = fitz.Pixmap(raw)
                if pix.alpha:
                    pix = fitz.Pixmap(fitz.csRGB, pix)  # remove alpha
                return pix.tobytes("jpeg")
        except Exception:
            pass  # fallback to page render

    # Render full page as thumbnail
    zoom = max_w / page.rect.width if page.rect.width > 0 else 1
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)
    jpeg_bytes = pix.tobytes("jpeg")
    doc.close()
    return jpeg_bytes

# ── Helpers ───────────────────────────────────────────────────────
def _confidence_label(conf: float) -> str:
    """Map numeric confidence to human-friendly label (S-B UGE)."""
    if conf >= 0.8:  return "High"
    if conf >= 0.5:  return "Medium"
    if conf >= 0.2:  return "Low"
    return "Disputed"

def _efqp_score(edge: dict, alpha=0.3, beta=0.4, gamma=0.2, delta=0.1) -> float:
    """S-A Evidence-First Query Planning score."""
    conf = edge.get("confidence", 0.5)
    evidence = edge.get("evidence", [])
    ev_strength = sum(e.get("ev_strength", 0) for e in evidence) / max(len(evidence), 1)
    # Diversity: unique snippet sources
    snippet_ids = {e["snippet_id"] for e in evidence if e.get("snippet_id")}
    diversity = min(len(snippet_ids) / 10.0, 1.0)
    # Redundancy penalty: high overlap
    redundancy = max(0, (len(evidence) - 20) / 100.0)
    return alpha * conf + beta * ev_strength + gamma * diversity - delta * redundancy

# ── API: Graph ────────────────────────────────────────────────────
@app.get("/api/graph")
async def get_graph(
    bundle: str = Query("open", pattern="^(open|derived)$"),
    predicate: Optional[str] = None,
    entity_type: Optional[str] = None,
    min_confidence: float = 0.0,
    time_scope: Optional[str] = None,
):
    """Return filtered knowledge graph."""
    g = DATA["graph"] if bundle == "open" else DATA["derived_graph"]
    nodes = g["nodes"]
    edges = g["edges"]

    # Filter edges
    if predicate:
        edges = [e for e in edges if e["predicate"] == predicate]
    if min_confidence > 0:
        edges = [e for e in edges if e.get("confidence", 0) >= min_confidence]
    if time_scope and time_scope != "all":
        edges = [e for e in edges if e.get("time_scope") == time_scope]

    # Collect referenced node IDs
    node_ids = set()
    for e in edges:
        node_ids.add(e["source"])
        node_ids.add(e["target"])

    # Filter nodes
    if entity_type:
        types = set(entity_type.split(","))
        nodes = [n for n in nodes if n["type"] in types and n["id"] in node_ids]
    else:
        nodes = [n for n in nodes if n["id"] in node_ids]

    # Annotate with human labels and EFQP scores
    edges_out = []
    for e in edges:
        ec = dict(e)
        ec["confidence_label"] = _confidence_label(e.get("confidence", 0))
        ec["efqp_score"] = round(_efqp_score(e), 4)
        # Trim evidence list for transport (keep top 5 by strength)
        ev = sorted(e.get("evidence", []), key=lambda x: -x.get("ev_strength", 0))
        ec["evidence_count"] = len(ev)
        ec["evidence_top5"] = ev[:5]
        ec.pop("evidence", None)
        edges_out.append(ec)

    nodes_out = []
    for n in nodes:
        nc = dict(n)
        nc["confidence_label"] = _confidence_label(n.get("confidence", 0))
        nc["degree"] = len(DATA["src_idx"].get(n["id"], [])) + len(DATA["tgt_idx"].get(n["id"], []))
        nodes_out.append(nc)

    return {
        "metadata": g["metadata"],
        "nodes": nodes_out,
        "edges": edges_out,
        "filters": {
            "predicates": sorted(set(e["predicate"] for e in g["edges"])),
            "entity_types": sorted(set(n["type"] for n in g["nodes"])),
            "time_scopes": sorted(set(e.get("time_scope","unknown") for e in g["edges"])),
        }
    }

@app.get("/api/graph/stats")
async def get_graph_stats():
    """Dataset overview statistics."""
    g = DATA["graph"]
    from collections import Counter
    type_counts = Counter(n["type"] for n in g["nodes"])
    pred_counts = Counter(e["predicate"] for e in g["edges"])
    conf_dist = {"High": 0, "Medium": 0, "Low": 0, "Disputed": 0}
    for e in g["edges"]:
        conf_dist[_confidence_label(e.get("confidence", 0))] += 1
    return {
        "total_nodes": len(g["nodes"]),
        "total_edges": len(g["edges"]),
        "total_snippets": len(DATA["snippets"]),
        "total_visual": len(DATA["visual"]),
        "node_types": dict(type_counts),
        "predicates": dict(pred_counts),
        "confidence_distribution": conf_dist,
        "step1_metrics": DATA.get("metrics", {}),
    }

# ── API: Node detail ──────────────────────────────────────────────
@app.get("/api/node/{node_id}")
async def get_node(node_id: str):
    node = DATA["node_idx"].get(node_id)
    if not node:
        raise HTTPException(404, f"Node {node_id} not found")
    # Connected edges
    out_edges = DATA["src_idx"].get(node_id, [])
    in_edges = DATA["tgt_idx"].get(node_id, [])
    # Visual evidence (TVEA)
    vis_ev = DATA["ent_vis"].get(node_id, [])
    return {
        **node,
        "confidence_label": _confidence_label(node.get("confidence", 0)),
        "outgoing_edges": len(out_edges),
        "incoming_edges": len(in_edges),
        "connected_edges": [
            {"id": e["id"], "predicate": e["predicate"],
             "source": e["source"], "target": e["target"],
             "confidence": e.get("confidence", 0),
             "confidence_label": _confidence_label(e.get("confidence", 0)),
             "evidence_count": len(e.get("evidence", [])),
             "source_label": DATA["node_idx"].get(e["source"], {}).get("label", "?"),
             "target_label": DATA["node_idx"].get(e["target"], {}).get("label", "?")}
            for e in out_edges + in_edges
        ],
        "visual_evidence": vis_ev[:20],
    }

# ── API: Evidence for an edge ─────────────────────────────────────
@app.get("/api/evidence/{edge_id}")
async def get_evidence(edge_id: str, limit: int = 20, offset: int = 0):
    """Return evidence snippets for a relation, sorted by EFQP score."""
    snippet_ids = DATA["edge_ev"].get(edge_id, [])
    # Also get from inline evidence
    edge = None
    for e in DATA["graph"]["edges"]:
        if e["id"] == edge_id:
            edge = e
            break
    if not edge:
        raise HTTPException(404, f"Edge {edge_id} not found")

    evidence_items = edge.get("evidence", [])
    # Sort by ev_strength (EFQP component)
    evidence_items.sort(key=lambda x: -x.get("ev_strength", 0))

    results = []
    for ev in evidence_items[offset:offset+limit]:
        sid = ev.get("snippet_id")
        snippet = DATA["snippets"].get(sid)
        vis = None
        if ev.get("vsnippet_id"):
            vis = DATA["visual"].get(ev["vsnippet_id"])
        # Enrich snippet with source filename
        snippet_enriched = None
        if snippet:
            doc = DATA.get("doc_idx", {}).get(snippet.get("doc_id", ""), {})
            snippet_enriched = dict(snippet)
            snippet_enriched["source_filename"] = os.path.basename(doc.get("source_path", ""))
            snippet_enriched["title_zh"] = doc.get("title_zh", "")
            snippet_enriched["source_group"] = doc.get("source_group", "")
        results.append({
            "evlink_id": ev.get("evlink_id"),
            "ev_strength": ev.get("ev_strength", 0),
            "snippet": snippet_enriched,
            "visual_snippet": vis,
        })

    return {
        "edge_id": edge_id,
        "source": DATA["node_idx"].get(edge["source"], {}).get("label", "?"),
        "target": DATA["node_idx"].get(edge["target"], {}).get("label", "?"),
        "predicate": edge["predicate"],
        "confidence": edge.get("confidence", 0),
        "confidence_label": _confidence_label(edge.get("confidence", 0)),
        "total_evidence": len(evidence_items),
        "offset": offset,
        "limit": limit,
        "items": results,
    }

# ── API: Snippet search ──────────────────────────────────────────
@app.get("/api/snippets/search")
async def search_snippets(
    q: str = Query(..., min_length=1),
    limit: int = 30,
    offset: int = 0,
):
    """Full-text search over open snippets (brute-force linear scan)."""
    q_lower = q.lower()
    terms = re.findall(r'[\w\u4e00-\u9fff]+', q_lower)
    if not terms:
        return {"query": q, "total": 0, "items": []}

    # Linear scan through text cache
    results = []
    text_cache = DATA.get("text_cache", {})
    for sid, text in text_cache.items():
        if all(t in text for t in terms):
            score = sum(text.count(t) for t in terms)
            results.append((score, sid))

    # Rank by match quality
    results.sort(key=lambda x: -x[0])
    total = len(results)
    page = results[offset:offset+limit]

    items = []
    for score, sid in page:
        sn = DATA["snippets"].get(sid)
        if sn:
            doc = DATA.get("doc_idx", {}).get(sn.get("doc_id", ""), {})
            enriched_sn = {"score": score, **sn}
            if doc:
                enriched_sn["source_filename"] = os.path.basename(doc.get("source_path", ""))
                enriched_sn["title_zh"] = doc.get("title_zh", "")
                enriched_sn["source_group"] = doc.get("source_group", "")
            items.append(enriched_sn)

    return {
        "query": q,
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": items,
    }

@app.get("/api/snippet/{snippet_id}")
async def get_snippet(snippet_id: str):
    sn = DATA["snippets"].get(snippet_id)
    if not sn:
        raise HTTPException(404, f"Snippet {snippet_id} not found")
    # Enrich with document source filename
    doc = DATA.get("doc_idx", {}).get(sn.get("doc_id", ""), {})
    out = dict(sn)
    if doc:
        out["source_filename"] = os.path.basename(doc.get("source_path", ""))
        out["source_path"] = doc.get("source_path", "")
        out["title_zh"] = doc.get("title_zh", "")
        out["source_group"] = doc.get("source_group", "")
    return out

# ── API: Document info ────────────────────────────────────────────
@app.get("/api/doc/{doc_id}")
async def get_document(doc_id: str):
    """Return document metadata including source filename."""
    doc = DATA.get("doc_idx", {}).get(doc_id)
    if not doc:
        raise HTTPException(404, f"Document {doc_id} not found")
    return doc

@app.get("/api/docs")
async def list_documents():
    """List all documents with source filenames."""
    docs = DATA.get("doc_idx", {})
    items = []
    for did, d in sorted(docs.items()):
        items.append({
            "doc_id": did,
            "title_zh": d.get("title_zh", ""),
            "source_path": d.get("source_path", ""),
            "source_filename": os.path.basename(d.get("source_path", "")),
            "source_group": d.get("source_group", ""),
            "source_owner": d.get("source_owner", ""),
            "release_tier": d.get("release_tier", ""),
            "num_pages": d.get("num_pages", 0),
        })
    return {"total": len(items), "items": items}

@app.get("/api/doc/{doc_id}/pages")
async def list_document_pages(doc_id: str, offset: int = 0, limit: int = 40):
    """List image thumbnails for a specific document, ordered by page number."""
    doc = DATA.get("doc_idx", {}).get(doc_id)
    if not doc:
        raise HTTPException(404, f"Document {doc_id} not found")
    doc_images = DATA.get("doc_images", {}).get(doc_id, [])
    total = len(doc_images)
    return {
        "doc_id": doc_id,
        "source_filename": os.path.basename(doc.get("source_path", "")),
        "total_pages": total,
        "offset": offset,
        "limit": limit,
        "pages": doc_images[offset:offset + limit],
    }

# ── API: Thumbnail extraction ─────────────────────────────────────
@app.get("/api/thumbnail/{image_id}")
async def get_thumbnail(image_id: str, max_w: int = 400):
    """Extract and serve a JPEG thumbnail from the source PDF.
    Uses cached files to avoid re-extraction."""
    # Check cache first
    cache_path = os.path.join(THUMB_CACHE, f"{image_id}_w{max_w}.jpg")
    if os.path.exists(cache_path):
        return FileResponse(cache_path, media_type="image/jpeg")

    # Look up image in index
    img_meta = DATA.get("images", {}).get(image_id)
    if not img_meta:
        raise HTTPException(404, f"Image {image_id} not found")

    uri = img_meta.get("uri_restricted", "")
    # Parse: "folder/subfolder/file.pdf#page=N#img=M"
    parts = uri.split("#")
    rel_path = parts[0]
    page_no = 1
    xref = img_meta.get("xref")
    for part in parts[1:]:
        if part.startswith("page="):
            try: page_no = int(part.split("=")[1])
            except: pass

    # Resolve full path
    pdf_path = os.path.join(DATA_ROOT, rel_path)
    if not os.path.exists(pdf_path):
        # Try alternate roots
        for alt in [os.path.join(DATA_ROOT, "Ya", rel_path),
                    os.path.join(os.path.dirname(STEP1_OUTPUT), "..", rel_path)]:
            if os.path.exists(alt):
                pdf_path = alt
                break
        else:
            raise HTTPException(404, f"PDF not found: {rel_path}")

    try:
        jpeg_bytes = _extract_thumbnail(pdf_path, page_no, xref, max_w)
        # Cache the result
        with open(cache_path, "wb") as f:
            f.write(jpeg_bytes)
        return Response(content=jpeg_bytes, media_type="image/jpeg")
    except Exception as e:
        log.error("Thumbnail extraction failed for %s: %s", image_id, e)
        raise HTTPException(500, f"Thumbnail extraction failed: {str(e)}")

@app.get("/api/page-thumbnail/{page_id}")
async def get_page_thumbnail(page_id: str, max_w: int = 400):
    """Render a page as a JPEG thumbnail."""
    cache_path = os.path.join(THUMB_CACHE, f"{page_id}_w{max_w}.jpg")
    if os.path.exists(cache_path):
        return FileResponse(cache_path, media_type="image/jpeg")

    page_meta = DATA.get("pages", {}).get(page_id)
    if not page_meta:
        raise HTTPException(404, f"Page {page_id} not found")

    uri = page_meta.get("scan_uri_restricted", "")
    parts = uri.split("#")
    rel_path = parts[0]
    page_no = 1
    for part in parts[1:]:
        if part.startswith("page="):
            try: page_no = int(part.split("=")[1])
            except: pass

    pdf_path = os.path.join(DATA_ROOT, rel_path)
    if not os.path.exists(pdf_path):
        for alt in [os.path.join(DATA_ROOT, "Ya", rel_path)]:
            if os.path.exists(alt):
                pdf_path = alt
                break
        else:
            raise HTTPException(404, f"PDF not found: {rel_path}")

    try:
        jpeg_bytes = _extract_thumbnail(pdf_path, page_no, None, max_w)
        with open(cache_path, "wb") as f:
            f.write(jpeg_bytes)
        return Response(content=jpeg_bytes, media_type="image/jpeg")
    except Exception as e:
        log.error("Page thumbnail failed for %s: %s", page_id, e)
        raise HTTPException(500, f"Thumbnail extraction failed: {str(e)}")

# ── API: Visual evidence ─────────────────────────────────────────
@app.get("/api/visual/{entity_id}")
async def get_visual_evidence(entity_id: str, min_conf: float = 0.0):
    """TVEA visual evidence for an entity."""
    vis_list = DATA["ent_vis"].get(entity_id, [])
    if min_conf > 0:
        vis_list = [v for v in vis_list if v.get("confidence", 0) >= min_conf]
    enriched = []
    for v in vis_list:
        vs = DATA["visual"].get(v["vsnippet_id"], {})
        # Look up the image to find the source PDF info
        img = DATA.get("images", {}).get(vs.get("image_id", ""), {})
        page = DATA.get("pages", {}).get(img.get("page_id", ""), {})
        doc_id = page.get("doc_id", "")
        doc = DATA.get("doc_idx", {}).get(doc_id, {})
        enriched.append({
            **v,
            "image_id": vs.get("image_id"),
            "bbox": vs.get("bbox"),
            "quality": vs.get("quality"),
            "page_id": img.get("page_id"),
            "doc_id": doc_id,
            "source_filename": os.path.basename(doc.get("source_path", "")),
            "has_thumbnail": bool(vs.get("image_id")),
        })
    return {
        "entity_id": entity_id,
        "label": DATA["node_idx"].get(entity_id, {}).get("label", "?"),
        "total": len(enriched),
        "items": enriched,
    }

@app.get("/api/visual-snippet/{vsnippet_id}")
async def get_visual_snippet(vsnippet_id: str):
    vs = DATA["visual"].get(vsnippet_id)
    if not vs:
        raise HTTPException(404, f"Visual snippet {vsnippet_id} not found")
    # Strip embedding to save bandwidth
    out = {k: v for k, v in vs.items() if k != "embedding"}
    return out

# ── API: Comparison (V5) ─────────────────────────────────────────
@app.get("/api/compare")
async def compare_entities(a: str, b: str):
    """Compare two entities: shared/unique edges, evidence overlap."""
    node_a = DATA["node_idx"].get(a)
    node_b = DATA["node_idx"].get(b)
    if not node_a or not node_b:
        raise HTTPException(404, "One or both entities not found")

    edges_a = set()
    for e in DATA["src_idx"].get(a, []) + DATA["tgt_idx"].get(a, []):
        edges_a.add(e["id"])
    edges_b = set()
    for e in DATA["src_idx"].get(b, []) + DATA["tgt_idx"].get(b, []):
        edges_b.add(e["id"])

    shared = edges_a & edges_b
    only_a = edges_a - edges_b
    only_b = edges_b - edges_a

    def edge_summary(eid):
        for e in DATA["graph"]["edges"]:
            if e["id"] == eid:
                return {
                    "id": eid,
                    "predicate": e["predicate"],
                    "source_label": DATA["node_idx"].get(e["source"], {}).get("label"),
                    "target_label": DATA["node_idx"].get(e["target"], {}).get("label"),
                    "confidence": e.get("confidence", 0),
                    "evidence_count": len(e.get("evidence", [])),
                }
        return None

    return {
        "entity_a": {"id": a, "label": node_a["label"], "type": node_a["type"]},
        "entity_b": {"id": b, "label": node_b["label"], "type": node_b["type"]},
        "shared_edges": [edge_summary(eid) for eid in shared if edge_summary(eid)],
        "only_a": [edge_summary(eid) for eid in only_a if edge_summary(eid)],
        "only_b": [edge_summary(eid) for eid in only_b if edge_summary(eid)],
    }

# ── API: Audit (V6) ──────────────────────────────────────────────
class AuditAction(BaseModel):
    item_type: str   # "edge" | "entity" | "tvea"
    item_id: str
    action: str      # "confirm" | "reject" | "dispute" | "merge" | "split"
    reason: str = ""
    reviewer: str = "anonymous"

@app.get("/api/audit/queue")
async def get_audit_queue(
    item_type: str = Query("edge", pattern="^(edge|entity|tvea)$"),
    max_confidence: float = 0.6,
    limit: int = 50,
):
    """Return items needing audit (low confidence)."""
    items = []
    if item_type == "edge":
        for e in DATA["graph"]["edges"]:
            if e.get("confidence", 1) <= max_confidence:
                items.append({
                    "id": e["id"],
                    "type": "edge",
                    "predicate": e["predicate"],
                    "source_label": DATA["node_idx"].get(e["source"], {}).get("label"),
                    "target_label": DATA["node_idx"].get(e["target"], {}).get("label"),
                    "confidence": e.get("confidence", 0),
                    "confidence_label": _confidence_label(e.get("confidence", 0)),
                    "evidence_count": len(e.get("evidence", [])),
                })
    elif item_type == "entity":
        for n in DATA["graph"]["nodes"]:
            if n.get("confidence", 1) <= max_confidence:
                items.append({
                    "id": n["id"],
                    "type": "entity",
                    "label": n["label"],
                    "entity_type": n["type"],
                    "confidence": n.get("confidence", 0),
                    "confidence_label": _confidence_label(n.get("confidence", 0)),
                })
    elif item_type == "tvea":
        for ent_id, vis_list in DATA["ent_vis"].items():
            for v in vis_list:
                if v.get("confidence", 1) <= max_confidence:
                    items.append({
                        "id": f"{ent_id}:{v['vsnippet_id']}",
                        "type": "tvea",
                        "entity_id": ent_id,
                        "entity_label": DATA["node_idx"].get(ent_id, {}).get("label"),
                        "vsnippet_id": v["vsnippet_id"],
                        "confidence": v.get("confidence", 0),
                        "confidence_label": _confidence_label(v.get("confidence", 0)),
                    })

    items.sort(key=lambda x: x.get("confidence", 0))
    return {"item_type": item_type, "total": len(items), "items": items[:limit]}

@app.post("/api/audit/action")
async def submit_audit_action(action: AuditAction):
    """Record an audit decision."""
    entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "item_type": action.item_type,
        "item_id": action.item_id,
        "action": action.action,
        "reason": action.reason,
        "reviewer": action.reviewer,
    }
    os.makedirs(AUDIT_LOG_DIR, exist_ok=True)
    log_path = os.path.join(AUDIT_LOG_DIR, "step2_audit_log.jsonl")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "ok", "entry": entry}

# ── API: Citation Pack (S-C CPG) ─────────────────────────────────
class CitationRequest(BaseModel):
    edge_ids: List[str]
    title: str = "Evidence Pack"
    format: str = "json"   # "json" | "bibtex" | "markdown"

@app.post("/api/citation-pack")
async def generate_citation_pack(req: CitationRequest):
    """S-C Citation Pack Generator: one-click evidence export."""
    pack = {
        "title": req.title,
        "generated": datetime.datetime.now().isoformat(),
        "format": req.format,
        "claims": [],
    }
    for eid in req.edge_ids:
        edge = None
        for e in DATA["graph"]["edges"]:
            if e["id"] == eid:
                edge = e
                break
        if not edge:
            continue

        src = DATA["node_idx"].get(edge["source"], {})
        tgt = DATA["node_idx"].get(edge["target"], {})
        evidence = edge.get("evidence", [])[:10]

        snippets = []
        for ev in evidence:
            sn = DATA["snippets"].get(ev.get("snippet_id", ""), {})
            if sn:
                snippets.append({
                    "snippet_id": sn.get("snippet_id"),
                    "doc_id": sn.get("doc_id"),
                    "page_id": sn.get("page_id"),
                    "text": sn.get("text_zh", "")[:200],
                    "quality": sn.get("quality"),
                })

        claim = {
            "edge_id": eid,
            "claim": f"{src.get('label','?')} —[{edge['predicate']}]→ {tgt.get('label','?')}",
            "confidence": edge.get("confidence", 0),
            "confidence_label": _confidence_label(edge.get("confidence", 0)),
            "evidence_count": len(edge.get("evidence", [])),
            "evidence_snippets": snippets,
            "source_entity": {"id": src.get("id"), "label": src.get("label"), "type": src.get("type")},
            "target_entity": {"id": tgt.get("id"), "label": tgt.get("label"), "type": tgt.get("type")},
        }
        pack["claims"].append(claim)

    if req.format == "markdown":
        md = f"# {req.title}\n\n*Generated: {pack['generated']}*\n\n"
        for i, c in enumerate(pack["claims"], 1):
            md += f"## Claim {i}: {c['claim']}\n"
            md += f"- Confidence: {c['confidence']:.3f} ({c['confidence_label']})\n"
            md += f"- Evidence items: {c['evidence_count']}\n\n"
            for j, sn in enumerate(c["evidence_snippets"], 1):
                md += f"  **[{j}]** `{sn['snippet_id']}` (Doc: {sn['doc_id']}, Page: {sn['page_id']})\n"
                md += f"  > {sn['text']}\n\n"
        pack["markdown"] = md

    pack["pack_id"] = hashlib.md5(
        json.dumps(req.edge_ids).encode()
    ).hexdigest()[:12]
    return pack

# ── API: Timeline data (v2 – year-mention density) ───────────────
@app.get("/api/timeline")
async def get_timeline_data():
    """Return year-mention density from all snippets + historical eras."""
    year_index = DATA.get("year_index", {})
    # Build year counts list sorted
    year_list = []
    for yr_str, info in sorted(year_index.items(), key=lambda x: int(x[0])):
        year_list.append({
            "year": int(yr_str),
            "count": info["count"],
            "sample_snippets": info["samples"][:3],
        })
    # Define historical eras for Chaoshan drawnwork
    eras = [
        {"start": 1800, "end": 1839, "label_zh": "手工萌芽期", "label_en": "Handicraft Origin",
         "color": "#8B7355"},
        {"start": 1840, "end": 1859, "label_zh": "开埠通商期", "label_en": "Treaty Port Opening",
         "color": "#C97D60"},
        {"start": 1860, "end": 1899, "label_zh": "抽纱兴起期", "label_en": "Drawnwork Rise",
         "color": "#B8860B"},
        {"start": 1900, "end": 1918, "label_zh": "近代发展期", "label_en": "Modern Development",
         "color": "#2A7B6F"},
        {"start": 1919, "end": 1936, "label_zh": "黄金时期", "label_en": "Golden Age",
         "color": "#6A7FC1"},
        {"start": 1937, "end": 1949, "label_zh": "战争与转折", "label_en": "War & Transition",
         "color": "#A0452A"},
        {"start": 1950, "end": 1965, "label_zh": "社会主义建设", "label_en": "Socialist Construction",
         "color": "#9B59B6"},
        {"start": 1966, "end": 1977, "label_zh": "文革时期", "label_en": "Cultural Revolution",
         "color": "#888"},
        {"start": 1978, "end": 1999, "label_zh": "改革开放期", "label_en": "Reform & Opening",
         "color": "#E67E22"},
        {"start": 2000, "end": 2025, "label_zh": "遗产传承期", "label_en": "Heritage Preservation",
         "color": "#3B4F8A"},
    ]
    return {
        "years": year_list,
        "eras": eras,
        "total_mentions": sum(info["count"] for info in year_index.values()),
    }


@app.get("/api/timeline/year/{year}")
async def get_timeline_year_detail(year: int, limit: int = 30):
    """Return snippets mentioning a specific year."""
    year_index = DATA.get("year_index", {})
    info = year_index.get(str(year))
    if not info:
        return {"year": year, "count": 0, "snippets": []}
    snippet_ids = info.get("snippet_ids", [])[:limit]
    snippets_out = []
    for sid in snippet_ids:
        sn = DATA["snippets"].get(sid, {})
        doc_id = sn.get("doc_id", "")
        doc = DATA.get("doc_idx", {}).get(doc_id, {})
        snippets_out.append({
            "snippet_id": sid,
            "text_zh": sn.get("text_zh", ""),
            "doc_id": doc_id,
            "page_id": sn.get("page_id", ""),
            "source_filename": os.path.basename(doc.get("source_path", "")),
            "source_group": doc.get("release_tier", ""),
        })
    return {"year": year, "count": info["count"], "snippets": snippets_out}

# ── API: Interaction logging (NFR4) ──────────────────────────────
class InteractionLog(BaseModel):
    session_id: str
    action: str
    view: str
    target_id: Optional[str] = None
    details: Optional[dict] = None

@app.post("/api/log")
async def log_interaction(entry: InteractionLog):
    log_dir = os.path.join(STEP1_OUTPUT, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "interaction_log.jsonl")
    record = {
        "timestamp": datetime.datetime.now().isoformat(),
        **entry.dict(),
    }
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"status": "ok"}

# ── Static files (frontend) ──────────────────────────────────────
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

# ── Entry point ───────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8765, reload=True)
