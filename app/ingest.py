"""News collection: fetch RSS/Atom, filter, classify, verify, dedupe, link to projects, store."""
import html
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from . import db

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


def clean(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()


def clean_body(s):
    """Like clean() but keeps one line per paragraph, so fact extraction can tell the standfirst from the rest."""
    s = re.sub(r"(?i)</p>|<br\s*/?>|</h\d>|</li>", "\n", html.unescape(s or ""))
    lines = (re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ln)).strip() for ln in s.split("\n"))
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
    return {"region": region, "country": country, "city": city, "category": category, "tags": ",".join(tags),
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


def store_items(items, source):
    """Classify + dedupe + insert. Returns (inserted, duplicates)."""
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
               verification,importance,relevance,is_breaking,future_signal,dup_of,project_id,body) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (it["title"], it["url"], tn, source["id"], it["source_name"] or source["name"], it["published_at"], it["summary"],
             cls["region"], cls["country"], cls["city"], cls["category"], cls["tags"], cls["verification"], cls["importance"],
             cls["relevance"], breaking, cls["future_signal"], dup, pid, it.get("body") or None))
        if dup:
            dups += 1
            c.execute("UPDATE news SET coverage = coverage + 1 WHERE id=?", (dup,))
        else:
            inserted += 1
            recent.append({"id": cur.lastrowid, "title_norm": tn})
    c.commit()
    return inserted, dups


def fetch(url, timeout=20):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout).read()


_lock = threading.Lock()
listeners_version = {"v": 0}  # bumped when new items land; SSE clients poll it


def sync_all():
    """One sync run over all active sources. Serialised so the scheduler and manual runs never overlap."""
    if not _lock.acquire(blocking=False):
        return {"skipped": "sync already running"}
    try:
        started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        run = {"sources": 0, "fetched": 0, "inserted": 0, "duplicates": 0, "errors": 0}
        log = []
        for s in db.rows("SELECT * FROM sources WHERE active=1"):
            run["sources"] += 1
            try:
                items = parse_feed(fetch(s["url"]))
                ins, dup = store_items(items, s)
                run["fetched"] += len(items); run["inserted"] += ins; run["duplicates"] += dup
                status = f"ok {len(items)} items, {ins} new"
            except Exception as e:  # one bad feed must not stop the run
                run["errors"] += 1
                status = f"error: {type(e).__name__}: {str(e)[:150]}"
            log.append(f"{s['name']}: {status}")
            db.exec_("UPDATE sources SET last_fetched=?, last_status=? WHERE id=?", (started, status, s["id"]))
        db.exec_("INSERT INTO sync_runs(started_at,finished_at,sources,fetched,inserted,duplicates,errors,log) VALUES(?,?,?,?,?,?,?,?)",
                 (started, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), run["sources"], run["fetched"],
                  run["inserted"], run["duplicates"], run["errors"], "\n".join(log)))
        if run["inserted"]:
            listeners_version["v"] += 1
        return run
    finally:
        _lock.release()


def start_scheduler(minutes):
    def loop():
        while True:
            try:
                sync_all()
            except Exception as e:
                print("sync failed:", e)
            time.sleep(minutes * 60)
    threading.Thread(target=loop, daemon=True, name="sync").start()
