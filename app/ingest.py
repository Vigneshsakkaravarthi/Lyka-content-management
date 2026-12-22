"""News collection: fetch RSS/Atom, filter, classify, verify, dedupe, link to projects, store, and push live updates."""
import html
import re
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime

from . import db, live, places

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LykaIntel/1.0"  # standard format; some publisher firewalls reject bare tokens
STOP = set("the a an of in on at to for and or with by from as is are be its it this that new over after amid into up out than will has have was were says said more how what why who".split())

# Strong terms are about property on their own; weak ones (hotel, metro, airport...) turn up in crime,
# travel and tech stories too, so they only count when they are in the headline.
STRONG = re.compile(r"\b(real estate|propert(y|ies)|housing|home (prices?|sales?|buyers?|loans?)|homebuyers?|homeowners?|villas?|"
                    r"skyscrapers?|supertall|construction|developers?|off-plan|rents?|rental|mortgages?|masterplan|master plan|"
                    r"land (plots?|sales?|prices?)|realty|reits?|giga-?projects?|megaprojects?|landlords?|tenants?|leasing|"
                    r"square (feet|foot|metres?)|sq ft|freehold|leasehold|brokerage|dld|rera|townhouses?|residences|penthouses?|breaks? ground|"
                    r"groundbreaking|emaar|nakheel|damac|aldar|modon|azizi|sobha|binghatti|meraas|ellington|danube|omniyat|wasl|arada|roshn)\b", re.I)
WEAK = re.compile(r"\b(homes|apartments?|towers?|development|metro|railway|rail (line|network|project)|airport|infrastructure|"
                  r"buildings?|hotels?|resorts?|urban|bridge|tunnel|(street|road) (project|upgrade|expansion))\b", re.I)


# War, crime and accident headlines from general news feeds, even when they mention a bridge or a hotel.
NOISE = re.compile(r"\b(attacks?|missiles?|drones? strike|air ?strikes?|killed|war|shelling|troops|stabbed|murder|found dead|arrested)\b", re.I)


def on_topic(title, summary="", tier="major"):
    if tier == "trade":  # property/construction trade feeds are on-topic by editorial scope
        return True
    if NOISE.search(title) and not STRONG.search(title) and not re.search(r"\b(opens?|launch(es)?)\b", title, re.I):
        return False
    return bool(STRONG.search(f"{title} {summary}") or WEAK.search(title))


