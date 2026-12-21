"""QA sweep against a RUNNING portal: every filter value, sort, pagination, bad input and role rule.

Run:  python tests/qa_live.py http://127.0.0.1:8765 ceo@lyka.local <password> [viewer-email viewer-password]
Read-only: it never creates, edits or deletes data. Exits non-zero if any check fails.
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE, EMAIL, PW = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
VIEWER = sys.argv[4:6]
DUBAI = timezone(timedelta(hours=4))
fails, passes = [], 0


def call(path, body=None, ck=None, method=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 LykaQA", **({"Cookie": ck} if ck else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw or b"null"), r.headers
            except ValueError:
                return r.status, raw[:200], r.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"null"), e.headers
        except ValueError:
            return e.code, raw[:200], e.headers


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
    else:
        fails.append(f"{name}: {detail}")
        print("FAIL", name, detail)


def login(email, pw):
    code, _, h = call("/api/login", {"email": email, "password": pw})
    assert code == 200, f"login failed for {email}: {code}"
    return h["Set-Cookie"].split(";")[0]


def qs(**kw):
    return urllib.parse.urlencode({k: v for k, v in kw.items() if v is not None})


def dubai_date(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(DUBAI).date().isoformat()


ck = login(EMAIL, PW)

# ---------------- news ----------------
code, base, _ = call("/api/news?size=100", ck=ck)
check("news list", code == 200 and base["total"] > 0, code)
for facet in ("region", "category", "verification"):
    for f in base["facets"][facet]:
        code, d, _ = call(f"/api/news?{qs(**{facet: f['k'], 'size': 100})}", ck=ck)
        check(f"news {facet}={f['k']} status", code == 200, code)
        check(f"news {facet}={f['k']} items match", all(i[facet] == f["k"] for i in d["items"]), [i[facet] for i in d["items"]][:5])
        check(f"news {facet}={f['k']} total = facet count", d["total"] == f["n"], f"total {d['total']} vs facet {f['n']}")
for tag in ("off-plan", "ready", "luxury", "commercial", "residential", "hospitality", "golden-visa", "mortgage"):
    code, d, _ = call(f"/api/news?tag={tag}&size=100", ck=ck)
    check(f"news tag={tag}", code == 200 and all(tag in (i["tags"] or "").split(",") for i in d["items"]), code)
code, d, _ = call("/api/news?breaking=1&size=100", ck=ck)
check("news breaking only", code == 200 and all(i["is_breaking"] == 1 for i in d["items"]), code)
for sort, key in (("relevance", "relevance"), ("importance", "importance")):
    code, d, _ = call(f"/api/news?sort={sort}&size=100", ck=ck)
    vals = [i[key] for i in d["items"]]
    check(f"news sort={sort}", vals == sorted(vals, reverse=True), vals[:10])
code, d, _ = call("/api/news?size=100", ck=ck)
dates = [i["published_at"] for i in d["items"]]
check("news default sort newest first", dates == sorted(dates, reverse=True), dates[:3])
# date filters are Dubai calendar days (the CEO works in Dubai time)
today = datetime.now(DUBAI).date()
for days in (0, 1, 7):
    day = (today - timedelta(days=days)).isoformat()
    code, d, _ = call(f"/api/news?from={day}&to={day}&size=100", ck=ck)
    check(f"news from=to={day} status", code == 200, code)
    bad = [i["published_at"] for i in d["items"] if dubai_date(i["published_at"]) != day]
    check(f"news from=to={day} only that Dubai day", not bad, bad[:3])
wk = (today - timedelta(days=7)).isoformat()
code, d, _ = call(f"/api/news?from={wk}&size=100", ck=ck)
check("news from=last week", code == 200 and all(dubai_date(i["published_at"]) >= wk for i in d["items"]), code)
code, d, _ = call("/api/news?from=not-a-date", ck=ck)
check("news bad date -> 400", code == 400, code)
# search
for term in ("Dubai", "off-plan", "Emaar", "tower"):
    code, d, _ = call(f"/api/news?{qs(q=term, size=100)}", ck=ck)
    words = [w.lower() for w in term.replace("-", " ").split()]
    miss = [i["title"][:60] for i in d["items"] if not all(w in (i["title"] + " " + (i["summary"] or "")).lower() for w in words)]
    check(f"news search '{term}' status", code == 200, code)
    check(f"news search '{term}' results contain the words", len(miss) <= max(1, len(d["items"]) // 5), miss[:3])
code, d, _ = call("/api/news?q=%22%29%28*%5E", ck=ck)
check("news search with symbols doesn't crash", code == 200, code)
# combined filters
code, d, _ = call("/api/news?region=Dubai&category=launch&sort=relevance&size=100", ck=ck)
check("news combined filters", code == 200 and all(i["region"] == "Dubai" and i["category"] == "launch" for i in d["items"]), code)
# pagination
code, p1, _ = call("/api/news?size=10&page=1", ck=ck)
code2, p2, _ = call("/api/news?size=10&page=2", ck=ck)
check("news page 2 differs from page 1", {i["id"] for i in p1["items"]}.isdisjoint({i["id"] for i in p2["items"]}), "overlap")
code, d, _ = call(f"/api/news?size=10&page={p1['total'] // 10 + 5}", ck=ck)
check("news page past the end is empty", code == 200 and d["items"] == [], code)
for bad in ("page=abc", "page=-1", "size=abc", "size=0", "size=100000"):
    code, d, _ = call(f"/api/news?{bad}", ck=ck)
    check(f"news {bad} handled", code in (200, 400), code)
# detail
nid = base["items"][0]["id"]
code, d, _ = call(f"/api/news/{nid}", ck=ck)
check("news detail", code == 200 and d["id"] == nid and "coverage_items" in d, code)
check("news detail unknown -> 404", call("/api/news/99999999", ck=ck)[0] == 404)

# ---------------- projects ----------------
code, pj, _ = call("/api/projects", ck=ck)
check("projects list", code == 200 and len(pj["items"]) >= 15, code)
for facet in ("country", "status", "category"):
    for f in pj["facets"][facet]:
        code, d, _ = call(f"/api/projects?{qs(**{facet: f['k']})}", ck=ck)
        check(f"projects {facet}={f['k']}", code == 200 and len(d["items"]) == f["n"] and all(i[facet] == f["k"] for i in d["items"]),
              f"{len(d['items'])} vs {f['n']}")
for facet in ("region", "verification", "city"):
    for v in sorted({i[facet] for i in pj["items"] if i[facet]}):
        code, d, _ = call(f"/api/projects?{qs(**{facet: v})}", ck=ck)
        check(f"projects {facet}={v}", code == 200 and d["items"] and all(i[facet] == v for i in d["items"]), code)
code, d, _ = call("/api/projects?sort=height", ck=ck)
h = [i["height_m"] or 0 for i in d["items"]]
check("projects sort=height", h == sorted(h, reverse=True), h[:5])
code, d, _ = call("/api/projects?sort=name", ck=ck)
n = [i["name"].lower() for i in d["items"]]
check("projects sort=name (A-Z, case-insensitive)", n == sorted(n), n[:5])
code, d, _ = call("/api/projects?sort=completion", ck=ck)
c = [i["completion_on"] or "" for i in d["items"]]
check("projects sort=completion", c == sorted(c, reverse=True), c[:5])
for term in ("Khalifa", "Emaar", "Dubai", "jeddah"):
    code, d, _ = call(f"/api/projects?{qs(q=term)}", ck=ck)
    check(f"projects search '{term}'", code == 200 and d["items"], code)
pid = pj["items"][0]["id"]
code, d, _ = call(f"/api/projects/{pid}", ck=ck)
check("project detail", code == 200 and "events" in d, code)
check("project detail unknown -> 404", call("/api/projects/99999999", ck=ck)[0] == 404)

# ---------------- calendar, reports, ideas, dashboard, DLD ----------------
code, d, _ = call("/api/events", ck=ck)
check("calendar", code == 200 and "items" in d, code)
frm, to = today.isoformat(), (today + timedelta(days=30)).isoformat()
code, d, _ = call(f"/api/events?from={frm}&to={to}", ck=ck)
check("calendar range", code == 200 and all(frm <= e["date"] <= to for e in d["items"]), code)
for period in ("day", "week", "month", "quarter", "year"):
    code, d, _ = call(f"/api/reports?period={period}", ck=ck)
    check(f"report {period}", code == 200, code)
check("report bad period -> 400", call("/api/reports?period=decade", ck=ck)[0] == 400)
code, ideas, _ = call("/api/ideas", ck=ck)
check("ideas list", code == 200, code)
for st in ideas["statuses"]:
    code, d, _ = call(f"/api/ideas?status={st}", ck=ck)
    check(f"ideas status={st}", code == 200 and all(i["status"] == st for i in d["items"]), code)
code, d, _ = call("/api/dashboard", ck=ck)
check("dashboard", code == 200 and d["counts"]["projects"] > 0, code)
code, d, _ = call("/api/dld", ck=ck)
check("DLD summary", code == 200 and d["total"] > 0 and d["sales"]["n"] > 0, code)

# ---------------- security & roles ----------------
check("no login -> 401", call("/api/dashboard")[0] == 401)
check("wrong password -> 401", call("/api/login", {"email": EMAIL, "password": "wrong-password"})[0] == 401)
check("unknown route -> 404", call("/api/nope", ck=ck)[0] == 404)
_, _, h = call("/", ck=ck)
for hdr in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
    check(f"header {hdr}", bool(h.get(hdr)), "missing")
code, _, _ = call("/../app/server.py")
check("path traversal blocked", code in (200, 400, 404), code)
_, body, _ = call("/..%2fapp%2fserver.py")
check("path traversal does not leak source", not (isinstance(body, bytes) and b"import" in body), body[:60] if isinstance(body, bytes) else "")
if VIEWER:
    vk = login(*VIEWER)
    check("viewer can read news", call("/api/news", ck=vk)[0] == 200)
    check("viewer cannot generate ideas", call(f"/api/news/{nid}/ideas", {}, ck=vk)[0] == 403)
    check("viewer cannot edit projects", call(f"/api/projects/{pid}", {"name": "x"}, ck=vk, method="PUT")[0] == 403)
    check("viewer cannot read settings", call("/api/settings", ck=vk)[0] == 403)
    check("viewer cannot sync", call("/api/sync", {}, ck=vk)[0] == 403)

print(f"\n{passes} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
