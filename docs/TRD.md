# TRD: Lyka Realty Intelligence Portal

**Version 1.0 · 20 Dec 2026** · Companion to [PRD.md](PRD.md)

## 1. Architecture

```
 RSS/Atom sources ──► Ingestion (scheduler thread) ──► SQLite (WAL, FTS5)
   (21 feeds)          fetch → parse → filter →            ▲      │
                       classify → verify → dedupe →        │      ▼
                       link project → store          HTTP API (JSON)  ──►  SPA (vanilla JS)
                                                           │   ▲            dashboard, news, projects,
 Anthropic API ◄── AI engine (Claude / rules) ◄────────────┘   └─ SSE ──── calendar, reports, studio, admin
```

- **One process, standard library only.** It uses `http.server.ThreadingHTTPServer`, `sqlite3`, `urllib` and `xml.etree`. The `anthropic` SDK is optional and imported lazily.
- **Why this stack:** it runs on any office PC or small VM with just `python run.py`. There is no build step, and nothing to install except the optional SDK. The data layer is plain SQL, so moving to PostgreSQL later is a contained change.

| Path | Responsibility |
|---|---|
| `run.py` | Entry point: init DB, seed on first run, start scheduler, serve |
| `app/db.py` | Schema, per-thread connections, helpers |
| `app/ingest.py` | Feed fetch and parse, classification, verification, dedupe, project linking, sync runs, scheduler |
| `app/ai.py` | Content recommendation and briefing: Claude (structured JSON output) or rules engine |
| `app/server.py` | Routing, auth, permissions, all API endpoints, dashboard and report aggregation, SSE, static files |
| `app/seed.py` | First-run users, sources, projects with history, calendar |
| `static/` | `index.html` (shell, grouped sidebar, inline SVG icon set), `styles.css` (design tokens at the top: colours, radius, shadows), `app.js` (hash-routed SPA; `tabbedCard()` keeps the chosen tab across live redraws) |
| `app/connectors.py` | Real-time external data: social metrics (YouTube, Instagram), DLD transactions, settings/secrets store, schedulers |
| `tests/test_portal.py` | Unit and API integration tests |

## 2. Database (SQLite)

| Table | Key columns | Notes |
|---|---|---|
| `users` | email, name, role ∈ {ceo, manager, content, viewer}, pw_hash, salt | PBKDF2-SHA256, 200k iterations |
| `sessions` | token, user_id, expires_at | 7-day HttpOnly cookie |
| `sources` | name, url, region, tier ∈ {official, major, trade, aggregator}, active, last_status | Tier sets the default verification level |
| `news` | title, url (unique), title_norm, source_name, published_at (UTC ISO), summary, region, country, city, district, category, tags, verification, importance, relevance, is_breaking, future_signal, dup_of, coverage, project_id | `dup_of` points to the first report of the story. `district` is the community (`app/places.py`), set for Dubai/UAE stories |
| `news_fts` | FTS5 over title, summary, tags | Kept in sync by triggers |
| `projects` | slug, name, aliases, location fields, district, use_type, floors_built, developer, architect, contractor, category, status, height_m, floors, value_usd, dates, description, original_plan, change_summary, change_reason, decision_by, alternative, future_outlook, verification, image_url, sources | |
| `project_events` | project_id, date, type, title, detail, source_url, verification, created_by, image_url, floor, suggested_status, reported_by | Project history. Status changes are added automatically. `suggested_status` marks a news signal or team report awaiting review; `floor` feeds the floor counter |
| `events` | date, title, category, city, country, description, source_url, verification, project_id, news_id, created_at | Calendar. `news_id` is set when the date was detected in a story |
| `follows` | user_id, kind ∈ {project, district}, ref | What each user follows, for alerts and the "Following" feed |
| `project_leads` | news_id, title, height_m, floors, city, district, status_guess, use_guess, state ∈ {open, created, dismissed}, project_id | Towers announced in the news that are not tracked yet |
| `content_ideas` | news_id / project_id, engine, title, payload (JSON), score, status, assignee, platform, published_url, reach, engagement, leads | |
| `sync_runs` | started/finished, sources, fetched, inserted, duplicates, errors, log | Audit of every sync |

