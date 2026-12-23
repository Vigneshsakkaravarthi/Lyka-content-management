"""Keeps the permanent workers.dev address pointing at the current quick-tunnel address.

Every 20 s: read the newest https://….trycloudflare.com address from data/logs/tunnel.log and, when it
changed, store it in the Worker's KV (key "origin") with Wrangler, which is signed in on this PC.
Started by deploy/start-hidden.vbs. Log: data/logs/publish.log
"""
import os, re, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TUNNEL_LOG = os.path.join(ROOT, "data", "logs", "tunnel.log")
# deploy/worker/wrangler.toml (office PC); the Mac sets LYKA_KV_NAMESPACE to the id in wrangler.mac.toml
NAMESPACE = os.environ.get("LYKA_KV_NAMESPACE", "4441c358d13449608d3cc074d7bc1c5c")
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def latest_url(text):
    """Newest quick-tunnel address in the log text, or None. The API host is not a tunnel address."""
    found = [u for u in URL_RE.findall(text) if u != "https://api.trycloudflare.com"]
    return found[-1] if found else None


def read_tail(path, size=65536):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - size))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def publish(url):
    npx = shutil.which("npx") or "npx"
    r = subprocess.run([npx, "--yes", "wrangler@4", "kv", "key", "put", "origin", url, "--namespace-id", NAMESPACE, "--remote"],
                       capture_output=True, text=True, timeout=180, env={**os.environ, "WRANGLER_HIDE_BANNER": "true"})
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]


def main():
    published = None
    while True:
        url = latest_url(read_tail(TUNNEL_LOG))
        if url and url != published:
            ok, out = publish(url)
            print(time.strftime("[%Y-%m-%d %H:%M:%S]"), "published" if ok else "FAILED", url, "" if ok else out, flush=True)
            if ok:
                published = url
        time.sleep(20)


if __name__ == "__main__":
    if sys.argv[1:] == ["--once"]:
        u = latest_url(read_tail(TUNNEL_LOG))
        print(u, *publish(u)) if u else print("no tunnel address in log yet")
    else:
        main()