REGIONS = [  # (pattern, region, country, city) — first match wins
    (r"\bdubai\b|jumeirah|downtown dubai|business bay|dubai marina|jebel ali|emaar|nakheel|damac|meraas|azizi|binghatti|\bdld\b", "Dubai", "UAE", "Dubai"),
    (r"abu dhabi|saadiyat|yas island|aldar|reem island", "UAE", "UAE", "Abu Dhabi"),
    (r"sharjah|arada|alef group", "UAE", "UAE", "Sharjah"),
    (r"ras al khaimah|\brak\b|al marjan", "UAE", "UAE", "Ras Al Khaimah"),
    (r"ajman|umm al quwain|fujairah|\buae\b|emirates|emirati", "UAE", "UAE", None),
    (r"riyadh|jeddah|neom|saudi|red sea global|diriyah|mukaab|the line\b|qiddiya|roshn", "GCC", "Saudi Arabia", None),
    (r"\bqatar\b|doha|lusail", "GCC", "Qatar", None),
    (r"bahrain|manama|\boman\b|muscat|kuwait", "GCC", None, None),
    (r"chennai|tamil nadu|coimbatore|madurai|bengaluru|bangalore|mumbai|india|maharashtra|maharera|pune|delhi|gurugram|gurgaon|noida|hyderabad|kolkata|thane|vasai|virar", "Global", "India", None),
    (r"sri lanka|colombo", "Global", "Sri Lanka", None),
    (r"london|\buk\b|britain|england|manchester", "Global", "United Kingdom", None),
    (r"new york|\bus\b|\busa\b|america|miami|texas|california", "Global", "United States", None),
    (r"singapore|malaysia|kuala lumpur", "Global", None, None),
]
CATEGORIES = [  # first match wins; order = priority
    ("cancellation", r"cancel|\bscrap(s|ped|ping)?\b|shelv|\bhalt|postpon|delay|on hold|suspend|\bpaus|\bstall|abandon|scaled back|downsiz"),
    ("regulation", r"\blaw\b|regulat|\brera\b|\bdld\b|golden visa|decree|ministry|policy|\bfees?\b|\btax|government|cabinet|escrow"),
    ("launch", r"launch|unveil|announc|introduc|break(s)? ground|groundbreaking|new project|plans? to build"),
    ("prices", r"price|valuation|per sq|index|record (sale|deal)|transaction|sold for|sales value"),
    ("rental", r"\brent|rental|tenant|lease|landlord"),
    ("infrastructure", r"metro|rail|airport|road|bridge|tram|transport|tunnel|utility|highway|port\b"),
    ("construction", r"construct|contract award|topped out|topping|complet|handover|hand over|tower|skyscraper|build"),
    ("investment", r"invest|\broi\b|yield|fund|reit|\bfdi\b|capital|ipo\b"),
    ("market", r"market|demand|supply|forecast|report|outlook|trend|survey"),
]
SEGMENTS = {"off-plan": r"off-plan|off plan", "ready": r"ready|secondary market|handover", "luxury": r"luxury|branded residence|penthouse|ultra-prime|prime",
            "commercial": r"office|commercial|retail|warehouse|industrial", "residential": r"residential|apartment|villa|home|housing",
            "hospitality": r"hotel|resort", "golden-visa": r"golden visa", "mortgage": r"mortgage|loan|interest rate"}
VERIFY = [("rumour", r"rumou?r|speculat|unconfirmed|allegedly|sources say|insiders"),
          ("prediction", r"forecast|expected to|predict|could reach|projected|outlook|set to (rise|fall|grow)|will (rise|fall)"),
          ("proposal", r"plans? to|propos|considering|mulls|eyes |could build|in talks|seeks approval|concept")]
FUTURE = re.compile(r"tomorrow|next week|this week|upcoming|to open|to launch|will launch|set to open|due to open|later this month|next month|scheduled", re.I)
REGION_W = {"Dubai": 40, "UAE": 30, "GCC": 16, "Global": 6}
CAT_W = {"launch": 22, "prices": 20, "regulation": 20, "cancellation": 18, "rental": 16, "investment": 16,
         "infrastructure": 12, "construction": 10, "market": 12, None: 0}
DIASPORA = {"India", "Sri Lanka", "United Kingdom", "United States"}


def norm_title(t):
    return " ".join(w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP and len(w) > 1)


def jaccard(a, b):
    a, b = set(a.split()), set(b.split())
    return len(a & b) / len(a | b) if a and b else 0.0


BOILERPLATE = re.compile(r"The post .{3,400}? appeared first on [^.\n]{2,120}\.?", re.I)  # WordPress feed footer


