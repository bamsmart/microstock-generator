#!/usr/bin/env bash
# ==============================================================================
# Step 1 (1-Click): High-Demand Image + Google Flow (Veo) Video Research
# Generates BOTH commercial Image prompts (Scene 3:2 + Isolated 1:1) AND
# Google Flow Video prompts (16:9 + 9:16) with 120-day anti-repeat history,
# then automatically opens both newest prompt packs for copy-paste.
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

"$SCRIPT_DIR/run.sh" --research-all "$@"

# Automatically open newest Image prompt pack & Google Flow Video prompt pack on macOS
LATEST_IMG_PROMPT=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_[0-9]*.txt "$SCRIPT_DIR/output/prompts/"prompts_[0-9]*.txt 2>/dev/null | head -n 1 || true)
LATEST_VID_PROMPT=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_video_*.txt "$SCRIPT_DIR/output/prompts/"prompts_video_*.txt 2>/dev/null | head -n 1 || true)

if [ -n "$LATEST_IMG_PROMPT" ] && command -v open &>/dev/null; then
    echo ""
    echo "📂 Opening Image prompt pack      : $LATEST_IMG_PROMPT"
    open "$LATEST_IMG_PROMPT"
fi
if [ -n "$LATEST_VID_PROMPT" ] && command -v open &>/dev/null; then
    echo "🎬 Opening Flow Video prompt pack : $LATEST_VID_PROMPT"
    open "$LATEST_VID_PROMPT"
fi

echo ""
read -p "Press [Enter] to close this window..."
