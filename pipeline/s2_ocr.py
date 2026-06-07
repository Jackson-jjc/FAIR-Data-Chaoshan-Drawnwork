"""
Step 2: OCR + q(OCR) – Extract text from every page of every document.
For DOCX/TXT files, extract text directly (q=0.95/0.98).

Performance strategy (11 GB corpus, 180 docs, ALL pages processed):
  Phase A – fast native text extraction via PyMuPDF (no Tesseract).
  Phase B – Tesseract OCR only for pages with < threshold native text.
  Per-page Tesseract timeout prevents hanging on complex scanned pages.
  ALL pages processed, NO sampling.
"""
import os, sys, re, json, datetime, random, signal, time as _time, gc
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (DATA_ROOT, OUTPUT_ROOT, RANDOM_SEED,
                    TESSERACT_LANG, TESSERACT_PSM, OCR_DPI)
from data_store import DataStore

random.seed(RANDOM_SEED)

# ── Tunable constants ─────────────────────────────────────────────
TESSERACT_PAGE_TIMEOUT = 90     # Seconds per page for Tesseract
NATIVE_TEXT_MIN_CHARS = 20      # Threshold: page "has embedded text"
MAX_IMAGES_PER_PAGE = 10        # Limit image extraction per page


class _TesseractTimeout(Exception):
    pass

def _timeout_handler(signum, frame):
    raise _TesseractTimeout("Tesseract timeout")


def _tesseract_page(page, dpi: int = 150):
    """Run Tesseract OCR on a single page with timeout protection.
    Returns (text, quality, method_str).
    """
    try:
        import pytesseract
        from PIL import Image
        import io

        old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
        signal.alarm(TESSERACT_PAGE_TIMEOUT)
        try:
            pix = page.get_pixmap(dpi=dpi)
            img_bytes = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_bytes))
            data = pytesseract.image_to_data(
                img, lang=TESSERACT_LANG,
                config=f"--psm {TESSERACT_PSM}",
                output_type=pytesseract.Output.DICT
            )
            text = " ".join(
                w for w, c in zip(data["text"], data["conf"])
                if str(c).lstrip("-").isdigit() and int(c) > 0
            )
            confidences = [int(c) for c in data["conf"]
                           if str(c).lstrip("-").isdigit() and int(c) > 0]
            quality = (sum(confidences) / len(confidences) / 100.0) if confidences else 0.0
            return text, quality, "tesseract"
        except _TesseractTimeout:
            return "", 0.0, "tesseract_timeout"
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)
    except Exception as e:
        return "", 0.0, f"tesseract_failed:{e}"


def ocr_pdf(fpath: str, store: DataStore, doc_id: str, release_tier: str):
    """Extract text from ALL pages of a PDF.

    Two-phase approach for speed:
      Phase A: PyMuPDF native text extraction for every page (extremely fast).
      Phase B: Tesseract OCR only for pages where native text < threshold.
    """
    import fitz  # PyMuPDF
    pages_added = 0
    pdf = None
    fname = os.path.basename(fpath)

    # ── Open PDF safely ───────────────────────────────────────────
    try:
        pdf = fitz.open(fpath)
        if pdf.is_encrypted:
            if not pdf.authenticate(""):
                print(f"    [WARN] Encrypted PDF (cannot decrypt): {fname}")
                pdf.close()
                return 0
    except Exception as e:
        print(f"    [WARN] Cannot open {fname}: {e}")
        if pdf:
            try: pdf.close()
            except Exception: pass
        return 0

    try:
        n_pages = len(pdf)
    except Exception as e:
        print(f"    [WARN] Cannot read page count for {fname}: {e}")
        try: pdf.close()
        except Exception: pass
        return 0

    if n_pages > 200:
        print(f"    [INFO] {fname}: {n_pages} pages (large file)")

    # ── Phase A: Native text extraction for ALL pages (fast) ──────
    native_texts = {}  # pg_idx -> text
    for pg_idx in range(n_pages):
        try:
            page = pdf[pg_idx]
            text = page.get_text("text")
            if len(text.strip()) >= NATIVE_TEXT_MIN_CHARS:
                native_texts[pg_idx] = text
        except Exception:
            pass

    native_ratio = len(native_texts) / max(n_pages, 1)
    tess_count = n_pages - len(native_texts)

    if tess_count > 0 and n_pages > 50:
        print(f"    [INFO] {fname}: {len(native_texts)}/{n_pages} native, "
              f"{tess_count} need Tesseract")

    # ── Phase B: Process every page ───────────────────────────────
    for pg_idx in range(n_pages):
        try:
            page = pdf[pg_idx]
        except Exception:
            continue

        page_id = store.next_id("PG")

        if pg_idx in native_texts:
            text = native_texts.pop(pg_idx)  # pop to free memory immediately
            n_chars = len(text.strip())
            ocr_quality = min(0.95, 0.7 + 0.25 * min(n_chars / 500, 1.0))
            ocr_method = "native"
        else:
            # Tesseract OCR for this page
            text, ocr_quality, ocr_method = _tesseract_page(page, dpi=OCR_DPI)

        scan_uri = os.path.relpath(fpath, DATA_ROOT) + f"#page={pg_idx+1}"
        page_rec = {
            "page_id": page_id,
            "doc_id": doc_id,
            "page_no": pg_idx + 1,
            "scan_uri_restricted": scan_uri,
            "ocr_quality": round(ocr_quality, 4),
            "ocr_text_length": len(text),
            "ocr_confidence_mean": round(ocr_quality, 4),
            "ocr_method": ocr_method,
            "text_raw": text,
        }
        store.add("pages", page_rec)

        # Extract embedded images for visual snippet catalogue
        try:
            img_list = page.get_images(full=True)
            for img_idx, img_info in enumerate(img_list[:MAX_IMAGES_PER_PAGE]):
                xref = img_info[0]
                img_id = store.next_id("IMG")
                store.add("images", {
                    "image_id": img_id,
                    "source_owner": store.lookup_one(
                        "documents", "doc_id", doc_id)["source_owner"],
                    "license_status": release_tier,
                    "uri_restricted": f"{scan_uri}#img={img_idx}",
                    "width": img_info[2] if len(img_info) > 2 else 0,
                    "height": img_info[3] if len(img_info) > 3 else 0,
                    "page_id": page_id,
                    "xref": xref,
                })
        except Exception:
            pass

        pages_added += 1

    # Free remaining native texts and close PDF
    native_texts.clear()
    try: pdf.close()
    except Exception: pass
    # Force GC for large PDFs to free C-level pixmap/image memory
    if n_pages > 100:
        gc.collect()
    return pages_added


