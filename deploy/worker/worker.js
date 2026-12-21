// Permanent front door for the portal: https://lyka-portal.<account>.workers.dev
// The portal runs on the office PC behind a Cloudflare quick tunnel whose address changes on every
// restart. deploy/publish_url.py writes the current address to KV key "origin"; this Worker forwards
// every request there, so the public address never changes.
let cached = { origin: null, at: 0 };

async function origin(env, fresh) {
  if (fresh || !cached.origin || Date.now() - cached.at > 30000) {
    const v = await env.ORIGIN.get("origin");
    // Only ever forward to a quick-tunnel address, whatever ends up in KV.
    cached = { origin: /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(v || "") ? v : null, at: Date.now() };
  }
  return cached.origin;
}

async function forward(request, base) {
  const url = new URL(request.url);
  const res = await fetch(new Request(base + url.pathname + url.search, request), { redirect: "manual" });
  const loc = res.headers.get("Location");
  if (loc && loc.startsWith(base)) {
    const out = new Response(res.body, res);
    out.headers.set("Location", url.origin + loc.slice(base.length));
    return out;
  }
  return res;
}

const DOWN = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="20"><title>Lyka Realty Intelligence Portal</title>
<body style="font-family:system-ui;background:#5a1645;color:#fffcf5;display:grid;place-items:center;min-height:90vh;text-align:center">
<div><h1 style="color:#e8bd68">Lyka Realty Intelligence Portal</h1><p>The portal is starting up or the office PC is offline.</p>
<p>This page retries every 20 seconds.</p></div>`;

export default {
  async fetch(request, env) {
    // Retry once with a fresh KV read: the tunnel may have just restarted under a new address.
    for (const fresh of [false, true]) {
      const base = await origin(env, fresh);
      if (!base) continue;
      try {
        const res = await forward(request.clone(), base);
        if (res.status !== 530 && res.status !== 502) return res;  // 530/502 = tunnel gone
      } catch (e) { /* tunnel unreachable */ }
    }
    return new Response(DOWN, { status: 503, headers: { "content-type": "text/html; charset=utf-8", "retry-after": "20" } });
  },
};
