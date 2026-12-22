"""Real-time external data: social media metrics, Dubai Land Department transactions.

Every connector needs credentials the user supplies for their OWN accounts (stored in the
settings table, admin-only, never returned to the browser). Nothing here uses anyone else's keys.
Parsers are kept separate from the HTTP calls so they can be unit-tested with sample payloads.
"""
import hashlib
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from . import db, live

UA = "Mozilla/5.0 (LykaIntel/1.0)"
SECRET_KEYS = {"youtube_api_key", "instagram_token", "dubai_pulse_key", "dubai_pulse_secret", "ai_api_key"}
# Keys the admin screen offers, with a label and whether the value is a secret.
SETTING_DEFS = [
    ("youtube_api_key", "YouTube Data API key (Google Cloud)", True),
    ("instagram_token", "Instagram Graph API access token", True),
    ("dubai_pulse_key", "Dubai Pulse access key", True),
    ("dubai_pulse_secret", "Dubai Pulse secret key", True),
    ("dubai_pulse_url", "Dubai Pulse DLD endpoint", False),
    ("dubai_pulse_auth", "Dubai Pulse auth style: bearer | params | header", False),
    ("dld_days", "DLD open data: days of transactions to pull each sync (no key needed)", False),
]
DEFAULTS = {"dubai_pulse_url": "https://api.dubaipulse.gov.ae/open/dld/dld_transactions-open-api",
            "dubai_pulse_auth": "bearer", "dld_days": "7"}


def get(key):
    r = db.row("SELECT value FROM settings WHERE key=?", (key,))
    return (r["value"] if r else None) or DEFAULTS.get(key)


def set_(key, value):
    db.exec_("INSERT INTO settings(key,value,updated_at) VALUES(?,?,datetime('now')) "
             "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=datetime('now')", (key, value))


def public_settings():
    """For the admin UI: secrets show only whether they are set, never the value."""
    out = []
    for key, label, secret in SETTING_DEFS:
        v = get(key)
        out.append({"key": key, "label": label, "secret": secret, "set": bool(v), "value": "" if secret else (v or "")})
    return out


def _fetch(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _run(kind, fn):
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ok, detail = 1, ""
    try:
        detail = fn()
    except Exception as e:
        ok, detail = 0, f"{type(e).__name__}: {str(e)[:200]}"
    db.exec_("INSERT INTO connector_runs(kind,started_at,finished_at,ok,detail) VALUES(?,?,?,?,?)",
             (kind, started, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), ok, detail))
    live.publish({"dld": "market"}.get(kind, kind), {"ok": bool(ok), "detail": detail})  # open dashboards redraw
    return {"ok": bool(ok), "detail": detail}


# ---------------- social metrics ----------------
def platform_of(url):
    if re.search(r"youtube\.com|youtu\.be", url or ""):
        return "youtube"
    if "instagram.com" in (url or ""):
        return "instagram"
    return None


def youtube_id(url):
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/)([\w-]{11})", url or "")
    return m.group(1) if m else None


def parse_youtube(payload):
    """Google videos.list statistics -> reach/engagement. Raises if the video is missing."""
    items = payload.get("items") or []
    if not items:
        raise ValueError("video not found or not public")
    s = items[0].get("statistics", {})
    views = int(s.get("viewCount", 0))
    return {"reach": views, "engagement": int(s.get("likeCount", 0)) + int(s.get("commentCount", 0)), "ref": items[0].get("id")}


def fetch_youtube(url):
    key = get("youtube_api_key")
    if not key:
        raise RuntimeError("YouTube API key not configured")
    vid = youtube_id(url)
    if not vid:
        raise ValueError("could not read a video id from the URL")
    q = urllib.parse.urlencode({"part": "statistics", "id": vid, "key": key})
    return parse_youtube(_fetch("https://www.googleapis.com/youtube/v3/videos?" + q))


