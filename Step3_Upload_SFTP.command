#!/usr/bin/env bash
# ==============================================================================
# Step 3: Adobe Stock Staggered SFTP Upload (v3.2 Anti-Spam & Anti-Duplicate Tracking)
# Default: uploads <= 5 files / 24h round-robin across batches (override cap via --max-per-day N).
# Optional: use once SFTP is unlocked on your Adobe Stock Contributor account.
# Otherwise, upload result/ assets manually via Drag & Drop + Upload CSV.
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

"$SCRIPT_DIR/run.sh" --upload --staggered "$@"

echo ""
read -p "Press [Enter] to close this window..."
