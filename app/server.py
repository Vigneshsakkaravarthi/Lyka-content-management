"""HTTP API + static file server (standard library only)."""
import json
import mimetypes
import os
import re
import secrets
import threading
import time
import traceback
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import base64

from . import ai, connectors, db, facts, ingest
from .seed import hash_pw

ROOT = os.path.dirname(os.path.dirname(__file__))
STATIC = os.path.join(ROOT, "static")
UPLOADS = os.environ.get("LYKA_UPLOADS", os.path.join(ROOT, "data", "uploads"))
IMG_MAGIC = {b"\xff\xd8\xff": "jpg", b"\x89PNG": "png", b"GIF8": "gif", b"RIFF": "webp"}
DUBAI = timezone(timedelta(hours=4))
PERMS = {"read": {"ceo", "manager", "content", "viewer"}, "ideas": {"ceo", "manager", "content"},
         "projects": {"ceo", "manager"}, "sync": {"ceo", "manager"}, "admin": {"ceo"}}
STATUSES = ["Vision", "Proposed", "Approved", "Site Prep", "Under Construction", "Topped Out", "Completed",
            "On Hold", "Cancelled", "Redesigned", "Under Review", "Demolished"]
VERIFS = ["confirmed", "reported", "proposal", "rumour", "prediction", "unverified"]
IDEA_STATUSES = ["suggested", "shortlisted", "in_production", "published", "rejected"]
PROJECT_FIELDS = ["name", "aliases", "city", "country", "region", "location", "developer", "architect", "contractor", "category", "status",
                  "height_m", "floors", "value_usd", "announced_on", "start_on", "completion_on", "description", "original_plan",
                  "change_summary", "change_reason", "decision_by", "alternative", "future_outlook", "verification", "image_url"]


class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dubai_day_utc(day, end=False):
    """UTC timestamp for the start (or end) of a Dubai calendar day 'YYYY-MM-DD'; 400 on a bad date."""
    try:
        start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=DUBAI)
    except (TypeError, ValueError):
        raise ApiError(400, "dates must be YYYY-MM-DD")
    return utc(start + timedelta(days=1 if end else 0))


def day_bounds(offset=0):
    """UTC [start, end) for a Dubai-local calendar day."""
    start = datetime.now(DUBAI).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=offset)
    return utc(start), utc(start + timedelta(days=1)), start.date().isoformat()


def fts_query(q):
    toks = re.findall(r"\w+", q)
    return " ".join(f'"{t}"*' for t in toks) if toks else None


NEWS_COLS = "id,title,url,source_name,published_at,summary,region,country,city,category,tags,verification,importance,relevance,is_breaking,future_signal,coverage,project_id"


def news_list(where="1=1", args=(), order="published_at DESC", limit=10):
    return db.rows(f"SELECT {NEWS_COLS} FROM news WHERE dup_of IS NULL AND {where} ORDER BY {order} LIMIT ?", (*args, limit))


def trending(hours=48):
    now = datetime.now(timezone.utc)
    recent = db.rows("SELECT title_norm FROM news WHERE published_at >= ?", (utc(now - timedelta(hours=hours)),))
    base = db.rows("SELECT title_norm FROM news WHERE published_at >= ? AND published_at < ?",
                   (utc(now - timedelta(days=9)), utc(now - timedelta(hours=hours))))
    noise = {"dubai", "uae", "news", "year", "2026", "2027", "first", "says", "million", "billion", "aed", "one", "two", "day", "week"}
    rc = Counter(w for r in recent for w in set((r["title_norm"] or "").split()) if len(w) > 3 and w not in noise and not w.isdigit())
    bc = Counter(w for r in base for w in set((r["title_norm"] or "").split()))
    scale = max(1, len(base)) / max(1, len(recent))
    out = [{"term": w, "mentions": n, "growth": round((n * scale + 1) / (bc[w] + 1), 1)} for w, n in rc.items() if n >= 2]
    return sorted(out, key=lambda x: x["mentions"] * min(x["growth"], 5), reverse=True)[:15]


