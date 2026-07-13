#!/bin/bash
#
# Stop ONLY this project's dev server.
#
# Safe for shared / multi-project environments: this script never touches the
# webhook trigger listeners (trigger_webhook.py) or the shared router on port
# 8001. Killing those by process name or port takes down EVERY project's
# webhook delivery at once — do not do it from a per-project teardown.
#
# This is the script referenced by .claude/commands/review.md for cleanup.

set -u

# Resolve this project's dev server port (worktree-aware), default 3001.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$SCRIPT_DIR/.ports.env" ]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.ports.env"
fi
DEV_SERVER_PORT="${DEV_SERVER_PORT:-3001}"

echo "Stopping dev server on port ${DEV_SERVER_PORT}..."
lsof -ti:"${DEV_SERVER_PORT}" | xargs -r kill 2>/dev/null
echo "Done."
