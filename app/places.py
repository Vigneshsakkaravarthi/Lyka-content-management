"""Communities (districts): the level below the city, as SkyscraperCity organises Dubai (Business Bay, Marsa Dubai, JLT...).

Buyers search by community, DLD reports by master-community area, and SSC files project threads by district, so the portal
tags news and projects with one. Each entry: (name, city, pattern for news text, DLD area names that belong to it).
"""
import re

DISTRICTS = [
    # Dubai
    ("Downtown Dubai", "Dubai", r"downtown dubai|burj khalifa district|opera district|dubai mall|dubai opera", ["BURJ KHALIFA"]),
    ("Business Bay", "Dubai", r"business bay", ["BUSINESS BAY"]),
    ("Dubai Marina", "Dubai", r"dubai marina|marsa dubai|\bjbr\b|jumeirah beach residence", ["DUBAI MARINA", "JUMEIRAH BEACH RESIDENCE", "MARSA DUBAI"]),
    ("Dubai Harbour", "Dubai", r"dubai harbou?r|emaar beachfront", ["DUBAI HARBOUR"]),
    ("Jumeirah Lake Towers", "Dubai", r"jumeirah lakes? towers|\bjlt\b", ["JUMEIRAH LAKES TOWERS"]),
    ("Jumeirah Village Circle", "Dubai", r"jumeirah village circle|\bjvc\b", ["JUMEIRAH VILLAGE CIRCLE"]),
    ("Jumeirah Village Triangle", "Dubai", r"jumeirah village triangle|\bjvt\b", ["JUMEIRAH VILLAGE TRIANGLE"]),
    ("Palm Jumeirah", "Dubai", r"palm jumeirah", ["PALM JUMEIRAH"]),
    ("Palm Jebel Ali", "Dubai", r"palm jebel ali", ["PALM JABAL ALI", "PALM JEBEL ALI"]),
    ("Dubai Islands", "Dubai", r"dubai islands|deira islands|palm deira", ["PALM DEIRA", "DUBAI ISLANDS"]),
    ("Dubai Creek Harbour", "Dubai", r"dubai creek harbou?r|creek harbou?r|creek tower", ["DUBAI CREEK HARBOUR"]),
    ("Dubai Hills Estate", "Dubai", r"dubai hills", ["DUBAI HILLS"]),
    ("DIFC & Za'abeel", "Dubai", r"\bdifc\b|za'?abeel|zabeel", ["ZAABEEL", "ZA'ABEEL"]),
    ("Sheikh Zayed Road & Trade Centre", "Dubai", r"sheikh zayed road|\bszr\b|trade cent(er|re)|al satwa", ["TRADE CENTER FIRST", "TRADE CENTER SECOND", "AL SATWA"]),
    ("Meydan & MBR City", "Dubai", r"meydan|mohammed bin rashid city|mbr city|sobha hartland|district one", ["MEYDAN ONE", "MEYDAN", "SOBHA HEARTLAND", "HADAEQ SHEIKH MOHAMMED BIN RASHID"]),
    ("Al Jaddaf & Culture Village", "Dubai", r"al jaddaf|jaddaf|culture village|healthcare city", ["JADDAF WATERFRONT", "SAMA AL JADAF", "DUBAI HEALTHCARE CITY - PHASE 2"]),
    ("Dubailand", "Dubai", r"dubai ?land|arjan|majan|liwan|living legends|damac hills|damac lagoons|town square|the valley|tilal al ghaf|arabian ranches|villanova|al barari|city of arabia",
     ["DUBAI LAND RESIDENCE COMPLEX", "ARJAN", "MAJAN", "LIWAN", "LIVING LEGENDS", "DAMAC HILLS", "TOWN SQUARE", "ARABIAN RANCHES I", "ARABIAN RANCHES II",
      "VILLANOVA", "CITY OF ARABIA", "AL HEBIAH FIFTH", "AL HEBIAH SIXTH", "AL HEBIAH FOURTH", "AL ROWAIYAH FIRST", "WADI AL SAFA 3", "WADI AL SAFA 5", "WADI AL SAFA 7"]),
    ("Dubai Sports City & Motor City", "Dubai", r"sports city|motor city|jumeirah golf", ["DUBAI SPORTS CITY", "MOTOR CITY", "JUMEIRAH GOLF"]),
    ("Al Furjan & Jebel Ali", "Dubai", r"al furjan|discovery gardens|jebel ali|jabal ali", ["AL FURJAN", "DISCOVERY GARDENS", "JABAL ALI FIRST", "DOWN TOWN JABAL ALI"]),
    ("Dubai South", "Dubai", r"dubai south|al maktoum (international )?airport|dubai world central|expo city", ["DUBAI SOUTH", "MADINAT AL MATAAR"]),
    ("Barsha & Tecom", "Dubai", r"al barsha|barsha heights|tecom|media city|internet city|emirates hills|the greens|emirates living",
     ["BARSHA HEIGHTS", "EMIRATE LIVING", "THE GREENS", "AL BARSHA FIRST", "AL BARSHA SOUTH FOURTH"]),
    ("Silicon Oasis & International City", "Dubai", r"silicon oasis|international city|academic city", ["SILICON OASIS", "INTERNATIONAL CITY PH 1", "INTERNATIONAL CITY PH 2 & 3"]),
    ("Deira & Bur Dubai", "Dubai", r"\bdeira\b|bur dubai|al karama|dubai maritime city|mina rashid|port rashid", ["DUBAI MARITIME CITY", "AL KIFAF"]),
    ("Jumeirah & Al Wasl", "Dubai", r"\bjumeirah\b(?! (village|lakes?|beach|golf))|al wasl|city walk|umm suqeim|la mer", ["AL WASL", "JUMEIRAH FIRST", "UMM SUQEIM FIRST"]),
    # Abu Dhabi
    ("Saadiyat Island", "Abu Dhabi", r"saadiyat", []),
    ("Yas Island", "Abu Dhabi", r"yas island|\byas\b", []),
    ("Al Reem Island", "Abu Dhabi", r"reem island|al reem", []),
    ("Al Maryah Island", "Abu Dhabi", r"maryah island|al maryah", []),
    ("Al Raha & Masdar", "Abu Dhabi", r"al raha|masdar city|hudayriyat", []),
    # Northern Emirates
    ("Aljada", "Sharjah", r"aljada", []),
    ("Al Marjan Island", "Ras Al Khaimah", r"marjan island|al marjan", []),
]

