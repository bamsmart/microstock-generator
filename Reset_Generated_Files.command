#!/usr/bin/env bash
# ==============================================================================
# Reset Generated Files (Interactive Preview + Confirmation)
# Deletes pipeline-generated outputs: upscaled/, result/, rejected_*,
# qa_*contact_sheet.jpg, caches, .portfolio_index.json, prompts/, & run logs.
# Raw inputs (raw/) are preserved unless you pass --include-raw.
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

"$SCRIPT_DIR/run.sh" --reset "$@"

echo ""
read -p "Press [Enter] to close this window..."