def dashboard():
    t0, t1, today = day_bounds(0)
    y0, _, _ = day_bounds(-1)
    m0, m1, tomorrow = day_bounds(1)
    now = datetime.now(timezone.utc)
    week = utc(now - timedelta(days=7)); month = utc(now - timedelta(days=30)); d1 = utc(now - timedelta(hours=24))
    count = lambda w, a=(): db.row(f"SELECT COUNT(*) n FROM news WHERE dup_of IS NULL AND {w}", a)["n"]
    by_cat = lambda since: db.rows("SELECT category, COUNT(*) n FROM news WHERE dup_of IS NULL AND published_at>=? GROUP BY category ORDER BY n DESC", (since,))
    return {
        "dates": {"today": today, "tomorrow": tomorrow, "generated_at": utc(now)},
        "counts": {"today": count("published_at>=? AND published_at<?", (t0, t1)), "yesterday": count("published_at>=? AND published_at<?", (y0, t0)),
                   "week": count("published_at>=?", (week,)), "breaking": count("is_breaking=1 AND published_at>=?", (d1,)),
                   "projects": db.row("SELECT COUNT(*) n FROM projects")["n"],
                   "ideas_open": db.row("SELECT COUNT(*) n FROM content_ideas WHERE status IN ('suggested','shortlisted','in_production')")["n"]},
        "breaking": news_list("published_at>=? AND (is_breaking=1 OR importance>=70)", (d1,), "is_breaking DESC, importance DESC", 5),
        "today": news_list("published_at>=? AND published_at<?", (t0, t1), "importance+relevance DESC", 10),
        "yesterday": news_list("published_at>=? AND published_at<?", (y0, t0), "importance+relevance DESC", 6),
        "tomorrow_events": db.rows("SELECT * FROM events WHERE date=?", (tomorrow,)),
        "signals": news_list("future_signal=1 AND published_at>=?", (utc(now - timedelta(hours=72)),), "relevance DESC", 6),
        "upcoming_events": db.rows("SELECT e.*, p.name project_name FROM events e LEFT JOIN projects p ON p.id=e.project_id WHERE date>=? ORDER BY date LIMIT 8", (today,)),
        "project_activity": db.rows("SELECT pe.*, p.name project_name, p.slug, p.status FROM project_events pe JOIN projects p ON p.id=pe.project_id ORDER BY pe.date DESC, pe.id DESC LIMIT 8"),
        "cancellations": news_list("category='cancellation' AND published_at>=?", (month,), "published_at DESC", 6),
        "stalled_projects": db.rows("SELECT id,name,city,country,status,change_summary FROM projects WHERE status IN ('Cancelled','On Hold','Under Review','Redesigned') ORDER BY updated_at DESC LIMIT 6"),
        "dubai": news_list("region='Dubai'", (), "published_at DESC", 6),
        "uae": news_list("region='UAE'", (), "published_at DESC", 6),
        "global": news_list("region IN ('GCC','Global')", (), "published_at DESC", 6),
        "trending": trending(),
        "opportunities": news_list("published_at>=? AND id NOT IN (SELECT news_id FROM content_ideas WHERE news_id IS NOT NULL)",
                                   (utc(now - timedelta(hours=72)),), "relevance DESC, importance DESC", 6),
        "ideas": db.rows("SELECT id,title,engine,score,status,news_id,project_id,created_at FROM content_ideas WHERE status IN ('suggested','shortlisted') ORDER BY score DESC, id DESC LIMIT 6"),
        "summary": {"day": by_cat(d1), "week": by_cat(week), "month": by_cat(month)},
        "last_sync": db.row("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1"),
        "market": connectors.dld_summary(),
    }


PERIODS = {"day": 1, "week": 7, "month": 30, "quarter": 91, "year": 365}


def report(period):
    if period not in PERIODS:
        raise ApiError(400, "period must be one of " + ", ".join(PERIODS))
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=PERIODS[period])
    s = utc(start)
    g = lambda col: db.rows(f"SELECT {col} k, COUNT(*) n FROM news WHERE dup_of IS NULL AND published_at>=? GROUP BY {col} ORDER BY n DESC", (s,))
    ideas = db.row("SELECT COUNT(*) created, SUM(status='published') published, COALESCE(SUM(reach),0) reach, COALESCE(SUM(engagement),0) engagement, "
                   "COALESCE(SUM(leads),0) leads FROM content_ideas WHERE created_at>=?", (s.replace("T", " ").rstrip("Z"),))
    r = {"period": period, "from": s, "to": utc(now),
         "total": db.row("SELECT COUNT(*) n FROM news WHERE dup_of IS NULL AND published_at>=?", (s,))["n"],
         "duplicates_merged": db.row("SELECT COUNT(*) n FROM news WHERE dup_of IS NOT NULL AND published_at>=?", (s,))["n"],
         "by_category": g("category"), "by_region": g("region"), "by_verification": g("verification"),
         "top_stories": news_list("published_at>=?", (s,), "importance+relevance+coverage*5 DESC", 10),
         "project_changes": db.rows("SELECT pe.*, p.name project_name FROM project_events pe JOIN projects p ON p.id=pe.project_id WHERE pe.date>=? ORDER BY pe.date DESC",
                                    (start.date().isoformat(),)),
         "upcoming": db.rows("SELECT * FROM events WHERE date>=? AND date<=? ORDER BY date", (now.date().isoformat(), (now + timedelta(days=PERIODS[period])).date().isoformat())),
         "ideas": ideas, "trending": trending(hours=24 * PERIODS[period]) if period != "day" else trending()}
    return r


def report_text(r):
    lines = [f"Period: last {r['period']} ({r['from'][:10]} to {r['to'][:10]}). {r['total']} unique stories, {r['duplicates_merged']} duplicate reports merged."]
    lines.append("By category: " + ", ".join(f"{x['k']} {x['n']}" for x in r["by_category"]))
    lines.append("By region: " + ", ".join(f"{x['k']} {x['n']}" for x in r["by_region"]))
    lines.append("Top stories:\n" + "\n".join(f"- {x['title']} ({x['source_name']}, {x['published_at'][:10]}, {x['verification']})" for x in r["top_stories"]))
    if r["project_changes"]:
        lines.append("Project changes:\n" + "\n".join(f"- {x['date']} {x['project_name']}: {x['title']}" for x in r["project_changes"][:10]))
    if r["upcoming"]:
        lines.append("Upcoming:\n" + "\n".join(f"- {x['date']} {x['title']} ({x['verification']})" for x in r["upcoming"][:8]))
    i = r["ideas"]
    lines.append(f"Content: {i['created'] or 0} ideas created, {i['published'] or 0} published, reach {i['reach']}, leads {i['leads']}.")
    return "\n".join(lines)


