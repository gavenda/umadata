#!/usr/bin/env bash
# Sync exported data from umadump into this repo.
#
# Usage: ./sync.sh [-n|--dry-run]
#   UMADUMP_DIR=/path/to/umadump ./sync.sh   # override source
#
# Copies the top-level *_data*.json files and the career_data/ tree.
# Never deletes files here that are missing from the source.
set -euo pipefail

SRC="${UMADUMP_DIR:-$HOME/Apps/umadump}"
DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -d "$SRC" ]]; then
  echo "error: source '$SRC' not found (set UMADUMP_DIR)" >&2
  exit 1
fi

RSYNC_OPTS=(-a --itemize-changes --prune-empty-dirs)
[[ "${1:-}" == "-n" || "${1:-}" == "--dry-run" ]] && RSYNC_OPTS+=(--dry-run)

rsync "${RSYNC_OPTS[@]}" \
  --include='/*_data*.json' \
  --include='/career_data/***' \
  --exclude='*' \
  "$SRC/" "$DEST/"

echo "Synced from $SRC"

# Build token-optimized digests (raw turns/log/events are gitignored).
if [[ "${1:-}" != "-n" && "${1:-}" != "--dry-run" ]]; then
  for dir in "$DEST"/career_data/*/; do
    [[ -d "$dir/turns" && -f "$dir/events.json" ]] || continue
    python3 -I "$DEST/tools/digest.py" "$dir" > "$dir/digest.txt.tmp" && mv "$dir/digest.txt.tmp" "$dir/digest.txt"
  done
  echo "Digests written to career_data/*/digest.txt"
fi
