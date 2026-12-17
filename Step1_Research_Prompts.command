#!/usr/bin/env bash
# ==============================================================================
# Step 1 (1-Click): Research Prompts — Custom Topic atau Default Global Events
# Exports 4 tool-specific prompt .txt files (+ 1 .json backup):
#   1. gemini_illustration_asset_*.txt      (Scene / Illustration .jpg -> Gemini)
#   2. flow_isolated_asset_*.txt            (Isolated .png -> Google Flow)
#   3. flow_banner_background_and_etc_*.txt (Banner / Background / Overlay / Texture / Decor / Icon -> Flow)
#   4. flow_video_asset_*.txt               (2 Best Video .mov -> Google Flow / Veo)
# Then the Adobe Stock AI Director (Claude Opus 5.5 via Claude Code, subscription
# only - never API billing) refines each file into *_director.txt and removes the
# superseded original .txt. If the subscription is unavailable or the limit is
# reached, the original files are kept.
# Skip the director: ./Step1_Research_Prompts.command --no-director
# Non-interactive custom topic: ./Step1_Research_Prompts.command --topic "April Mob"
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

HAS_TOPIC_FLAG=0
for arg in "$@"; do
    case "$arg" in
        --niche|--niche=*|--topic|--topic=*)
            HAS_TOPIC_FLAG=1
            break
            ;;
    esac
done

EXTRA_ARGS=()
if [ "$HAS_TOPIC_FLAG" -eq 0 ] && [ -t 0 ]; then
    echo "========================================================================"
    echo "🎯 Step 1: Research Prompts — Custom Topic atau Default?"
    echo "========================================================================"
    echo "Mau buat asset khusus tema tertentu?"
    echo "  Contoh: Chinese Lunar New Year, April Mob, Ramadan Lantern"
    echo "  Atau tekan [Enter] langsung untuk pakai jadwal Global Events DEFAULT."
    echo ""
    read -r -p "Tema khusus (kosongkan = default): " CUSTOM_TOPIC
    # Trim leading & trailing whitespace
    CUSTOM_TOPIC="$(printf '%s' "$CUSTOM_TOPIC" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
    if [ -n "$CUSTOM_TOPIC" ]; then
        echo ""
        echo "✨ Menggunakan tema khusus: $CUSTOM_TOPIC"
        EXTRA_ARGS+=(--niche "$CUSTOM_TOPIC")
    else
        echo ""
        echo "🌍 Menggunakan mode DEFAULT (Daily Global Events Rotation)"
    fi
    echo ""
fi

if [ "${#EXTRA_ARGS[@]}" -gt 0 ]; then
    "$SCRIPT_DIR/run.sh" --research-all --director "${EXTRA_ARGS[@]}" "$@"
else
    "$SCRIPT_DIR/run.sh" --research-all --director "$@"
fi

# Automatically open the newest prompt files on macOS (the *_director.txt version when present)
LATEST_SCENE=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"gemini_illustration_asset_*.txt "$SCRIPT_DIR/output/prompts/"gemini_illustration_asset_*.txt 2>/dev/null | head -n 1 || true)
LATEST_ISO=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"flow_isolated_asset_*.txt "$SCRIPT_DIR/output/prompts/"flow_isolated_asset_*.txt 2>/dev/null | head -n 1 || true)
LATEST_BANNER=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"flow_banner_background_and_etc_*.txt "$SCRIPT_DIR/output/prompts/"flow_banner_background_and_etc_*.txt 2>/dev/null | head -n 1 || true)
LATEST_VIDEO=$(ls -t "$HOME/Desktop/microstock_generator/prompts/"flow_video_asset_*.txt "$SCRIPT_DIR/output/prompts/"flow_video_asset_*.txt 2>/dev/null | head -n 1 || true)

if command -v open &>/dev/null; then
    echo ""
    for f in "$LATEST_SCENE" "$LATEST_ISO" "$LATEST_BANNER" "$LATEST_VIDEO"; do
        if [ -n "$f" ] && [ -f "$f" ]; then
            echo "📂 Opening prompt file: $f"
            open "$f"
        fi
    done
fi

echo ""
read -p "Press [Enter] to close this window..."
