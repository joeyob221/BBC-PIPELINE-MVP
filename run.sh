#!/bin/bash
set -e

CONFIG_PATH="${1:-campaign_config.json}"
OUTPUT_ROOT="${2:-outputs}"

echo "=== BBC Campaign Pipeline ==="
echo ""
echo "Config: ${CONFIG_PATH}"
echo "Output root: ${OUTPUT_ROOT}"
echo ""

echo "[1/3] Aggregating data..."
python3 aggregate.py --config "${CONFIG_PATH}" --output-root "${OUTPUT_ROOT}"

echo ""
echo "[2/3] Generating PDFs..."
python3 generate_reports.py --config "${CONFIG_PATH}" --output-root "${OUTPUT_ROOT}"

RUN_OUTPUT_DIR=$(python3 -c "from pipeline_paths import load_config, run_output_dir; import sys; config = load_config(sys.argv[1]); print(run_output_dir(config, sys.argv[2]))" "${CONFIG_PATH}" "${OUTPUT_ROOT}")

echo ""
echo "[3/3] Stripping macOS metadata..."
xattr -cr "${RUN_OUTPUT_DIR}"/*.pdf 2>/dev/null || true

echo ""
echo "=== Done. Files in ${RUN_OUTPUT_DIR} ==="
ls -lh "${RUN_OUTPUT_DIR}"
