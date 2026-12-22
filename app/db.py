"""SQLite storage: schema, connection helper, row utilities."""
import json
import os
import sqlite3
import threading

DB_PATH = os.environ.get("LYKA_DB", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "lyka.db"))
_local = threading.local()

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('ceo','manager','content','viewer')),
  pw_hash TEXT NOT NULL, salt TEXT NOT NULL, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT UNIQUE NOT NULL,
  region TEXT DEFAULT 'Global', tier TEXT DEFAULT 'major' CHECK(tier IN ('official','major','trade','aggregator')),
  active INTEGER DEFAULT 1, last_fetched TEXT, last_status TEXT);
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, aliases TEXT DEFAULT '',
  city TEXT, country TEXT, region TEXT, location TEXT, developer TEXT, architect TEXT, contractor TEXT,
  category TEXT, status TEXT NOT NULL DEFAULT 'Proposed', height_m REAL, floors INTEGER, value_usd REAL,
  announced_on TEXT, start_on TEXT, completion_on TEXT, description TEXT,
  original_plan TEXT, change_summary TEXT, change_reason TEXT, decision_by TEXT, alternative TEXT,
  future_outlook TEXT, verification TEXT DEFAULT 'reported', image_url TEXT, sources TEXT DEFAULT '[]',
  updated_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS project_events(
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  date TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, detail TEXT, source_url TEXT,
  verification TEXT DEFAULT 'reported', created_by INTEGER, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS news(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, url TEXT UNIQUE NOT NULL, title_norm TEXT,
  source_id INTEGER REFERENCES sources(id), source_name TEXT, published_at TEXT, fetched_at TEXT DEFAULT (datetime('now')),
  summary TEXT, region TEXT, country TEXT, city TEXT, category TEXT, tags TEXT DEFAULT '',
  verification TEXT DEFAULT 'unverified', importance INTEGER DEFAULT 0, relevance INTEGER DEFAULT 0,
  is_breaking INTEGER DEFAULT 0, future_signal INTEGER DEFAULT 0, dup_of INTEGER REFERENCES news(id),
  coverage INTEGER DEFAULT 1, project_id INTEGER REFERENCES projects(id));
CREATE INDEX IF NOT EXISTS ix_news_pub ON news(published_at DESC);
CREATE INDEX IF NOT EXISTS ix_news_dup ON news(dup_of);
CREATE VIRTUAL TABLE IF NOT EXISTS news_fts USING fts5(title, summary, tags, content='news', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS news_ai AFTER INSERT ON news BEGIN
  INSERT INTO news_fts(rowid,title,summary,tags) VALUES (new.id,new.title,new.summary,new.tags); END;
CREATE TRIGGER IF NOT EXISTS news_ad AFTER DELETE ON news BEGIN
  INSERT INTO news_fts(news_fts,rowid,title,summary,tags) VALUES('delete',old.id,old.title,old.summary,old.tags); END;
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, title TEXT NOT NULL, category TEXT, city TEXT, country TEXT,
  description TEXT, source_url TEXT, verification TEXT DEFAULT 'reported', project_id INTEGER REFERENCES projects(id));
CREATE TABLE IF NOT EXISTS content_ideas(
  id INTEGER PRIMARY KEY, news_id INTEGER REFERENCES news(id), project_id INTEGER REFERENCES projects(id),
  engine TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL, score INTEGER DEFAULT 0,
  status TEXT DEFAULT 'suggested' CHECK(status IN ('suggested','shortlisted','in_production','published','rejected')),
  assignee TEXT, notes TEXT, platform TEXT, published_url TEXT,
  reach INTEGER DEFAULT 0, engagement INTEGER DEFAULT 0, leads INTEGER DEFAULT 0,
  created_by INTEGER, created_at TEXT DEFAULT (datetime('now')), updated_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sync_runs(
  id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, sources INTEGER DEFAULT 0, fetched INTEGER DEFAULT 0,
  inserted INTEGER DEFAULT 0, duplicates INTEGER DEFAULT 0, errors INTEGER DEFAULT 0, log TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT, updated_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS dld_transactions(
  id INTEGER PRIMARY KEY, uid TEXT UNIQUE, txn_date TEXT, area TEXT, property_type TEXT, rooms TEXT,
  procedure TEXT, usage TEXT, amount REAL, area_sqm REAL, fetched_at TEXT DEFAULT (datetime('now')));
CREATE INDEX IF NOT EXISTS ix_dld_date ON dld_transactions(txn_date DESC);
CREATE TABLE IF NOT EXISTS metric_history(
  id INTEGER PRIMARY KEY, idea_id INTEGER REFERENCES content_ideas(id) ON DELETE CASCADE,
  date TEXT DEFAULT (datetime('now')), reach INTEGER, engagement INTEGER, source TEXT);
CREATE TABLE IF NOT EXISTS connector_runs(
  id INTEGER PRIMARY KEY, kind TEXT, started_at TEXT, finished_at TEXT, ok INTEGER, detail TEXT);
"""

# Columns added after v1 shipped; applied on every start, ignored once present.
MIGRATIONS = [
    "ALTER TABLE content_ideas ADD COLUMN metric_platform TEXT",
    "ALTER TABLE content_ideas ADD COLUMN metric_ref TEXT",
    "ALTER TABLE content_ideas ADD COLUMN metrics_updated_at TEXT",
    "ALTER TABLE project_events ADD COLUMN image_url TEXT",
    "ALTER TABLE news ADD COLUMN body TEXT",
    "ALTER TABLE dld_transactions ADD COLUMN grp TEXT",  # Sales | Mortgage | Gifts (DLD open-data gateway)
    "ALTER TABLE dld_transactions ADD COLUMN offplan INTEGER",
    "ALTER TABLE dld_transactions ADD COLUMN project TEXT",  # full article text when the feed carries it (content:encoded)
    "ALTER TABLE project_events ADD COLUMN suggested_status TEXT",  # status a news headline suggests; a person confirms it
    "ALTER TABLE events ADD COLUMN news_id INTEGER REFERENCES news(id)",  # calendar entries detected automatically in a story
    "CREATE INDEX IF NOT EXISTS ix_events_news ON events(news_id)",
    # SkyscraperCity-style structure: community (district), use type, floor counter, team status reports, follows, leads.
    "ALTER TABLE projects ADD COLUMN district TEXT",
    "ALTER TABLE projects ADD COLUMN use_type TEXT",  # Res | Com | Mixed-Use | Hotel | Infrastructure | Masterplan | Civic
    "ALTER TABLE projects ADD COLUMN floors_built INTEGER",  # floor counter: highest floor reached so far
    "ALTER TABLE project_events ADD COLUMN floor INTEGER",  # floor reached at this update ("now at 42 of 80 floors")
    "ALTER TABLE project_events ADD COLUMN reported_by INTEGER REFERENCES users(id)",  # a team member's status report
    "ALTER TABLE news ADD COLUMN district TEXT",
    "CREATE INDEX IF NOT EXISTS ix_news_district ON news(district)",
    "ALTER TABLE events ADD COLUMN created_at TEXT",
    """CREATE TABLE IF NOT EXISTS follows(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind TEXT NOT NULL CHECK(kind IN ('project','district')),
       ref TEXT NOT NULL, created_at TEXT DEFAULT (datetime('now')), PRIMARY KEY(user_id, kind, ref))""",
    """CREATE TABLE IF NOT EXISTS project_leads(id INTEGER PRIMARY KEY, news_id INTEGER UNIQUE REFERENCES news(id), title TEXT, height_m REAL, floors INTEGER,
       city TEXT, country TEXT, region TEXT, district TEXT, status_guess TEXT, use_guess TEXT, state TEXT DEFAULT 'open' CHECK(state IN ('open','created','dismissed')),
       project_id INTEGER REFERENCES projects(id), created_at TEXT DEFAULT (datetime('now')))""",
    # Some feeds occasionally emit a doubled link ("https://site.comhttps://site.com/story"); keep the real one.
    "UPDATE OR IGNORE news SET url=substr(url, instr(substr(url,9),'http')+8) WHERE instr(substr(url,9),'http')>0 AND url LIKE 'http%'",
]


def conn():
    """One connection per thread (sqlite objects can't cross threads)."""
    c = getattr(_local, "c", None)
    if c is None:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        _local.c = c
    return c


def init():
    c = conn()
    c.executescript(SCHEMA)
    for m in MIGRATIONS:
        try:
            c.execute(m)
        except sqlite3.OperationalError:
            pass  # duplicate column: already migrated
    c.commit()


def rows(sql, args=()):
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def row(sql, args=()):
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def exec_(sql, args=()):
    c = conn()
    cur = c.execute(sql, args)
    c.commit()
    return cur.lastrowid


def jload(s, default=None):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default
