# Lyka Realty: Global Real Estate Intelligence & Content Portal

One place where Lyka Realty's CEO and management can see what is happening in Dubai, UAE, GCC and global real estate and development, and turn it into social media content that brings in leads.

## Run it

Requires Python 3.10+ (tested on 3.14). No other installs are needed. To get Claude-written content ideas, install the optional `anthropic` package (`pip install -r requirements.txt`) and set `ANTHROPIC_API_KEY`.

```bash
python run.py
# open http://localhost:8765
```

| User | Role | Password (first run) |
|---|---|---|
| ceo@lyka.local | CEO (full access, users, sources) | `Lyka@2026` |
| manager@lyka.local | Manager (projects, events, sync, content) | `Lyka@2026` |
| content@lyka.local | Content creator (ideas, pipeline) | `Lyka@2026` |
| viewer@lyka.local | Viewer (read only) | `Lyka@2026` |

**Change these passwords in Sources & Admin → Users after the first login.** To use a different first-run password, set `LYKA_DEFAULT_PASSWORD` before the first start.

### Settings (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `PORT` / `LYKA_HOST` | `8765` / `127.0.0.1` | Where the server listens. Use `0.0.0.0` to open it to your office network. |
| `LYKA_SYNC_MINUTES` | `30` | How often news is collected. `0` turns the schedule off. |
| `ANTHROPIC_API_KEY` | (unset) | Turns on Claude for content ideas and executive briefings. Without it, a built-in rules engine is used. |
| `LYKA_MODEL` | `claude-opus-5-5` | Which Claude model to use. |
| `LYKA_AI_BASE_URL` | (unset) | Use a **free, open-source local model** instead of Claude: point this at any OpenAI-compatible server, e.g. Ollama's `http://localhost:11434/v1`. No key needed. |
| `LYKA_AI_MODEL` | `llama3.1` | The model name for that local server. |
| `LYKA_METRICS_MINUTES` | `60` | How often published-idea social metrics refresh (0 = off). |
| `LYKA_DLD_HOURS` | `12` | How often DLD transactions sync (0 = off). |
| `LYKA_DB` | `data/lyka.db` | SQLite database file. |

### AI options (no leaked keys, ever)

