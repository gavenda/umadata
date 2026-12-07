#!/usr/bin/env bash
# Sync exported data from umadump into this repo, build digests, commit and push.
#
# Usage: ./sync.sh [-n|--dry-run] [--no-commit] [--no-push]
#   UMADUMP_DIR=/path/to/umadump ./sync.sh   # override source
#
# Copies the top-level *_data*.json files and the career_data/ tree,
# writes career_data/*/digest.txt, then commits and pushes what git tracks
# (raw turns/log/events and master.mdb.gz are gitignored).
# Never deletes files here that are missing from the source.
set -euo pipefail

DRY_RUN=0 COMMIT=1 PUSH=1
for arg in "$@"; do
  case "$arg" in
    -n|--dry-run) DRY_RUN=1 ;;
    --no-commit)  COMMIT=0; PUSH=0 ;;
    --no-push)    PUSH=0 ;;
    -h|--help)    sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "error: unknown option '$arg'" >&2; exit 2 ;;
  esac
done

SRC="${UMADUMP_DIR:-$HOME/Apps/umadump}"
DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -d "$SRC" ]]; then
  echo "error: source '$SRC' not found (set UMADUMP_DIR)" >&2
  exit 1
fi

RSYNC_OPTS=(-a --itemize-changes --prune-empty-dirs)
(( DRY_RUN )) && RSYNC_OPTS+=(--dry-run)

rsync "${RSYNC_OPTS[@]}" \
  --include='/*_data*.json' \
  --include='/career_data/***' \
  --exclude='*' \
  "$SRC/" "$DEST/"

echo "Synced from $SRC"
(( DRY_RUN )) && exit 0

# Build token-optimized digests.
for dir in "$DEST"/career_data/*/; do
  [[ -d "$dir/turns" && -f "$dir/events.json" ]] || continue
  python3 -I "$DEST/tools/digest.py" "$dir" > "$dir/digest.txt.tmp" && mv "$dir/digest.txt.tmp" "$dir/digest.txt"
done
echo "Digests written to career_data/*/digest.txt"

(( COMMIT )) || exit 0

cd "$DEST"
git add -A .
if git diff --cached --quiet; then
  echo "Nothing to commit"
else
  # Name new careers in the message, e.g. "Add career run smc-797".
  new_runs=$(git diff --cached --name-only --diff-filter=A -- 'career_data/*/digest.txt' \
    | sed -E 's|career_data/[^/]*--(smc-[0-9]+)--.*|\1|' | sort -u | paste -sd, -)
  if [[ -n "$new_runs" ]]; then
    msg="Add career run ${new_runs//,/, }"
  else
    msg="Update career data"
  fi
  git commit -q -m "$msg"
  echo "Committed: $msg"
fi

(( PUSH )) || exit 0

if ! git remote | grep -q .; then
  echo "No git remote configured; skipping push" >&2
  exit 0
fi
if git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
  ahead=$(git rev-list --count '@{u}..HEAD')
  if (( ahead == 0 )); then echo "Already up to date with remote"; exit 0; fi
  git push
else
  git push -u origin HEAD
fi