def parse_instagram(media, insights):
    """Graph API media fields + insights -> reach/engagement."""
    likes = int(media.get("like_count", 0))
    comments = int(media.get("comments_count", 0))
    vals = {d.get("name"): (d.get("values") or [{}])[0].get("value", 0) for d in (insights.get("data") or [])}
    reach = int(vals.get("reach") or media.get("play_count") or media.get("view_count") or 0)
    engagement = likes + comments + int(vals.get("shares") or 0) + int(vals.get("saved") or 0)
    return {"reach": reach, "engagement": engagement, "ref": media.get("id")}


def fetch_instagram(url):
    token = get("instagram_token")
    if not token:
        raise RuntimeError("Instagram access token not configured")
    # The URL must point at a media id the token can read; the shortcode alone is not enough via the public API.
    m = re.search(r"instagram\.com/(?:reel|p|tv)/([\w-]+)", url or "")
    if not m:
        raise ValueError("not an Instagram post/reel URL")
    ref = db.row("SELECT metric_ref FROM content_ideas WHERE published_url=? AND metric_ref IS NOT NULL", (url,))
    media_id = ref["metric_ref"] if ref else m.group(1)
    base = f"https://graph.facebook.com/v21.0/{urllib.parse.quote(media_id)}"
    media = _fetch(f"{base}?fields=id,like_count,comments_count,play_count&access_token={urllib.parse.quote(token)}")
    try:
        insights = _fetch(f"{base}/insights?metric=reach,saved,shares&access_token={urllib.parse.quote(token)}")
    except Exception:
        insights = {"data": []}  # some media types have no insights; likes/comments still count
    return parse_instagram(media, insights)


def refresh_one(idea):
    plat = idea.get("metric_platform") or platform_of(idea.get("published_url"))
    if not plat:
        raise ValueError("no platform: set a YouTube or Instagram published URL first")
    data = {"youtube": fetch_youtube, "instagram": fetch_instagram}[plat](idea["published_url"])
    db.exec_("UPDATE content_ideas SET reach=?, engagement=?, metric_platform=?, metric_ref=?, metrics_updated_at=datetime('now') WHERE id=?",
             (data["reach"], data["engagement"], plat, data.get("ref"), idea["id"]))
    db.exec_("INSERT INTO metric_history(idea_id,reach,engagement,source) VALUES(?,?,?,?)", (idea["id"], data["reach"], data["engagement"], plat))
    live.publish("idea", {"id": idea["id"], "reason": "metrics"})
    return {"id": idea["id"], **data, "platform": plat}


def refresh_metrics():
    """Pull live numbers for every published idea that has a social URL."""
    def work():
        ideas = db.rows("SELECT * FROM content_ideas WHERE status='published' AND published_url IS NOT NULL AND published_url<>''")
        done = errs = 0
        notes = []
        for i in ideas:
            if not (i.get("metric_platform") or platform_of(i["published_url"])):
                continue
            try:
                refresh_one(i); done += 1
            except Exception as e:
                errs += 1; notes.append(f"#{i['id']}: {type(e).__name__}")
        return f"updated {done}, {errs} errors" + (" (" + "; ".join(notes[:5]) + ")" if notes else "")
    return _run("metrics", work)


# ---------------- Dubai Land Department transactions ----------------
FIELD = {
    "uid": ["transaction_id", "trans_id", "transaction_number", "procedure_id", "_id"],
    "txn_date": ["instance_date", "transaction_date", "trans_date", "procedure_date", "date"],
    "area": ["area_name_en", "area_en", "area_name", "master_project_en", "area"],
    "property_type": ["property_type_en", "property_sub_type_en", "prop_type_en", "property_type"],
    "rooms": ["rooms_en", "rooms", "room_en"],
    "procedure": ["procedure_name_en", "trans_group_en", "procedure_en", "procedure"],
    "usage": ["property_usage_en", "usage_en", "usage"],
    "amount": ["actual_worth", "trans_value", "amount", "procedure_value", "worth"],
    "area_sqm": ["procedure_area", "actual_area", "area_sqm", "size"],
}


def _pick(rec, names):
    for n in names:
        if rec.get(n) not in (None, ""):
            return rec[n]
    return None


