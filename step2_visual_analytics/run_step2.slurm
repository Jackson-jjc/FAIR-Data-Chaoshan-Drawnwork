#!/bin/bash
#SBATCH --job-name=step2_vis
#SBATCH --partition=swarm_a100
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=step2_%j.out
#SBATCH --error=step2_%j.err

# ── Step 2: Visual Analytics System ──
# Launch the FastAPI server on a compute node

set -euo pipefail
echo "=== Step 2 Visual Analytics System ==="
echo "Job ID: $SLURM_JOB_ID"
echo "Node:   $(hostname)"
echo "Time:   $(date)"

# ── Environment ──
source ~/.bashrc
conda activate easygen-clean

cd /iridisfs/scratch/jc15u24/Code/Ya/reasearch2/step2_visual_analytics

# ── Install dependencies ──
pip install --quiet fastapi uvicorn[standard] pydantic 2>/dev/null || true

# ── Set data path ──
export STEP1_DATA="/iridisfs/scratch/jc15u24/Code/Ya/reasearch2/v4_output"

# ── Get the compute node hostname and a free port ──
HOST=$(hostname)
PORT=8765

echo ""
echo "======================================"
echo "  Server starting on:"
echo "  http://${HOST}:${PORT}"
echo ""
echo "  SSH tunnel command (run from local):"
echo "  ssh -L ${PORT}:${HOST}:${PORT} jc15u24@iridis5.soton.ac.uk"
echo ""
echo "  Then open: http://localhost:${PORT}"
echo "======================================"
echo ""

# ── Launch ──
python -m uvicorn server:app --host 0.0.0.0 --port ${PORT} --workers 1

echo "=== Server stopped ==="
