"""Real facts for content: read the publisher's article and keep the sentences that carry figures.

Content built from these always shows where each figure came from (source + date), so the team
can check it before publishing. Nothing here invents numbers.
"""
import html
import json
import re
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LykaIntel/1.0"
FIGURE = re.compile(
    r"(?:AED|Dhs?|US\$|USD|SAR|QAR|£|€|\$|Rs\.?|INR)\s?\d[\d,.]*\s?(?:bn|billion|million|mn|m|k|crore|lakh)?\b"
    r"|\b\d[\d,.]*\s?(?:billion|million|bn|mn|crore|lakh)\b"
    r"|\b\d+(?:\.\d+)?\s?(?:%|per ?cent|percent)"
    r"|\b\d[\d,]*\s?(?:sq ?ft|sqft|sqm|square (?:feet|foot|metres?|meters?)|hectares?|acres?|km)\b"
    r"|\b\d[\d,]*\s?(?:units|homes|villas|apartments|residences|townhouses|plots|towers|buildings|floors|storeys|stories|"
    r"deals|transactions|sales|mortgages|rooms|keys|bedrooms?|stations|gates|runways|passengers|jobs)\b"
    r"|\b\d{2,4}(?:\.\d+)?\s?(?:m|metres|meters)\s(?:tall|high)\b"
    r"|\b(?:Q[1-4]|H[12])\s?20\d\d\b|\b20[2-4]\d\b",
    re.I)
NOISE = re.compile(r"subscribe|newsletter|cookie|all rights reserved|magazine|sign up|follow us|illustrative purpose|"
                   r"click here|read more|advertis|copyright|terms of use|privacy policy|download (?:the|our) app", re.I)
STOP = set("the a an of in on at to for and or with by from as is are be its it this that will has have was were says said".split())


class _Paragraphs(HTMLParser):
    """Collect <p> text, skipping scripts, navigation and footers."""
    SKIP = {"script", "style", "nav", "footer", "aside", "form", "header", "noscript"}

    def __init__(self):
        super().__init__()
        self.skip = self.inp = 0
        self.cur, self.out = [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "p" and not self.skip:
            self.inp += 1
            self.cur = []

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "p" and self.inp:
            self.inp -= 1
            txt = re.sub(r"\s+", " ", "".join(self.cur)).strip()
            if len(txt) > 60:  # noise is filtered per sentence later, so one credit line can't sink a paragraph
                self.out.append(txt)

    def handle_data(self, data):
        if self.inp and not self.skip:
            self.cur.append(data)


def fetch_article(url, timeout=15):
    """Main text of a publisher page, or '' (Google News redirect links can't be read directly)."""
    if not url or "news.google.com" in url:
        return ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if "html" not in (r.headers.get("Content-Type") or "html"):
                return ""
            raw = r.read(2_000_000).decode("utf-8", "replace")
    except Exception:
        return ""
    p = _Paragraphs()
    try:
        p.feed(raw)
    except Exception:
        pass
    text = "\n".join(p.out)
    ld = _ld_body(raw)  # many news sites put the full story in JSON-LD even when the visible body is built by scripts
    return (ld if len(ld) > len(text) else text)[:20000]


def _ld_body(raw):
    best = ""
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', raw, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = [data]
        while stack:
            d = stack.pop()
            if isinstance(d, list):
                stack += d
            elif isinstance(d, dict):
                b = d.get("articleBody")
                if isinstance(b, str) and len(b) > len(best):
                    best = b
                stack += [v for v in d.values() if isinstance(v, (dict, list))]
    best = re.sub(r"<[^>]+>", " ", html.unescape(best))
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in re.split(r"\n+|(?<=[.!?])\s{2,}", best) if ln.strip())


def _tokens(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP and len(w) > 2}


# WordPress feeds end every item with "The post <headline> appeared first on <site>." It is not a fact.
BOILERPLATE = re.compile(r"The post .{3,400}? appeared first on [^.\n]{2,120}\.?|Continue reading.*$|Read more.*$", re.I)
GENERIC = set("dubai uae abu dhabi emirates saudi project projects launch launches launched new tower towers city homes property real estate "
              "market sales billion million developer development first biggest largest record deal plan plans masterplan".split())


def salient(title):
    """Distinctive words of a headline (names, places), for telling whether two stories are about the same thing."""
    return {w for w in _tokens(title) if len(w) > 3 and w not in GENERIC and not w.isdigit()}


