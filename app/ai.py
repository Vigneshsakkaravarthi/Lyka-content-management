"""Content recommendations and digests.

Engine 'claude' (Anthropic API, when ANTHROPIC_API_KEY is set) or engine 'rules'
(deterministic templates, always available). The UI shows which engine produced each idea.
"""
import json
import os
import re
import time
import urllib.request

MODEL = os.environ.get("LYKA_MODEL", "claude-opus-5-5")
# Open-source / self-hosted option: any OpenAI-compatible endpoint (e.g. Ollama at
# http://localhost:11434/v1). Needs no paid key. Set LYKA_AI_BASE_URL to turn it on.
OSS_BASE = os.environ.get("LYKA_AI_BASE_URL")
OSS_MODEL = os.environ.get("LYKA_AI_MODEL", "")
OSS_KEY = os.environ.get("LYKA_AI_KEY", "")
OLLAMA = os.environ.get("LYKA_OLLAMA_URL", "http://127.0.0.1:11434")
PREFERRED = ["gpt-oss:20b", "gemma3:12b", "qwen3:8b", "gemma3:4b", "qwen3:4b", "llama3.1:8b", "llama3.2:3b"]  # best Tamil first
_detected = {"at": 0.0, "cfg": None}


def oss_config():
    """(base_url, model) for an open-source model: LYKA_AI_BASE_URL if set, else a local Ollama if one is running with a model."""
    if OSS_BASE:
        return OSS_BASE, OSS_MODEL or "llama3.1"
    if time.time() - _detected["at"] > 60:  # re-check once a minute, so starting Ollama later is picked up
        _detected["at"], _detected["cfg"] = time.time(), None
        try:
            with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2) as r:
                names = [m["name"] for m in json.loads(r.read()).get("models", [])]
            pick = OSS_MODEL if OSS_MODEL in names else next((m for m in PREFERRED if m in names), names[0] if names else None)
            if pick:
                _detected["cfg"] = (OLLAMA + "/v1", pick)
        except Exception:
            pass
    return _detected["cfg"]

LIST = {"type": "array", "items": {"type": "string"}}
STR = {"type": "string"}
FIELDS = {
    "why_important": STR, "audience_relevance": STR, "tamil_relevance": STR, "target_audience": STR,
    "suitable_for_reels": {"type": "boolean"}, "suitable_for_educational": {"type": "boolean"},
    "suitable_for_trending": {"type": "boolean"}, "attracts_buyers_investors": {"type": "boolean"},
    "lead_potential": {"type": "string", "enum": ["high", "medium", "low"]}, "lead_potential_reason": STR,
    "topic_title": STR, "hook": STR, "reel_concepts": LIST, "video_script": STR, "educational_ideas": LIST,
    "trending_angles": LIST, "tamil_ideas": LIST, "english_ideas": LIST, "caption_en": STR, "caption_ta": STR,
    "hashtags": LIST, "seo_keywords": LIST, "cta": LIST, "lead_opportunities": LIST,
}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}

SYSTEM = """You are the content strategist for Lyka Realty, a Tamil-speaking real estate agency in Dubai, UAE.
Its audience: Tamil-speaking residents of Dubai and the UAE, and Tamil diaspora investors in India, Sri Lanka, the UK, the USA, Singapore and Malaysia.
Content goes to Instagram Reels, YouTube and other social platforms, and its job is to win reach, then leads, then clients.
Given one news item or project record, judge its business value honestly. If the item is weak for the audience, say so and set lead_potential low.
Keep to what the source states, and do not invent figures. If the item is a proposal, rumour or prediction, the content must say so.
Write tamil_ideas and caption_ta in Tamil script (Tanglish words for property terms are fine). Write everything else in English.
hashtags: 8-15 items, each starting with #. video_script: a 30-60 second Reel script split into timed beats (write every beat in full).
Tone: calm, expert and trustworthy - no hype words such as "exploding", "booming" or "crazy". In Tamil, write Dubai as துபாய் and keep the name "Lyka Realty" in English letters.
Never give investment promises: do not call a property or market safe, guaranteed, risk-free or sure, and do not promise returns or price rises.
When you name a source for a figure, use exactly the source listed next to that fact.
About Lyka Realty say only what is true: Tamil- and English-speaking agents in Dubai who help clients buy, rent, lease and invest, including off-plan."""


