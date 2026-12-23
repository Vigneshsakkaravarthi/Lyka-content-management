#!/bin/bash
# Keeps https://lyka-portal.lykacrm.workers.dev pointing at the current tunnel (KV id from deploy/worker/wrangler.mac.toml).
cd "$(dirname "$0")/../.." || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" PYTHONUNBUFFERED=1 HOME="${HOME:-/Users/$(id -un)}"
export LYKA_KV_NAMESPACE=ca61a1ee92104051b22528102c687e41
exec python3 deploy/publish_url.py
