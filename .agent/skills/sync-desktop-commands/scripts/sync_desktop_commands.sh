#!/usr/bin/env bash
# ==============================================================================
# Sync Desktop Run Commands (3-Step Clean Policy)
# Synchronizes ONLY the 3 canonical step launchers from the project root to
# ~/Desktop/microstock_generator/ and removes all other launcher files there.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
DESKTOP_DIR="${1:-$HOME/Desktop/microstock_generator}"

ALLOWED_STEPS=(
  "Step1_Research_Prompts.command"
  "Step2_Process_And_Metadata.command"
  "Step3_Upload_SFTP.command"
)

if [ ! -d "$PROJECT_ROOT" ]; then
  echo "ERROR: Project root not found: $PROJECT_ROOT" >&2
  exit 1
fi

# 1. Verify all 3 canonical step launchers exist in project root and are executable
for step in "${ALLOWED_STEPS[@]}"; do
  src="$PROJECT_ROOT/$step"
  if [ ! -f "$src" ]; then
    echo "ERROR: Missing source launcher in project root: $src" >&2
    exit 1
  fi
  chmod 755 "$src"
done

if [ -f "$PROJECT_ROOT/run.sh" ]; then
  chmod 755 "$PROJECT_ROOT/run.sh"
fi

# 2. Ensure Desktop working directory exists
mkdir -p "$DESKTOP_DIR"

# 3. Prune any launcher file (*.command, *.bat, *.sh) in Desktop dir not in ALLOWED_STEPS
removed_count=0
shopt -s nullglob
for candidate in "$DESKTOP_DIR"/*.command "$DESKTOP_DIR"/*.bat "$DESKTOP_DIR"/*.sh; do
  base="$(basename "$candidate")"
  keep=0
  for allowed in "${ALLOWED_STEPS[@]}"; do
    if [ "$base" = "$allowed" ]; then
      keep=1
      break
    fi
  done
  if [ "$keep" -eq 0 ]; then
    rm -f "$candidate"
    echo "Removed extraneous Desktop launcher: $candidate"
    removed_count=$((removed_count + 1))
  fi
done
shopt -u nullglob

# 4. Write/update the 3 thin wrapper launchers on Desktop
updated_count=0
for step in "${ALLOWED_STEPS[@]}"; do
  dest="$DESKTOP_DIR/$step"
  expected="$(printf '#!/usr/bin/env bash\ncd "%s" && ./%s "$@"\n' "$PROJECT_ROOT" "$step")"
  current=""
  if [ -f "$dest" ]; then
    current="$(cat "$dest")"
  fi
  if [ "$current" != "$expected" ]; then
    printf '%s\n' "$expected" > "$dest"
    echo "Synced Desktop launcher: $dest"
    updated_count=$((updated_count + 1))
  fi
  chmod 755 "$dest"
done

# 5. Strict verification: confirm exactly the 3 allowed launchers exist
actual_launchers=()
shopt -s nullglob
for f in "$DESKTOP_DIR"/*.command "$DESKTOP_DIR"/*.bat "$DESKTOP_DIR"/*.sh; do
  actual_launchers+=("$(basename "$f")")
done
shopt -u nullglob

if [ "${#actual_launchers[@]}" -ne "${#ALLOWED_STEPS[@]}" ]; then
  echo "ERROR: Verification failed. Expected ${#ALLOWED_STEPS[@]} launchers, found ${#actual_launchers[@]}: ${actual_launchers[*]}" >&2
  exit 1
fi

echo "OK: Desktop launchers clean & synced ($updated_count updated, $removed_count removed)."
printf '  - %s\n' "${actual_launchers[@]}"
