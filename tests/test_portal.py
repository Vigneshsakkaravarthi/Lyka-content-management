"""Run: python -m unittest discover tests   (offline: no network, no API key needed)"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

_TMP = tempfile.mkdtemp()
os.environ["LYKA_DB"] = os.path.join(_TMP, "test.db")
os.environ["LYKA_UPLOADS"] = os.path.join(_TMP, "uploads")  # never write test files into the real uploads folder
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("LYKA_AI_BASE_URL", None)
os.environ["LYKA_OLLAMA_URL"] = "http://127.0.0.1:9"  # never reach a real local model from tests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import ai, connectors, db, facts, ingest, live, seed, server  # noqa: E402

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Emaar launches new off-plan towers in Dubai Creek Harbour - Gulf News</title><link>https://example.com/a</link>
<pubDate>Sun, 20 Dec 2026 08:00:00 GMT</pubDate><source url="https://gulfnews.com">Gulf News</source><description>Launch details</description></item>
<item><title>Emaar launches new off-plan towers at Dubai Creek Harbour</title><link>https://example.com/b</link><pubDate>Sun, 20 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>Football club wins cup</title><link>https://example.com/c</link><pubDate>Sun, 20 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>Developer plans to build 1km tower in Jeddah Tower district</title><link>https://example.com/d</link></item>
</channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Rent prices rise in Abu Dhabi</title><link href="https://example.com/e"/>
<updated>2026-12-19T10:00:00Z</updated><summary>Rental market report</summary></entry></feed>"""


class Classify(unittest.TestCase):
    def test_region_category_verification(self):
        c = ingest.classify("Dubai Land Department announces new rental law", "", "official")
        self.assertEqual((c["region"], c["category"], c["verification"]), ("Dubai", "regulation", "confirmed"))
        self.assertEqual(ingest.classify("Tower project in Riyadh cancelled")["category"], "cancellation")
        self.assertEqual(ingest.classify("Developer plans to build skyscraper")["verification"], "proposal")
        self.assertEqual(ingest.classify("Prices expected to rise 10% in 2027")["verification"], "prediction")
        self.assertEqual(ingest.classify("Rumour: big developer to merge")["verification"], "rumour")

    def test_no_substring_false_positives(self):
        self.assertEqual(ingest.classify("Miami's tallest skyscraper sends a message")["category"], "construction")  # 'scrap' in skyscraper
        self.assertEqual(ingest.classify("Tower plan scrapped")["category"], "cancellation")
        for t in ("Erling Haaland matches Harry Kane record", "Australia investigates cyber attack on Home Affairs", "Migrants found on Thai island"):
            self.assertFalse(ingest.on_topic(t), t)
        self.assertTrue(ingest.on_topic("Dubai villa prices climb"))
        # Real headlines that leaked in through a weak word in the summary.
        self.assertFalse(ingest.on_topic("Indian couple found dead in Dubai, social worker says", "found in their apartment"))
        self.assertFalse(ingest.on_topic("AI boom puts data security in spotlight", "cloud infrastructure spending"))
        self.assertTrue(ingest.on_topic("Dubai Metro Blue Line opens to riders"))
        self.assertFalse(ingest.on_topic("Ukraine stages new attack on Crimea bridge"))
        self.assertTrue(ingest.on_topic("I don't think real estate is a safe investment after my family lost land in Iraq war"))
        self.assertTrue(ingest.on_topic("Red Sea Ritz-Carlton opens in spite of Houthi attacks", "the resort includes branded residences"))
        self.assertEqual(ingest.classify("Vasai-Virar ordered to blacklist developers", "MahaRERA said")["country"], "India")

    def test_headline_beats_summary(self):
        c = ingest.classify("Modon announces sell-out of residences", "work was delayed elsewhere; a luxury concept", "major")
        self.assertEqual((c["category"], c["verification"]), ("launch", "reported"))

    def test_relevance_prefers_dubai(self):
        self.assertGreater(ingest.classify("Dubai off-plan launch")["relevance"], ingest.classify("Chicago office market")["relevance"])

    def test_dedupe_similarity(self):
        a = ingest.norm_title("Emaar launches new off-plan towers in Dubai Creek Harbour")
        b = ingest.norm_title("Emaar launches new off-plan towers at Dubai Creek Harbour")
        self.assertGreaterEqual(ingest.jaccard(a, b), 0.6)
        self.assertLess(ingest.jaccard(a, ingest.norm_title("Abu Dhabi rent index falls")), 0.3)


class Parse(unittest.TestCase):
    def test_rss_and_atom(self):
        items = ingest.parse_feed(RSS)
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0]["title"], "Emaar launches new off-plan towers in Dubai Creek Harbour")  # " - Gulf News" stripped
        self.assertEqual(items[0]["source_name"], "Gulf News")
        self.assertEqual(items[0]["published_at"], "2026-12-20T08:00:00Z")
        atom = ingest.parse_feed(ATOM)
        self.assertEqual((atom[0]["url"], atom[0]["published_at"]), ("https://example.com/e", "2026-12-19T10:00:00Z"))


class AI(unittest.TestCase):
    def test_rules_engine_fills_every_field(self):
        engine, p, score = ai.recommend({"title": "Dubai rent caps announced", "category": "regulation", "region": "Dubai", "city": "Dubai", "tags": "residential"})
        self.assertEqual(engine, "rules")
        self.assertEqual(set(ai.FIELDS) - set(p), set())
        self.assertEqual(p["lead_potential"], "high")
        self.assertTrue(all(h.startswith("#") for h in p["hashtags"]))
        self.assertTrue(0 < score <= 100)

    def test_hedges_unconfirmed(self):
        _, p, _ = ai.recommend({"title": "Rumoured tower", "category": "launch", "region": "Dubai", "verification": "rumour"})
        self.assertIn("not confirmed", p["why_important"])


