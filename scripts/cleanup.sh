#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# 1. Clean git worktrees
echo "1. Cleaning git worktrees..."
worktrees=$(git -C "$ROOT" worktree list --porcelain | grep "^worktree " | grep -v "$ROOT$" | sed 's/^worktree //' || true)
if [ -n "$worktrees" ]; then
  while IFS= read -r wt; do
    echo "   Removing worktree: $wt"
    git -C "$ROOT" worktree remove --force "$wt" 2>/dev/null || true
  done <<< "$worktrees"
  git -C "$ROOT" worktree prune
  echo "   Worktrees cleaned."
else
  echo "   No extra worktrees found."
fi

# 2-7. Delete directories
dirs=("trees" "agents" ".playwright-mcp" "output" "specs" "logs")
step=2
for dir in "${dirs[@]}"; do
  target="$ROOT/$dir"
  echo "$step. Deleting $dir/..."
  if [ -d "$target" ]; then
    rm -rf "$target"
    echo "   Deleted."
  else
    echo "   Not found, skipping."
  fi
  ((step++))
done

# Remove image files from repository root
echo "$step. Removing image files from root..."
removed=0
for img in "$ROOT"/*.{png,jpg,jpeg,gif,bmp,svg,webp,ico,tiff,tif}; do
  if [ -f "$img" ]; then
    echo "   Removing: $(basename "$img")"
    rm -f "$img"
    ((removed++))
  fi
done
if [ "$removed" -eq 0 ]; then
  echo "   No image files found in root."
else
  echo "   Removed $removed image file(s)."
fi
((step++))

echo ""
echo "=== Cleanup complete ==="
