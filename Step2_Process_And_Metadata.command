#!/usr/bin/env bash
# ==============================================================================
# Step 2 (1-Click): Process Raw Images + Google Flow Videos & Metadata (v3.3)
# Run after dropping raw images (.png/.jpg) and/or Flow videos (.mp4/.mov) into <batch>/raw/:
# - Images: pHash (<=6 local / <=9 global) -> Quantitative QC -> ORB Clustering (max 3/concept)
#           -> Vision QC & SEO -> Pre-Upscale USM + Smart Upscayl 4x
#           -> White Matte Flatten + Enclosed-Window Punch + Edge Smoothing + PyMatting PNG / sRGB JPEG -> XMP/CSV
# - Videos: 5-60s & 1080p/4K check -> 3-frame t=5.0s Vision QC -> FFmpeg -an Apple ProRes 422 HQ .mov (default) or H.264 .mp4 -> CSV
# - Generates Dark-Canvas QA Contact Sheet(s) & .txt run log
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

MARKER=$(mktemp)
trap 'rm -f "$MARKER"' EXIT

"$SCRIPT_DIR/run.sh" "$@"

# Automatically open QA Contact Sheet(s) generated/updated during this run
OPENED_ANY=0
if command -v open &>/dev/null; then
    while IFS= read -r sheet; do
        if [ -n "$sheet" ]; then
            echo "🖼️  Opening QA Contact Sheet: $sheet"
            open "$sheet"
            OPENED_ANY=1
        fi
    done < <(find "$HOME/Desktop/microstock_generator" "$SCRIPT_DIR/input" -maxdepth 2 -type f \( -name "qa_contact_sheet.jpg" -o -name "qa_video_contact_sheet.jpg" \) -newer "$MARKER" 2>/dev/null || true)

    if [ "$OPENED_ANY" -eq 0 ]; then
        LATEST_SHEET=$(ls -t "$HOME/Desktop/microstock_generator/"*/qa_contact_sheet.jpg "$HOME/Desktop/microstock_generator/qa_contact_sheet.jpg" "$SCRIPT_DIR/input/"*/qa_contact_sheet.jpg "$SCRIPT_DIR/input/qa_contact_sheet.jpg" 2>/dev/null | head -n 1 || true)
        if [ -n "$LATEST_SHEET" ]; then
            echo ""
            echo "🖼️  Opening newest QA Contact Sheet: $LATEST_SHEET"
            open "$LATEST_SHEET"
        fi
    fi
fi

echo ""
read -p "Press [Enter] to close this window..."