def extract_facts(text, title="", limit=6):
    """Sentences that contain a figure, ranked by overlap with the headline and position in the article."""
    text = BOILERPLATE.sub("", text or "")
    title_t = _tokens(title)
    sentences = [(pi, s) for pi, para in enumerate((text or "").split("\n"))
                 for s in re.split(r"(?<=[.!?])\s+(?=[^\W\d_]|[\"'“])", para)]
    scored, seen = [], set()
    for pos, (pi, s) in enumerate(sentences):
        s = s.strip()
        # Body sentences end with punctuation; unpunctuated lines are only trusted as the standfirst
        # (first paragraphs) - further down they are usually sidebar/related-story headlines.
        if not (40 <= len(s) <= 320) or NOISE.search(s) or (pi > 1 and not re.search(r"[.!?][\"'”’]?$", s)):
            continue
        figs = FIGURE.findall(s)
        if not figs:
            continue
        overlap = len(_tokens(s) & title_t)
        # Year-only sentences are weak evidence; real amounts, counts and percentages are strong.
        strong = sum(1 for f in figs if not re.fullmatch(r"20[2-4]\d", f.strip()))
        if strong == 0 and overlap < 2:
            continue
        key = re.sub(r"\W+", "", s.lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        scored.append((overlap * 3 + strong * 2 - pos * 0.15, s))
    return [s for _, s in sorted(scored, key=lambda x: -x[0])[:limit]]


def title_figures(title):
    return [f.strip() for f in FIGURE.findall(title or "") if not re.fullmatch(r"20[2-4]\d", f.strip())]


def project_facts(p, events=()):
    """Facts from a structured project record (already sourced and verification-labelled)."""
    out = []
    done = p.get("status") == "Completed"
    if p.get("height_m"):
        out.append(f"{p['name']} {'stands' if done else 'is planned'} at {p['height_m']:g} m" + (f" with {p['floors']} floors." if p.get("floors") else "."))
    if p.get("value_usd"):
        v = p["value_usd"]
        out.append(f"Estimated value: US${v / 1e9:.1f} billion." if v >= 1e9 else f"Estimated value: US${v / 1e6:.0f} million.")
    if p.get("developer"):
        out.append(f"Developer: {p['developer']}.")
    if p.get("status"):
        out.append(f"Completed {p['completion_on']}." if done and p.get("completion_on") else
                   f"Current status: {p['status']}" + (f"; expected completion {p['completion_on']}." if p.get("completion_on") else "."))
    if p.get("change_summary"):
        out.append(p["change_summary"])
    for e in list(events)[:3]:
        out.append(f"{e['date']}: {e['title']}.")
    return out


def facts_json(facts, source, url, date):
    return json.dumps([{"fact": f, "source": source, "url": url, "date": date} for f in facts], ensure_ascii=False)


def _f(fact, source, url, date, kind):
    return {"fact": fact, "source": source or "", "url": url or "", "date": (date or "")[:10], "kind": kind}


def for_news(n, related=(), project=None, events=(), dld=None, alternates=()):
    """All sourced facts for one news item. Order of trust: the publisher's article, the full text the feed carried,
    the same story at another outlet, the feed summary, then the headline. Then project, related coverage and DLD data."""
    src = (n.get("source_name"), n.get("url"), n.get("published_at"))
    out = [_f(s, *src, "article") for s in extract_facts(fetch_article(n.get("url")), n.get("title"))]
    if not out and n.get("body"):
        out = [_f(s, *src, "article") for s in extract_facts(n["body"], n.get("title"))]
    for a in alternates:  # same story (duplicate-detected) from a readable publisher
        if out:
            break
        out = [_f(s, a.get("source_name"), a.get("url"), a.get("published_at"), "article")
               for s in extract_facts(a.get("body") or fetch_article(a.get("url")), a.get("title"))]
    if not out:
        out = [_f(s, *src, "summary") for s in extract_facts(n.get("summary") or "", n.get("title"), limit=3)]
    if not out and title_figures(n.get("title")):
        out = [_f(n["title"], *src, "headline")]
    if project:
        out += [_f(s, "Portal project record", "", project.get("updated_at"), "project") for s in project_facts(project, events)[:4]]
    key = salient(n.get("title"))
    for r in related:  # other outlets' recent reporting on the same topic - context, never presented as this story's facts
        if not key & salient(f"{r.get('title') or ''} {(r.get('summary') or '')[:300]}"):
            continue  # same category and region is not enough: an Azizi story is no context for an Aldar launch
        out += [_f(s, r.get("source_name"), r.get("url"), r.get("published_at"), "related")
                for s in extract_facts(r.get("body") or r.get("summary") or "", r.get("title"), limit=1)]
    out += dld_facts(dld, (n.get("region") == "Dubai" or n.get("city") == "Dubai"))
    return out


def for_project(p, events=(), dld=None):
    return ([_f(s, "Portal project record", "", p.get("updated_at"), "project") for s in project_facts(p, events)]
            + dld_facts(dld, p.get("city") == "Dubai"))


def dld_facts(dld, applies):
    """Dubai Land Department registered sales (official open data), only for Dubai items and only when data is on file."""
    if not applies or not dld or not dld.get("total"):
        return []
    src, sales = "Dubai Land Department open data", dld.get("sales") or {}
    if not sales.get("n"):
        return [_f(f"{dld['total']:,} registered transactions on file, latest dated {dld['latest']}.", src, "", dld["latest"], "dld")]
    period = f"{sales['since']} to {sales['until']}"
    out = [_f(f"Dubai registered {sales['n']:,} property sales worth AED {sales['value'] / 1e9:.2f} billion ({period}), "
              f"average AED {sales['avg_amount']:,.0f} per sale.", src, "", sales["until"], "dld")]
    if sales.get("offplan_pct") is not None:
        out.append(_f(f"{sales['offplan_pct']:g}% of those sales were off-plan.", src, "", sales["until"], "dld"))
    if sales.get("per_sqft"):
        out.append(_f(f"Average sale price: about AED {sales['per_sqft']:,.0f} per sq ft.", src, "", sales["until"], "dld"))
    top = (dld.get("sales_by_area") or [])[:3]
    if top:
        out.append(_f("Busiest areas by sales: " + "; ".join(f"{a['k']} ({a['n']:,}, avg AED {a['avg_amount']:,.0f})" for a in top) + ".",
                      src, "", sales["until"], "dld"))
    return out