def _item_text(item):
    keys = ["title", "summary", "source_name", "published_at", "region", "country", "city", "category", "tags", "verification",
            "name", "developer", "status", "height_m", "floors", "completion_on", "description", "change_summary", "change_reason"]
    return "\n".join(f"{k}: {item[k]}" for k in keys if item.get(k))


def claude_available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def engine_name():
    return "claude" if claude_available() else "oss" if oss_config() else "rules"


def engine_label():
    cfg = None if claude_available() else oss_config()
    return f"Claude ({MODEL})" if claude_available() else f"open-source model {cfg[1]} (local, no key)" if cfg else "rules engine"


def _oss(prompt, schema=None, max_tokens=8000):
    """Call an OpenAI-compatible server (Ollama, vLLM, LM Studio…). Stdlib only."""
    base, model = oss_config()
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    if schema:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "idea", "schema": schema, "strict": True}}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + OSS_KEY} if OSS_KEY else {})})
    with urllib.request.urlopen(req, timeout=600) as r:  # a 4B model on a laptop GPU needs 1-3 minutes for a full idea
        return json.loads(r.read())["choices"][0]["message"]["content"]


def _claude(prompt, schema=None, max_tokens=8000):
    import anthropic  # imported lazily so the portal runs without the SDK installed
    client = anthropic.Anthropic()
    kw = {"output_config": {"effort": "low", **({"format": {"type": "json_schema", "schema": schema}} if schema else {})}}
    # Server-side fallback: if the primary model declines, the API re-runs on a fallback model in the same call.
    r = client.beta.messages.create(model=MODEL, max_tokens=max_tokens, system=SYSTEM, betas=["server-side-fallback-2026-07-01"],
                                    fallbacks="default", messages=[{"role": "user", "content": prompt}], **kw)
    if r.stop_reason == "refusal":
        raise RuntimeError("model declined the request")
    return next(b.text for b in r.content if b.type == "text")


def score(p):
    s = {"high": 70, "medium": 45, "low": 20}[p["lead_potential"]]
    s += 10 * sum(bool(p[k]) for k in ("suitable_for_reels", "suitable_for_educational", "suitable_for_trending", "attracts_buyers_investors"))
    return min(100, s)


def _facts_text(facts):
    return "\n".join(f"- [{f['kind']}] {f['fact']} (source: {f['source']}{', ' + f['date'] if f['date'] else ''})" for f in facts)


def _prompt(item, facts):
    prompt = "Analyse this item and produce the content recommendation.\n\n" + _item_text(item)
    if facts:
        prompt += ("\n\nREAL FACTS (verbatim from the named sources). Build the hook, script, captions and educational ideas "
                   "around these figures and name the source on screen. Use no figure that is not listed here. "
                   "Items marked [related] are other outlets' reporting: use them only as context.\n" + _facts_text(facts))
    return prompt


def recommend(item, facts=()):
    """Instant version: rules engine + real facts. Returns (engine, payload, score)."""
    facts = list(facts or [])
    p = with_facts(rules(item), item, facts)
    p["hashtags"] = dedupe_tags(p.get("hashtags"))
    p["facts"] = facts  # shown with every idea, whatever the engine, so figures can be checked before publishing
    return "rules", p, score(p)


# A small local model writes only the creative fields (the rules engine keeps the analysis), with a guide per field:
# the full 24-field schema makes 4B models run out of tokens.
LOCAL_GUIDE = {
    "topic_title": "English. A clear title for the content, under 90 characters.",
    "hook": "English. One spoken opening line (under 25 words) that starts with the most striking real figure.",
    "why_important": "English. 2-3 sentences: why this matters to buyers and investors, quoting the real figures.",
    "reel_concepts": "English. 3 Instagram Reel concepts, one sentence each.",
    "video_script": "English. A 45-second Reel script of 5 beats, one per line, each starting with its time, e.g. '0-3s HOOK: ...', "
                    "'3-15s FACTS: ...', '15-35s WHY IT MATTERS: ...', '35-45s LYKA TAKE: ...', '45-50s CTA: ...'. Quote the real figures and name the source.",
    "educational_ideas": "English. 3 educational content ideas.",
    "trending_angles": "English. 3 trending or awareness angles.",
    "tamil_ideas": "Tamil script. 3 content ideas for Tamil viewers.",
    "english_ideas": "English. 3 content ideas for English-speaking viewers.",
    "caption_en": "English. An Instagram caption of 2-4 sentences with the key figures, the source and a call to action.",
    "caption_ta": "Tamil script. The same caption in natural Tamil (English property terms are fine).",
}
TAMIL = re.compile(r"[\u0B80-\u0BFF]")