def parse_dld(payload):
    """Accept CKAN {result:{records:[]}}, {records:[]}, {data:[]} or a bare list."""
    if isinstance(payload, list):
        records = payload
    else:
        records = (payload.get("result") or {}).get("records") or payload.get("records") or payload.get("data") or []
    out = []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            continue
        amt = _pick(rec, FIELD["amount"])
        try:
            amt = float(str(amt).replace(",", "")) if amt not in (None, "") else None
        except ValueError:
            amt = None
        area = _pick(rec, FIELD["area_sqm"])
        try:
            area = float(str(area).replace(",", "")) if area not in (None, "") else None
        except ValueError:
            area = None
        date = str(_pick(rec, FIELD["txn_date"]) or "")[:10]
        uid = str(_pick(rec, FIELD["uid"]) or f"{date}:{_pick(rec, FIELD['area'])}:{amt}:{i}")
        out.append({"uid": uid, "txn_date": date, "area": _pick(rec, FIELD["area"]), "property_type": _pick(rec, FIELD["property_type"]),
                    "rooms": _pick(rec, FIELD["rooms"]), "procedure": _pick(rec, FIELD["procedure"]), "usage": _pick(rec, FIELD["usage"]),
                    "amount": amt, "area_sqm": area})
    return out


GATEWAY = "https://gateway.dubailand.gov.ae/open-data/transactions"  # DLD's own open-data service; no key


def parse_gateway(records):
    """Rows from the DLD open-data gateway. Transaction numbers repeat for multi-unit deals, so the id covers the whole row."""
    out = []
    for r in records:
        if not isinstance(r, dict):
            continue
        uid = "gw:" + hashlib.sha1(json.dumps({k: v for k, v in r.items() if k not in ("RN", "TOTAL")}, sort_keys=True).encode()).hexdigest()[:20]
        out.append({"uid": uid, "txn_date": str(r.get("INSTANCE_DATE") or "")[:10], "area": r.get("AREA_EN"),
                    "property_type": r.get("PROP_SB_TYPE_EN") or r.get("PROP_TYPE_EN"), "rooms": r.get("ROOMS_EN"),
                    "procedure": r.get("PROCEDURE_EN"), "usage": r.get("USAGE_EN"), "amount": r.get("TRANS_VALUE"),
                    "area_sqm": r.get("ACTUAL_AREA") or r.get("PROCEDURE_AREA"), "grp": r.get("GROUP_EN"),
                    "offplan": 1 if r.get("IS_OFFPLAN_EN") == "Off-Plan" else 0 if r.get("IS_OFFPLAN_EN") else None,
                    "project": r.get("PROJECT_EN")})
    return out


