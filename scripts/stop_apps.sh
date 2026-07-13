#!/bin/bash

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# IMPORTANT: This script stops ONLY this project's local dev services. It must
# NOT kill cross-project infrastructure. It deliberately does NOT:
#   - pkill trigger_webhook.py  (that name is shared by EVERY project's webhook
#     listener, so it would stop webhook delivery for all projects at once)
#   - kill the shared router on port 8001
# To stop a webhook listener on purpose, run scripts/kill_trigger_webhook.sh
# explicitly. To stop just the dev server, prefer scripts/stop.sh.

echo -e "${BLUE}Stopping addin.ro Word Add-in Services...${NC}"

# Resolve this project's dev server port (worktree-aware), default 3001.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$SCRIPT_DIR/.ports.env" ]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.ports.env"
fi
DEV_SERVER_PORT="${DEV_SERVER_PORT:-3001}"

# Kill any running start.sh processes
echo -e "${GREEN}Killing start.sh processes...${NC}"
pkill -f "start.sh" 2>/dev/null

# Kill the dev server bound to THIS project's port (covers the webpack dev server)
echo -e "${GREEN}Killing process on port ${DEV_SERVER_PORT}...${NC}"
lsof -ti:"${DEV_SERVER_PORT}" | xargs -r kill -9 2>/dev/null

echo -e "${GREEN}Services stopped successfully!${NC}"
