#!/usr/bin/env bash
# ==============================================================================
# Optional macOS launchd Installer for Staggered Adobe Stock SFTP Uploads
# Uploads at most `upload.staggered_max_files_per_day` (default 5) files every 24h.
# Usage:
#   ./scripts/install_staggered_upload.sh                 # Install daily 02:00 AM upload job
#   ./scripts/install_staggered_upload.sh --with-process  # Run Step 2 process -> Staggered SFTP upload
#   ./scripts/install_staggered_upload.sh --hour 14       # Install daily 14:00 job
#   ./scripts/install_staggered_upload.sh --remove        # Uninstall scheduled job
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLIST_LABEL="com.microstock.generator.staggered_upload"
LEGACY_DAILY_PLIST="$HOME/Library/LaunchAgents/com.microstock.generator.daily.plist"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_LABEL}.plist"
HOUR=2
WITH_PROCESS=false

while [ "$#" -gt 0 ]; do
    case "$1" in
        --remove)
            launchctl unload "$PLIST_PATH" 2>/dev/null || true
            launchctl unload "$LEGACY_DAILY_PLIST" 2>/dev/null || true
            rm -f "$PLIST_PATH" "$LEGACY_DAILY_PLIST"
            echo "✅ Removed scheduled staggered upload job: $PLIST_LABEL"
            exit 0
            ;;
        --hour)
            shift
            HOUR="${1:-2}"
            ;;
        --with-process)
            WITH_PROCESS=true
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
    shift || true
done

RUN_CMD="cd \"${SCRIPT_DIR}\" &amp;&amp; ./run.sh --upload --staggered"
if [ "$WITH_PROCESS" = true ]; then
    RUN_CMD="cd \"${SCRIPT_DIR}\" &amp;&amp; ./run.sh &amp;&amp; ./run.sh --upload --staggered"
fi

mkdir -p "$HOME/Library/LaunchAgents" "$SCRIPT_DIR/logs"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${PLIST_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>-lc</string>
        <string>${RUN_CMD}</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>${HOUR}</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>${SCRIPT_DIR}/logs/staggered_upload_stdout.txt</string>
    <key>StandardErrorPath</key>
    <string>${SCRIPT_DIR}/logs/staggered_upload_stderr.txt</string>
    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
EOF

launchctl unload "$LEGACY_DAILY_PLIST" 2>/dev/null || true
rm -f "$LEGACY_DAILY_PLIST"
launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo "✅ Staggered SFTP upload schedule installed ($PLIST_LABEL): runs daily at ${HOUR}:00"
if [ "$WITH_PROCESS" = true ]; then
    echo "   Command: cd \"${SCRIPT_DIR}\" && ./run.sh && ./run.sh --upload --staggered"
else
    echo "   Command: cd \"${SCRIPT_DIR}\" && ./run.sh --upload --staggered"
fi
echo "   Logs   : ${SCRIPT_DIR}/logs/"
echo "   Remove : ./scripts/install_staggered_upload.sh --remove"
