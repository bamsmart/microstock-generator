#!/usr/bin/env bash
# ==============================================================================
# Step 1 (1-Click): Daily Global Event Research (4 Tool-Specific Prompt Files)
# Rotates 5 Global Events daily (45-day event cooldown + 120-day subject memory)
# and exports 4 separate prompt .txt files (+ 1 .json backup):
#   1. prompts_scene_jpg_*.txt     (Scene .jpg -> Gemini)
#   2. prompts_isolated_png_*.txt  (Isolated .png -> Google Flow)
#   3. prompts_video_mov_*.txt     (Video .mov -> Google Flow)
#   4. prompts_design_assets_*.txt (Overlay / Texture / Banner / Decor PNG / Icon)
# Then the Adobe Stock AI Director (Claude Opus 5.5 via Claude Code, subscription
# only - never API billing) refines each file into *_director.txt and removes the
# superseded original .txt. If the subscription is unavailable or the limit is
# reached, the original files are kept.
# Skip the director: ./Step1_Research_Prompts.command --no-director
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

"$SCRIPT_DIR/run.sh" --research-all --director "$@"

# Automatically open the newest prompt files on macOS (the *_director.txt version when present)
LATEST_SCENE=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_scene_jpg_*.txt "$SCRIPT_DIR/output/prompts/"prompts_scene_jpg_*.txt 2>/dev/null | head -n 1 || true)
LATEST_ISO=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_isolated_png_*.txt "$SCRIPT_DIR/output/prompts/"prompts_isolated_png_*.txt 2>/dev/null | head -n 1 || true)
LATEST_VIDEO=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_video_mov_*.txt "$SCRIPT_DIR/output/prompts/"prompts_video_mov_*.txt 2>/dev/null | head -n 1 || true)
LATEST_DESIGN=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"prompts_design_assets_*.txt "$SCRIPT_DIR/output/prompts/"prompts_design_assets_*.txt 2>/dev/null | head -n 1 || true)

if command -v open &>/dev/null; then
    echo ""
    for f in "$LATEST_SCENE" "$LATEST_ISO" "$LATEST_VIDEO" "$LATEST_DESIGN"; do
        if [ -n "$f" ] && [ -f "$f" ]; then
            echo "📂 Opening prompt file: $f"
            open "$f"
        fi
    done
fi

echo ""
read -p "Press [Enter] to close this window..."