def clean(s):
    s = BOILERPLATE.sub(" ", re.sub(r"<[^>]+>", " ", html.unescape(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def clean_body(s):
    """Like clean() but keeps one line per paragraph, so fact extraction can tell the standfirst from the rest."""
    s = re.sub(r"(?i)</p>|<br\s*/?>|</h\d>|</li>", "\n", html.unescape(s or ""))
    lines = (re.sub(r"\s+", " ", BOILERPLATE.sub(" ", re.sub(r"<[^>]+>", " ", ln))).strip() for ln in s.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def classify(title, summary="", tier="major"):
    """Pure function: region/category/tags/verification/scores for one item."""
    text = f"{title} {summary}"
    region = country = city = None
    for pat, r, c, ci in REGIONS:
        if re.search(pat, text, re.I):
            region, country, city = r, c, ci
            break
    region = region or "Global"
    district = places.detect(title, summary) if region in ("Dubai", "UAE") else None  # community, as SSC files Dubai threads
    if district and not city:
        city = places.CITY_OF[district]
    # Headline decides first; the summary only breaks ties when the headline matches nothing.
    category = next((c for t in (title, summary) for c, pat in CATEGORIES if t and re.search(pat, t, re.I)), "market")
    tags = [s for s, pat in SEGMENTS.items() if re.search(pat, text, re.I)]
    # Hedging words count only in the headline; summaries use words like "concept" or "expected" loosely.
    verification = next((v for v, pat in VERIFY if re.search(pat, title, re.I)), None)
    if not verification:
        verification = {"official": "confirmed", "major": "reported", "trade": "reported", "aggregator": "reported"}.get(tier, "unverified")
    importance = min(100, 30 + CAT_W.get(category, 0) + (25 if re.search(r"billion|bn\b|record|largest|tallest|biggest|world'?s", text, re.I) else 0)
                     + (15 if category == "cancellation" else 0))
    relevance = min(100, REGION_W.get(region, 0) + CAT_W.get(category, 0) + 6 * len(tags)
                    + (10 if country in DIASPORA else 0) + (8 if re.search(r"invest|buyer|expat|nri|tamil", text, re.I) else 0))
    return {"region": region, "country": country, "city": city, "district": district, "category": category, "tags": ",".join(tags),
            "verification": verification, "importance": importance, "relevance": relevance,
            "future_signal": 1 if FUTURE.search(text) else 0}


def parse_feed(xml_bytes):
    """Return [{title,url,summary,published_at,source_name}] from RSS 2.0 or Atom."""
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        # Elements without children are falsy, so never chain them with `or`.
        get = lambda *names: next((c for c in it if c.tag.split("}")[-1] in names), None)
        title = clean(getattr(get("title"), "text", ""))
        link_el = get("link")
        url = (link_el.get("href") if link_el is not None and link_el.get("href") else getattr(link_el, "text", "")) or ""
        date_el = get("pubDate", "published", "updated", "date")
        src_el = get("source")
        pub = None
        if date_el is not None and date_el.text:
            try:
                pub = parsedate_to_datetime(date_el.text.strip())
            except (TypeError, ValueError):
                try:
                    pub = datetime.fromisoformat(date_el.text.strip().replace("Z", "+00:00"))
                except ValueError:
                    pub = None
        if pub and pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone.utc)
        source_name = clean(src_el.text) if src_el is not None and src_el.text else None
        if source_name and title.endswith(" - " + source_name):  # Google News appends " - Outlet"
            title = title[: -len(source_name) - 3]
        texts = [clean(getattr(get(n), "text", "") or "") for n in ("description", "summary", "content", "encoded")]
        texts = [t for t in texts if t]
        summary = min(texts, key=len) if texts else ""  # empty elements are skipped, so a blank <description> can't hide the text
        raw = max((getattr(get(n), "text", "") or "" for n in ("description", "summary", "content", "encoded")), key=len)
        body = clean_body(raw)
        if summary.startswith(title):  # aggregator descriptions just repeat the headline
            summary = ""
        if title and url:
            url = url.strip()
            if "http" in url[8:]:  # doubled link from the feed: keep the last full URL
                url = url[url.index("http", 8):]
            out.append({"title": title, "url": url, "summary": summary[:1200], "body": body[:20000] if len(body) > 400 else "",
                        "published_at": (pub or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "source_name": source_name})
    return out


def _projects_index():
    idx = []
    for p in db.rows("SELECT id, name, aliases FROM projects"):
        for n in [p["name"]] + [a for a in (p["aliases"] or "").split("|") if a]:
            if len(n) > 4:
                idx.append((re.compile(r"\b" + re.escape(n) + r"\b", re.I), p["id"]))
    return idx




def store_items(items, source, new=None):
    """Classify + dedupe + insert. Returns (inserted, duplicates); appends each stored story to `new` if given."""
    inserted = dups = 0
    since = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = db.rows("SELECT id, title_norm FROM news WHERE dup_of IS NULL AND published_at >= ?", (since,))
    pidx = _projects_index()
    c = db.conn()
    for it in items:
        if not on_topic(it["title"], it["summary"], source["tier"]):
            continue
        if c.execute("SELECT 1 FROM news WHERE url=?", (it["url"],)).fetchone():
            continue
        tn = norm_title(it["title"])
        dup = next((r["id"] for r in recent if jaccard(tn, r["title_norm"] or "") >= 0.6), None)
        cls = classify(it["title"], it["summary"], source["tier"])
        hours_old = (datetime.now(timezone.utc) - datetime.fromisoformat(it["published_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        breaking = 1 if (hours_old <= 6 and cls["importance"] >= 70) or re.search(r"\bbreaking\b", it["title"], re.I) else 0
        pid = next((p for rx, p in pidx if rx.search(it["title"])), None)
        cur = c.execute(
            """INSERT INTO news(title,url,title_norm,source_id,source_name,published_at,summary,region,country,city,category,tags,
               verification,importance,relevance,is_breaking,future_signal,dup_of,project_id,body,district) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (it["title"], it["url"], tn, source["id"], it["source_name"] or source["name"], it["published_at"], it["summary"],
             cls["region"], cls["country"], cls["city"], cls["category"], cls["tags"], cls["verification"], cls["importance"],
             cls["relevance"], breaking, cls["future_signal"], dup, pid, it.get("body") or None, cls["district"]))
        if dup:
            dups += 1
            c.execute("UPDATE news SET coverage = coverage + 1 WHERE id=?", (dup,))
        else:
            inserted += 1
            recent.append({"id": cur.lastrowid, "title_norm": tn})
        if new is not None:
            new.append({"id": cur.lastrowid, "title": it["title"], "url": it["url"], "summary": it["summary"], "published_at": it["published_at"],
                        "source_name": it["source_name"] or source["name"], "project_id": pid, "dup_of": dup, "is_breaking": breaking,
                        "hours_old": round(hours_old, 1), **cls})
    c.commit()
    return inserted, dups


# ---------- real-time follow-ups on newly stored stories ----------

# Headline wording that suggests a tracked project's status moved. Only a suggestion: a person confirms it.
STATUS_SIGNALS = [
    ("Cancelled", r"\b(cancel+ed|cancels|scrapped|scraps|axed|abandon(ed|s))\b"),
    ("On Hold", r"\b(postpone[ds]?|delay(ed|s)?|on hold|suspend(ed|s)|paused|stall(ed|s)|halt(ed|s))\b"),
    ("Topped Out", r"\btop(s|ped)? out\b|\btopping[- ]out\b"),
    ("Completed", r"\b(completed|inaugurat(ed|es)|officially opens?|opens? to (the )?public|opened)\b"),
    ("Under Construction", r"\b(breaks? ground|groundbreaking|construction (begins|starts|started|kicks off|resumes)|work (begins|starts|resumes))\b"),
    ("Redesigned", r"\b(redesign(ed|s)?|revised design|new design)\b"),
    ("Approved", r"\b(approve[ds]?|wins approval|gets approval|green[- ]light(ed|s)?)\b"),
]


def status_signal(title):
    return next((st for st, pat in STATUS_SIGNALS if re.search(pat, title or "", re.I)), None)


MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_DM = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"\b(?:,?\s+(20\d\d))?", re.I)
DATE_MD = re.compile(r"\b" + _MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d))?", re.I)
EVENT_VERB = re.compile(r"\b(launch|open|unveil|start|begin|break(s)? ground|groundbreaking|complet|handover|hand over|inaugurat|deadline|"
                        r"takes? effect|come(s)? into (effect|force)|auction|expo|summit|conference|exhibition|show|forum|registration|sales? (start|begin|open))", re.I)
DUBAI_TZ = timezone(timedelta(hours=4))
PAST_ONLY = re.compile(r"\b(launched|opened|completed|began|started|unveiled|held|inaugurated|handed over|took effect|came into)\b", re.I)
FUTURE_WORD = re.compile(r"\b(will|to (launch|open|start|begin|complete|hold|host|unveil)|set to|due|scheduled|expected|planned|plans|tomorrow|next|upcoming|from)\b", re.I)


def future_dates(title, summary, published_at):
    """[(YYYY-MM-DD, sentence)] for dated, forward-looking announcements in a story: 'opens tomorrow', 'launches on 15 January'.
    Conservative on purpose: a date counts only next to an event verb, after the publication day and within ~13 months."""
    pub = datetime.fromisoformat(published_at.replace("Z", "+00:00")).astimezone(DUBAI_TZ).date()
    today = datetime.now(DUBAI_TZ).date()
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", f"{title}. {summary or ''}"):
        if not EVENT_VERB.search(sent) or (PAST_ONLY.search(sent) and not FUTURE_WORD.search(sent)):
            continue  # "launched on 5 January" reports the past
        if re.search(r"\btomorrow\b", sent, re.I) and pub + timedelta(days=1) >= today:
            out.append(((pub + timedelta(days=1)).isoformat(), sent))
        for rx, d_i, m_i in ((DATE_DM, 0, 1), (DATE_MD, 1, 0)):
            for m in rx.finditer(sent):
                if re.search(r"\b(until|till|through|runs to|ends?|closes?|by)\s*$", sent[max(0, m.start() - 12):m.start()], re.I):
                    continue  # an end date or deadline phrase, not the day something happens
                g = m.groups()
                try:
                    day, mon = int(g[d_i]), MONTHS[g[m_i][:3].lower()]
                    year = int(g[2]) if g[2] else pub.year
                    d = datetime(year, mon, day).date()
                    if not g[2] and d <= pub:
                        d = datetime(year + 1, mon, day).date()  # "15 January" written in December means next year...
                        if (d - pub).days > 120:
                            continue  # ...but "10 December" written on 20 December is a past date
                except (ValueError, KeyError):
                    continue
                if pub < d <= pub + timedelta(days=400) and d >= today:  # old articles in a feed must not add past dates
                    out.append((d.isoformat(), sent))
    seen, uniq = set(), []
    for d, sent in out:
        if d not in seen:
            seen.add(d); uniq.append((d, sent.strip()[:400]))
    return uniq


# New-project leads: SSC opens a thread the day a tower is announced. A headline with a tower word and a height or
# floor count that matches no tracked project becomes a lead a manager can turn into a project in one click.
TOWER_WORD = re.compile(r"\b(tower|towers|skyscraper|supertall|megatall|high-?rise|residences|hotel|building|landmark)\b", re.I)
HEIGHT = re.compile(r"\b(\d{3,4}(?:\.\d)?)\s?(?:-?\s?(?:m|metres?|meters?|metre|meter))\b(?!\s?(?:sq|square|aed|dhs|dirhams|usd|\$|bn|billion|million))", re.I)
FLOORS = re.compile(r"\b(\d{2,3})[- ](?:storey|story|stories|storeys|floors?)\b|\b(\d{2,3})F\b", re.I)
USE_GUESS = [("Hotel", r"\bhotel|resort\b"), ("Res", r"residen|apartment|homes|villas"), ("Com", r"office|commercial|business tower"), ("Mixed-Use", r"mixed[- ]use")]


def project_lead(n):
    """(height_m, floors) if a fresh, unlinked headline announces a tall building; None otherwise."""
    if n["project_id"] or not TOWER_WORD.search(n["title"]):
        return None
    money = re.compile(r"(\$|usd|aed|dhs|omr|sar|qar|bhd|kwd|£|€|eur|gbp|rs\.?|inr|rm)\s*$", re.I)
    hm = next((m for t in (n["title"], n.get("summary") or "") for m in HEIGHT.finditer(t) if not money.search(t[max(0, m.start() - 6):m.start()])), None)
    fm = FLOORS.search(n["title"]) or FLOORS.search(n.get("summary") or "")
    h = float(hm.group(1)) if hm else None
    f = int(fm.group(1) or fm.group(2)) if fm else None
    if h and not 100 <= h <= 2500:
        h = None
    if f and not 25 <= f <= 250:
        f = None
    if n.get("region") not in ("Dubai", "UAE") and not ((h or 0) >= 150 or (f or 0) >= 40):
        return None  # outside the UAE, only skyscraper-grade announcements
    return (h, f) if (h or f) else None


def follow_up(new):
    """Turn newly stored stories into project timeline signals and calendar entries. Returns what changed."""
    projects, events, leads = set(), [], []
    for n in new:
        if n["dup_of"]:
            continue
        lead = project_lead(n)
        if lead and not db.row("SELECT 1 FROM project_leads WHERE news_id=?", (n["id"],)):
            use = next((u for u, pat in USE_GUESS if re.search(pat, n["title"], re.I)), None)
            lid = db.exec_("INSERT INTO project_leads(news_id,title,height_m,floors,city,country,region,district,status_guess,use_guess) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (n["id"], n["title"], lead[0], lead[1], n["city"], n["country"], n["region"], n["district"],
                            status_signal(n["title"]) or ("Proposed" if n["category"] == "launch" else None), use))
            leads.append({"id": lid, "title": n["title"]})
        if n["project_id"]:
            projects.add(n["project_id"])
            st = status_signal(n["title"])
            cur = db.row("SELECT status FROM projects WHERE id=?", (n["project_id"],))
            pending = db.row("SELECT 1 FROM project_events WHERE project_id=? AND suggested_status=?", (n["project_id"], st)) if st else None
            if st and cur and st != cur["status"] and not pending:  # one open signal per suggested status
                db.exec_("INSERT INTO project_events(project_id,date,type,title,detail,source_url,verification,suggested_status) VALUES(?,?,?,?,?,?,?,?)",
                         (n["project_id"], n["published_at"][:10], "news_signal", n["title"],
                          f"Auto-added from {n['source_name']}: the headline suggests the status may now be \"{st}\" (currently \"{cur['status']}\"). "
                          "Read the source and apply the status only if it is confirmed.", n["url"], n["verification"], st))
                db.exec_("UPDATE projects SET updated_at=datetime('now') WHERE id=?", (n["project_id"],))
        for d, sent in future_dates(n["title"], n["summary"], n["published_at"]):
            if db.row("SELECT 1 FROM events WHERE news_id=? AND date=?", (n["id"], d)):
                continue
            eid = db.exec_("INSERT INTO events(date,title,category,city,country,description,source_url,verification,project_id,news_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now'))",
                           (d, n["title"][:300], n["category"], n["city"], n["country"],
                            f"Auto-detected from {n['source_name']}: \"{sent}\" Check the source before relying on this date.",
                            n["url"], n["verification"], n["project_id"], n["id"]))
            events.append({"id": eid, "date": d, "title": n["title"]})
    return {"projects": sorted(projects), "events": events, "leads": leads}


# ---------- fetching ----------

_validators = {}  # url -> (etag, last-modified): unchanged feeds answer 304 and cost almost nothing


def fetch(url, timeout=20):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout).read()


def fetch_feed(url, timeout=20):
    """Conditional GET. Returns the body, or None when the feed has not changed since the last fetch."""
    headers = {"User-Agent": UA}
    etag, lm = _validators.get(url, (None, None))
    if etag:
        headers["If-None-Match"] = etag
    if lm:
        headers["If-Modified-Since"] = lm
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            body = r.read()
            _validators[url] = (r.headers.get("ETag"), r.headers.get("Last-Modified"))
            return body
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise


_lock = threading.Lock()
after_sync = []  # callbacks(new_stories) registered by the server, e.g. automatic content ideas
FETCH_WORKERS = 8


def sync_all():
    """One sync run over all active sources. Serialised so the scheduler and manual runs never overlap.
    Feeds are downloaded in parallel; storing stays on this thread (one SQLite writer)."""
    if not _lock.acquire(blocking=False):
        return {"skipped": "sync already running"}
    try:
        started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        live.set_sync(running=True, started_at=started)
        run = {"sources": 0, "fetched": 0, "inserted": 0, "duplicates": 0, "errors": 0, "unchanged": 0}
        log, new = [], []
        sources = db.rows("SELECT * FROM sources WHERE active=1")
        with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            futures = {pool.submit(fetch_feed, s["url"]): s for s in sources}
            for fut in as_completed(futures):
                s = futures[fut]
                run["sources"] += 1
                try:
                    body = fut.result()
                    if body is None:
                        run["unchanged"] += 1
                        status = "ok unchanged since last check"
                    else:
                        items = parse_feed(body)
                        ins, dup = store_items(items, s, new)
                        run["fetched"] += len(items); run["inserted"] += ins; run["duplicates"] += dup
                        status = f"ok {len(items)} items, {ins} new"
                except Exception as e:  # one bad feed must not stop the run
                    run["errors"] += 1
                    status = f"error: {type(e).__name__}: {str(e)[:150]}"
                log.append(f"{s['name']}: {status}")
                db.exec_("UPDATE sources SET last_fetched=?, last_status=? WHERE id=?", (started, status, s["id"]))
        finished = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        db.exec_("INSERT INTO sync_runs(started_at,finished_at,sources,fetched,inserted,duplicates,errors,log) VALUES(?,?,?,?,?,?,?,?)",
                 (started, finished, run["sources"], run["fetched"], run["inserted"], run["duplicates"], run["errors"], "\n".join(sorted(log))))
        if new:
            announce(new)
        live.set_sync(running=False, last={**run, "finished_at": finished})
        return run
    except Exception:
        live.set_sync(running=False)
        raise
    finally:
        _lock.release()


def announce(new):
    """Follow-ups and live events for stories stored in one sync run."""
    changes = follow_up(new)
    fresh = sorted((n for n in new if not n["dup_of"]), key=lambda n: -(n["importance"] + n["relevance"]))
    if fresh:
        live.publish("news", {"count": len(fresh), "top": [{k: n[k] for k in ("id", "title", "region", "category", "relevance")} for n in fresh[:5]],
                              "projects": sorted({n["project_id"] for n in fresh if n["project_id"]}), "districts": sorted({n["district"] for n in fresh if n["district"]})})
    for n in fresh:
        if n["is_breaking"] and n["hours_old"] <= 6:
            live.publish("breaking", {k: n[k] for k in ("id", "title", "source_name", "region", "category", "published_at")})
    merged = {n["dup_of"] for n in new if n["dup_of"]}  # corroboration counts went up on these
    if merged:
        live.publish("news", {"count": 0, "coverage": sorted(merged)})
    for pid in changes["projects"]:
        p = db.row("SELECT name, district FROM projects WHERE id=?", (pid,)) or {}
        live.publish("project", {"id": pid, "reason": "news", "name": p.get("name"), "district": p.get("district")})
    if changes["events"]:
        live.publish("calendar", {"added": changes["events"][:20]})
    if changes["leads"]:
        live.publish("lead", {"added": changes["leads"][:20]})
    for cb in after_sync:
        try:
            cb(new)
        except Exception as e:
            print("after-sync hook failed:", e)


def start_scheduler(minutes):
    seconds = max(30, int(float(minutes) * 60))

    def loop():
        while True:
            try:
                sync_all()
            except Exception as e:
                print("sync failed:", e)
            live.set_sync(next_at=(datetime.now(timezone.utc) + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ"), interval_s=seconds)
            time.sleep(seconds)
    threading.Thread(target=loop, daemon=True, name="sync").start()
