#!/usr/bin/env bash
# ==============================================================================
# Microstock Generator - Cross-Platform 1-Click Launcher (Linux & macOS)
# ==============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 1. Detect or bootstrap Python environment (prefer 3.10 - 3.12 for AI/Vision wheel compatibility)
PYTHON_CMD=""
COMPAT_PYTHON=""
for cand in \
    python3.12 python3.11 python3.10 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10 \
    /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3.10; do
    if command -v "$cand" &>/dev/null; then
        COMPAT_PYTHON="$(command -v "$cand")"
        PYTHON_CMD="$COMPAT_PYTHON"
        break
    fi
done
if [ -z "$PYTHON_CMD" ]; then
    if command -v python3 &>/dev/null; then
        PYTHON_CMD="python3"
    elif command -v python &>/dev/null; then
        PYTHON_CMD="python"
    else
        echo "❌ Error: Python 3 not found. Please install Python 3.10-3.12 first."
        exit 1
    fi
fi

# 2. Auto-create or self-heal virtual environment if missing, wrong Python version, or missing deps
RECREATE_VENV=0
if [ ! -d "$SCRIPT_DIR/.venv" ] && [ ! -d "$SCRIPT_DIR/venv" ]; then
    RECREATE_VENV=1
elif [ -d "$SCRIPT_DIR/.venv" ]; then
    if ! "$SCRIPT_DIR/.venv/bin/python" -c "import sys" &>/dev/null; then
        echo "⚠️ Stale or invalid virtual environment detected. Self-healing..."
        rm -rf "$SCRIPT_DIR/.venv"
        RECREATE_VENV=1
    elif [ -n "$COMPAT_PYTHON" ] && ! "$SCRIPT_DIR/.venv/bin/python" -c "import sys; raise SystemExit(0 if (3, 10) <= sys.version_info < (3, 13) else 1)" &>/dev/null; then
        echo "⚠️ Incompatible Python version inside .venv (rebuilding with $COMPAT_PYTHON)..."
        rm -rf "$SCRIPT_DIR/.venv"
        RECREATE_VENV=1
    fi
fi

if [ "$RECREATE_VENV" -eq 1 ]; then
    echo "=================================================="
    echo "⚡ Setting Up Python Virtual Environment..."
    echo "=================================================="
    "$PYTHON_CMD" -m venv "$SCRIPT_DIR/.venv"
    "$SCRIPT_DIR/.venv/bin/pip" install --upgrade pip
    if [ -f "$SCRIPT_DIR/requirements.txt" ]; then
        echo "📦 Installing required dependencies..."
        "$SCRIPT_DIR/.venv/bin/pip" install --prefer-binary --only-binary numba,llvmlite,cryptography -r "$SCRIPT_DIR/requirements.txt"
    fi
    echo "✅ Setup complete! Launching pipeline..."
    echo ""
elif [ -d "$SCRIPT_DIR/.venv" ]; then
    if ! "$SCRIPT_DIR/.venv/bin/python" -c "import numpy, cv2, PIL, yaml, imageio_ffmpeg" &>/dev/null; then
        echo "📦 Repairing missing dependencies in .venv..."
        if [ -f "$SCRIPT_DIR/requirements.txt" ]; then
            "$SCRIPT_DIR/.venv/bin/pip" install --prefer-binary --only-binary numba,llvmlite,cryptography -r "$SCRIPT_DIR/requirements.txt"
        fi
    fi
fi

# 3. Determine virtualenv python binary
if [ -f "$SCRIPT_DIR/.venv/bin/python3" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python3"
elif [ -f "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
elif [ -f "$SCRIPT_DIR/venv/bin/python3" ]; then
    PYTHON_BIN="$SCRIPT_DIR/venv/bin/python3"
else
    PYTHON_BIN="$PYTHON_CMD"
fi

export PYTHONUNBUFFERED=1
export PYTHONIOENCODING=utf-8

# Prevent macOS sleep while processing batches
if command -v caffeinate &>/dev/null; then
    caffeinate -i "$PYTHON_BIN" "$SCRIPT_DIR/main.py" "$@"
else
    "$PYTHON_BIN" "$SCRIPT_DIR/main.py" "$@"
fi