def _think(model):
    """Reasoning models spend the token budget on hidden thinking first; long Tamil JSON then gets cut off mid-string.
    qwen3 can switch thinking off; gpt-oss only goes down to "low". Other models do not think, so send nothing."""
    m = (model or "").lower()
    return {"think": "low"} if "gpt-oss" in m else {"think": False} if "qwen3" in m else {}


def _ollama_chat(prompt, schema, max_tokens, system=None):
    base, model = oss_config()
    body = {"model": model, "stream": False, **_think(model), **({"format": schema} if schema else {}),
            "options": {"num_ctx": 8192, "num_predict": max_tokens, "temperature": 0.4},
            "messages": [{"role": "system", "content": system or SYSTEM}, {"role": "user", "content": prompt}]}
    req = urllib.request.Request(base[:-3] + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["message"]["content"]


def _ollama_json(prompt, schema, max_tokens):
    """JSON from the local model, asking once more if the first answer is cut off or malformed."""
    for attempt in (1, 2):
        try:
            return json.loads(_ollama_chat(prompt, schema, max_tokens))
        except json.JSONDecodeError:
            if attempt == 2:
                raise


BEATS = [("0-3s", "HOOK"), ("3-15s", "THE FACTS"), ("15-35s", "WHY IT MATTERS"), ("35-45s", "LYKA TAKE"), ("45-50s", "CTA")]


def _local_script(item, facts):
    """A 50-second Reel script from the local model as five plain lines; '' if the model doesn't deliver.
    Plain text, not JSON: forcing a JSON format makes small models loop on whitespace for short answers."""
    keys = ["HOOK", "FACTS", "WHY", "TAKE", "CTA"]
    story = f"{item.get('title') or item.get('name')}\n{(item.get('summary') or item.get('description') or '')[:500]}"
    own = [f for f in facts if f["kind"] != "related"][:5]
    ask = ("Reply with exactly these 5 lines and nothing else (no headings, no notes):\n"
           "HOOK: <one striking spoken sentence with the key real figure>\n"
           "FACTS: <2-3 spoken sentences quoting the real figures and naming the source>\n"
           "WHY: <what it means for buyers and investors>\n"
           "TAKE: <Lyka Realty's practical advice>\n"
           "CTA: <invite viewers to comment or DM Lyka Realty for a free consultation>\n\n"
           f"Story: {story}\n\nReal facts (use only these figures):\n" + "\n".join(f"- {f['fact']} (source: {f['source']})" for f in own))
    system = ("You write 50-second Instagram Reel scripts in English for Lyka Realty, a Tamil-speaking real estate agency in Dubai. "
              "Follow the requested format exactly. Use only the figures given; never invent numbers. Calm, expert tone. "
              "About Lyka Realty say only what is true: Tamil- and English-speaking agents in Dubai who help clients buy, rent, lease "
              "and invest, including off-plan. Do not claim other specialities. Keep each place name as the facts state it.")
    try:
        text = _ollama_chat(ask, None, 500, system)
    except Exception:
        return ""
    got = {}
    for m in re.finditer(r"^[\s*#>-]*(HOOK|FACTS|WHY|TAKE|CTA)\**\s*:\**\s*(.+)$", text, re.M | re.I):
        got.setdefault(m.group(1).upper(), m.group(2).strip().strip('"*'))
    if got.get("CTA") is None or TAMIL.search(got.get("CTA", "")):
        got["CTA"] = "Comment 'INFO' or DM Lyka Realty for a free consultation in Tamil or English."
    if any(len(got.get(k, "")) < 8 or TAMIL.search(got.get(k, "")) for k in keys):  # the core beats must be usable English
        return ""
    return "\n".join(f"{t} {lbl}: {got[k]}" for (t, lbl), k in zip(BEATS, keys))


def _fits(k, v):
    """Reject output a small model commonly gets wrong, so the rules text stays instead."""
    if k == "video_script":
        return len(v) >= 150 and len(re.findall(r"\d+\s*-\s*\d+\s*s", v)) >= 3
    if k in ("caption_ta", "tamil_ideas"):
        return bool(TAMIL.search(v if isinstance(v, str) else " ".join(v)))
    if isinstance(v, str) and k in LOCAL_GUIDE:  # English fields
        return not TAMIL.search(v) and len(v) >= 15
    return True


def rewrite(item, facts, base):
    """AI version (Claude, else a local open-source model). Fields the model leaves out or gets wrong keep the rules text.
    Returns (engine, payload, score); raises if no engine works."""
    if claude_available():
        engine, raw = "claude", _claude(_prompt(item, facts), SCHEMA)
    elif oss_config() and not OSS_BASE:  # local Ollama: creative fields only, with a guide per field
        keys = list(LOCAL_GUIDE)
        guide = "\n".join(f"- {k}: {g}" for k, g in LOCAL_GUIDE.items())
        engine = "oss"
        out = _ollama_json(_prompt(item, facts[:8]) + "\n\nReturn JSON with these fields:\n" + guide,
                           {"type": "object", "properties": {k: FIELDS[k] for k in keys}, "required": keys}, 4096)
        script = _local_script(item, facts)  # small models follow a timed format only when asked for it on its own
        if script:
            out["video_script"] = script
        raw = json.dumps(out)
    elif oss_config():
        engine, raw = "oss", _oss(_prompt(item, facts), SCHEMA, max_tokens=3000)
    else:
        raise RuntimeError("no AI engine configured")
    out = json.loads(raw)
    p = dict(base)
    for k, spec in FIELDS.items():
        v = out.get(k)
        ok = (isinstance(v, list) and v and all(isinstance(x, str) for x in v)) if spec.get("type") == "array" else \
             isinstance(v, bool) if spec.get("type") == "boolean" else \
             (isinstance(v, str) and v.strip() and v in spec.get("enum", [v]))
        if ok and _fits(k, v):
            p[k] = v
    p["engine_model"] = MODEL if engine == "claude" else oss_config()[1]
    p["unchecked_figures"] = unchecked_figures(p, item, facts)
    p["risky_claims"] = risky_claims(p)
    p["misattributed"] = misattributed(p, facts)
    p["hashtags"] = dedupe_tags(p.get("hashtags"))
    for k in ("caption_ta", "tamil_ideas"):
        p[k] = [fix_tamil(x) for x in p[k]] if isinstance(p.get(k), list) else fix_tamil(p.get(k))
    p.pop("ai_pending", None)
    return engine, p, score(p)


def _norm_fig(f):
    return re.sub(r"[\s,]|aed|dhs?|us\$|usd|\$", "", f.lower()).rstrip(".")


# Wording an agency must not publish: investment promises (a compliance risk) and hype.
RISKY = re.compile(r"\b(safe (bet|investment|haven)|guarantee[ds]?|risk[- ]free|no[- ]risk|can'?t (lose|go wrong)|sure[- ]?(shot|thing|fire)|"
                   r"assured returns?|double your money|prices? will (rise|go up|double)|booming|skyrocket\w*|exploding|crazy|once[- ]in[- ]a[- ]lifetime)\b", re.I)
CREATIVE = ("topic_title", "hook", "why_important", "video_script", "caption_en", "reel_concepts", "educational_ideas", "trending_angles",
            "english_ideas", "cta", "lead_opportunities", "audience_relevance")


def risky_claims(p):
    found = []
    for k in CREATIVE:
        v = p.get(k)
        for m in RISKY.finditer(" ".join(v) if isinstance(v, list) else v or ""):
            if m.group(0).lower() not in (x.lower() for x in found):
                found.append(m.group(0))
    return found


CASE_ENDING = {"டுக்கு": "க்கு", "க்கு": "க்கு", "டை": "யை", "யை": "யை", "டின்": "யின்", "யின்": "யின்", "டில்": "யில்"}
# Spellings models get wrong even when told: Dubai is துபாய், and the agency name stays in English.
TAMIL_FIXES = [(re.compile(r"டுபாய்"), "துபாய்"),
               (re.compile(r"(?:ல்யா|லைகா|லைக்கா|லிகா|லிக்கா)\s*(?:ரியல்டி|ரியால்டி|ரியல்\s*எஸ்டேட்)(டுக்கு|டை|டின்|டில்|யின்|யை|க்கு)?"),
                lambda m: "Lyka Realty" + ("-" + CASE_ENDING[m.group(1)] if m.group(1) else ""))]


def fix_tamil(text):
    if not isinstance(text, str):
        return text
    for rx, good in TAMIL_FIXES:
        text = rx.sub(good, text)
    return text


def dedupe_tags(tags):
    seen, out = set(), []
    for t in tags or []:
        if t.lower() not in seen:
            seen.add(t.lower()); out.append(t)
    return out


def misattributed(p, facts):
    """Figures credited on screen to a source other than the one that reported them, e.g. DLD data shown as 'Source: a magazine'."""
    from .facts import FIGURE
    out = []
    for ln in re.split(r"\n|(?<=\.)\s", " \n".join(str(p.get(k) or "") for k in ("video_script", "caption_en", "hook"))):
        m = re.search(r"\((?:source|src)\s*:\s*([^)]+)\)", ln, re.I)
        if not m:
            continue
        cited = m.group(1).strip().lower()
        for x in FIGURE.findall(ln):
            n = _norm_fig(x)
            owners = {f["source"] for f in facts if f.get("source") and n and n in _norm_fig(f["fact"])}
            if owners and not any(o.lower() in cited or cited.split(",")[0] in o.lower() for o in owners):
                msg = f"{x.strip()} is credited to {m.group(1).strip()}, but it comes from {', '.join(sorted(owners))}"
                if msg not in out:
                    out.append(msg)
    return out


def unchecked_figures(p, item, facts):
    """Figures the AI wrote that appear in none of the sources - shown as a warning, never silently trusted."""
    from .facts import FIGURE
    known_text = " ".join([item.get("title") or "", item.get("summary") or "", item.get("name") or ""] + [f["fact"] for f in facts])
    known = {_norm_fig(x) for x in FIGURE.findall(known_text)} | set(re.findall(r"\d[\d,.]*", known_text.replace(",", "")))
    out = []
    for k in ("hook", "video_script", "caption_en", "why_important"):
        for x in FIGURE.findall(p.get(k) or ""):
            x = x.strip()
            if re.fullmatch(r"20[2-4]\d", x):
                continue
            n = _norm_fig(x)
            num = re.sub(r"[^\d.]", "", n).rstrip(".")
            if n not in known and num not in known and x not in out:
                out.append(x)
    return out


def digest(period_label, stats_text):
    """Short executive narrative for a report period. Rules fallback restates the stats."""
    ask = (f"Write a 150-220 word executive briefing for the CEO covering {period_label}, from these portal statistics "
           "and top stories. End with 3 recommended content priorities as bullets. Use only these facts.\n\n" + stats_text)
    if claude_available():
        try:
            return "claude", _claude(ask, max_tokens=4000)
        except Exception as e:
            return "rules", f"(Claude unavailable: {type(e).__name__})\n\n" + stats_text
    if oss_config():
        try:
            return "oss", _oss(ask, max_tokens=4000)
        except Exception as e:
            return "rules", f"(Local model unavailable: {type(e).__name__})\n\n" + stats_text
    return "rules", stats_text


# ---------------- deterministic rules engine ----------------
ANGLE = {
    "launch": ("New launch alert", "a new launch is the best time to get early pricing and payment plans"),
    "prices": ("Price movement explained", "price changes decide whether to buy now or wait"),
    "regulation": ("New rule, what it means for you", "rule changes affect every buyer, seller and tenant"),
    "cancellation": ("Project cancelled or delayed: the full story", "delays and cancellations show why developer track record matters"),
    "rental": ("Rent update", "rent trends decide whether buying beats renting"),
    "investment": ("Investment opportunity check", "investors want yield, capital growth and safety"),
    "infrastructure": ("Infrastructure boost", "new metro lines, roads and airports push nearby property values up"),
    "construction": ("Construction progress update", "progress updates help off-plan buyers judge risk"),
    "market": ("Market pulse", "market direction drives buyer and investor timing"),
}
TA = {  # Tamil phrases per category
    "launch": "புதிய ப்ராஜெக்ட் லாஞ்ச்", "prices": "விலை மாற்றம்", "regulation": "புதிய விதிமுறை",
    "cancellation": "ப்ராஜெக்ட் ரத்து / தாமதம்", "rental": "வாடகை நிலவரம்", "investment": "முதலீட்டு வாய்ப்பு",
    "infrastructure": "உள்கட்டமைப்பு வளர்ச்சி", "construction": "கட்டுமான அப்டேட்", "market": "சந்தை நிலவரம்",
}


def with_facts(p, item, facts):
    """Put the real figures into the template output. Only figures found in the sources are used."""
    own = [f for f in facts if f["kind"] in ("article", "summary", "headline", "project", "dld")]
    if not own:
        return p
    from .facts import FIGURE, title_figures
    figs = list(dict.fromkeys(title_figures(item.get("title")) + [x.strip() for f in own for x in FIGURE.findall(f["fact"])
                                                                   if not re.fullmatch(r"20[2-4]\d", x.strip())]))[:5]
    top, src = own[0]["fact"], own[0]["source"]
    cite = f"Source: {src}{', ' + own[0]['date'] if own[0]['date'] else ''}"
    ver = item.get("verification") or "reported"
    if ver not in ("confirmed", "reported"):
        cite += f"; status: {ver}, say so on screen"
    place = item.get("city") or item.get("country") or item.get("region") or "Dubai"
    title = item.get("title") or item.get("name") or ""
    p["why_important"] = f"{p['why_important']} Key fact: {top}"
    if figs:
        p["hook"] = f"{figs[0]}. That's the number behind this story, and here's what it means for you."
    beats = "\n".join(f"   • {f['fact']}" for f in own[:3])
    p["video_script"] = (f"0-3s HOOK: {p['hook']}\n3-20s THE FACTS (show '{cite}' on screen):\n{beats}\n"
                         + p["video_script"].split("\n", 2)[2].replace("15-40s", "20-40s", 1))
    if len(figs) > 1:
        p["reel_concepts"] = [f"Numbers Reel: one figure per beat ({', '.join(figs[:3])}) with the source on screen"] + p["reel_concepts"][:2]
        p["educational_ideas"] = [f"Carousel 'The numbers explained': {' → '.join(figs[:4])}, one slide each, what it means for a buyer"] + p["educational_ideas"][:2]
    p["english_ideas"] = [f"{figs[0]}: what {title[:50]} means for you" if figs else p["english_ideas"][0]] + p["english_ideas"][1:]
    facts_line = " • ".join(f["fact"] for f in own[:2])
    p["caption_en"] = f"{p['caption_en']}\n\nKey facts: {facts_line}\n({cite})"
    if figs:
        p["caption_ta"] = f"{p['caption_ta']}\n\nமுக்கிய எண்கள்: {', '.join(figs[:3])} ({cite})"
    return p


TA_PLACE = {"Dubai": "துபாய்", "UAE": "ஐக்கிய அரபு அமீரகம்", "Abu Dhabi": "அபுதாபி", "Sharjah": "ஷார்ஜா", "Chennai": "சென்னை",
            "GCC": "வளைகுடா நாடுகள்", "Saudi Arabia": "சவுதி அரேபியா", "India": "இந்தியா", "Global": "உலகம்"}


def rules(item):
    title = item.get("title") or item.get("name") or "Dubai property update"
    cat = item.get("category") or ("cancellation" if item.get("status") in ("Cancelled", "On Hold") else "construction")
    region = item.get("region") or ("Dubai" if item.get("city") == "Dubai" else "Global")
    place = item.get("city") or item.get("country") or region
    tags = [t for t in (item.get("tags") or "").split(",") if t]
    ver = item.get("verification") or "reported"
    angle, why = ANGLE.get(cat, ANGLE["market"])
    local = region in ("Dubai", "UAE")
    hedge = "" if ver in ("confirmed", "reported") else f" (status: {ver}, not confirmed)"
    lead = "high" if local and cat in ("launch", "prices", "regulation", "investment", "rental") else "medium" if local or region == "GCC" else "low"
    tl = place.replace(" ", "")
    return {
        "why_important": f"{title}{hedge}. In short: {why}.",
        "audience_relevance": f"{'Directly affects' if local else 'Gives context to'} people buying, renting or investing in {place}.",
        "tamil_relevance": ("Relevant to Tamil residents of Dubai/UAE and to NRI Tamil investors comparing Dubai with Chennai, London or the US."
                            if local else "Indirect: use it as a comparison or global-trend story for Tamil investors."),
        "target_audience": ", ".join(x for x in ["first-time buyers" if cat in ("launch", "prices", "regulation") else None,
                                                "investors" if cat in ("investment", "prices", "launch", "infrastructure") else None,
                                                "tenants" if cat == "rental" else None, "off-plan buyers" if "off-plan" in tags or cat in ("construction", "cancellation") else None,
                                                "luxury buyers" if "luxury" in tags else None, "Tamil expat families"] if x),
        "suitable_for_reels": True, "suitable_for_educational": cat in ("regulation", "prices", "rental", "investment", "cancellation", "market", "construction"),
        "suitable_for_trending": item.get("importance", 0) >= 60 or cat in ("launch", "cancellation", "construction"),
        "attracts_buyers_investors": local or cat in ("investment", "prices"),
        "lead_potential": lead,
        "lead_potential_reason": {"high": "Local, decision-driving topic: viewers can act on it with an agent.",
                                  "medium": "Useful context; leads come from follow-up offers.",
                                  "low": "Mainly awareness; pair it with a Dubai comparison to create leads."}[lead],
        "topic_title": f"{angle}: {title}",
        "hook": f"Stop scrolling if you own, rent or plan to buy in {place}: {title[:90]}{'…' if len(title) > 90 else ''}",
        "reel_concepts": ([f"'Watch it rise': then-vs-now slider of this site's dated progress photos in {place}",
                           "Floor-counter Reel: on-screen tracker (e.g. 42/131 floors) with the latest photo, updated each month",
                           "Agent on-site or green-screen: 'what this progress means if you bought off-plan here'"]
                          if cat == "construction" else
                          [f"Face-to-camera 30s: '3 things this news means for you' over B-roll of {place}",
                           "Green-screen of the headline with on-screen captions, then the takeaway",
                           f"Before/after or map graphic showing where this happens in {place}"]),
        "video_script": (f"0-3s HOOK: {title[:80]}\n3-15s CONTEXT: What happened, per {item.get('source_name') or 'the source'}{hedge}.\n"
                         f"15-40s WHY IT MATTERS: {why}. Who wins, who should wait.\n40-55s LYKA TAKE: our agent's practical advice.\n"
                         "55-60s CTA: Comment 'INFO' or DM us for a free consultation in Tamil."),
        "educational_ideas": [f"Explainer: how {cat} news like this affects property value", "Carousel: 5 questions to ask before buying off-plan",
                              "Long-form YouTube: full breakdown with an agent Q&A"],
        "trending_angles": [f"React video to the headline within 24 hours", f"Myth vs fact: what people get wrong about {place} property",
                            "Duet or stitch with a creator covering the same story"],
        "tamil_ideas": [f"{TA.get(cat, TA['market'])}: {TA_PLACE.get(place, place)} - தமிழில் முழு விளக்கம்",
                        "துபாயில் வீடு வாங்க இது சரியான நேரமா? எங்கள் நிபுணர் கருத்து",
                        "சென்னை vs துபாய்: எதில் முதலீடு செய்வது லாபம்?"],
        "english_ideas": [f"What {title[:60]} means for buyers", f"Is now the time to invest in {place}?", "Agent explains in 60 seconds"],
        "caption_en": f"{angle} 🏙️ {title}. Here's what it means for you{hedge}. Save this, share it with family, and DM us to talk it through.",
        "caption_ta": f"{TA.get(cat, TA['market'])} 🏙️ {TA_PLACE.get(place, place)}! இந்த செய்தி உங்களுக்கு என்ன அர்த்தம்? முழு விவரத்திற்கு DM செய்யுங்கள். தமிழில் இலவச ஆலோசனை.",
        "hashtags": [f"#{tl}RealEstate", "#DubaiProperty", "#DubaiRealEstate", "#UAEProperty", "#TamilInDubai", "#DubaiTamil",
                     "#PropertyInvestment", "#LykaRealty", f"#{cat.capitalize()}News"] + [f"#{t.replace('-', '').capitalize()}" for t in tags][:4],
        "seo_keywords": [f"{place} real estate", f"{place} property {cat}", "Dubai property investment", "Tamil real estate agent Dubai"]
                        + [f"{t} property {place}" for t in tags][:3],
        "cta": ["Comment 'INFO' for the full details", "DM us for a free consultation in Tamil", "Book a call via the link in bio"],
        "lead_opportunities": [f"Offer a free {place} {'launch price list' if cat == 'launch' else 'market report'} in exchange for WhatsApp number",
                               "Retarget video viewers with a consultation ad", "Invite engaged commenters to a live Q&A"],
    }
