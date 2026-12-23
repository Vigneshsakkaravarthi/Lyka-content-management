#!/bin/bash
# Cloudflare quick tunnel to the portal. Its random trycloudflare.com address goes to data/logs/tunnel.log,
# where run-publish.sh picks it up. (A config.yml in ~/.cloudflared would stop quick tunnels from starting.)
cd "$(dirname "$0")/../.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
echo "[$(date '+%F %T')] starting tunnel"
exec cloudflared tunnel --no-autoupdate --url http://localhost:8780
