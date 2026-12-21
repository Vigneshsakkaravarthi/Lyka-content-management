"""Run: python -m unittest discover tests   (offline: no network, no API key needed)"""
import json
import os
import sys
import tempfile
import threading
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

from app import ai, connectors, db, facts, ingest, seed, server  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
