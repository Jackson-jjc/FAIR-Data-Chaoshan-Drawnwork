#!/bin/bash
# Quick local/login-node launch for development & testing
# Usage: bash launch_dev.sh

set -euo pipefail

cd "$(dirname "$0")"

# Activate conda
source ~/.bashrc
conda activate easygen-clean 2>/dev/null || true

# Install deps if needed
pip install --quiet fastapi uvicorn[standard] pydantic 2>/dev/null || true

# Set data path
export STEP1_DATA="/iridisfs/scratch/jc15u24/Code/Ya/reasearch2/v4_output"

HOST=$(hostname)
PORT=${PORT:-8765}

echo "=========================================="
echo "  Step 2 Visual Analytics – Dev Server"
echo "=========================================="
echo "  URL: http://${HOST}:${PORT}"
echo "  Data: ${STEP1_DATA}"
echo ""
echo "  SSH tunnel (from local machine):"
echo "    ssh -L ${PORT}:${HOST}:${PORT} jc15u24@iridis5.soton.ac.uk"
echo "  Then open: http://localhost:${PORT}"
echo "=========================================="
echo ""

python -m uvicorn server:app --host 0.0.0.0 --port ${PORT} --reload
