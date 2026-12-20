# TRD: Lyka Reality Intelligence Portal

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
| `static/` | `index.html`, `styles.css`, `app.js` (hash-routed SPA) |
| `app/connectors.py` | Real-time external data: social metrics (YouTube, Instagram), DLD transactions, settings/secrets store, schedulers |
| `tests/test_portal.py` | Unit and API integration tests |

## 2. Database (SQLite)

| Table | Key columns | Notes |
|---|---|---|
| `users` | email, name, role ∈ {ceo, manager, content, viewer}, pw_hash, salt | PBKDF2-SHA256, 200k iterations |
| `sessions` | token, user_id, expires_at | 7-day HttpOnly cookie |
| `sources` | name, url, region, tier ∈ {official, major, trade, aggregator}, active, last_status | Tier sets the default verification level |
| `news` | title, url (unique), title_norm, source_name, published_at (UTC ISO), summary, region, country, city, category, tags, verification, importance, relevance, is_breaking, future_signal, dup_of, coverage, project_id | `dup_of` points to the first report of the story |
| `news_fts` | FTS5 over title, summary, tags | Kept in sync by triggers |
| `projects` | slug, name, aliases, location fields, developer, architect, contractor, category, status, height_m, floors, value_usd, dates, description, original_plan, change_summary, change_reason, decision_by, alternative, future_outlook, verification, image_url, sources | |
| `project_events` | project_id, date, type, title, detail, source_url, verification, created_by | Project history. Status changes are added automatically |
| `events` | date, title, category, city, country, description, source_url, verification, project_id | Calendar |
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
| GET `/stream` | read | Server-sent events: `news` whenever a sync stores new items |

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
11. **Record** a `sync_runs` row with a per-feed log. If new items arrived, bump the SSE version.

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
- Server-sent events on `/api/stream`. The server checks a version counter every 10 s and sends a keep-alive otherwise. The browser shows a "New stories arrived" toast and refreshes the dashboard.
- The source is RSS polling (every 30 min by default). True push would need publisher webhooks or paid news APIs (v2).

## 8. Data accuracy rules
- Every news item stores its original URL, source name and publication date. The UI shows all three.
- Verification is shown as a coloured badge everywhere: news, projects, history and the calendar.
- News never changes project facts automatically. A manager edits the project, and the change is logged with a note, date, source and verification level.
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