def _gateway_page(frm, to, skip, take=1000):
    body = {"P_FROM_DATE": frm.strftime("%m/%d/%Y"), "P_TO_DATE": to.strftime("%m/%d/%Y"), "P_GROUP_ID": "", "P_IS_OFFPLAN": "",
            "P_IS_FREE_HOLD": "", "P_AREA_ID": "", "P_USAGE_ID": "", "P_PROP_TYPE_ID": "", "P_TAKE": str(take),
            "P_SKIP": str(skip or ""), "P_SORT": "TRANSACTION_NUMBER_ASC"}
    req = urllib.request.Request(GATEWAY, data=json.dumps(body).encode(), method="POST",
                                 headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return (json.loads(r.read()).get("response") or {}).get("result") or []


def sync_gateway(days=7, max_pages=25):
    """Pull the last `days` of registered transactions, a page at a time, politely (1 s between pages)."""
    to = datetime.now(timezone.utc).date()
    frm = to - timedelta(days=days)
    got = new = 0
    for page in range(max_pages):
        rows = _gateway_page(frm, to, page * 1000)
        recs = parse_gateway(rows)
        got += len(recs)
        new += store_dld(recs)
        if len(rows) < 1000:
            break
        time.sleep(1)
    return f"DLD open data: fetched {got} transactions ({frm} to {to}), {new} new"


def store_dld(records):
    c = db.conn()
    n = 0
    for r in records:
        r = {"grp": None, "offplan": None, "project": None, **r}
        cur = c.execute("INSERT OR IGNORE INTO dld_transactions(uid,txn_date,area,property_type,rooms,procedure,usage,amount,area_sqm,grp,offplan,project) "
                        "VALUES(:uid,:txn_date,:area,:property_type,:rooms,:procedure,:usage,:amount,:area_sqm,:grp,:offplan,:project)", r)
        n += cur.rowcount
    c.commit()
    return n


def sync_dld(limit=1000):
    def work():
        key, secret = get("dubai_pulse_key"), get("dubai_pulse_secret")
        if not key:  # no key needed: DLD's open-data gateway
            return sync_gateway(int(get("dld_days") or 7))
        url = get("dubai_pulse_url")
        style = (get("dubai_pulse_auth") or "bearer").lower()
        headers = {"Accept": "application/json"}
        params = {"limit": limit}
        if style == "params":
            params["access_key"] = key
            if secret:
                params["secret_key"] = secret
        elif style == "header":
            headers["access-key"] = key
            if secret:
                headers["secret-key"] = secret
        else:  # bearer
            headers["Authorization"] = "Bearer " + key
            if secret:
                headers["secret-key"] = secret
        full = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        recs = parse_dld(_fetch(full, headers))
        got = store_dld(recs)
        return f"fetched {len(recs)} transactions, {got} new"
    return _run("dld", work)


def dld_summary():
    total = db.row("SELECT COUNT(*) n, MAX(txn_date) latest FROM dld_transactions")
    return {
        "total": total["n"], "latest": total["latest"],
        "by_area": db.rows("SELECT area k, COUNT(*) n, ROUND(AVG(amount)) avg_amount FROM dld_transactions "
                           "WHERE area IS NOT NULL AND amount>0 GROUP BY area ORDER BY n DESC LIMIT 12"),
        "sales": db.row("SELECT COUNT(*) n, ROUND(SUM(amount)) value, ROUND(AVG(amount)) avg_amount, MIN(txn_date) since, MAX(txn_date) until, "
                        "ROUND(100.0*SUM(offplan=1)/NULLIF(SUM(offplan IS NOT NULL),0),1) offplan_pct, "
                        "ROUND(AVG(CASE WHEN area_sqm>0 THEN amount/(area_sqm*10.7639) END)) per_sqft FROM dld_transactions WHERE grp='Sales' AND amount>0"),
        "sales_by_area": db.rows("SELECT area k, COUNT(*) n, ROUND(AVG(amount)) avg_amount FROM dld_transactions WHERE grp='Sales' AND amount>0 "
                                 "AND area IS NOT NULL GROUP BY area ORDER BY n DESC LIMIT 12"),
        "top_projects": db.rows("SELECT project k, COUNT(*) n, ROUND(AVG(amount)) avg_amount FROM dld_transactions WHERE grp='Sales' AND project IS NOT NULL "
                                "GROUP BY project ORDER BY n DESC LIMIT 10"),
        "by_type": db.rows("SELECT property_type k, COUNT(*) n, ROUND(AVG(amount)) avg_amount FROM dld_transactions "
                           "WHERE property_type IS NOT NULL GROUP BY property_type ORDER BY n DESC LIMIT 8"),
        "recent": db.rows("SELECT txn_date,area,project,property_type,rooms,procedure,amount FROM dld_transactions ORDER BY txn_date DESC, id DESC LIMIT 15"),
        "last_run": db.row("SELECT * FROM connector_runs WHERE kind='dld' ORDER BY id DESC LIMIT 1"),
    }


def configured():
    return {"youtube": bool(get("youtube_api_key")), "instagram": bool(get("instagram_token")), "dld": True}  # the DLD open-data gateway needs no key


def start_schedulers(metrics_min, dld_hours):
    def loop(fn, seconds):
        time.sleep(20)  # let the first news sync go first
        while True:
            try:
                fn()
            except Exception as e:
                print("connector loop error:", e)
            time.sleep(seconds)
    if metrics_min > 0:
        threading.Thread(target=loop, args=(refresh_metrics, max(60, int(float(metrics_min) * 60))), daemon=True, name="metrics").start()
    if dld_hours > 0:
        threading.Thread(target=loop, args=(sync_dld, max(600, int(float(dld_hours) * 3600))), daemon=True, name="dld").start()
