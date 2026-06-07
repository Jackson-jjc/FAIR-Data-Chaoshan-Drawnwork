"""
Step 0: Create output directory structure.
"""
import os, sys, json, shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import OUTPUT_ROOT, get_run_config

DIRS = [
    "",
    "pipeline",
    "release/open",
    "release/derived",
    "release/restricted",
    "logs/audit_logs",
    "figures_tables",
]

def setup():
    for d in DIRS:
        p = os.path.join(OUTPUT_ROOT, d)
        os.makedirs(p, exist_ok=True)
        print(f"  [dir] {p}")

    # Write run_config.json
    cfg = get_run_config()
    cfg_path = os.path.join(OUTPUT_ROOT, "logs", "run_config.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print(f"  [cfg] {cfg_path}")

    # Initialize decisions.log
    dec_path = os.path.join(OUTPUT_ROOT, "logs", "decisions.log")
    if not os.path.exists(dec_path):
        with open(dec_path, "w") as f:
            f.write("# Decisions Log – Chaoshan Drawnwork V4 Pipeline\n")
            f.write("# Format: [TIMESTAMP] [STAGE] decision | reason\n\n")
    print("  [log] decisions.log initialized")

    # Copy pipeline scripts to output for reproducibility
    pipe_src = os.path.dirname(os.path.abspath(__file__))
    pipe_dst = os.path.join(OUTPUT_ROOT, "pipeline")
    for fn in os.listdir(pipe_src):
        if fn.endswith(".py") or fn.endswith(".yaml") or fn.endswith(".yml"):
            shutil.copy2(os.path.join(pipe_src, fn), os.path.join(pipe_dst, fn))

    print("[Step 0] Directory structure created.\n")

if __name__ == "__main__":
    setup()
