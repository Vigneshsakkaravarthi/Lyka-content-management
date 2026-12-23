# Handoff

Updated: 2026-12-22

## Done
- 2026-12-22: cloned from github.com/johithjpr-lab/Lyka-content-management (made public that day by its owner).
- 2026-12-22: real-time upgrade (uncommitted at time of writing):
  - `app/live.py` event bus; `/api/stream` SSE pushes every change with `Last-Event-ID` replay; `/api/live` sync state.
  - Feeds are fetched in parallel with conditional GET, every 5 min (was 30); a run takes about 5 s (was sequential).
  - News follow-ups: project status *signals* (apply/dismiss), calendar dates detected in stories, automatic content ideas (3 per sync, relevance ≥ 60).
  - Frontend redraws the open page in place, with a breaking banner, desktop alerts and a Live/next-check status bar.
  - DLD sync every hour (was 12 h), social metrics every 15 min (was 60).
  - Checked in a browser against live feeds: two-user updates arrived in about 2 s.
- 2026-12-22: SkyscraperCity studied live in a browser (findings in `docs/RESEARCH-SkyscraperCity.md` section 2.3, mapping in 7.2). Built from it:
  - Communities (`app/places.py`, 31 districts mapped to DLD master-community names), community pages with live DLD sales.
  - SSC Dubai title line, use type, Ground Works / Never Built statuses, bulk **Import list** of SSC-style lines.
  - Floor counter with pace and projected topping out; Rankings page (status groups × height class).
  - Team status reports into the review queue; What's New feed; follows with alerts; new-project leads from the news.
  - Browser-checked with live news and DLD (3,974 transactions): import, rankings, follow alerts and floor counter all updated live.
- 2026-12-22: content generation checked end to end (44 tests pass):
  - Rules version is instant (~0.4 s) with sourced facts; hashtags are now de-duplicated.
  - Local AI rewrite failed before the fix ("Unterminated string"): qwen3's hidden thinking plus token-heavy Tamil used up the 1,800-token limit. Now `think` is off (qwen3) or "low" (gpt-oss), the limit is 4,096, and a bad JSON answer is retried once.
  - `gpt-oss:20b` is preferred when installed: its Tamil reads naturally, qwen3 8B produced garbled Tamil. Rewrites now take 27-68 s on the M4 Pro.
  - Safety flags on each idea: hype or investment-promise words (`risky_claims`), figures credited to the wrong source (`misattributed`), figures not in the sources (`unchecked_figures`). `fix_tamil` corrects டுபாய் → துபாய் and Tamil spellings of "Lyka Realty".
- 2026-12-22: UI/UX redesign (`static/`):
  - Grouped sidebar with icons and a review badge, sticky top bar (search with `/` shortcut, Live pill, alerts bell), split-screen sign-in, phone menu under 1100 px.
  - Dashboard restructured into an executive briefing: KPI row, "Needs your decision" (status changes, new projects, dates), tabbed Top stories and Coming up, Dubai market pulse, right rail for content. Page height went from about 5,400 px to 3,400 px.
  - Status badge colours now work (class names used to contain a dot, so they never matched). Emoji icons replaced with SVG. Empty project details collapse into one line.
  - Static files are sent with `Cache-Control: no-cache` so browsers pick up a new version right after an update.
  - Trending topics ignore plain English words (`TREND_NOISE` in `app/server.py`).
- Live updates through the public address (2026-12-22): Cloudflare quick tunnels do not carry SSE, so `/api/poll` (long polling) was added. On workers.dev the browser polls straight away; elsewhere it falls back after 6 s with no `hello`. A browser test with the stream blocked showed an update 0.8 s after a manager added an event. `deploy/run-portal.cmd` now defaults news checks to 5 min (was 30). Asset links carry `?v=` so old cached scripts are not used.

## Current state
- 2026-12-23: the portal is public from this Mac at https://lyka-portal.lykacrm.workers.dev. That is the Cloudflare account signed in here, workers.dev name `lykacrm`, KV `lyka-portal-origin` (id in `deploy/worker/wrangler.mac.toml`). The Mac runs three processes: the portal on 127.0.0.1:8780 (8765 is TabTracker, 8770 is macOS sharingd), `cloudflared` quick tunnel, and `deploy/publish_url.py` with `LYKA_KV_NAMESPACE`. Logs are in `data/logs/`.
- Those processes were started from a Claude Code session and stop when it ends. launchd agents `~/Library/LaunchAgents/com.lyka.portal-{portal,tunnel,publish}.plist` run `deploy/mac/run-*.sh` with KeepAlive. macOS loads them at the next login. To start them now: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.lyka.portal-<name>.plist`. Stop them with `launchctl bootout gui/$(id -u)/com.lyka.portal-<name>`. If a log in `data/logs/` shows "Operation not permitted", macOS privacy settings are blocking access to ~/Documents: give bash Full Disk Access, or move the repo out of Documents.
- The four logins on this Mac now have random passwords in `data/PASSWORDS.txt` (git-ignored, mode 600). `Lyka@2026` no longer works here.
- Do not touch the `lyka-edge` named tunnel in that account: another service uses it.
- The live site (https://lyka-portal.antony-johith03.workers.dev) answered 503 "office PC is offline" on 2026-12-22, and runs the old code until the office PC pulls and restarts.
- All work is committed locally on `main`. Vigneshsakkaravarthi has read-only access to johithjpr-lab/Lyka-content-management (checked 2026-12-22), so it cannot push there directly.
- The repo is public and the README lists the default password `Lyka@2026`. The passwords on the live portal must be changed.

## Next
- Get the commit into johithjpr-lab/Lyka-content-management: the owner merges the pull request, or adds Vigneshsakkaravarthi as a collaborator with write access.
- On the office PC: `git pull`, then restart the PC. `run-portal.cmd` changed, and a batch file edited while it runs can misbehave, so a reboot is safer than killing processes.
- Better hosting: a named Cloudflare tunnel (it needs a domain on Cloudflare) supports SSE and has no 200-request limit. Polling works meanwhile.
- Tune `LYKA_AUTO_IDEA_MIN` after a week of real data.
- Grow the project list: only 17 seed projects, so Rankings is thin until the team imports lists or accepts leads.
- Not built yet (needs a decision): a map view (would need a map library and tile server), view counts / "Popular".

## Gotchas
- The office PC's AI engine is unknown: content quality there depends on which Ollama model it has (or an `ANTHROPIC_API_KEY`). Without either, ideas are rules-only.
- A model can still blur two figures (e.g. "sales fell 52.2%" when the source says off-plan sales); a person must read each idea before publishing.
- Python 3.15 prints ResourceWarnings for per-thread SQLite connections in tests: harmless, pre-existing.
- Real data on 2026-12-22: Guggenheim Abu Dhabi has opened, but the seed still says "Under Construction". The news signal flags it.
- Community regexes only apply to Dubai/UAE stories, so "downtown Manhattan" stays untagged. DLD area names are upper-case master communities (e.g. Downtown = "BURJ KHALIFA").
- Lead detection ignores numbers right after a currency ("$470m") and, outside the UAE, anything under 150 m / 40 floors.
- Date detection is deliberately conservative: it needs an event verb next to the date and skips past-tense and "until …" phrases.
