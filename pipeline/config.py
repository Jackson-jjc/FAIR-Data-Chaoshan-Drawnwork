"""
Step 1 (v4) Pipeline Configuration
===================================
Chaoshan Drawnwork Visual Heritage Dataset
All paths, seeds, parameters in one place for reproducibility.
"""
import os, json, datetime

# ── Paths ──────────────────────────────────────────────────────────────
DATA_ROOT   = "/iridisfs/scratch/jc15u24/Code/Ya"
# Allow override via env var – used to redirect I/O to node-local /tmp
# so that Lustre page-cache does not inflate the cgroup memory counter.
OUTPUT_ROOT = os.environ.get(
    "V4_OUTPUT_ROOT",
    os.path.join(DATA_ROOT, "reasearch2", "v4_output"),
)
PIPELINE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Reproducibility ────────────────────────────────────────────────────
RANDOM_SEED = 42
VERSION     = "v4.0.0"

# ── OCR settings ───────────────────────────────────────────────────────
TESSERACT_LANG  = "chi_sim+eng"
TESSERACT_PSM   = 6           # assume a uniform block of text
OCR_DPI         = 300
OCR_ENGINE_VERSION = "tesseract"  # filled at runtime

# ── EUSO parameters ───────────────────────────────────────────────────
EUSO_TARGET_MIN = 80          # Chinese chars
EUSO_TARGET_MAX = 250
EUSO_LAMBDA_COH  = 1.0       # coherence weight
EUSO_LAMBDA_COV  = 0.8       # coverage weight
EUSO_LAMBDA_LEN  = 0.5       # length penalty weight
EUSO_LAMBDA_RED  = 0.3       # redundancy weight
EUSO_OVERLAP     = 20        # chars overlap for B1 baseline

# ── PWC parameters ────────────────────────────────────────────────────
PWC_ALPHA = 0.3   # lexical sim weight
PWC_BETA  = 0.4   # embedding sim weight
PWC_GAMMA = 0.2   # PMI weight
PWC_DELTA = 0.1   # temporal inconsistency penalty
PWC_COMMUNITY_RESOLUTION = 1.0

# ── UAEL parameters ──────────────────────────────────────────────────
UAEL_W1 = 0.25    # p_RE
UAEL_W2 = 0.20    # audit agree
UAEL_W3 = 0.20    # r(doc)
UAEL_W4 = 0.15    # q(OCR)
UAEL_W5 = 0.20    # ambiguity

# ── TVEA-A parameters ────────────────────────────────────────────────
TVEA_MODEL_NAME = "OFA-Sys/chinese-clip-vit-base-patch16"
TVEA_TOP_K = 10
TVEA_BATCH_SIZE = 32

# ── Embedding model for EUSO / PWC ──────────────────────────────────
EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

# ── Source path mapping (for metadata inference) ─────────────────────
SOURCE_FOLDERS = {
    "潮州档案馆抽纱公司史料": "chaozhou_archive",
    "广东省档案馆资料":       "guangdong_archive",
    "汕头抽纱档案资料":       "shantou_sources",
    "潮州资料整理":           "chaozhou_compiled",
    "抽纱文献":               "literature",
}

# ── Time periods ─────────────────────────────────────────────────────
PERIOD_MAP = {
    "P1": (1886, 1949),   # Late Qing → Republic
    "P2": (1949, 1978),   # Early PRC → Reform
    "P3": (1978, 2000),   # Reform era
}

# ── Predicates for UAEL ─────────────────────────────────────────────
PREDICATES = [
    "uses_technique",
    "features_motif",
    "produces",
    "exports_to",
    "occurs_in",
    "drives_change",
]

# ── Entity types ─────────────────────────────────────────────────────
ENTITY_TYPES = [
    "Person", "Organization", "Place", "Technique",
    "Motif", "WorkType", "Material", "Market",
    "Event", "Policy", "TimePeriod",
]


def get_run_config():
    """Return serialisable run configuration for logging."""
    return {
        "version": VERSION,
        "random_seed": RANDOM_SEED,
        "data_root": DATA_ROOT,
        "output_root": OUTPUT_ROOT,
        "timestamp": datetime.datetime.now().isoformat(),
        "ocr": {
            "engine": OCR_ENGINE_VERSION,
            "lang": TESSERACT_LANG,
            "psm": TESSERACT_PSM,
            "dpi": OCR_DPI,
        },
        "euso": {
            "target_min": EUSO_TARGET_MIN,
            "target_max": EUSO_TARGET_MAX,
            "lambda_coh": EUSO_LAMBDA_COH,
            "lambda_cov": EUSO_LAMBDA_COV,
            "lambda_len": EUSO_LAMBDA_LEN,
            "lambda_red": EUSO_LAMBDA_RED,
        },
        "pwc": {
            "alpha": PWC_ALPHA, "beta": PWC_BETA,
            "gamma": PWC_GAMMA, "delta": PWC_DELTA,
        },
        "uael": {
            "w1": UAEL_W1, "w2": UAEL_W2, "w3": UAEL_W3,
            "w4": UAEL_W4, "w5": UAEL_W5,
        },
        "tvea": {
            "model": TVEA_MODEL_NAME,
            "top_k": TVEA_TOP_K,
        },
        "embedding_model": EMBEDDING_MODEL,
    }
