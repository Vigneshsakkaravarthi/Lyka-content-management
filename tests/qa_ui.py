"""Browser QA (Playwright) for a RUNNING portal. Clicks every page, filter, view and main action for each role.

Run against a SANDBOX copy, because it creates ideas, events and project updates:
    python tests/qa_ui.py http://127.0.0.1:8799 '{"ceo": ["ceo@lyka.local", "pw"], "manager": [...], "content": [...], "viewer": [...]}'
"""
import json
import sys
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
ACCOUNTS = json.loads(sys.argv[2])
fails, passes = [], 0


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
    else:
        fails.append(f"{name}: {detail}")
        print("FAIL", name, detail)


def api(path, ck):
    req = urllib.request.Request(BASE + "/api" + path, headers={"Cookie": ck})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def new_page(br, errors, width=1400):
    pg = br.new_page(viewport={"width": width, "height": 900})
    pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    pg.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" and "favicon" not in m.text else None)
    return pg


def login(pg, role):
    email, pw = ACCOUNTS[role]
    pg.goto(BASE + "/")
    pg.fill("input[name=email]", email)
    pg.fill("input[name=password]", pw)
    pg.click("button[type=submit]")
    pg.wait_for_selector("#nav a", timeout=20000)
    return "sid=" + next(c for c in pg.context.cookies() if c["name"] == "sid")["value"]


def wait_view(pg):
    pg.wait_for_function("() => !document.querySelector('#view .empty') || !/Loading/.test(document.querySelector('#view').innerText)", timeout=30000)
    pg.wait_for_timeout(250)


def total_from_heading(pg, word):
    txt = pg.inner_text("#view .head .muted")
    return int(txt.split(word)[0].strip().split()[-1])