def make_idea(item, news_id, project_id, user, fs=()):
    """Save the instant version (rules + real facts) now; an AI engine, if any, rewrites it in the background."""
    engine, payload, score = ai.recommend(item, fs)
    payload["ai_pending"] = ai.engine_name() != "rules"
    iid = db.exec_("INSERT INTO content_ideas(news_id,project_id,engine,title,payload,score,created_by) VALUES(?,?,?,?,?,?,?)",
                   (news_id, project_id, engine, payload.get("topic_title", "Idea")[:300], json.dumps(payload, ensure_ascii=False), score, user["id"]))
    if payload["ai_pending"]:
        threading.Thread(target=_ai_rewrite, args=(iid, item, list(fs), payload), daemon=True).start()
    return idea(iid)


_AI_LOCK = threading.Lock()  # one rewrite at a time: a local model gains nothing from parallel requests


def _ai_rewrite(iid, item, fs, base):
    with _AI_LOCK:
        try:
            engine, p, score = ai.rewrite(item, fs, base)
            db.exec_("UPDATE content_ideas SET engine=?, payload=?, score=?, title=?, updated_at=datetime('now') WHERE id=?",
                     (engine, json.dumps(p, ensure_ascii=False), score, p.get("topic_title", "Idea")[:300], iid))
        except Exception as e:
            base = {**base, "ai_pending": False, "engine_note": f"AI rewrite failed ({type(e).__name__}: {str(e)[:120]}); showing the rules version with real figures."}
            db.exec_("UPDATE content_ideas SET payload=? WHERE id=?", (json.dumps(base, ensure_ascii=False), iid))


def news_facts(n):
    proj = db.row("SELECT * FROM projects WHERE id=?", (n["project_id"],)) if n["project_id"] else None
    evs = db.rows("SELECT date,title FROM project_events WHERE project_id=? ORDER BY date DESC LIMIT 3", (proj["id"],)) if proj else []
    root = n["dup_of"] or n["id"]
    same = db.rows("SELECT title,url,body,source_name,published_at FROM news WHERE (id=? OR dup_of=?) AND id<>? AND url NOT LIKE '%news.google.com%' LIMIT 3",
                   (root, root, n["id"]))
    related = db.rows("SELECT title,summary,body,url,source_name,published_at FROM news WHERE category=? AND region=? AND id<>? AND dup_of IS NULL "
                      "AND published_at>=datetime('now','-30 days') AND (length(summary)>80 OR length(body)>200) ORDER BY importance DESC LIMIT 3",
                      (n["category"], n["region"], n["id"]))
    return facts.for_news(n, related, proj, evs, connectors.dld_summary(), same)


def project_facts(p):
    evs = db.rows("SELECT date,title FROM project_events WHERE project_id=? ORDER BY date DESC LIMIT 3", (p["id"],))
    return facts.for_project(p, evs, connectors.dld_summary())


def idea(iid):
    i = db.row("SELECT * FROM content_ideas WHERE id=?", (iid,))
    if not i:
        raise ApiError(404, "idea not found")
    i["payload"] = db.jload(i["payload"], {})
    return i


def clean_project(body):
    d = {k: body.get(k) for k in PROJECT_FIELDS if k in body}
    for k in ("height_m", "value_usd"):
        if k in d:
            d[k] = float(d[k]) if d[k] not in (None, "") else None
    if "floors" in d:
        d["floors"] = int(d["floors"]) if d["floors"] not in (None, "") else None
    if d.get("status") and d["status"] not in STATUSES:
        raise ApiError(400, "invalid status")
    if d.get("verification") and d["verification"] not in VERIFS:
        raise ApiError(400, "invalid verification")
    return d