_COMPILED = [(name, city, re.compile(r"\b(?:" + pat + r")", re.I)) for name, city, pat, _ in DISTRICTS]
CITY_OF = {name: city for name, city, _, _ in DISTRICTS}
DLD_AREAS = {name: [a.upper() for a in areas] for name, _, _, areas in DISTRICTS}


def detect(*texts):
    """First community named in the texts (headline first), or None."""
    for t in texts:
        if not t:
            continue
        for name, _, rx in _COMPILED:
            if rx.search(t):
                return name
    return None


def names():
    return [d[0] for d in DISTRICTS]


def height_class(h):
    """SkyscraperCity's top-level sections: Megatalls (600m+), Supertalls (300m+), Skyscrapers (150m+), Highrises."""
    if not h:
        return None
    return "Megatall" if h >= 600 else "Supertall" if h >= 300 else "Skyscraper" if h >= 150 else "Highrise"


# ---------- SkyscraperCity title lines -> structured project fields ----------
SSC_STATUS = {"U/C": "Under Construction", "UNDER C": "Under Construction", "UNDER CONSTRUCTION": "Under Construction", "UC": "Under Construction",
              "GROUND WORKS": "Ground Works", "GW": "Ground Works", "PREP": "Site Prep", "SITE PREP": "Site Prep",
              "T/O": "Topped Out", "TOPPED OUT": "Topped Out", "COM": "Completed", "COMPLETED": "Completed",
              "APP": "Approved", "APPROVED": "Approved", "PRO": "Proposed", "PROP": "Proposed", "PROPOSED": "Proposed", "PROJECT": "Proposed",
              "VISION": "Vision", "ON HOLD": "On Hold", "HOLD": "On Hold", "CANC": "Cancelled", "CANCELLED": "Cancelled", "CANCELED": "Cancelled",
              "NEVER BUILT": "Never Built", "DEMO": "Demolished", "DEMOLISHED": "Demolished", "REV": "Redesigned", "REVISED": "Redesigned"}
SSC_USE = {"RES": "Res", "RESIDENTIAL": "Res", "COM": "Com", "COMMERCIAL": "Com", "OFFICE": "Com", "HOTEL": "Hotel", "MIX": "Mixed-Use",
           "MIXED-USE": "Mixed-Use", "MIXED USE": "Mixed-Use", "RES+COM": "Mixed-Use", "RES + COM": "Mixed-Use"}


def parse_ssc_line(line, default_city="Dubai"):
    """'#U/C | Bayz 101 Tower | 363m | 108F | Res | Business Bay' -> dict of project fields, or None for a blank line.
    Also reads the global form 'DUBAI | Name | 828m | 163 fl | Com'. Multi-tower values keep the tallest ('184m + 178m', '2x36F')."""
    parts = [p.strip() for p in line.strip().strip("|").split("|") if p.strip()]
    if not parts:
        return None
    out = {"status": None, "name": None, "height_m": None, "floors": None, "use_type": None, "district": None, "city": None}
    rest = []
    for i, tok in enumerate(parts):
        up = tok.lstrip("#").strip().upper()
        h = [float(x) for x in re.findall(r"(\d{2,4}(?:\.\d+)?)\s?(?:m|meters?|metres?)\b\+?", tok, re.I)]
        f = re.findall(r"(?:\d+\s?x\s?)?(\d{1,3})\s?(?:F|fl|floors?|p)\b\+?", tok, re.I)
        if up in SSC_STATUS and not out["status"]:
            out["status"] = SSC_STATUS[up]
        elif h and not out["height_m"] and not re.search(r"[a-z]{4,}", re.sub(r"(meters?|metres?)", "", tok, flags=re.I)):
            out["height_m"] = max(h)
        elif f and not out["floors"] and len(tok) <= 40 and not re.search(r"[a-z]{4,}", re.sub(r"(floors?)", "", tok, flags=re.I)):
            out["floors"] = max(int(x) for x in f)
        elif up in SSC_USE and not out["use_type"]:
            out["use_type"] = SSC_USE[up]
        elif re.fullmatch(r"\?\s?(m|F|fl)", tok, re.I):
            continue  # unknown height or floors
        elif out["name"] and detect(tok) and not out["district"]:
            out["district"] = detect(tok)
        elif i == 0 and tok.isupper() and len(parts) > 2 and not tok.startswith("#") and not out["name"]:
            out["city"] = tok.title()  # global form starts with the city in capitals
        elif not out["name"]:
            out["name"] = tok.lstrip("#").strip()
        else:
            rest.append(tok)
    if not out["name"]:
        return None
    if not out["district"]:
        out["district"] = next((detect(t) for t in rest if detect(t)), None)
    out["city"] = out["city"] or (CITY_OF[out["district"]] if out["district"] else default_city)
    return out