class Connectors(unittest.TestCase):
    def test_platform_and_youtube_id(self):
        self.assertEqual(connectors.platform_of("https://youtu.be/abcdefghijk"), "youtube")
        self.assertEqual(connectors.platform_of("https://www.instagram.com/reel/XYZ/"), "instagram")
        self.assertIsNone(connectors.platform_of("https://tiktok.com/x"))
        self.assertEqual(connectors.youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(connectors.youtube_id("https://youtube.com/shorts/dQw4w9WgXcQ"), "dQw4w9WgXcQ")

    def test_parse_youtube(self):
        d = connectors.parse_youtube({"items": [{"id": "v1", "statistics": {"viewCount": "1000", "likeCount": "80", "commentCount": "20"}}]})
        self.assertEqual((d["reach"], d["engagement"], d["ref"]), (1000, 100, "v1"))
        self.assertRaises(ValueError, connectors.parse_youtube, {"items": []})

    def test_parse_instagram(self):
        d = connectors.parse_instagram({"id": "m1", "like_count": 50, "comments_count": 10},
                                       {"data": [{"name": "reach", "values": [{"value": 900}]}, {"name": "saved", "values": [{"value": 5}]}]})
        self.assertEqual((d["reach"], d["engagement"]), (900, 65))

    def test_parse_dld_shapes(self):
        rows = connectors.parse_dld({"result": {"records": [
            {"transaction_id": "T1", "instance_date": "2026-12-01", "area_name_en": "Business Bay", "property_type_en": "Unit", "actual_worth": "1,500,000"}]}})
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["uid"], rows[0]["area"], rows[0]["amount"]), ("T1", "Business Bay", 1500000.0))
        self.assertEqual(len(connectors.parse_dld([{"area_name_en": "JVC", "actual_worth": "bad"}])), 1)  # bad amount tolerated

    def test_settings_mask_secrets(self):
        db.init()
        connectors.set_("youtube_api_key", "SECRET123")
        connectors.set_("dubai_pulse_url", "https://x")
        pub = {p["key"]: p for p in connectors.public_settings()}
        self.assertTrue(pub["youtube_api_key"]["set"])
        self.assertEqual(pub["youtube_api_key"]["value"], "")  # secret never exposed
        self.assertEqual(pub["dubai_pulse_url"]["value"], "https://x")  # non-secret shown

    def test_parse_gateway_keeps_multi_unit_rows(self):
        a = {"TRANSACTION_NUMBER": "9-9", "INSTANCE_DATE": "2026-12-18T10:00:00", "GROUP_EN": "Sales", "TRANS_VALUE": 1, "RN": 1}
        recs = connectors.parse_gateway([a, {**a, "TRANS_VALUE": 2, "RN": 2}, {**a, "RN": 3}])
        self.assertEqual(len({r["uid"] for r in recs}), 2)  # same number, different unit kept; exact repeat collapses

    def test_feed_body_and_doubled_link(self):
        xml = (b'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>Tower launch</title>'
               b'<link>https://a.com https://a.com/story</link><description></description>'
               b'<content:encoded><![CDATA[<p>Standfirst line</p><p>' + b'The tower adds 300 units priced from AED 2 million. ' * 8 + b'</p>]]></content:encoded></item></channel></rss>')
        it = ingest.parse_feed(xml)[0]
        self.assertEqual(it["url"], "https://a.com/story")
        self.assertTrue(it["summary"])  # an empty <description> no longer hides the text
        self.assertEqual(it["body"].split("\n")[0], "Standfirst line")

    def test_ai_rewrite_merges_and_flags_invented_figures(self):
        base = ai.with_facts(ai.rules({"title": "Launch", "category": "launch", "region": "Dubai"}), {}, [])
        fs = [{"fact": "The launch adds 300 units.", "source": "S", "url": "", "date": "", "kind": "article"}]
        real = (ai.oss_config, ai._ollama_chat)
        ai.oss_config, ai._ollama_chat = (lambda: ("http://x/v1", "m")), (lambda *a, **k: json.dumps(
            {"hook": "300 units and prices up 40%", "lead_potential": "huge", "hashtags": ["#ok"], "suitable_for_reels": False,
             "video_script": "30-60 seconds", "caption_ta": "English only caption here"}))
        try:
            engine, p, _ = ai.rewrite({"title": "Launch"}, fs, base)
        finally:
            ai.oss_config, ai._ollama_chat = real
        self.assertEqual((p["video_script"], p["caption_ta"]), (base["video_script"], base["caption_ta"]))  # weak output keeps rules text
        self.assertEqual((engine, p["hook"], p["hashtags"], p["suitable_for_reels"]), ("oss", "300 units and prices up 40%", ["#ok"], False))
        self.assertEqual(p["lead_potential"], base["lead_potential"])  # invalid enum keeps the rules value
        self.assertEqual(p["unchecked_figures"], ["40%"])  # 300 units is sourced, 40% is not

    def test_store_dld_dedupes(self):
        db.init()
        recs = connectors.parse_dld([{"transaction_id": "D9", "instance_date": "2026-12-02", "area_name_en": "Marina", "actual_worth": "900000"}])
        self.assertEqual(connectors.store_dld(recs), 1)
        self.assertEqual(connectors.store_dld(recs), 0)  # same uid ignored


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init(); seed.run()
        # Offline stand-in for the publisher page: figures in the body, plus a sidebar headline that must be ignored.
        facts.fetch_article = lambda url, timeout=15: (
            "Emaar opened sales at Creek Harbour towers.\nThe launch adds 1,250 units priced from AED 1.6 million, with handover in Q4 2029.\n"
            "Gold prices fall 3% in Dubai") if url == "https://example.com/a" else ""
        src = db.row("SELECT * FROM sources LIMIT 1")
        cls.ins, cls.dups = ingest.store_items(ingest.parse_feed(RSS) + ingest.parse_feed(ATOM), src)
        cls.httpd = server.serve("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, method, path, body=None, cookie=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={**({"Content-Type": "application/json"} if body is not None else {}), **({"Cookie": cookie} if cookie else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read()), r.headers.get("Set-Cookie")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()), None

    def login(self, email):
        code, _, ck = self.call("POST", "/api/login", {"email": email, "password": seed.DEFAULT_PW})
        self.assertEqual(code, 200)
        return ck.split(";")[0]

    def test_ingest_filters_and_dedupes(self):
        self.assertEqual((self.ins, self.dups), (3, 1))  # football dropped, one duplicate merged
        self.assertEqual(db.row("SELECT coverage FROM news WHERE url='https://example.com/a'")["coverage"], 2)
        self.assertIsNotNone(db.row("SELECT project_id FROM news WHERE url='https://example.com/d'")["project_id"])  # linked to Jeddah Tower

    def test_auth_required_and_bad_password(self):
        self.assertEqual(self.call("GET", "/api/dashboard")[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"email": "ceo@lyka.local", "password": "nope"})[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"email": " CEO@lyka.local ", "password": seed.DEFAULT_PW + " "})[0], 200)  # pasted with spaces

    def test_image_upload(self):
        import base64
        ck = self.login("manager@lyka.local")
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nrest-of-a-tiny-png").decode()
        code, r, _ = self.call("POST", "/api/upload", {"data": "data:image/png;base64," + png}, cookie=ck)
        self.assertEqual(code, 200)
        self.assertTrue(r["url"].startswith("/uploads/") and r["url"].endswith(".png"))
        # the uploaded file is served back
        with urllib.request.urlopen(self.base + r["url"]) as resp:
            self.assertTrue(resp.read().startswith(b"\x89PNG"))
        # a non-image is rejected
        self.assertEqual(self.call("POST", "/api/upload", {"data": base64.b64encode(b"not an image").decode()}, cookie=ck)[0], 415)
        # viewers cannot upload
        self.assertEqual(self.call("POST", "/api/upload", {"data": png}, cookie=self.login("viewer@lyka.local"))[0], 403)

    def test_connector_settings_and_dld_endpoints(self):
        ck = self.login("ceo@lyka.local")
        self.assertEqual(self.call("PUT", "/api/settings", {"dubai_pulse_url": "https://example.test/x"}, cookie=ck)[0], 200)
        _, s, _ = self.call("GET", "/api/settings", cookie=ck)
        self.assertEqual({p["key"]: p["value"] for p in s["items"]}["dubai_pulse_url"], "https://example.test/x")
        # DLD summary works with no data; with no Dubai Pulse key the sync uses DLD's open-data gateway (stubbed offline)
        self.assertEqual(self.call("GET", "/api/dld", cookie=ck)[0], 200)
        real = connectors._gateway_page
        connectors._gateway_page = lambda frm, to, skip, take=1000: [] if skip else [
            {"TRANSACTION_NUMBER": "1-1", "INSTANCE_DATE": "2026-12-18T10:00:00", "GROUP_EN": "Sales", "AREA_EN": "Business Bay",
             "PROJECT_EN": "Tower A", "PROP_SB_TYPE_EN": "Flat", "TRANS_VALUE": 2000000, "ACTUAL_AREA": 100, "IS_OFFPLAN_EN": "Off-Plan"},
            {"TRANSACTION_NUMBER": "1-2", "INSTANCE_DATE": "2026-12-18T11:00:00", "GROUP_EN": "Mortgage", "AREA_EN": "Business Bay", "TRANS_VALUE": 9000000}]
        try:
            _, r, _ = self.call("POST", "/api/dld/sync", cookie=ck)
        finally:
            connectors._gateway_page = real
        self.assertTrue(r["ok"], r)
        self.assertIn("DLD open data", r["detail"])
        _, d, _ = self.call("GET", "/api/dld", cookie=ck)
        self.assertEqual((d["sales"]["n"], d["sales"]["avg_amount"], d["sales"]["offplan_pct"]), (1, 2000000, 100.0))  # mortgages excluded
        self.assertIn("1 property sales", facts.dld_facts(d, True)[0]["fact"])
        # non-admins cannot read or write settings
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.login("manager@lyka.local"))[0], 403)

    def test_construction_photo_update_and_content(self):
        ck = self.login("manager@lyka.local")
        pid = self.call("GET", "/api/projects?q=Burj%20Azizi", cookie=ck)[1]["items"][0]["id"]
        body = {"date": "2026-12-15", "type": "construction_progress", "title": "Now at 42 of 131 floors", "image_url": "/uploads/abc123.jpg"}
        code, p, _ = self.call("POST", f"/api/projects/{pid}/events", body, cookie=ck)
        self.assertEqual(code, 200)
        ev = next(e for e in p["events"] if e["title"] == "Now at 42 of 131 floors")
        self.assertEqual((ev["image_url"], ev["type"]), ("/uploads/abc123.jpg", "construction_progress"))
        # a script/other-scheme image URL is refused
        bad = {**body, "image_url": "javascript:alert(1)"}
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/events", bad, cookie=ck)[0], 400)
        # content generated from that dated update
        code, idea, _ = self.call("POST", f"/api/projects/{pid}/events/{ev['id']}/ideas", cookie=ck)
        self.assertEqual(code, 200)
        self.assertIn("Now at 42 of 131 floors", idea["payload"]["topic_title"])
        self.assertEqual(idea["project_id"], pid)
        # viewers can't create content; a wrong project/update pair is 404
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/events/{ev['id']}/ideas", cookie=self.login("viewer@lyka.local"))[0], 403)
        self.assertEqual(self.call("POST", f"/api/projects/{pid + 1}/events/{ev['id']}/ideas", cookie=ck)[0], 404)

    def test_metric_refresh_needs_platform(self):
        ck = self.login("content@lyka.local")
        iid = self.call("POST", "/api/news/1/ideas", cookie=ck)[1]["id"]
        self.call("PUT", f"/api/ideas/{iid}", {"status": "published", "published_url": "https://example.com/not-social"}, cookie=ck)
        code, r, _ = self.call("POST", f"/api/ideas/{iid}/refresh", cookie=ck)
        self.assertEqual(code, 400)  # no YouTube/Instagram platform in the URL

    def test_full_flow(self):
        ck = self.login("ceo@lyka.local")
        code, d, _ = self.call("GET", "/api/dashboard", cookie=ck)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(d["counts"]["projects"], 15)
        code, n, _ = self.call("GET", "/api/news?q=emaar&region=Dubai", cookie=ck)
        self.assertEqual((code, n["total"]), (200, 1))
        nid = n["items"][0]["id"]
        code, det, _ = self.call("GET", f"/api/news/{nid}", cookie=ck)
        self.assertEqual(len(det["coverage_items"]), 1)
        code, idea, _ = self.call("POST", f"/api/news/{nid}/ideas", cookie=ck)
        self.assertEqual((code, idea["engine"]), (200, "rules"))
        fs = idea["payload"]["facts"]  # real figures from the article, attributed, and woven into the content
        self.assertEqual([f["fact"] for f in fs if f["kind"] == "article"],
                         ["The launch adds 1,250 units priced from AED 1.6 million, with handover in Q4 2029."])
        self.assertEqual(fs[0]["url"], "https://example.com/a")
        self.assertIn("1,250 units", idea["payload"]["hook"] + idea["payload"]["video_script"])
        self.assertIn("AED 1.6 million", idea["payload"]["caption_en"])
        self.assertFalse(idea["payload"]["ai_pending"])  # no AI engine in tests
        # an old idea can be rebuilt with today's figures; its workflow fields stay
        db.exec_("UPDATE content_ideas SET payload='{}', notes='keep me' WHERE id=?", (idea["id"],))
        code, again, _ = self.call("POST", f"/api/ideas/{idea['id']}/regenerate", cookie=ck)
        self.assertEqual((code, again["notes"]), (200, "keep me"))
        self.assertTrue(again["payload"]["facts"])
        code, idea, _ = self.call("PUT", f"/api/ideas/{idea['id']}", {"status": "published", "reach": 1200, "leads": 4}, cookie=ck)
        self.assertEqual((idea["status"], idea["leads"]), ("published", 4))
        self.assertEqual(self.call("PUT", f"/api/ideas/{idea['id']}", {"status": "bogus"}, cookie=ck)[0], 400)
        # project status change writes history automatically
        pid = self.call("GET", "/api/projects?q=Creek%20Tower", cookie=ck)[1]["items"][0]["id"]
        code, p, _ = self.call("PUT", f"/api/projects/{pid}", {"status": "Under Construction", "change_note": "Restart announced"}, cookie=ck)
        self.assertEqual(p["events"][0]["title"], "Status changed: On Hold → Under Construction")
        self.assertEqual(p["events"][0]["type"], "resumed")
        code, r, _ = self.call("GET", "/api/reports?period=month", cookie=ck)
        self.assertEqual(code, 200)
        self.assertEqual(r["ideas"]["leads"], 4)
        self.assertEqual(self.call("POST", "/api/reports/digest?period=week", cookie=ck)[1]["engine"], "rules")
        self.assertEqual(self.call("GET", "/api/reports?period=decade", cookie=ck)[0], 400)

    def test_roles(self):
        ck = self.login("viewer@lyka.local")
        self.assertEqual(self.call("GET", "/api/news", cookie=ck)[0], 200)
        self.assertEqual(self.call("POST", "/api/news/1/ideas", cookie=ck)[0], 403)
        self.assertEqual(self.call("POST", "/api/projects", {"name": "X"}, cookie=ck)[0], 403)
        ck = self.login("content@lyka.local")
        self.assertEqual(self.call("PUT", "/api/projects/1", {"status": "Completed"}, cookie=ck)[0], 403)
        self.assertEqual(self.call("GET", "/api/users", cookie=ck)[0], 403)
        ck = self.login("manager@lyka.local")
        code, p, _ = self.call("POST", "/api/projects", {"name": "Test Tower", "height_m": "300", "floors": "70"}, cookie=ck)
        self.assertEqual((code, p["height_m"], p["floors"]), (200, 300.0, 70))
        self.assertEqual(self.call("POST", "/api/projects", {"name": "Bad", "status": "Nope"}, cookie=ck)[0], 400)

    def test_rejects_non_json_post(self):
        req = urllib.request.Request(self.base + "/api/login", method="POST", data=b"email=x", headers={"Content-Type": "application/x-www-form-urlencoded"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 415)

    def test_static_and_traversal(self):
        with urllib.request.urlopen(self.base + "/../app/db.py") as r:
            self.assertIn(b"<!DOCTYPE html>", r.read())  # falls back to the SPA, never serves source

    def test_live_stream_pushes_and_replays(self):
        """An open browser gets each change within moments; a reconnecting one gets what it missed."""
        ck = self.login("viewer@lyka.local")
        before = live.last_id()

        def read_events(headers, want):
            req = urllib.request.Request(self.base + "/api/stream", headers={"Cookie": ck, **headers})
            got = []
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.headers.get("Content-Type"), "text/event-stream")
                kind = None
                for raw in r:
                    line = raw.decode().strip()
                    if line.startswith("event: "):
                        kind = line[7:]
                    elif line.startswith("data: ") and kind:
                        got.append((kind, json.loads(line[6:])))
                        if len([g for g in got if g[0] != "hello"]) >= want:
                            return got
            return got

        threading.Timer(0.5, lambda: live.publish("calendar", {"added": [{"id": 1}]})).start()
        got = read_events({}, 1)
        self.assertEqual(got[0][0], "hello")
        self.assertIn(("calendar", {"added": [{"id": 1}]}), got)
        live.publish("project", {"id": 7})
        replay = read_events({"Last-Event-ID": str(before)}, 2)  # missed both events while "offline"
        self.assertEqual([k for k, _ in replay if k != "hello"], ["calendar", "project"])
        self.assertEqual(self.call("GET", "/api/stream")[0], 401)  # never streams to anonymous visitors

    def test_new_story_updates_project_calendar_and_ideas_live(self):
        p = db.row("SELECT * FROM projects WHERE slug='burj-azizi'")
        src = db.row("SELECT * FROM sources LIMIT 1")
        now = ingest.datetime.now(ingest.timezone.utc)
        pub = now.strftime("%a, %d %b %Y %H:%M:%S GMT")
        launch = (now + ingest.timedelta(days=20)).strftime("%d %B %Y")
        rss = f"""<rss><channel>
<item><title>Burj Azizi construction delayed as Azizi revises plans</title><link>https://example.com/live1</link><pubDate>{pub}</pubDate>
<description>The Dubai developer said work is paused.</description></item>
<item><title>Emaar to launch Dubai Hills waterfront villas tomorrow</title><link>https://example.com/live2</link><pubDate>{pub}</pubDate>
<description>Sales open on {launch} for investors and expat buyers, with off-plan payment plans.</description></item>
</channel></rss>""".encode()
        seen = live.last_id()
        new = []
        ingest.store_items(ingest.parse_feed(rss), src, new)
        self.assertEqual(len(new), 2)
        ingest.announce(new)
        kinds = [k for _, k, _ in live.since(seen)]
        for k in ("news", "project", "calendar"):
            self.assertIn(k, kinds)
        sig = db.row("SELECT * FROM project_events WHERE project_id=? AND type='news_signal'", (p["id"],))
        self.assertEqual((sig["suggested_status"], sig["source_url"]), ("On Hold", "https://example.com/live1"))
        self.assertEqual(db.row("SELECT status FROM projects WHERE id=?", (p["id"],))["status"], p["status"])  # a person confirms it
        dates = [e["date"] for e in db.rows("SELECT date FROM events WHERE news_id=? ORDER BY date", (new[1]["id"],))]
        tomorrow = (now.astimezone(ingest.DUBAI_TZ).date() + ingest.timedelta(days=1)).isoformat()
        self.assertIn(tomorrow, dates)
        self.assertIn((now + ingest.timedelta(days=20)).date().isoformat(), dates)
        ingest.announce(new)  # a repeat run adds nothing twice
        self.assertEqual(len(db.rows("SELECT 1 FROM events WHERE news_id=?", (new[1]["id"],))), len(dates))
        # the Dubai launch is relevant enough to get a content idea without anyone clicking
        auto = db.row("SELECT * FROM content_ideas WHERE news_id=?", (new[1]["id"],))
        self.assertIsNotNone(auto)
        self.assertIsNone(auto["created_by"])
        # the signal is shown for review; applying it records history and clears it
        ck = self.login("manager@lyka.local")
        dash = self.call("GET", "/api/dashboard", cookie=ck)[1]
        self.assertIn(sig["id"], [e["id"] for e in dash["signals_to_review"]])
        code, pj, _ = self.call("PUT", f"/api/projects/{p['id']}", {"status": "On Hold", "change_source": sig["source_url"], "resolve_signal": sig["id"]}, cookie=ck)
        self.assertEqual((code, pj["status"]), (200, "On Hold"))
        self.assertIsNone(db.row("SELECT suggested_status FROM project_events WHERE id=?", (sig["id"],))["suggested_status"])
        self.assertEqual(self.call("POST", f"/api/projects/{p['id']}/signals/{sig['id']}/dismiss", cookie=self.login("content@lyka.local"))[0], 403)

    def test_communities_rankings_and_whats_new(self):
        """SkyscraperCity's structure: community pages with live DLD sales, auto status lists, one live activity feed."""
        self.assertEqual(db.row("SELECT district FROM projects WHERE slug='burj-khalifa'")["district"], "Downtown Dubai")
        db.exec_("INSERT INTO dld_transactions(uid,txn_date,area,grp,amount,area_sqm,offplan,project) VALUES('t-bb-1','2026-12-20','BUSINESS BAY','Sales',2000000,100,1,'Test Tower BB')")
        self.addCleanup(db.exec_, "DELETE FROM dld_transactions WHERE uid='t-bb-1'")  # other tests count DLD rows
        ck = self.login("viewer@lyka.local")
        code, ds, _ = self.call("GET", "/api/districts", cookie=ck)
        bb = next(x for x in ds["items"] if x["name"] == "Business Bay")
        self.assertEqual((code, bb["sales"], bb["offplan_pct"]), (200, 1, 100.0))
        code, d, _ = self.call("GET", "/api/districts/Business%20Bay", cookie=ck)
        self.assertEqual((code, d["market"]["sales"]["n"], d["market"]["top_projects"][0]["k"]), (200, 1, "Test Tower BB"))
        self.assertEqual(self.call("GET", "/api/districts/Atlantis", cookie=ck)[0], 404)
        code, r, _ = self.call("GET", "/api/rankings?city=Dubai&class=Supertall", cookie=ck)
        done = next(g for g in r["groups"] if g["group"] == "Completed & topped out")
        self.assertIn("Burj Khalifa", [p["name"] for p in done["items"]])
        self.assertTrue(all(p["height_m"] >= 300 for g in r["groups"] for p in g["items"]))
        code, feed, _ = self.call("GET", "/api/activity?kind=news", cookie=ck)
        self.assertEqual(code, 200)
        self.assertTrue(feed["items"] and all(i["kind"] == "news" and i["ts"].endswith("Z") for i in feed["items"]))
        self.assertEqual(self.call("GET", "/api/activity?kind=gossip", cookie=ck)[0], 400)

    def test_floor_counter_team_report_follow(self):
        ck = self.login("manager@lyka.local")
        pid = db.row("SELECT id FROM projects WHERE slug='jeddah-tower'")["id"]
        db.exec_("UPDATE projects SET floors=150 WHERE id=?", (pid,))
        for date, floor in (("2026-09-01", 70), ("2026-12-01", 100)):
            code, p, _ = self.call("POST", f"/api/projects/{pid}/events", {"date": date, "title": f"Now at {floor} floors", "type": "construction_progress", "floor": floor}, cookie=ck)
            self.assertEqual(code, 200)
        g = p["progress"]
        self.assertEqual((g["floors_built"], g["pct"]), (100, 67))
        self.assertAlmostEqual(g["pace_per_month"], 10.0, delta=0.3)
        self.assertTrue("2027-04-01" < g["projected_topout"] < "2027-06-01")
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/events", {"date": "2026-12-02", "title": "x", "floor": 999}, cookie=ck)[0], 400)
        # any team member can report a status change; it waits for a manager
        vk = self.login("viewer@lyka.local")
        code, p, _ = self.call("POST", f"/api/projects/{pid}/reports", {"status": "Topped Out", "note": "Crown visible", "source_url": "https://example.com/jt"}, cookie=vk)
        self.assertEqual((code, p["status"]), (200, db.row("SELECT status FROM projects WHERE id=?", (pid,))["status"]))
        rep = next(e for e in p["events"] if e["type"] == "team_report")
        self.assertEqual((rep["suggested_status"], rep["reporter"], rep["verification"]), ("Topped Out", "Viewer", "unverified"))
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/reports", {"status": "Bogus"}, cookie=vk)[0], 400)
        self.assertIn(rep["id"], [e["id"] for e in self.call("GET", "/api/dashboard", cookie=ck)[1]["signals_to_review"]])
        # follows: the viewer follows the project and sees its activity on the dashboard
        code, f, _ = self.call("POST", "/api/follows", {"kind": "project", "ref": str(pid)}, cookie=vk)
        self.assertEqual((code, f["follows"]), (200, [{"kind": "project", "ref": str(pid)}]))
        self.assertIn(pid, [a["project_id"] for a in self.call("GET", "/api/dashboard", cookie=vk)[1]["following"]])
        self.assertEqual(self.call("POST", "/api/follows", {"kind": "district", "ref": "Atlantis"}, cookie=vk)[0], 400)
        self.assertEqual(self.call("POST", "/api/follows", {"kind": "project", "ref": str(pid), "on": False}, cookie=vk)[1]["follows"], [])

    def test_project_lead_from_news(self):
        src = db.row("SELECT * FROM sources LIMIT 1")
        pub = ingest.datetime.now(ingest.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        rss = f"""<rss><channel><item><title>Developer unveils 450m Skyview Tower with 101 floors in Business Bay</title>
<link>https://example.com/lead1</link><pubDate>{pub}</pubDate><description>Residential supertall launch in Dubai.</description></item></channel></rss>""".encode()
        new = []
        ingest.store_items(ingest.parse_feed(rss), src, new)
        self.assertEqual(new[0]["district"], "Business Bay")
        ingest.announce(new)
        lead = db.row("SELECT * FROM project_leads WHERE news_id=?", (new[0]["id"],))
        self.assertEqual((lead["height_m"], lead["floors"], lead["district"], lead["state"]), (450, 101, "Business Bay", "open"))
        ck = self.login("manager@lyka.local")
        code, p, _ = self.call("POST", "/api/projects", {"name": "Skyview Tower", "height_m": 450, "floors": 101, "district": "Business Bay",
                                                         "use_type": "Res", "lead_id": lead["id"]}, cookie=ck)
        self.assertEqual((code, p["district"], p["height_class"]), (200, "Business Bay", "Supertall"))
        self.assertEqual(db.row("SELECT state FROM project_leads WHERE id=?", (lead["id"],))["state"], "created")
        self.assertEqual([n["url"] for n in p["news"]], ["https://example.com/lead1"])
        self.assertEqual(self.call("POST", "/api/projects", {"name": "X", "use_type": "Castle"}, cookie=ck)[0], 400)

    def test_project_import(self):
        ck = self.login("manager@lyka.local")
        text = "#U/C | Import Test Tower | 363m | 108F | Res | Business Bay\n#COMPLETED | Burj Khalifa | 828m | 163F | Downtown Dubai\n|  |"
        code, r, _ = self.call("POST", "/api/projects/import", {"text": text, "source_url": "https://example.com/list"}, cookie=ck)
        self.assertEqual((code, [c["name"] for c in r["created"]], r["skipped"]), (200, ["Import Test Tower"], ["Burj Khalifa"]))
        p = db.row("SELECT * FROM projects WHERE name='Import Test Tower'")
        self.assertEqual((p["district"], p["status"], p["height_m"], p["region"], p["sources"]), ("Business Bay", "Under Construction", 363.0, "Dubai", '["https://example.com/list"]'))
        self.assertEqual(self.call("POST", "/api/projects/import", {"text": text}, cookie=self.login("content@lyka.local"))[0], 403)

    def test_live_poll_fallback(self):
        """Long polling (for Cloudflare quick tunnels, which buffer event streams) delivers the same events."""
        ck = self.login("viewer@lyka.local")
        code, hs, _ = self.call("GET", "/api/poll?after=-1", cookie=ck)
        self.assertEqual((code, hs["events"], hs["gap"]), (200, [], False))
        start = hs["last"]
        threading.Timer(0.5, lambda: live.publish("calendar", {"added": [{"id": 2}]})).start()
        t0 = time.monotonic()
        code, got, _ = self.call("GET", f"/api/poll?after={start}", cookie=ck)  # waits for the event
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual([(e["kind"], e["data"]) for e in got["events"]], [("calendar", {"added": [{"id": 2}]})])
        live.publish("project", {"id": 9})
        code, again, _ = self.call("GET", f"/api/poll?after={start}", cookie=ck)  # a slow page catches up at once
        self.assertEqual([e["kind"] for e in again["events"]], ["calendar", "project"])
        self.assertEqual(again["last"], again["events"][-1]["id"])
        self.assertEqual(self.call("GET", "/api/poll?after=-1")[0], 401)

    def test_live_state_endpoint(self):
        ck = self.login("viewer@lyka.local")
        code, st, _ = self.call("GET", "/api/live", cookie=ck)
        self.assertEqual(code, 200)
        self.assertIn("running", st["sync"])


class LiveParts(unittest.TestCase):
    def test_bus_wait_and_gap(self):
        a = live.publish("news", {"count": 1})
        self.assertEqual([e[0] for e in live.since(a - 1)], [a])
        threading.Timer(0.2, lambda: live.publish("idea", {"id": 1})).start()
        self.assertEqual(live.wait(live.last_id(), 3)[0][1], "idea")
        self.assertEqual(live.wait(live.last_id(), 0.1), [])
        for _ in range(600):
            live.publish("sync", {})
        self.assertIsNone(live.since(a))  # too old for the buffer: the browser is told to redraw instead

    def test_communities_and_leads_detect(self):
        self.assertEqual(ingest.classify("Emaar launches waterfront towers in Business Bay")["district"], "Business Bay")
        self.assertEqual(ingest.classify("JVC rents climb as Dubai tenants move inland")["district"], "Jumeirah Village Circle")
        self.assertIsNone(ingest.classify("Downtown Manhattan office tower sold in New York")["district"])  # only Dubai/UAE stories
        lead = lambda t, pid=None: ingest.project_lead({"title": t, "summary": "", "project_id": pid, "region": "Dubai"})
        self.assertEqual(lead("Binghatti reveals 557m residential tower"), (557.0, None))
        self.assertEqual(lead("New 80-storey hotel tower planned for Dubai Marina"), (None, 80))
        self.assertIsNone(lead("Tower sells 300 sq m penthouse for AED 50 million"))  # area, not height
        self.assertIsNone(lead("Prince Alwaleed's $470m hotel deal"))  # money, not height
        self.assertIsNone(ingest.project_lead({"title": "Oman hotel tower adds 30 floors", "summary": "", "project_id": None, "region": "GCC"}))  # small, outside UAE
        self.assertIsNone(lead("Burj Azizi reaches 725m", 3))  # already a tracked project
        self.assertEqual(server.places.height_class(828), "Megatall")

    def test_parse_ssc_title_lines(self):
        P = server.places.parse_ssc_line
        self.assertEqual(P("#U/C | Bayz 101 Tower | 363m | 108F | Res | Business Bay"),
                         {"status": "Under Construction", "name": "Bayz 101 Tower", "height_m": 363.0, "floors": 108, "use_type": "Res", "district": "Business Bay", "city": "Dubai"})
        d = P("#UNDER C | Canal Crown | 184m + 178m | 2x36F | Res | Business Bay")
        self.assertEqual((d["height_m"], d["floors"]), (184.0, 36))
        d = P("#GROUND WORKS | Tiger Sky Tower | 600m+ | 120F+ | Res | Business Bay")
        self.assertEqual((d["status"], d["height_m"], d["floors"]), ("Ground Works", 600.0, 120))
        d = P("#GROUND WORKS | Avarra by Palace | 78F | ???m | Res | Business Bay")
        self.assertEqual((d["name"], d["height_m"], d["floors"]), ("Avarra by Palace", None, 78))
        d = P("ISLAMABAD | CIELO Tower | 28 Fl | MIX | U/C")
        self.assertEqual((d["city"], d["name"], d["floors"], d["use_type"], d["status"]), ("Islamabad", "CIELO Tower", 28, "Mixed-Use", "Under Construction"))
        self.assertIsNone(P("   "))

    def test_content_safety_checks(self):
        p = {"hook": "Off-plan is a safe bet in this booming market.", "video_script": "3-15s Off-plan sales hit 67.3% (Source: Construction Week)",
             "caption_en": "", "hashtags": ["#DubaiRealEstate", "#dubairealestate", "#LykaRealty"]}
        facts_ = [{"fact": "67.3% of those sales were off-plan.", "source": "Dubai Land Department open data"}]
        self.assertEqual(ai.risky_claims(p), ["safe bet", "booming"])
        self.assertEqual(ai.misattributed(p, facts_), ["67.3% is credited to Construction Week, but it comes from Dubai Land Department open data"])
        self.assertEqual(ai.dedupe_tags(p["hashtags"]), ["#DubaiRealEstate", "#LykaRealty"])
        self.assertEqual(ai.risky_claims({"hook": "Prices rose 4% this quarter, per DLD."}), [])

    def test_related_facts_must_share_a_name(self):
        n = {"title": "Aldar launches $8.2bn Dubai masterplan, its biggest city project", "source_name": "CW", "url": "", "published_at": "2026-12-14"}
        unrelated = {"title": "Azizi breaks ground on US $1.28bn Endowment District", "summary": "Azizi Developments has broken ground on a $1.28bn district.",
                     "source_name": "Big Project ME", "url": "https://x", "published_at": "2026-12-14"}
        related = {"title": "Aldar unveils The Grounds in Dubai", "summary": "Aldar launches The Grounds with nearly 12,000 homes.",
                   "source_name": "Arabian Business", "url": "https://y", "published_at": "2026-12-14"}
        got = facts.for_news(n, [unrelated, related])
        self.assertEqual([f["source"] for f in got if f["kind"] == "related"], ["Arabian Business"])
        self.assertEqual(facts.extract_facts("Dubai sales hit AED 2bn in the third quarter, says the land department.\n"
                                             "The post Azizi breaks ground on US $1.28bn district appeared first on Big Project ME."),
                         ["Dubai sales hit AED 2bn in the third quarter, says the land department."])
        self.assertNotIn("appeared first", ingest.clean("<p>Sales rose 5%.</p> The post Azizi breaks ground appeared first on Big Project ME."))

    def test_status_signal(self):
        cases = {"Tower project cancelled after review": "Cancelled", "Mega tower construction delayed to 2029": "On Hold",
                 "Burj Azizi tops out at 725m": "Topped Out", "Museum officially opens in Abu Dhabi": "Completed",
                 "Developer breaks ground on 100-storey tower": "Under Construction", "Council approves new skyscraper": "Approved",
                 "Prices rise in Dubai Marina": None}
        for title, want in cases.items():
            self.assertEqual(ingest.status_signal(title), want, title)

    def test_future_dates_are_conservative(self):
        today = ingest.datetime.now(ingest.DUBAI_TZ).date()
        pub = f"{today.isoformat()}T08:00:00Z"
        self.assertEqual([d for d, _ in ingest.future_dates("Metro line opens tomorrow", "", pub)], [(today + ingest.timedelta(days=1)).isoformat()])
        soon = today + ingest.timedelta(days=40)
        self.assertEqual([d for d, _ in ingest.future_dates(f"Expo launch set for {soon.day} {soon:%B}", "", pub)], [soon.isoformat()])
        self.assertEqual([d for d, _ in ingest.future_dates(f"Registration opens {soon:%B} {soon.day}, {soon.year} for the auction", "", pub)], [soon.isoformat()])
        self.assertEqual(ingest.future_dates(f"Christmas market launches, running until {soon.day} {soon:%B}", "", pub), [])  # an end date
        self.assertEqual(ingest.future_dates("Property Expo opens on 19 December", "", "2024-12-01T08:00:00Z"), [])  # old article in the feed
        self.assertEqual(ingest.future_dates("Sales rose 20% on 15 January", "", pub), [])  # no event verb: a past figure, not a plan
        past = today - ingest.timedelta(days=10)
        self.assertEqual(ingest.future_dates(f"Tower completed on {past.day} {past:%B}", "", pub), [])  # past date
        self.assertEqual(ingest.future_dates("Launch planned for 2031", "", pub), [])  # too vague to put on a calendar


class LocalModel(unittest.TestCase):
    def test_reasoning_models_do_not_spend_the_budget_thinking(self):
        self.assertEqual(ai._think("qwen3:8b"), {"think": False})
        self.assertEqual(ai._think("gpt-oss:20b"), {"think": "low"})
        self.assertEqual(ai._think("gemma3:12b"), {})  # not a thinking model: sending "think" would be refused

    def test_tamil_spellings_are_fixed(self):
        self.assertEqual(ai.fix_tamil("டுபாய் சந்தை"), "துபாய் சந்தை")
        self.assertEqual(ai.fix_tamil("ல்யா ரியல் எஸ்டேட்டுக்கு DM செய்யவும்"), "Lyka Realty-க்கு DM செய்யவும்")
        self.assertEqual(ai.fix_tamil("லைகா ரியல்டியின் குழு"), "Lyka Realty-யின் குழு")
        self.assertIsNone(ai.fix_tamil(None))

    def test_rules_ideas_have_no_duplicate_hashtags(self):
        item = {"title": "Dubai off-plan sales rise in Dubai Marina", "summary": "Dubai off-plan sales rose.", "region": "Dubai",
                "category": "Market", "tags": "offplan", "source_name": "Test", "url": "http://x", "published_at": "2026-12-20"}
        _, p, _ = ai.recommend(item)
        tags = [t.lower() for t in p["hashtags"]]
        self.assertEqual(len(tags), len(set(tags)))


if __name__ == "__main__":
    unittest.main()