## 3. API

All endpoints are JSON under `/api`. Requests need the session cookie (except login). Write requests must send `Content-Type: application/json`; together with the `SameSite=Strict` cookie, this blocks cross-site form posts.

| Method & path | Permission | Purpose |
|---|---|---|
| POST `/login`, POST `/logout`, GET `/me` | none / read | Session; `/me` returns role, permissions, AI engine, vocabularies |
| GET `/dashboard` | read | Everything the dashboard needs in one call |
| GET `/news?q&region&category&verification&tag&country&project&from&to&breaking&sort&page&size&dups` | read | Search (FTS5 prefix match), filters, facets, paging |
| GET `/news/{id}` | read | Item, other sources' coverage, linked project, ideas, related |
| POST `/news/{id}/ideas` | ideas | Generate a recommendation |
| GET/POST `/projects`, GET/PUT `/projects/{id}` | read / projects | List with facets; create; detail; update (status change writes history) |
| POST `/projects/{id}/events`, POST `/projects/{id}/ideas` | projects / ideas | Add a history entry; generate an idea |
| GET/POST `/events`, DELETE `/events/{id}` | read / projects | Calendar |
| GET `/ideas?status`, GET/PUT `/ideas/{id}` | read / ideas | Pipeline and results |
| GET `/reports?period=day\|week\|month\|quarter\|year`, POST `/reports/digest?period=` | read | Aggregated report; AI or statistics briefing |
| GET `/trending?hours=` | read | Terms rising compared with the previous period |
| GET/POST `/sources`, PUT `/sources/{id}` | read / admin | Feed management |
| POST `/sync`, GET `/sync/runs` | sync / read | Run a sync now (single-flight lock); history |
| GET/POST `/users`, PUT `/users/{id}` | admin | Users, roles, password reset (ends that user's sessions) |
| GET `/stream` | read | Server-sent events for every change (see section 7). Honours `Last-Event-ID` |
| GET `/poll?after=N` | read | Long-poll twin of `/stream` for links that buffer event streams: returns events newer than N at once, or waits up to 25 s. `after=-1` is the handshake |
| GET `/live` | read | Current sync state: running, last run, next check time |
| POST `/projects/{id}/signals/{eid}/dismiss` | projects | Mark a news status signal as checked without changing the status |
| POST `/projects/{id}/reports` | read | Any signed-in user reports a status change (status, note, source_url); it waits for review |
| POST `/projects/import` | projects | Bulk-add projects from SkyscraperCity-style title lines (`places.parse_ssc_line`); existing names are skipped |
| GET `/rankings?city=&country=&class=` | read | Projects with a height, in SSC status groups, tallest first; `class` = Megatall, Supertall, Skyscraper, Highrise |
| GET `/districts`, GET `/districts/{name}` | read | Communities with project and news counts and live DLD sales; one community's projects, news, activity and DLD market |
| GET `/activity?kind=` | read | What's New feed. `kind` = all, news, projects, photos, calendar, content, leads, following |
| POST `/follows` | read | `{kind, ref, on}` follow or unfollow a project or community |
| POST `/leads/{id}/dismiss` | projects | Close a new-project lead; `POST /projects` with `lead_id` turns one into a project and links its story |

Errors return `{"error": "..."}` with status 400/401/403/404/409/413/415/500.

## 4. Roles and permissions

| Permission | ceo | manager | content | viewer |
|---|:-:|:-:|:-:|:-:|
| read | ✓ | ✓ | ✓ | ✓ |
| ideas (generate, pipeline, results) | ✓ | ✓ | ✓ | |
| projects (projects, history, calendar) | ✓ | ✓ | | |
| sync | ✓ | ✓ | | |
| admin (users, sources) | ✓ | | | |

The server checks permissions on every request. The UI also hides controls a role can't use.

## 5. News aggregation and categorisation workflow

1. **Schedule:** a daemon thread runs `sync_all()` at start-up and every `LYKA_SYNC_MINUTES`. A non-blocking lock prevents a manual run and a scheduled run from overlapping.
2. **Fetch and parse:** RSS 2.0 and Atom. Dates are normalised to UTC. Google News "Title - Outlet" suffixes are stripped, and the outlet becomes the source name.
3. **Topic filter:** items must mention a real-estate or development term (word-bounded regex). This drops sport and politics from general feeds.
4. **Exact dedupe:** an item whose URL is already stored is skipped.
5. **Near-duplicate:** the headline is normalised (lower-case, stop-words removed) and compared by Jaccard similarity against unique items from the last 4 days. At 0.6 or more, the item is stored with `dup_of` set and the original's `coverage` count goes up.
6. **Classify:** region, country and city from the first matching place pattern. Category from the headline first, then the summary. Segment tags.
7. **Verify:** hedging words in the headline decide first (rumour > prediction > proposal); otherwise the source tier decides (official → confirmed, other tiers → reported). Summaries are not checked for hedging words, because they use words like "concept" loosely.
8. **Score:** importance = category weight + scale words (billion, record, tallest…) + a cancellation bonus. Relevance = region weight (Dubai 40 > UAE 30 > GCC 16 > Global 6) + category + segments + Tamil-diaspora countries + investor terms.
9. **Breaking and future signals:** breaking = under 6 hours old with importance of 70 or more, or "breaking" in the headline. Future signal = "tomorrow / next week / to launch / scheduled…".
10. **Project linking:** the headline is matched against project names and aliases.
11. **Record** a `sync_runs` row with a per-feed log.
12. **Follow up** on the new unique stories (`ingest.announce`):
    - **Project signals:** a headline linked to a tracked project that suggests a status change (cancelled, delayed, topped out, opened, breaks ground, redesigned, approved) adds a `news_signal` timeline entry with `suggested_status`. The status itself is not changed: a manager presses **Apply status** or **Dismiss**. One open signal per project and status.
    - **Calendar:** dated, forward-looking sentences ("opens tomorrow", "launches on 15 January") become `events` rows with `news_id`, the source link and the story's verification level. Only dates next to an event verb, from today up to about 13 months ahead; end dates ("until…") and past-tense reports are skipped.
    - **Automatic content ideas:** up to `LYKA_AUTO_IDEAS` (default 3) of the most relevant new stories under 48 hours old with relevance ≥ `LYKA_AUTO_IDEA_MIN` (default 60) get an idea with `created_by` empty.
    - **Live events** are published for all of the above.

Feeds are downloaded in parallel (8 workers) with conditional GET (`ETag` / `Last-Modified`), so an unchanged feed costs one small request; storing stays on one thread.

A failing feed is logged and skipped. It never stops the run.

## 6. Content recommendation workflow

1. A user with the `ideas` permission presses **Generate content ideas** on a news item or project.
2. **Real facts first** (`app/facts.py`). Before any engine runs, the server collects sourced figures:
   - **Article:** it reads the publisher page (`<p>` text only, skipping nav, footers and scripts) and keeps sentences that contain amounts, percentages, unit counts, areas, heights or quarters, ranked by overlap with the headline. Unpunctuated lines are trusted only in the first two paragraphs (the standfirst), so sidebar headlines are dropped.
   - **Fallbacks:** if the page can't be read (for example a Google News redirect link), it uses the feed summary, then the headline if the headline has a figure.
   - **Context:** it adds the linked project record, up to three related stories from the last 30 days (labelled *related*, context only), and Dubai Land Department figures for Dubai items when that connector holds data.
   - Each fact is stored with the idea as `{fact, source, url, date, kind}`. Nothing is computed or invented.
3. `ai.recommend(item, facts)`:
   - **Claude** (when `ANTHROPIC_API_KEY` is set): one Messages API call to `claude-opus-5-5`. A system prompt describes Lyka's audience, and structured output (`output_config.format` JSON schema) guarantees all 24 fields. Effort is `low` to keep it fast and cheap. A server-side refusal fallback is enabled. Any error falls back to the rules engine, and the idea records why.
   - **Rules engine:** deterministic templates keyed by category, region, tags and verification, with Tamil and English text. `with_facts()` then puts the real figures into the hook, the script's "facts" beat (with the on-screen source credit), the numbers Reel and carousel, and both captions.
   - Claude and the local model get the facts in the prompt with the rule "use no figure that is not listed here".
   - Every idea shows a **Real figures behind this idea** panel listing each fact with its source link and date, whatever the engine.
4. Score = lead potential (high 70 / medium 45 / low 20) + 10 for each format or audience flag, capped at 100.
5. The idea is stored with status `suggested`. The CEO shortlists it, the team moves it through production, and results (reach, engagement, leads) are entered on the idea and rolled up into Reports.

## 6a. Real-time external connectors

All credentials belong to the user's own accounts. They are stored in the `settings` table (admin-only write), and secret values are never returned to the browser — `public_settings()` reports only whether each is set. The portal never sources credentials from anywhere else.

| Connector | Credentials | Endpoint | Maps to |
|---|---|---|---|
| YouTube | Google Cloud API key | `youtube/v3/videos?part=statistics` | reach = views, engagement = likes + comments |
| Instagram | Graph API token | `graph.facebook.com/v21.0/{media}` + `/insights` | reach, engagement = likes + comments + shares + saves |
| DLD | Dubai Pulse key + secret | configurable (`dubai_pulse_url`, default the open DLD transactions dataset) | `dld_transactions` rows; dashboard shows avg price by area and counts by type |

- **Metrics refresh** runs on a schedule (`LYKA_METRICS_MINUTES`, default 60) and on demand per idea (`POST /api/ideas/{id}/refresh`) or for all published ideas (`POST /api/metrics/refresh`). Each refresh writes a `metric_history` row, so performance can be charted over time.
- **DLD sync** runs on a schedule (`LYKA_DLD_HOURS`, default 12) and via `POST /api/dld/sync`. Transactions dedupe on a stable `uid`. The auth style is configurable (bearer / params / header) because it varies by Dubai Pulse account tier.
- **Design note:** parsers (`parse_youtube`, `parse_instagram`, `parse_dld`) are pure functions, separated from the HTTP calls, and are unit-tested with sample payloads. A connector with no credentials records a failed `connector_runs` row with a clear message rather than raising to the user.

## 6b. Image uploads

`POST /api/upload` (projects permission) takes a base64 data URL in JSON (chosen over multipart because Python 3.13+ removed `cgi`). The server validates the file by magic bytes (JPG/PNG/GIF/WebP), caps it at 6 MB, writes it under `data/uploads/` with a random name, and returns `/uploads/<name>`. Files are served read-only with a path-traversal guard; the project form stores the returned path in `image_url`.

### Construction progress photos

`project_events.image_url` (migrated on start) holds an uploaded `/uploads/...` path or an http(s) URL; anything else is rejected. `POST /api/projects/{id}/events/{eid}/ideas` (ideas permission) builds a recommendation from that one dated update (project fields plus the update's title, date, detail and verification, category `construction`). The rules engine gives construction updates progress-specific Reel concepts (then-vs-now, floor counter).

## 6c. AI engines

`ai.engine_name()` picks, in order: **Claude** (`ANTHROPIC_API_KEY` set) → **open-source local model** (`LYKA_AI_BASE_URL` set — any OpenAI-compatible server such as Ollama, called over stdlib `urllib`, with JSON-schema response format) → **rules engine**. Each real-model path falls back to the rules engine on any error and records why on the idea. The UI shows which engine produced each idea.

## 7. Real-time updates
- `app/live.py` is an in-process event bus. Every change calls `live.publish(kind, data)`: `news`, `breaking`, `project`, `calendar`, `idea`, `market` (DLD), `metrics`, `sync` (start, finish, next check) and `sources`. Events get increasing ids and stay in a 500-event ring buffer.
- `/api/stream` (SSE) blocks on the bus and writes each event the moment it is published, with a keep-alive every 15 s for proxies and the tunnel. A browser that reconnects sends `Last-Event-ID` and receives what it missed; if the buffer no longer reaches back, the `hello` event says `gap: true` and the page redraws.
- `/api/poll` is the fallback. Cloudflare quick tunnels, which carry the public workers.dev address, buffer `text/event-stream` and do not support SSE. On `*.workers.dev` and `*.trycloudflare.com` the browser long-polls straight away. Anywhere else it falls back when the stream has not sent `hello` within 6 s. Each poll returns the moment an event is published, so updates still arrive within about a second.
- The browser opens one stream after sign-in. The page on screen redraws in place (scroll position kept) when an event concerns it: dashboard, news item, project, calendar, reports, studio, idea, admin. If the user is typing or has a dialog open, a **Show new updates** pill appears instead. On the news list, new stories show as a pill so the list does not move while reading.
- Breaking news shows a red banner on every page and, if the user allowed it, a desktop notification while the tab is in the background. The tab title counts unseen stories.
- The top bar shows the connection state (Live / Reconnecting), when news was last checked and when the next check runs. Relative times ("5m ago") update every 30 s.
- Schedules (env vars): news every 5 min (`LYKA_SYNC_MINUTES`), social metrics every 15 min (`LYKA_METRICS_MINUTES`), DLD every hour (`LYKA_DLD_HOURS`). **Sync now** runs in the background and returns at once; its progress arrives on the stream.
- Followers: `project` events carry the project's name and community and `news` events list the projects and communities they touch, so the browser can alert people who follow them (toast, plus a desktop notification in a background tab).
- Limit: the news itself still comes from RSS polling, so a story reaches the portal within about 5 minutes of the publisher's feed updating. True push would need publisher webhooks or paid news APIs.

## 8. Data accuracy rules
- Every news item stores its original URL, source name and publication date. The UI shows all three.
- Verification is shown as a coloured badge everywhere: news, projects, history and the calendar.
- News never changes project facts automatically. It can only suggest a status (a `news_signal` entry); a manager applies or dismisses it, and the change is logged with a note, date, source and verification level.
- Seed data is labelled with its provenance ("public reporting up to mid-2026").

## 9. Security
- PBKDF2 password hashing, random 256-bit session tokens, HttpOnly SameSite=Strict cookies, and a 0.5 s delay on failed logins.
- All SQL is parameterised. Column names in dynamic queries come from fixed allow-lists.
- The SPA escapes all server text before rendering. Links accept only `http(s)` URLs.
- Static file serving is confined to `static/` (path traversal falls back to the SPA).
- The server binds to `127.0.0.1` by default. For network use, put it behind HTTPS (a reverse proxy such as Caddy or nginx) and change the default passwords.

## 10. Testing and QA strategy
- **Automated** (`python -m unittest discover tests`, offline, about 2 s): classifier (region, category, verification, substring false positives), RSS and Atom parsing, dedupe similarity, every rules-engine field, ingestion filtering, dedupe and project linking, the auth failure path, the full API flow (dashboard → search → detail → idea → pipeline → project status history → reports → digest), role enforcement for all four roles, the non-JSON POST block, and path traversal.
- **End-to-end** (Playwright, run during development): login, every view loads without console errors, idea generation, shortlist, search, Studio.
- **Live feed check:** `sync_runs.log` and Admin → Sources show per-feed status after every run.
- **Manual QA checklist before release:** spot-check 20 random items for category and verification labels; confirm that seed facts marked reported or unverified are re-verified; check the dashboard on a laptop screen and a 1440-px screen.

## 11. Operations
- Back up `data/lyka.db` with any file backup; WAL mode allows copying while running.
- Scale path: one process handles a management team easily. For many users or multiple servers, move to PostgreSQL, run ingestion as a separate worker, and put the API behind a WSGI/ASGI server.
