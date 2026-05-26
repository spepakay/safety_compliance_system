#!/usr/bin/env bash
#
# Convenience wrapper for the PPE detection tester.
# Run from the repository root:  bash tests/run_ppe_tests.sh <input> [mode]
#
#   <input>  path to an image or video (required)
#   [mode]   raw (default) | compliance
#
set -euo pipefail

# Move to the repository root (parent of this script's directory).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}/.."

INPUT="${1:?Usage: bash tests/run_ppe_tests.sh <input-image-or-video> [raw|compliance]}"
MODE="${2:-raw}"

# Prefer the project virtualenv interpreter if it exists.
PYTHON="python"
if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
fi

echo "==> Running PPE detection test"
echo "    input : ${INPUT}"
echo "    mode  : ${MODE}"

"${PYTHON}" tests/ppe_detection_test.py \
    --input "${INPUT}" \
    --mode "${MODE}" \
    --conf 0.4 \
    --device cpu

echo "==> Done. See tests/output/"