with sync_playwright() as p:
    br = p.chromium.launch()

    # ---------- login screen & branding ----------
    errs = []
    pg = new_page(br, errs)
    pg.goto(BASE + "/")
    check("login logo loads", pg.evaluate("() => { const i = document.querySelector('.login-brand img'); return i && i.complete && i.naturalWidth > 0 }"))
    pg.fill("input[name=email]", ACCOUNTS["ceo"][0]); pg.fill("input[name=password]", "wrong-password-123"); pg.click("button[type=submit]")
    pg.wait_for_function("() => document.querySelector('#loginErr').innerText.trim().length > 0", timeout=15000)
    check("wrong password shows a message", "wrong" in pg.inner_text("#loginErr").lower(), pg.inner_text("#loginErr"))
    ck = login(pg, "ceo")
    errs.clear()  # the deliberate wrong-password attempt above logs an expected 401
    check("sidebar logo loads", pg.evaluate("() => { const i = document.querySelector('.side .brand img'); return i && i.complete && i.naturalWidth > 0 }"))
    check("Lyka maroon theme", "90, 22, 69" in pg.evaluate("() => getComputedStyle(document.querySelector('.side')).backgroundImage"))
    check("brand name spelled Lyka Realty", "Lyka Realty" in pg.title(), pg.title())

    # ---------- every page ----------
    for link in pg.query_selector_all("#nav a"):
        name = link.inner_text()
        link.click(); wait_view(pg)
        check(f"page '{name}' renders a heading", bool(pg.query_selector("#view h1")), name)

    # ---------- news filters: every option, compared with the API ----------
    pg.goto(BASE + "/#/news"); wait_view(pg)
    for name in ("region", "category", "verification", "tag", "sort"):
        options = pg.eval_on_selector(f"#nf select[name={name}]", "s => [...s.options].map(o => o.value).filter(Boolean)")
        for opt in options:
            pg.goto(BASE + "/#/admin"); wait_view(pg)  # leave the page so News renders fresh
            pg.goto(BASE + "/#/news"); pg.wait_for_function(f"() => document.querySelector('#nf select[name={name}]')?.value === ''", timeout=15000)
            print("news", name, opt, flush=True); pg.select_option(f"#nf select[name={name}]", opt)  # auto-applies, no Apply click
            pg.wait_for_function(f"() => location.hash.includes('{name}=')", timeout=10000); wait_view(pg)
            want = api("/news?" + urllib.parse.urlencode({name: opt}), ck)["total"]
            check(f"news filter {name}={opt}", total_from_heading(pg, "stories") == want, f"page {total_from_heading(pg, 'stories')} vs api {want}")
    pg.goto(BASE + "/#/news"); wait_view(pg)
    pg.check("#nf input[name=breaking]"); pg.wait_for_function("() => location.hash.includes('breaking=1')"); wait_view(pg)
    check("news breaking checkbox", total_from_heading(pg, "stories") == api("/news?breaking=1", ck)["total"])
    pg.goto(BASE + "/#/news"); wait_view(pg)
    day = api("/news?size=1", ck)["items"][0]["published_at"][:10]
    pg.fill("#nf input[name=from]", day); pg.dispatch_event("#nf input[name=from]", "change"); wait_view(pg)
    check("news From date", total_from_heading(pg, "stories") == api(f"/news?from={day}", ck)["total"])
    pg.goto(BASE + "/#/news"); wait_view(pg)
    pg.fill("#nf input[name=q]", "Dubai"); pg.press("#nf input[name=q]", "Enter"); wait_view(pg)
    check("news search", total_from_heading(pg, "stories") == api("/news?q=Dubai", ck)["total"])
    pg.goto(BASE + "/#/news"); wait_view(pg)
    if not pg.is_disabled("#next"):
        first = pg.inner_text("#view .card a.item-t")
        pg.click("#next"); wait_view(pg)
        check("news next page", "page=2" in pg.url and pg.inner_text("#view .card a.item-t") != first)
        pg.click("#prev"); wait_view(pg)
        check("news previous page", "page=1" in pg.url)
    pg.fill("#globalSearch input", "off-plan"); pg.press("#globalSearch input", "Enter"); wait_view(pg)
    check("global search goes to news", "q=off-plan" in pg.url and total_from_heading(pg, "stories") == api("/news?q=off-plan", ck)["total"], pg.url)

    # ---------- project filters ----------
    pg.goto(BASE + "/#/projects"); wait_view(pg)
    for name in ("region", "country", "status", "category", "verification", "sort"):
        options = pg.eval_on_selector(f"#pf select[name={name}]", "s => [...s.options].map(o => o.value).filter(Boolean)")
        for opt in options:
            pg.goto(BASE + "/#/admin"); wait_view(pg)
            pg.goto(BASE + "/#/projects"); pg.wait_for_function(f"() => document.querySelector('#pf select[name={name}]')?.value === ''", timeout=15000)
            pg.select_option(f"#pf select[name={name}]", opt)
            pg.wait_for_function(f"() => location.hash.includes('{name}=')", timeout=10000); wait_view(pg)
            want = len(api("/projects?" + urllib.parse.urlencode({name: opt}), ck)["items"])
            check(f"projects filter {name}={opt}", total_from_heading(pg, "tracked") == want, f"page {total_from_heading(pg, 'tracked')} vs api {want}")
    pg.goto(BASE + "/#/projects"); wait_view(pg)
    pg.click("text=By location"); wait_view(pg)
    check("projects by-location view", "view=location" in pg.url and len(pg.query_selector_all("#view section.card h2")) >= 2, pg.url)
    pg.goto(BASE + "/#/projects?q=Khalifa"); wait_view(pg)
    check("projects search", total_from_heading(pg, "tracked") == len(api("/projects?q=Khalifa", ck)["items"]))

    # ---------- reports ----------
    for period in ("day", "week", "month", "quarter", "year"):
        pg.goto(BASE + f"/#/reports?period={period}"); wait_view(pg)
        check(f"report {period}", bool(pg.query_selector("#view .bars")), period)
    pg.click("#dig"); pg.wait_for_function("() => document.querySelector('#digest').innerText.trim().length > 40", timeout=120000)
    check("executive briefing", len(pg.inner_text("#digest")) > 40)

    # ---------- actions (sandbox data) ----------
    nid = api("/news?size=1&sort=relevance", ck)["items"][0]["id"]
    pg.goto(BASE + f"/#/news/{nid}"); wait_view(pg)
    pg.click("#gen"); pg.wait_for_selector("[data-idea]", timeout=60000)
    check("generate ideas shows the figures panel", bool(pg.query_selector(".srcfacts")))
    pg.click("[data-shortlist]"); pg.wait_for_timeout(1500)
    iid = api("/ideas?status=shortlisted", ck)["items"]
    check("shortlist moves the idea", bool(iid))
    if iid:
        pg.goto(BASE + f"/#/ideas/{iid[0]['id']}"); wait_view(pg)
        pg.fill("textarea[name=notes]", "QA note"); pg.click("text=Save"); pg.wait_for_timeout(1500)
        check("idea edit saves", api(f"/ideas/{iid[0]['id']}", ck)["notes"] == "QA note")
        pg.click("[data-regen]"); pg.wait_for_timeout(3000)
        check("refresh with latest figures", bool(api(f"/ideas/{iid[0]['id']}", ck)["payload"].get("facts") is not None))
        pg.goto(BASE + "/#/studio"); wait_view(pg)
        pg.select_option(f"select[data-move='{iid[0]['id']}']", "in_production"); pg.wait_for_timeout(1500)
        check("studio move to in production", api(f"/ideas/{iid[0]['id']}", ck)["status"] == "in_production")
    pid = api("/projects?q=Creek", ck)["items"][0]["id"]
    pg.goto(BASE + f"/#/projects/{pid}"); wait_view(pg)
    pg.click("#addEv"); pg.wait_for_selector("dialog[open]")
    pg.fill("dialog input[name=title]", "QA: piling works started"); pg.click("dialog button.primary"); pg.wait_for_timeout(1500)
    check("add project update", any(e["title"] == "QA: piling works started" for e in api(f"/projects/{pid}", ck)["events"]))
    pg.goto(BASE + "/#/calendar"); wait_view(pg)
    pg.click("#addE"); pg.wait_for_selector("dialog[open]")
    pg.fill("dialog input[name=date]", "2027-01-15"); pg.fill("dialog input[name=title]", "QA launch event")
    pg.click("dialog button.primary"); pg.wait_for_timeout(1500)
    check("add calendar event", any(e["title"] == "QA launch event" for e in api("/events?from=2027-01-01&to=2027-01-31", ck)["items"]))
    pg.goto(BASE + "/#/admin"); wait_view(pg)
    check("admin shows DLD market data", bool(pg.wait_for_selector("#dldBox .fact", timeout=20000)))
    check("admin shows users", "viewer@lyka.local" in pg.inner_text("#view"))
    check("no JS errors as CEO", not errs, errs[:3])
    pg.close()

    # ---------- other roles: same portal, fewer controls ----------
    expect = {"manager": (True, True, False), "content": (True, False, False), "viewer": (False, False, False)}
    for role, (gen, addp, users) in expect.items():
        errs = []
        pg = new_page(br, errs)
        rck = login(pg, role)
        pg.goto(BASE + f"/#/news/{nid}"); wait_view(pg)
        check(f"{role}: generate button {'shown' if gen else 'hidden'}", bool(pg.query_selector("#gen")) == gen)
        pg.goto(BASE + "/#/projects"); wait_view(pg)
        check(f"{role}: add project {'shown' if addp else 'hidden'}", bool(pg.query_selector("#newP")) == addp)
        pg.goto(BASE + "/#/admin"); wait_view(pg)
        check(f"{role}: user admin {'shown' if users else 'hidden'}", ("viewer@lyka.local" in pg.inner_text("#view")) == users)
        check(f"{role}: no JS errors", not errs, errs[:3])
        pg.close()

    # ---------- phone width ----------
    errs = []
    pg = new_page(br, errs, width=390)
    login(pg, "ceo")
    for route in ("/#/", "/#/news", "/#/projects", "/#/studio"):
        pg.goto(BASE + route); wait_view(pg)
        over = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check(f"phone width {route}: no sideways scroll", over <= 2, f"{over}px too wide")
    pg.close()
    br.close()

print(f"\n{passes} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