class Handler(BaseHTTPRequestHandler):
    SECURITY_HEADERS = {
        # Only our own script; Google Fonts for the Lyka typefaces; project photos may be external https images.
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                                   "font-src https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self'; "
                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
    }

    def end_headers(self):
        for k, v in self.SECURITY_HEADERS.items():
            self.send_header(k, v)
        super().end_headers()

    server_version = "LykaIntel/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("LYKA_LOG"):
            super().log_message(fmt, *args)

    # ---------- plumbing ----------
    def send_json(self, obj, code=200, headers=None):
        data = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            raise ApiError(413, "body too large")
        if n and "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ApiError(415, "JSON body required")  # also blocks cross-site form posts
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            raise ApiError(400, "invalid JSON")

    def user(self):
        m = re.search(r"(?:^|;\s*)sid=([\w-]+)", self.headers.get("Cookie") or "")
        if not m:
            return None
        return db.row("SELECT u.id,u.email,u.name,u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>datetime('now')", (m.group(1),))

    def need(self, perm):
        u = self.user()
        if not u:
            raise ApiError(401, "login required")
        if u["role"] not in PERMS[perm]:
            raise ApiError(403, f"your role ({u['role']}) cannot do this")
        return u

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PUT(self): self.route("PUT")
    def do_DELETE(self): self.route("DELETE")

    def route(self, method):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if not url.path.startswith("/api/"):
                return self.static(url.path)
            for m, pat, fn in ROUTES:
                if m == method:
                    mt = re.fullmatch(pat, url.path)
                    if mt:
                        res = fn(self, q, *mt.groups())
                        if res is not None:
                            self.send_json(res)
                        return
            raise ApiError(404, "not found")
        except ApiError as e:
            self.send_json({"error": str(e)}, e.code)
        except (ValueError, KeyError) as e:
            self.send_json({"error": f"bad request: {e}"}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self.send_json({"error": "internal error"}, 500)

    def static(self, path):
        if path.startswith("/uploads/"):  # user-uploaded images, served read-only
            full = os.path.realpath(os.path.join(UPLOADS, path[len("/uploads/"):]))
            if not full.startswith(os.path.realpath(UPLOADS)) or not os.path.isfile(full):
                raise ApiError(404, "not found")
            with open(full, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
            return
        path = "/index.html" if path in ("/", "") else path
        full = os.path.realpath(os.path.join(STATIC, path.lstrip("/")))
        if not full.startswith(os.path.realpath(STATIC)) or not os.path.isfile(full):
            full = os.path.join(STATIC, "index.html")  # SPA fallback
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(full)[0] or "application/octet-stream") + ("; charset=utf-8" if full.endswith((".html", ".js", ".css")) else ""))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # ---------- auth ----------
    def login(self, q):
        b = self.body()
        u = db.row("SELECT * FROM users WHERE email=?", ((b.get("email") or "").strip().lower(),))
        # Passwords are trimmed when set and checked: spaces at the ends are copy-paste accidents.
        if not u or hash_pw((b.get("password") or "").strip(), u["salt"])[0] != u["pw_hash"]:
            time.sleep(0.5)
            raise ApiError(401, "wrong email or password")
        tok = secrets.token_urlsafe(32)
        db.exec_("INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,datetime('now','+7 days'))", (tok, u["id"]))
        self.send_json({"id": u["id"], "email": u["email"], "name": u["name"], "role": u["role"]},
                       headers={"Set-Cookie": f"sid={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800"
                                + ("; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else "")})

    def logout(self, q):
        m = re.search(r"sid=([\w-]+)", self.headers.get("Cookie") or "")
        if m:
            db.exec_("DELETE FROM sessions WHERE token=?", (m.group(1),))
        self.send_json({"ok": True}, headers={"Set-Cookie": "sid=; Path=/; Max-Age=0"})

    def me(self, q):
        if q.get("soft") == "1" and not self.user():  # the start-up check: "not signed in" is an answer, not an error
            return {"anonymous": True}
        u = self.need("read")
        return {**u, "perms": [p for p, roles in PERMS.items() if u["role"] in roles], "ai_engine": ai.engine_name(), "ai_label": ai.engine_label(), "connectors": connectors.configured(),
                "statuses": STATUSES, "verifications": VERIFS, "idea_statuses": IDEA_STATUSES}

    # ---------- news ----------
    def news_index(self, q):
        self.need("read")
        where, args = ["1=1"], []
        if q.get("dups") != "1":
            where.append("n.dup_of IS NULL")
        for f in ("region", "category", "verification", "country"):
            if q.get(f):
                where.append(f"n.{f}=?"); args.append(q[f])
        if q.get("tag"):
            where.append("(',' || n.tags || ',') LIKE ?"); args.append(f"%,{q['tag']},%")
        if q.get("project"):
            where.append("n.project_id=?"); args.append(int(q["project"]))
        if q.get("from"):  # dates are Dubai calendar days
            where.append("n.published_at>=?"); args.append(dubai_day_utc(q["from"]))
        if q.get("to"):
            where.append("n.published_at<?"); args.append(dubai_day_utc(q["to"], end=True))
        if q.get("breaking") == "1":
            where.append("n.is_breaking=1")
        join = ""
        if q.get("q") and fts_query(q["q"]):
            join = "JOIN news_fts f ON f.rowid=n.id"
            where.append("news_fts MATCH ?"); args.append(fts_query(q["q"]))
        order = {"relevance": "n.relevance DESC, n.published_at DESC", "importance": "n.importance DESC, n.published_at DESC"}.get(q.get("sort"), "n.published_at DESC")
        page, size = max(1, int(q.get("page", 1))), min(100, max(1, int(q.get("size", 25))))
        w = " AND ".join(where)
        total = db.row(f"SELECT COUNT(*) n FROM news n {join} WHERE {w}", args)["n"]
        cols = ",".join("n." + c for c in NEWS_COLS.split(","))
        items = db.rows(f"SELECT {cols} FROM news n {join} WHERE {w} ORDER BY {order} LIMIT ? OFFSET ?", (*args, size, (page - 1) * size))
        facets = {f: db.rows(f"SELECT {f} k, COUNT(*) n FROM news WHERE dup_of IS NULL AND {f} IS NOT NULL GROUP BY {f} ORDER BY n DESC") for f in ("region", "category", "verification")}
        return {"total": total, "page": page, "size": size, "items": items, "facets": facets}

    def news_detail(self, q, nid):
        self.need("read")
        n = db.row(f"SELECT {NEWS_COLS},dup_of,fetched_at FROM news WHERE id=?", (int(nid),))
        if not n:
            raise ApiError(404, "news not found")
        root = n["dup_of"] or n["id"]
        n["coverage_items"] = db.rows("SELECT id,title,url,source_name,published_at FROM news WHERE (id=? OR dup_of=?) AND id<>? ORDER BY published_at", (root, root, n["id"]))
        n["project"] = db.row("SELECT id,name,status,city,country FROM projects WHERE id=?", (n["project_id"],)) if n["project_id"] else None
        n["ideas"] = [idea(i["id"]) for i in db.rows("SELECT id FROM content_ideas WHERE news_id=? ORDER BY id DESC", (n["id"],))]
        n["related"] = news_list("category=? AND region=? AND id<>?", (n["category"], n["region"], n["id"]), "published_at DESC", 5)
        return n

    def news_idea(self, q, nid):
        u = self.need("ideas")
        n = db.row("SELECT * FROM news WHERE id=?", (int(nid),))
        if not n:
            raise ApiError(404, "news not found")
        return make_idea(n, n["id"], n["project_id"], u, news_facts(n))

    # ---------- projects ----------
    def projects_index(self, q):
        self.need("read")
        where, args = ["1=1"], []
        for f in ("country", "city", "status", "category", "region", "verification"):
            if q.get(f):
                where.append(f"{f}=?"); args.append(q[f])
        if q.get("q"):
            where.append("(name LIKE ? OR aliases LIKE ? OR developer LIKE ? OR city LIKE ? OR description LIKE ?)"); args += [f"%{q['q']}%"] * 5
        order = {"height": "COALESCE(height_m,0) DESC", "name": "name", "completion": "completion_on DESC"}.get(q.get("sort"), "updated_at DESC")
        items = db.rows(f"SELECT id,slug,name,city,country,region,developer,category,status,height_m,floors,value_usd,announced_on,completion_on,verification,"
                        f"(SELECT COUNT(*) FROM news WHERE project_id=projects.id) news_count FROM projects WHERE {' AND '.join(where)} ORDER BY {order}", args)
        facets = {f: db.rows(f"SELECT {f} k, COUNT(*) n FROM projects WHERE {f} IS NOT NULL AND {f}<>'' GROUP BY {f} ORDER BY n DESC") for f in ("country", "status", "category", "region", "verification")}
        return {"items": items, "facets": facets, "statuses": STATUSES}

    def project_detail(self, q, pid):
        self.need("read")
        p = db.row("SELECT * FROM projects WHERE id=?", (int(pid),))
        if not p:
            raise ApiError(404, "project not found")
        p["sources"] = db.jload(p["sources"], [])
        p["events"] = db.rows("SELECT * FROM project_events WHERE project_id=? ORDER BY date DESC, id DESC", (p["id"],))
        p["news"] = news_list("project_id=?", (p["id"],), "published_at DESC", 20)
        p["calendar"] = db.rows("SELECT * FROM events WHERE project_id=? ORDER BY date", (p["id"],))
        p["ideas"] = [idea(i["id"]) for i in db.rows("SELECT id FROM content_ideas WHERE project_id=? AND news_id IS NULL ORDER BY id DESC", (p["id"],))]
        return p

    def project_create(self, q):
        u = self.need("projects")
        d = clean_project(self.body())
        if not d.get("name"):
            raise ApiError(400, "name is required")
        slug = re.sub(r"[^a-z0-9]+", "-", d["name"].lower()).strip("-") + "-" + secrets.token_hex(2)
        d.setdefault("status", "Proposed")
        pid = db.exec_(f"INSERT INTO projects(slug,{','.join(d)}) VALUES(?,{','.join('?' * len(d))})", (slug, *d.values()))
        db.exec_("INSERT INTO project_events(project_id,date,type,title,verification,created_by) VALUES(?,?,?,?,?,?)",
                 (pid, datetime.now(DUBAI).date().isoformat(), "update", f"Project record created ({d['status']})", d.get("verification") or "reported", u["id"]))
        return self.project_detail(q, pid)

    def project_update(self, q, pid):
        u = self.need("projects")
        old = db.row("SELECT * FROM projects WHERE id=?", (int(pid),))
        if not old:
            raise ApiError(404, "project not found")
        b = self.body()
        d = clean_project(b)
        if d:
            db.exec_(f"UPDATE projects SET {','.join(k + '=?' for k in d)}, updated_at=datetime('now') WHERE id=?", (*d.values(), old["id"]))
        if d.get("status") and d["status"] != old["status"]:  # status history is automatic
            typ = {"Cancelled": "cancelled", "On Hold": "on_hold", "Completed": "completed", "Topped Out": "topped_out", "Redesigned": "redesign",
                   "Under Construction": "construction_start" if old["status"] in ("Proposed", "Approved", "Site Prep", "Vision") else "resumed"}.get(d["status"], "status_change")
            db.exec_("INSERT INTO project_events(project_id,date,type,title,detail,source_url,verification,created_by) VALUES(?,?,?,?,?,?,?,?)",
                     (old["id"], b.get("change_date") or datetime.now(DUBAI).date().isoformat(), typ, f"Status changed: {old['status']} → {d['status']}",
                      b.get("change_note") or d.get("change_reason"), b.get("change_source"), d.get("verification") or old["verification"], u["id"]))
        return self.project_detail(q, pid)

    def project_event(self, q, pid):
        u = self.need("projects")
        b = self.body()
        if not db.row("SELECT 1 FROM projects WHERE id=?", (int(pid),)):
            raise ApiError(404, "project not found")
        if not b.get("title") or not b.get("date"):
            raise ApiError(400, "date and title are required")
        if b.get("verification", "reported") not in VERIFS:
            raise ApiError(400, "invalid verification")
        img = b.get("image_url")
        if img and not (img.startswith("/uploads/") or img.startswith("http://") or img.startswith("https://")):
            raise ApiError(400, "image_url must be an uploaded path or an http(s) URL")
        db.exec_("INSERT INTO project_events(project_id,date,type,title,detail,source_url,verification,image_url,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                 (int(pid), b["date"], b.get("type") or "update", b["title"], b.get("detail"), b.get("source_url"), b.get("verification", "reported"), img, u["id"]))
        db.exec_("UPDATE projects SET updated_at=datetime('now') WHERE id=?", (int(pid),))
        return self.project_detail(q, pid)

    def project_idea(self, q, pid):
        u = self.need("ideas")
        p = db.row("SELECT * FROM projects WHERE id=?", (int(pid),))
        if not p:
            raise ApiError(404, "project not found")
        return make_idea({**p, "title": p["name"]}, None, p["id"], u, project_facts(p))

    def event_idea(self, q, pid, eid):
        """Content ideas for one dated update (e.g. a construction-progress photo)."""
        u = self.need("ideas")
        p = db.row("SELECT * FROM projects WHERE id=?", (int(pid),))
        e = db.row("SELECT * FROM project_events WHERE id=? AND project_id=?", (int(eid), int(pid)))
        if not p or not e:
            raise ApiError(404, "project or update not found")
        item = {**p, "title": f"{p['name']} — {e['title']} ({e['date']})",
                "summary": e.get("detail") or e["title"], "category": "construction",
                "verification": e.get("verification") or p.get("verification")}
        fs = [{"fact": f"{e['date']}: {e['title']}." + (f" {e['detail']}" if e.get("detail") else ""), "source": "Portal project timeline",
               "url": e.get("source_url") or "", "date": e["date"], "kind": "project"}] + facts.for_project(p, dld=connectors.dld_summary())
        return make_idea(item, None, p["id"], u, fs)

    # ---------- calendar ----------
    def events_index(self, q):
        self.need("read")
        frm = q.get("from") or datetime.now(DUBAI).date().isoformat()
        to = q.get("to") or "9999-12-31"
        return {"items": db.rows("SELECT e.*, p.name project_name FROM events e LEFT JOIN projects p ON p.id=e.project_id WHERE date>=? AND date<=? ORDER BY date", (frm, to)),
                "completions": db.rows("SELECT id,name,city,country,status,completion_on FROM projects WHERE completion_on>=? AND status NOT IN ('Completed','Cancelled') ORDER BY completion_on", (frm[:4],)),
                "signals": news_list("future_signal=1", (), "published_at DESC", 15)}

    def event_create(self, q):
        self.need("projects")
        b = self.body()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", b.get("date") or "") or not b.get("title"):
            raise ApiError(400, "date (YYYY-MM-DD) and title are required")
        if b.get("verification", "reported") not in VERIFS:
            raise ApiError(400, "invalid verification")
        eid = db.exec_("INSERT INTO events(date,title,category,city,country,description,source_url,verification,project_id) VALUES(?,?,?,?,?,?,?,?,?)",
                       (b["date"], b["title"], b.get("category"), b.get("city"), b.get("country"), b.get("description"), b.get("source_url"),
                        b.get("verification", "reported"), b.get("project_id") or None))
        return db.row("SELECT * FROM events WHERE id=?", (eid,))

    def event_delete(self, q, eid):
        self.need("projects")
        db.exec_("DELETE FROM events WHERE id=?", (int(eid),))
        return {"ok": True}

    # ---------- content studio ----------
    def ideas_index(self, q):
        self.need("read")
        where, args = ["1=1"], []
        if q.get("status"):
            where.append("i.status=?"); args.append(q["status"])
        items = db.rows(f"SELECT i.id,i.title,i.engine,i.score,i.status,i.assignee,i.platform,i.published_url,i.reach,i.engagement,i.leads,i.news_id,i.project_id,i.created_at,i.updated_at,"
                        f"n.title news_title, p.name project_name FROM content_ideas i LEFT JOIN news n ON n.id=i.news_id LEFT JOIN projects p ON p.id=i.project_id "
                        f"WHERE {' AND '.join(where)} ORDER BY i.score DESC, i.id DESC", args)
        totals = db.row("SELECT COUNT(*) n, COALESCE(SUM(reach),0) reach, COALESCE(SUM(engagement),0) engagement, COALESCE(SUM(leads),0) leads FROM content_ideas")
        return {"items": items, "totals": totals, "statuses": IDEA_STATUSES}

    def idea_detail(self, q, iid):
        self.need("read")
        i = idea(int(iid))
        i["metric_history"] = db.rows("SELECT date,reach,engagement,source FROM metric_history WHERE idea_id=? ORDER BY id DESC LIMIT 30", (int(iid),))
        return i

    def idea_refresh(self, q, iid):
        self.need("ideas")
        i = idea(int(iid))
        try:
            return {"ok": True, **connectors.refresh_one(i)}
        except Exception as e:
            raise ApiError(400, str(e))

    def idea_regenerate(self, q, iid):
        """Rebuild an idea's content with today's real figures (and AI, if available). Workflow fields are kept."""
        self.need("ideas")
        i = idea(iid)
        if i["news_id"]:
            item = db.row("SELECT * FROM news WHERE id=?", (i["news_id"],))
            fs = news_facts(item)
        elif i["project_id"]:
            p = db.row("SELECT * FROM projects WHERE id=?", (i["project_id"],))
            item, fs = {**p, "title": p["name"]}, project_facts(p)
        else:
            raise ApiError(400, "idea has no source to regenerate from")
        engine, payload, score = ai.recommend(item, fs)
        payload["ai_pending"] = ai.engine_name() != "rules"
        db.exec_("UPDATE content_ideas SET engine=?, payload=?, score=?, title=?, updated_at=datetime('now') WHERE id=?",
                 (engine, json.dumps(payload, ensure_ascii=False), score, payload.get("topic_title", "Idea")[:300], int(iid)))
        if payload["ai_pending"]:
            threading.Thread(target=_ai_rewrite, args=(int(iid), item, fs, payload), daemon=True).start()
        return idea(iid)

    def idea_update(self, q, iid):
        self.need("ideas")
        idea(int(iid))
        b = self.body()
        d = {k: b[k] for k in ("status", "assignee", "notes", "platform", "published_url", "reach", "engagement", "leads") if k in b}
        if "status" in d and d["status"] not in IDEA_STATUSES:
            raise ApiError(400, "invalid status")
        for k in ("reach", "engagement", "leads"):
            if k in d:
                d[k] = max(0, int(d[k] or 0))
        if d:
            db.exec_(f"UPDATE content_ideas SET {','.join(k + '=?' for k in d)}, updated_at=datetime('now') WHERE id=?", (*d.values(), int(iid)))
        return idea(int(iid))

    # ---------- reports ----------
    def reports(self, q):
        self.need("read")
        return report(q.get("period", "week"))

    def digest(self, q):
        self.need("read")
        r = report(q.get("period", "week"))
        engine, text = ai.digest(f"the last {r['period']}", report_text(r))
        return {"engine": engine, "text": text}

    def trending_ep(self, q):
        self.need("read")
        return {"items": trending(int(q.get("hours", 48)))}

    # ---------- admin ----------
    def sources_index(self, q):
        self.need("read")
        return {"items": db.rows("SELECT s.*, (SELECT COUNT(*) FROM news WHERE source_id=s.id) items FROM sources s ORDER BY region, name")}

    def source_create(self, q):
        self.need("admin")
        b = self.body()
        if not re.match(r"https?://", b.get("url") or "") or not b.get("name"):
            raise ApiError(400, "name and http(s) url are required")
        if b.get("tier", "major") not in ("official", "major", "trade", "aggregator"):
            raise ApiError(400, "invalid tier")
        db.exec_("INSERT INTO sources(name,url,region,tier) VALUES(?,?,?,?)", (b["name"], b["url"], b.get("region") or "Global", b.get("tier", "major")))
        return self.sources_index(q)

    def source_update(self, q, sid):
        self.need("admin")
        b = self.body()
        if "active" in b:
            db.exec_("UPDATE sources SET active=? WHERE id=?", (1 if b["active"] else 0, int(sid)))
        return self.sources_index(q)

    def sync_now(self, q):
        self.need("sync")
        return ingest.sync_all()

    def sync_runs(self, q):
        self.need("read")
        return {"items": db.rows("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 20")}

    def users_index(self, q):
        self.need("admin")
        return {"items": db.rows("SELECT id,email,name,role,created_at FROM users ORDER BY id")}

    def user_create(self, q):
        self.need("admin")
        b = self.body()
        b["password"] = (b.get("password") or "").strip()
        if b.get("role") not in PERMS["read"] or not b.get("email") or len(b["password"]) < 8:
            raise ApiError(400, "email, role and a password of at least 8 characters are required")
        h, s = hash_pw(b["password"])
        try:
            db.exec_("INSERT INTO users(email,name,role,pw_hash,salt) VALUES(?,?,?,?,?)", (b["email"].strip().lower(), b.get("name") or b["email"], b["role"], h, s))
        except Exception:
            raise ApiError(409, "email already exists")
        return self.users_index(q)

    def user_update(self, q, uid):
        me = self.need("admin")
        b = self.body()
        if "role" in b:
            if b["role"] not in PERMS["read"]:
                raise ApiError(400, "invalid role")
            if int(uid) == me["id"] and b["role"] != "ceo":
                raise ApiError(400, "you cannot remove your own admin role")
            db.exec_("UPDATE users SET role=? WHERE id=?", (b["role"], int(uid)))
        if (b.get("password") or "").strip():
            b["password"] = b["password"].strip()
            if len(b["password"]) < 8:
                raise ApiError(400, "password must be at least 8 characters")
            h, s = hash_pw(b["password"])
            db.exec_("UPDATE users SET pw_hash=?, salt=? WHERE id=?", (h, s, int(uid)))
            db.exec_("DELETE FROM sessions WHERE user_id=?", (int(uid),))
        return self.users_index(q)

    # ---------- uploads ----------
    def upload(self, q):
        self.need("projects")
        b = self.body()
        raw = (b.get("data") or "").split(",")[-1]  # strip a data: URL prefix if present
        try:
            blob = base64.b64decode(raw, validate=True)
        except Exception:
            raise ApiError(400, "data must be base64")
        if len(blob) > 6_000_000:
            raise ApiError(413, "image too large (max 6 MB)")
        ext = next((e for magic, e in IMG_MAGIC.items() if blob.startswith(magic)), None)
        if not ext:
            raise ApiError(415, "file is not a JPG, PNG, GIF or WebP image")
        os.makedirs(UPLOADS, exist_ok=True)
        name = f"{secrets.token_hex(8)}.{ext}"
        with open(os.path.join(UPLOADS, name), "wb") as f:
            f.write(blob)
        return {"url": "/uploads/" + name}

    # ---------- connectors ----------
    def settings_index(self, q):
        self.need("admin")
        return {"items": connectors.public_settings(), "configured": connectors.configured()}

    def settings_update(self, q):
        self.need("admin")
        b = self.body()
        allowed = {k for k, _, _ in connectors.SETTING_DEFS}
        for k, v in b.items():
            if k in allowed and v is not None:
                connectors.set_(k, str(v))  # blank clears a value
        return self.settings_index(q)

    def metrics_refresh(self, q):
        self.need("ideas")
        return connectors.refresh_metrics()

    def dld_index(self, q):
        self.need("read")
        return connectors.dld_summary()

    def dld_sync(self, q):
        self.need("sync")
        return connectors.sync_dld()

    def stream(self, q):
        """Server-sent events: tells open dashboards when a sync stored new stories."""
        self.need("read")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        seen = ingest.listeners_version["v"]
        try:
            for _ in range(360):  # ~1 hour, then the browser reconnects
                v = ingest.listeners_version["v"]
                msg = f"event: news\ndata: {v}\n\n" if v != seen else ": keepalive\n\n"
                seen = v
                self.wfile.write(msg.encode()); self.wfile.flush()
                time.sleep(10)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


ROUTES = [
    ("POST", r"/api/login", Handler.login), ("POST", r"/api/logout", Handler.logout), ("GET", r"/api/me", Handler.me),
    ("GET", r"/api/dashboard", lambda h, q: (h.need("read"), dashboard())[1]),
    ("GET", r"/api/news", Handler.news_index), ("GET", r"/api/news/(\d+)", Handler.news_detail), ("POST", r"/api/news/(\d+)/ideas", Handler.news_idea),
    ("GET", r"/api/projects", Handler.projects_index), ("POST", r"/api/projects", Handler.project_create),
    ("GET", r"/api/projects/(\d+)", Handler.project_detail), ("PUT", r"/api/projects/(\d+)", Handler.project_update),
    ("POST", r"/api/projects/(\d+)/events", Handler.project_event), ("POST", r"/api/projects/(\d+)/ideas", Handler.project_idea),
    ("POST", r"/api/projects/(\d+)/events/(\d+)/ideas", Handler.event_idea),
    ("GET", r"/api/events", Handler.events_index), ("POST", r"/api/events", Handler.event_create), ("DELETE", r"/api/events/(\d+)", Handler.event_delete),
    ("GET", r"/api/ideas", Handler.ideas_index), ("GET", r"/api/ideas/(\d+)", Handler.idea_detail), ("PUT", r"/api/ideas/(\d+)", Handler.idea_update),
    ("POST", r"/api/ideas/(\d+)/regenerate", Handler.idea_regenerate),
    ("GET", r"/api/reports", Handler.reports), ("POST", r"/api/reports/digest", Handler.digest), ("GET", r"/api/trending", Handler.trending_ep),
    ("GET", r"/api/sources", Handler.sources_index), ("POST", r"/api/sources", Handler.source_create), ("PUT", r"/api/sources/(\d+)", Handler.source_update),
    ("POST", r"/api/sync", Handler.sync_now), ("GET", r"/api/sync/runs", Handler.sync_runs),
    ("GET", r"/api/users", Handler.users_index), ("POST", r"/api/users", Handler.user_create), ("PUT", r"/api/users/(\d+)", Handler.user_update),
    ("POST", r"/api/upload", Handler.upload),
    ("GET", r"/api/settings", Handler.settings_index), ("PUT", r"/api/settings", Handler.settings_update),
    ("POST", r"/api/ideas/(\d+)/refresh", Handler.idea_refresh), ("POST", r"/api/metrics/refresh", Handler.metrics_refresh),
    ("GET", r"/api/dld", Handler.dld_index), ("POST", r"/api/dld/sync", Handler.dld_sync),
    ("GET", r"/api/stream", Handler.stream),
]


def serve(host, port):
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd
