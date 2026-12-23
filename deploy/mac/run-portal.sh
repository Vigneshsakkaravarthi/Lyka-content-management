#!/bin/bash
# Portal on localhost:8780 (8765 is TabTracker, 8770 is macOS sharing). caffeinate stops idle sleep while it runs.
cd "$(dirname "$0")/../.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" PYTHONUNBUFFERED=1
export LYKA_HOST=127.0.0.1 PORT=8780 LYKA_SYNC_MINUTES="${LYKA_SYNC_MINUTES:-5}"
echo "[$(date '+%F %T')] starting portal"
exec caffeinate -i python3 -W ignore run.py