The portal never searches for or uses API keys that belong to other people. Your choices:
1. **Rules engine** — default, free, no setup.
2. **Local open-source model (no key, free)** — install [Ollama](https://ollama.com) and run `ollama pull gemma3:4b` (good Tamil, fits a 4 GB GPU). The portal finds a running Ollama by itself; no setting needed. Ideas appear instantly from the rules engine with real figures, then the local model rewrites the creative fields in the background (about 30–60 s on a laptop GPU) and the card updates itself. Any figure the AI writes that is not in the sources is flagged on the card.
3. **Your own Claude key** — create one in your own Anthropic account and set `ANTHROPIC_API_KEY`.

### Real-time connectors (Sources & Admin → Real-time data connectors)

Each uses credentials from **your own** accounts. They're stored server-side and never shown back in the browser.

| Connector | What you provide | What it does |
|---|---|---|
| **YouTube** | A free Google Cloud API key | Pulls real views + likes + comments for any published idea whose URL is a YouTube video/Short. |
| **Instagram** | A Graph API access token (business/creator account) | Pulls reach + likes + comments + saves for a Reel/post. |
| **Dubai Land Department** | **Nothing** — uses DLD's own open-data service. A [Dubai Pulse](https://www.dubaipulse.gov.ae) key is optional | Syncs the last 7 days of registered transactions: sales count and value, average price and price per sq ft, off-plan share, busiest areas, top projects. These figures also feed content ideas for Dubai stories. |

Published ideas with a social URL refresh automatically on the schedule, or press **↻ Pull live stats** on an idea. DLD syncs on its schedule or via **Sync DLD now**. The Dubai Pulse endpoint and auth style are editable in Admin, because the exact auth header depends on your account tier.

### Image uploads and construction progress photos

- **Project cover image:** on a project's **Edit** form, choose a file under "Image URL, or upload a file".
- **Dated construction photos:** on a project page, press **+ Add update / photo**, pick the date and type (e.g. `construction_progress`), give it a title such as "Now at 42 of 80 floors", and upload a photo. It appears in the timeline at its date and in a **Construction progress photos** gallery, building a SkyscraperCity-style visual record over time.
- **Content from an update:** every timeline entry has **Create content from this update**. It produces a full recommendation (analysis plus the 13 deliverables) about that specific dated update, with progress-specific Reel ideas such as a then-vs-now slider and a floor-counter series.

JPG, PNG, GIF and WebP up to 6 MB are accepted; files are stored under `data/uploads/` (or `LYKA_UPLOADS`). Only add photos you own or have permission to use, and credit the photographer in the update's detail or source field.

### Tests

```bash
python -m unittest discover tests
```

The tests run offline: no network access and no API key needed.

## Going live (Cloudflare Tunnel)

**Permanent address: https://lyka-portal.antony-johith03.workers.dev** (free, never changes).

The portal runs on this PC. A Cloudflare quick tunnel gives it a public address that changes on every restart, so a free Cloudflare Worker (`deploy/worker/`) sits in front with a fixed workers.dev address and forwards every request to the current tunnel. `deploy/publish_url.py` watches the tunnel log and stores each new tunnel address in the Worker's KV store (via Wrangler, signed in on this PC) within about 20 seconds. Tested: after a forced tunnel restart the permanent address recovered by itself in 43 s. While the PC is off, the address shows a "portal is starting up" page that retries every 20 s.

Change every password first (Admin → Users); the default in this README is public.

**Always on.** `deploy\start-hidden.vbs` starts three background loops with no windows, and a copy in the Windows Startup folder (`Lyka Portal.vbs`) runs it at every sign-in:
- `deploy\run-portal.cmd` runs `python run.py` and restarts it 10 s after any crash. Log: `data\logs\portal.log`.
- `deploy\run-tunnel.cmd` runs the Cloudflare tunnel the same way. Log: `data\logs\tunnel.log`.
- `deploy\run-publish.cmd` runs the address updater. Log: `data\logs\publish.log`.

To start them by hand (for example after closing them), double-click `deploy\start-hidden.vbs`. Run it only once: a second copy would fight the first for the same port.

To change the Worker: edit `deploy/worker/worker.js`, then run `npx wrangler deploy` in `deploy/worker`. If Wrangler's sign-in ever expires, run `npx wrangler login` once; the updater log shows `FAILED` until then.

**Optional: portal.lykarealty.ae instead.** The domain must be in your Cloudflare account. Then run once:

```
powershell -ExecutionPolicy Bypass -File deploy\setup-domain.ps1 portal.lykarealty.ae
```

It opens the Cloudflare sign-in (click **Authorize** on the domain), creates the tunnel `lyka-portal`, points the hostname at it, and writes `%USERPROFILE%\.cloudflared\config.yml`. From then on the tunnel loop always uses that address. If the address does not come up within two minutes, the script puts the temporary link back and says so.

The account you authorise must be the one whose nameservers the domain uses. lykarealty.ae is served from the Cloudflare account on `trevor`/`rosemary.ns.cloudflare.com` (probably your web developer's). Either ask them to add you to that account as a member with DNS and Tunnel permissions, or have them run the script. Then run it with `-Relogin` and pick lykarealty.ae in that account. Session cookies are marked `Secure` automatically behind the tunnel.

The PC must stay on and awake: set **Settings → System → Power → Sleep (plugged in)** to Never.

## What's inside

| Area | What it does |
|---|---|
| **Dashboard** | Today, yesterday and tomorrow at a glance. Breaking news, top stories, content opportunities, upcoming events, cancellations and stalled projects, Dubai/UAE/Global feeds, trending topics, AI ideas, and 24h/7d/30d summaries. It updates itself when new stories arrive. |
| **News & Updates** | Full-text search. Filters for region, category, verification, segment (off-plan, luxury, golden visa…), date range and breaking only. Sort by newest, relevance or importance. Each story shows its original source, its publication date, the other outlets covering it, and related stories. |
| **Projects** | 17 landmark projects to start with (Burj Khalifa, Dubai Creek Tower, Burj Azizi, Nakheel Tower, Palm Jebel Ali, Jeddah Tower, The Line…). Each has a fact sheet, a height diagram, a timeline, and the full change story: what was planned, what changed, why, who decided, the alternative, and the outlook. Changing a status writes a history entry automatically. Two views, modelled on SkyscraperCity: a **Table** and a **By location** tree (country → city), both showing the forum-style line `CITY \| Name \| height \| floors \| STATUS`. Unlike the forum, every field is structured, filterable and kept as history. |
| **Upcoming & Calendar** | Scheduled events, expected completions, and forward-looking signals from the news ("to launch", "next week"…). |
| **Reports** | Daily, weekly, monthly, quarterly and yearly reports. A one-click executive briefing is written by Claude, or a statistics summary without it. |
| **Content Studio** | A board from Suggested to Shortlisted, In production, Published (or Rejected). Each idea records its assignee, platform, URL, reach, engagement and leads. |
| **Sources & Admin** | News sources (add or turn off), sync history with per-feed status, and users and roles. |

Each content recommendation answers the business questions (why it matters, why the audience cares, Reel, educational or trending fit, Tamil relevance for the UAE, UK and USA, target audience, lead potential) and provides all 13 deliverables: title, hook, Reel concepts, script, educational ideas, trending angles, Tamil ideas, English ideas, English and Tamil captions, hashtags, SEO keywords, CTAs, and lead-generation offers.

## Documents

- [docs/PRD.md](docs/PRD.md): product requirements
- [docs/TRD.md](docs/TRD.md): technical design, covering architecture, database, API, roles, workflows, AI, real-time updates and testing
- [docs/RESEARCH-SkyscraperCity.md](docs/RESEARCH-SkyscraperCity.md): reference platform analysis

## Important limits

- **Seed project data** comes from public reporting up to mid-2026. Each record carries a verification level. Re-check anything marked *reported*, *prediction* or *unverified* before publishing content based on it.
- **News sources** are 24 direct publisher feeds. The 8 Google News feeds are off by default (their links can't be read for figures, and their terms are personal, non-commercial); an admin can switch them back on.
- **Real figures in ideas:** each idea quotes figures from the article (or the full text the feed carries), with source and date. Publishers that block automated readers (for example Gulf Business, Construction Dive) fall back to the feed summary or headline, and the panel says so. Always open the source before publishing.
- **Local AI quality:** a 4B model writes good English and readable Tamil, but checks still matter: weak fields (for example a script without timed beats) keep the rules text, and invented figures are flagged. Claude (`ANTHROPIC_API_KEY`) writes better scripts.
- **DLD open data** is DLD's public service; it may change without notice, and one source reports it serves the current calendar year only. The portal keeps every transaction it has synced, so its own history keeps growing even if the service rolls over at year end.
- **YouTube / Instagram connectors** are not tested against live accounts (no credentials on the build machine); their parsing is unit-tested. The DLD open-data sync was tested live (3,397 transactions, 13–20 Dec 2026).
