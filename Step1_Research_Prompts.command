#!/usr/bin/env bash
# ==============================================================================
# Step 1 (1-Click): Daily Global Event Research (Single Unified File 5x3-3-3)
# Rotates 5 Global Events daily (45-day event cooldown + 120-day subject memory)
# and exports ONE unified prompts_*.txt containing 3 Scene + 3 Isolated + 3 Video
# prompts per event (15 Scene + 15 Isolated + 15 Video = 45 prompts total), then opens it.
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

"$SCRIPT_DIR/run.sh" --research-all "$@"

# Automatically open the ONE newest unified prompt pack .txt on macOS
LATEST_PROMPT=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_[0-9]*.txt "$SCRIPT_DIR/output/prompts/"prompts_[0-9]*.txt 2>/dev/null | head -n 1 || true)
if [ -n "$LATEST_PROMPT" ] && command -v open &>/dev/null; then
    echo ""
    echo "📂 Opening unified Global Event prompt pack: $LATEST_PROMPT"
    open "$LATEST_PROMPT"
fi

echo ""
read -p "Press [Enter] to close this window..."