def extract_docx(fpath: str, store: DataStore, doc_id: str, release_tier: str):
    """Extract text from DOCX files."""
    try:
        try:
            from docx import Document as DocxDocument
            doc = DocxDocument(fpath)
            full_text = "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
                full_text = f.read()

        if not full_text.strip():
            return 0

        page_id = store.next_id("PG")
        store.add("pages", {
            "page_id": page_id,
            "doc_id": doc_id,
            "page_no": 1,
            "scan_uri_restricted": os.path.relpath(fpath, DATA_ROOT),
            "ocr_quality": 0.95,
            "ocr_text_length": len(full_text),
            "ocr_confidence_mean": 0.95,
            "ocr_method": "docx_native",
            "text_raw": full_text,
        })
        return 1
    except Exception as e:
        print(f"    [WARN] DOCX extraction failed for {os.path.basename(fpath)}: {e}")
        return 0


def run_ocr(store: DataStore, decisions_log):
    """Run OCR on all ingested documents. ALL pages are processed, no sampling."""
    docs = store.get("documents")
    print(f"[Step 2] Running OCR on {len(docs)} documents (ALL pages, no sampling)...")

    total_pages = 0
    skipped = 0
    t_start = _time.time()

    for i, doc in enumerate(docs):
        fpath = os.path.join(DATA_ROOT, doc["source_path"])
        ext = doc.get("file_ext", os.path.splitext(fpath)[1].lower())
        t_doc = _time.time()

        try:
            if ext == ".pdf":
                n_p = ocr_pdf(fpath, store, doc["doc_id"], doc["release_tier"])
            elif ext in (".docx", ".doc"):
                n_p = extract_docx(fpath, store, doc["doc_id"], doc["release_tier"])
            elif ext == ".txt":
                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        text = f.read()
                    page_id = store.next_id("PG")
                    store.add("pages", {
                        "page_id": page_id,
                        "doc_id": doc["doc_id"],
                        "page_no": 1,
                        "scan_uri_restricted": doc["source_path"],
                        "ocr_quality": 0.98,
                        "ocr_text_length": len(text),
                        "ocr_confidence_mean": 0.98,
                        "ocr_method": "plaintext",
                        "text_raw": text,
                    })
                    n_p = 1
                except Exception:
                    n_p = 0
            else:
                n_p = 0
        except Exception as e:
            print(f"    [WARN] Failed to process {os.path.basename(fpath)}: {e}")
            n_p = 0
            skipped += 1

        doc["num_pages"] = n_p
        total_pages += n_p
        doc_elapsed = _time.time() - t_doc

        # Periodic garbage collection to free C-level memory (PyMuPDF/Tesseract)
        if (i + 1) % 10 == 0:
            gc.collect()

        if (i + 1) % 10 == 0 or i == len(docs) - 1 or doc_elapsed > 30:
            elapsed = _time.time() - t_start
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            eta = (len(docs) - i - 1) / rate if rate > 0 else 0
            print(f"    [{i+1}/{len(docs)}] pages={total_pages}, "
                  f"elapsed={elapsed:.0f}s, ETA={eta:.0f}s" +
                  (f", skipped={skipped}" if skipped else "") +
                  (f" (last doc: {doc_elapsed:.1f}s)" if doc_elapsed > 5 else ""))

    # OCR quality distribution
    pages = store.get("pages")
    if pages:
        quals = [p["ocr_quality"] for p in pages]
        avg_q = sum(quals) / len(quals)
        hi_q = sum(1 for q in quals if q >= 0.7)
        methods = {}
        for p in pages:
            m = p["ocr_method"]
            methods[m] = methods.get(m, 0) + 1
        print(f"[Step 2] OCR complete: {total_pages} pages, avg q(OCR)={avg_q:.3f}, "
              f"{hi_q}/{len(quals)} pages q>=0.7")
        print(f"    Methods: {json.dumps(methods)}")
    else:
        avg_q = 0.0

    decisions_log.write(
        f"[{datetime.datetime.now().isoformat()}] [OCR] "
        f"Processed {len(docs)} docs -> {total_pages} pages. "
        f"Avg q(OCR)={avg_q:.3f}. Skipped={skipped}.\n"
    )
    decisions_log.flush()

    return store


if __name__ == "__main__":
    store = DataStore(OUTPUT_ROOT)
    store.load("after_ingestion")
    log_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    with open(log_path, "a", encoding="utf-8") as log:
        run_ocr(store, log)
    store.save("after_ocr")
    print(store.stats())
