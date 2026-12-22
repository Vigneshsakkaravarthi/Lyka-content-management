"""First-run data: users, verified feed sources, landmark projects with history, upcoming events.

Project facts are from public reporting up to mid-2026. Each record carries a verification level.
Anything marked 'reported', 'prediction' or 'unverified' should be re-checked before it is published.
"""
import hashlib
import json
import os
import secrets

from . import db


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex(), salt


DEFAULT_PW = os.environ.get("LYKA_DEFAULT_PASSWORD", "Lyka@2026")
USERS = [("ceo@lyka.local", "CEO", "ceo"), ("manager@lyka.local", "Marketing Manager", "manager"),
         ("content@lyka.local", "Content Creator", "content"), ("viewer@lyka.local", "Viewer", "viewer")]

GN = "https://news.google.com/rss/search?hl=en-AE&gl=AE&ceid=AE:en&q="
SOURCES = [  # verified live on 2026-12-20
    ("The National - Business", "https://www.thenationalnews.com/arc/outboundfeeds/rss/category/business/?outputType=xml", "UAE", "major"),
    ("Gulf News", "https://gulfnews.com/feed", "UAE", "major"),
    ("Khaleej Times", "https://www.khaleejtimes.com/stories.rss", "UAE", "major"),
    ("Emirates 24|7 - Business", "https://www.emirates247.com/rss/mobile/v2/business.rss", "UAE", "major"),
    ("Gulf Business", "https://gulfbusiness.com/feed/", "GCC", "major"),
    ("Dubai Chronicle", "https://www.dubaichronicle.com/feed/", "Dubai", "trade"),
    ("Big Project ME", "https://www.bigprojectme.com/feed/", "GCC", "trade"),
    ("Global Construction Review", "https://www.globalconstructionreview.com/feed/", "Global", "trade"),
    ("World Construction Network", "https://www.worldconstructionnetwork.com/feed/", "Global", "trade"),
    ("Construction Dive", "https://www.constructiondive.com/feeds/news/", "Global", "trade"),
    ("Dezeen - Architecture", "https://www.dezeen.com/architecture/feed/", "Global", "trade"),
    ("ArchDaily", "https://www.archdaily.com/feed", "Global", "trade"),
    ("HousingWire", "https://www.housingwire.com/feed/", "Global", "trade"),
    # Direct publisher feeds (verified 2026-12-20): their articles can be read, so ideas quote real figures.
    ("Arabian Business", "https://www.arabianbusiness.com/feed", "GCC", "major"),
    ("PropertyNews.ae", "https://www.propertynews.ae/feed", "Dubai", "trade"),
    ("Construction Week Middle East", "https://www.constructionweekonline.com/feed", "GCC", "trade"),
    ("Construction Business News ME", "https://www.cbnme.com/feed/", "GCC", "trade"),
    ("Middle East Construction News", "https://www.meconstructionnews.com/feed", "GCC", "trade"),
    ("AGBI - Arabian Gulf Business Insight", "https://www.agbi.com/feed/", "GCC", "major"),
    ("New York YIMBY (skyscrapers)", "https://newyorkyimby.com/feed", "Global", "trade"),
    ("Chicago YIMBY (skyscrapers)", "https://chicagoyimby.com/feed", "Global", "trade"),
    ("Florida YIMBY (towers)", "https://floridayimby.com/feed", "Global", "trade"),
    ("The Hindu - Real Estate (India/NRI)", "https://www.thehindu.com/real-estate/feeder/default.rss", "Global", "trade"),
    ("ET Realty (India/NRI)", "https://realty.economictimes.indiatimes.com/rss/topstories", "Global", "trade"),
    # Google News: off by default (its links can't be read for figures, and its feed terms are personal/non-commercial).
    ("Google News: Dubai real estate", GN + "Dubai+real+estate+when:7d", "Dubai", "aggregator"),
    ("Google News: Dubai off-plan launches", GN + "Dubai+off-plan+launch+when:7d", "Dubai", "aggregator"),
    ("Google News: UAE construction projects", GN + "UAE+construction+project+when:7d", "UAE", "aggregator"),
    ("Google News: GCC giga-projects", "https://news.google.com/rss/search?q=NEOM+OR+%22giga-project%22+OR+%22Red+Sea+Global%22+OR+Diriyah+when:7d&hl=en&gl=SA&ceid=SA:en", "GCC", "aggregator"),
    ("Google News: WAM (official) real estate", GN + "site:wam.ae+real+estate+OR+infrastructure", "UAE", "official"),
    ("Google News: Skyscraper construction", "https://news.google.com/rss/search?q=skyscraper+construction+when:7d&hl=en&gl=US&ceid=US:en", "Global", "aggregator"),
    ("Google News: Projects cancelled/postponed", "https://news.google.com/rss/search?q=project+cancelled+OR+postponed+skyscraper+OR+megaproject&hl=en&gl=US&ceid=US:en", "Global", "aggregator"),
    ("Google News: Chennai real estate (NRI)", "https://news.google.com/rss/search?q=Chennai+real+estate+when:7d&hl=en-IN&gl=IN&ceid=IN:en", "Global", "aggregator"),
]

# (slug, name, aliases, city, country, region, location, developer, architect, contractor, category, status, height, floors, value_usd,
#  announced, start, completion, description, original_plan, change_summary, change_reason, decision_by, alternative, future, verification, events)
P = []


def proj(**kw):
    P.append(kw)


proj(slug="burj-khalifa", name="Burj Khalifa", aliases="Burj Dubai", city="Dubai", country="UAE", region="Dubai", location="Downtown Dubai",
     developer="Emaar Properties", architect="Adrian Smith (Skidmore, Owings & Merrill)", contractor="Samsung C&T, BESIX, Arabtec",
     category="Supertall / mixed-use", status="Completed", height_m=828, floors=163, value_usd=1.5e9,
     announced_on="2003", start_on="2004-09-21", completion_on="2010-01-04",
     description="World's tallest building since 2010. Y-shaped buttressed-core design, inspired by the Hymenocallis desert flower. Holds residences, offices and the Armani Hotel.",
     original_plan="Developed as 'Burj Dubai', centrepiece of the Downtown Dubai district. Emaar kept the final height confidential during construction.",
     change_summary="Renamed from Burj Dubai to Burj Khalifa at the opening ceremony on 4 January 2010.",
     change_reason="Named in honour of Sheikh Khalifa bin Zayed Al Nahyan, President of the UAE and Ruler of Abu Dhabi. The renaming came after Abu Dhabi gave financial support to Dubai during the 2009 debt crisis.",
     decision_by="Sheikh Mohammed bin Rashid Al Maktoum, Ruler of Dubai (announced at the opening).", alternative="None. The tower was built to its final design.",
     future_outlook="Operational landmark. Its height record faces challenges from Jeddah Tower (Saudi Arabia) and Dubai Creek Tower if those projects are completed.",
     verification="confirmed",
     events=[("2004-01-06", "construction_start", "Excavation begins", "confirmed"), ("2004-09-21", "construction_start", "Main construction starts", "confirmed"),
             ("2007-07-21", "milestone", "Surpasses Taipei 101 as the world's tallest building under construction", "reported"),
             ("2009-01-17", "topped_out", "Spire topped out at 828 m", "confirmed"),
             ("2010-01-04", "completed", "Opened. Renamed from Burj Dubai to Burj Khalifa", "confirmed")])
proj(slug="dubai-creek-tower", name="Dubai Creek Tower", aliases="The Tower at Dubai Creek Harbour", city="Dubai", country="UAE", region="Dubai",
     location="Dubai Creek Harbour", developer="Emaar Properties", architect="Santiago Calatrava", contractor="", category="Observation tower",
     status="On Hold", height_m=None, floors=None, value_usd=1.0e9, announced_on="2016-04-10", start_on="2016-10-10", completion_on="",
     description="Observation tower planned as the centrepiece of Dubai Creek Harbour. Emaar did not disclose its final height but said it would be taller than Burj Khalifa.",
     original_plan="Calatrava's cable-stayed design, inspired by the lily flower, with a 2020 target to coincide with Expo 2020.",
     change_summary="Work stopped after foundation and piling. The project has been on hold since about 2020.",
     change_reason="Reported: Emaar paused the project during the COVID-19 pandemic and the market slowdown. Emaar has spoken of a possible redesign, but no new design has been officially confirmed.",
     decision_by="Emaar Properties", alternative="The surrounding Dubai Creek Harbour residential community continues to be built and handed over.",
     future_outlook="Uncertain. Watch Emaar announcements for a redesign or restart.", verification="reported",
     events=[("2016-04-10", "announced", "Announced by Emaar with a Santiago Calatrava design", "confirmed"),
             ("2016-10-10", "construction_start", "Groundbreaking ceremony", "confirmed"),
             ("2020-01-01", "on_hold", "Construction paused (approximate date)", "reported")])
proj(slug="burj-azizi", name="Burj Azizi", city="Dubai", country="UAE", region="Dubai", location="Sheikh Zayed Road", developer="Azizi Developments",
     architect="", contractor="", category="Supertall / mixed-use", status="Under Construction", height_m=725, floors=None, value_usd=None,
     announced_on="2024", start_on="2025", completion_on="2028",
     description="Planned supertall on Sheikh Zayed Road. It is reported to be designed as the world's second-tallest building after Burj Khalifa, with residences, a hotel and observation decks.",
     original_plan="", change_summary="", change_reason="", decision_by="", alternative="",
     future_outlook="Reported 2028 completion target. A strong content topic: off-plan sales and record-height stories.", verification="reported",
     events=[("2024-06-01", "announced", "Azizi announces Burj Azizi (approximate date)", "reported"),
             ("2025-01-01", "construction_start", "Sales launch and start of works reported", "reported")])
proj(slug="nakheel-tower", name="Nakheel Harbour & Tower", aliases="Nakheel Tower", city="Dubai", country="UAE", region="Dubai", location="Near Jebel Ali / Ibn Battuta",
     developer="Nakheel", architect="Woods Bagot", contractor="", category="Supertall (proposed)", status="Cancelled", height_m=1000, floors=200, value_usd=38e9,
     announced_on="2008-10-05", start_on="", completion_on="",
     description="Proposed tower over 1 km tall, at the centre of a harbour development. Announced at the peak of the 2008 market.",
     original_plan="A kilometre-plus tower surrounded by a mixed-use harbour district.",
     change_summary="Shelved, then officially cancelled in December 2009.",
     change_reason="The 2008-09 global financial crisis and the debt restructuring at Nakheel's parent, Dubai World, made the project unfundable.",
     decision_by="Nakheel / Dubai World", alternative="No direct replacement. Nakheel turned to completing existing communities.",
     future_outlook="Cancelled. A useful historical example for content on how markets cycle and why developer finances matter.", verification="reported",
     events=[("2008-10-05", "announced", "Unveiled at Cityscape Dubai", "reported"), ("2009-01-01", "on_hold", "Work put on hold", "reported"),
             ("2009-12-01", "cancelled", "Officially cancelled", "reported")])
proj(slug="palm-jebel-ali", name="Palm Jebel Ali", city="Dubai", country="UAE", region="Dubai", location="Jebel Ali coast", developer="Nakheel",
     architect="", contractor="", category="Island masterplan", status="Under Construction", height_m=None, floors=None, value_usd=None,
     announced_on="2002", start_on="2002", completion_on="",
     description="The second Palm island, about twice the size of Palm Jumeirah. Land reclamation finished in 2008, but development stalled for 15 years.",
     original_plan="A palm-shaped island with homes, hotels and water parks, started in 2002.",
     change_summary="Stalled after the 2008 crisis, then relaunched in May 2023 with a new master plan.",
     change_reason="The 2008 financial crisis halted it. The relaunch followed Dubai's market recovery and its 2040 Urban Master Plan.",
     decision_by="Government of Dubai / Nakheel (relaunch approved by Sheikh Mohammed bin Rashid)", alternative="The 2023 master plan replaced the original design.",
     future_outlook="Villa sales launched in 2023. Watch for handover timelines.", verification="reported",
     events=[("2002-10-01", "announced", "Original announcement", "reported"), ("2008-01-01", "milestone", "Land reclamation complete", "reported"),
             ("2009-01-01", "on_hold", "Development stalls after the financial crisis", "reported"),
             ("2023-05-31", "resumed", "Relaunched with a new master plan", "confirmed")])
proj(slug="deira-islands", name="Deira Islands", aliases="Palm Deira", city="Dubai", country="UAE", region="Dubai", location="Deira coast", developer="Nakheel",
     architect="", contractor="", category="Island masterplan", status="Redesigned", height_m=None, floors=None, value_usd=None,
     announced_on="2004", start_on="2004", completion_on="",
     description="Originally planned as Palm Deira, the largest of the Palm islands. Scaled down and rebranded as Deira Islands.",
     original_plan="Palm Deira: a palm island larger than Palm Jumeirah and Palm Jebel Ali.",
     change_summary="Scaled back after partial reclamation, and rebranded in 2013 as Deira Islands, four smaller man-made islands.",
     change_reason="The 2008 crisis and the restructuring of Nakheel's debts made the original scale unviable.",
     decision_by="Nakheel", alternative="Deira Islands: four islands with a night souk, residential towers and hotels.",
     future_outlook="Phased development continues.", verification="reported",
     events=[("2004-10-01", "announced", "Palm Deira announced", "reported"), ("2009-01-01", "on_hold", "Reclamation slows amid the crisis", "reported"),
             ("2013-01-01", "redesign", "Rebranded and scaled down as Deira Islands", "reported")])
proj(slug="dubai-metro-blue-line", name="Dubai Metro Blue Line", aliases="Blue Line", city="Dubai", country="UAE", region="Dubai", location="Creek, Mirdif, Academic City, Dubai Silicon Oasis",
     developer="Roads and Transport Authority (RTA)", architect="", contractor="MAPA, Limak, CRRC consortium (reported)", category="Metro / transit",
     status="Under Construction", height_m=None, floors=None, value_usd=5.6e9, announced_on="2023-11-01", start_on="2025", completion_on="2029-09-09",
     description="New metro line of about 30 km with 14 stations, including an iconic station at Emaar Creek Harbour. It links the Red and Green lines.",
     original_plan="", change_summary="", change_reason="", decision_by="", alternative="",
     future_outlook="A major value driver for nearby areas (Mirdif, Dubai Silicon Oasis, Academic City, International City). Prime content topic.", verification="reported",
     events=[("2023-11-01", "announced", "Blue Line approved and announced", "confirmed"), ("2024-12-01", "milestone", "Main contract awarded (reported)", "reported")])
proj(slug="al-maktoum-airport", name="Al Maktoum International Airport expansion", aliases="DWC|Dubai World Central airport", city="Dubai", country="UAE", region="Dubai",
     location="Dubai South", developer="Dubai Airports / Government of Dubai", architect="", contractor="", category="Airport", status="Under Construction",
     height_m=None, floors=None, value_usd=35e9, announced_on="2024-04-28", start_on="2024", completion_on="",
     description="AED 128bn expansion to make DWC the world's largest airport, with capacity for 260 million passengers, 400 gates and five runways. Operations will move from DXB over the coming decade.",
     original_plan="", change_summary="", change_reason="", decision_by="Sheikh Mohammed bin Rashid Al Maktoum", alternative="",
     future_outlook="Expected to transform Dubai South and the surrounding property market.", verification="confirmed",
     events=[("2024-04-28", "announced", "AED 128bn expansion approved and announced", "confirmed")])
proj(slug="jeddah-tower", name="Jeddah Tower", aliases="Kingdom Tower", city="Jeddah", country="Saudi Arabia", region="GCC", location="Jeddah Economic City",
     developer="Jeddah Economic Company", architect="Adrian Smith + Gordon Gill Architecture", contractor="Saudi Binladin Group", category="Supertall",
     status="Under Construction", height_m=1000, floors=167, value_usd=1.2e9, announced_on="2011", start_on="2013", completion_on="2028",
     description="Planned to be the first building over 1 km tall. Construction stopped in 2018 at about a third of its height, and resumed in 2025.",
     original_plan="Kingdom Tower: a 1 km-plus tower, centrepiece of Kingdom City.",
     change_summary="Renamed Jeddah Tower. Work halted in 2018 and resumed in January 2025 (reported).",
     change_reason="Reported: the halt followed labour and contractor issues and the 2017 anti-corruption detentions that affected the developer's backers.",
     decision_by="Jeddah Economic Company", alternative="", future_outlook="Reported 2028 target. Would overtake Burj Khalifa.", verification="reported",
     events=[("2013-04-01", "construction_start", "Construction begins", "reported"), ("2018-01-01", "on_hold", "Construction halts", "reported"),
             ("2025-01-01", "resumed", "Construction resumes (reported)", "reported")])
proj(slug="the-line-neom", name="The Line (NEOM)", aliases="NEOM The Line|The Line", city="Tabuk Province", country="Saudi Arabia", region="GCC", location="NEOM",
     developer="NEOM", architect="Morphosis and others", contractor="", category="Linear city / giga-project", status="Redesigned",
     height_m=500, floors=None, value_usd=None, announced_on="2021-01-10", start_on="2021", completion_on="",
     description="A car-free linear city originally planned as 170 km long and 500 m tall, enclosed by mirrored walls.",
     original_plan="170 km long, for 9 million residents.",
     change_summary="Reported in 2024 to be scaled back, with about 2.4 km targeted by 2030. Further reviews were reported in 2025.",
     change_reason="Reported: cost, funding priorities and timeline pressure on Saudi giga-projects.",
     decision_by="NEOM / Public Investment Fund (reported)", alternative="A phased, much smaller first stage.",
     future_outlook="Uncertain. Treat all figures as reported until officially confirmed.", verification="reported",
     events=[("2021-01-10", "announced", "Announced by Crown Prince Mohammed bin Salman", "confirmed"), ("2022-07-25", "milestone", "Design revealed (500 m mirrored walls)", "confirmed"),
             ("2024-04-01", "redesign", "Scale-back reported (about 2.4 km by 2030)", "reported")])
proj(slug="mukaab", name="Mukaab (New Murabba)", aliases="Mukaab|New Murabba", city="Riyadh", country="Saudi Arabia", region="GCC", location="New Murabba district",
     developer="New Murabba Development Company (PIF)", architect="", contractor="", category="Giga-project", status="Under Review", height_m=400, floors=None,
     value_usd=None, announced_on="2023-02-16", start_on="2024", completion_on="",
     description="A 400 m cube-shaped landmark at the centre of Riyadh's New Murabba district.",
     original_plan="Cube building with an immersive dome interior, targeted for 2030.",
     change_summary="Reports in 2025 said work had been slowed or paused pending review.",
     change_reason="Reported: PIF reprioritising giga-project spending. Not officially confirmed.", decision_by="", alternative="",
     future_outlook="Watch for official statements from PIF or New Murabba.", verification="unverified",
     events=[("2023-02-16", "announced", "Announced by the Crown Prince", "confirmed"), ("2025-01-01", "update", "Slowdown or review reported", "unverified")])
proj(slug="wynn-al-marjan", name="Wynn Al Marjan Island", city="Ras Al Khaimah", country="UAE", region="UAE", location="Al Marjan Island",
     developer="Wynn Resorts / Marjan / RAK Hospitality Holding", architect="", contractor="", category="Integrated resort", status="Under Construction",
     height_m=None, floors=None, value_usd=3.9e9, announced_on="2022-01-01", start_on="2023", completion_on="2027",
     description="Integrated resort expected to host the UAE's first licensed gaming operation. It is driving a property boom across Ras Al Khaimah.",
     original_plan="", change_summary="", change_reason="", decision_by="", alternative="",
     future_outlook="Opening reported for early 2027. A strong investor content angle for RAK off-plan projects.", verification="reported",
     events=[("2022-01-01", "announced", "Project announced", "reported"), ("2024-01-01", "milestone", "Construction progresses; nearby RAK land prices rise", "reported")])
proj(slug="merdeka-118", name="Merdeka 118", city="Kuala Lumpur", country="Malaysia", region="Global", location="Merdeka district", developer="PNB",
     architect="Fender Katsalidis", contractor="Samsung C&T / UEM", category="Supertall", status="Completed", height_m=678.9, floors=118, value_usd=None,
     announced_on="2010", start_on="2014", completion_on="2023",
     description="The world's second-tallest building, completed in 2023.", original_plan="", change_summary="", change_reason="", decision_by="", alternative="",
     future_outlook="Completed.", verification="confirmed",
     events=[("2021-11-30", "topped_out", "Spire topped out", "confirmed"), ("2023-01-01", "completed", "Completed", "confirmed")])
proj(slug="dubai-2040", name="Dubai 2040 Urban Master Plan", aliases="Dubai 2040", city="Dubai", country="UAE", region="Dubai", location="Emirate-wide",
     developer="Government of Dubai", architect="", contractor="", category="Masterplan", status="Approved", height_m=None, floors=None, value_usd=None,
     announced_on="2021-03-13", start_on="2021", completion_on="2040",
     description="Long-term plan built around five urban centres. It doubles green and leisure areas, expands public beaches by 400%, and plans for population growth to about 5.8 million.",
     original_plan="", change_summary="", change_reason="", decision_by="Sheikh Mohammed bin Rashid Al Maktoum", alternative="",
     future_outlook="Shapes where new communities and transit will be built. Useful for 'where to invest' content.", verification="confirmed",
     events=[("2021-03-13", "announced", "Plan launched", "confirmed")])
proj(slug="etihad-rail-passenger", name="Etihad Rail passenger services", aliases="Etihad Rail", city="Abu Dhabi", country="UAE", region="UAE", location="UAE national network",
     developer="Etihad Rail", architect="", contractor="", category="Rail", status="Under Construction", height_m=None, floors=None, value_usd=None,
     announced_on="2009", start_on="2009", completion_on="2026",
     description="National rail network of about 900 km. Freight is running, and passenger services connecting the emirates were planned for 2026.",
     original_plan="", change_summary="", change_reason="", decision_by="", alternative="",
     future_outlook="Check whether passenger launch dates have been officially confirmed.", verification="unverified",
     events=[("2023-02-23", "milestone", "Freight network officially launched", "reported")])
proj(slug="guggenheim-abu-dhabi", name="Guggenheim Abu Dhabi", city="Abu Dhabi", country="UAE", region="UAE", location="Saadiyat Cultural District",
     developer="Department of Culture and Tourism - Abu Dhabi", architect="Frank Gehry", contractor="", category="Museum", status="Under Construction",
     height_m=None, floors=None, value_usd=None, announced_on="2006-07-08", start_on="2011", completion_on="2026",
     description="Frank Gehry-designed museum on Saadiyat Island, delayed for more than a decade.",
     original_plan="Announced in 2006 with an original opening target of about 2012.", change_summary="Repeatedly delayed. Work resumed in the 2020s.",
     change_reason="Reported: funding reprioritisation after the 2008 crisis and contractor tendering delays.", decision_by="Abu Dhabi government", alternative="",
     future_outlook="Check for a confirmed opening date.", verification="reported",
     events=[("2006-07-08", "announced", "Agreement announced", "confirmed"), ("2012-01-01", "on_hold", "Construction delayed", "reported")])
proj(slug="dubailand", name="Dubailand", city="Dubai", country="UAE", region="Dubai", location="Emirates Road / Al Ain Road", developer="Tatweer (Dubai Holding)",
     architect="", contractor="", category="Leisure masterplan", status="Redesigned", height_m=None, floors=None, value_usd=64e9,
     announced_on="2003-10-01", start_on="2004", completion_on="",
     description="Giant leisure and entertainment district. Many announced parks and attractions were cancelled after 2008. Today the area mostly holds residential communities.",
     original_plan="A theme-park mega district with dozens of attractions, including a Universal Studios park.",
     change_summary="Most theme-park components were cancelled or suspended. The land was largely re-planned for residential communities.",
     change_reason="The 2008 financial crisis and investors withdrawing.", decision_by="Dubai Holding / Tatweer",
     alternative="Residential communities (Villanova, Living Legends, Al Barari and others). Theme parks were later delivered at Dubai Parks & Resorts.",
     future_outlook="Fast-growing mid-market residential area.", verification="reported",
     events=[("2003-10-01", "announced", "Dubailand announced", "reported"), ("2009-01-01", "cancelled", "Many components suspended or cancelled", "reported")])

EVENTS = [  # (date, title, category, city, country, description, verification, project_slug)
    ("2027-01-06", "2026 full-year Dubai transaction figures", "market", "Dubai", "UAE",
     "The DLD and major brokerages usually publish full-year sales data in early January. Good for a 'year in numbers' Reel.", "prediction", None),
    ("2027-01-15", "Q4 2026 Dubai market reports", "market", "Dubai", "UAE", "Consultancies usually release quarterly price and rent reports in mid-January.", "prediction", None),
    ("2027-03-31", "Wynn Al Marjan Island opening window (early 2027)", "launch", "Ras Al Khaimah", "UAE", "Reported opening target. Confirm the date with Wynn announcements.", "reported", "wynn-al-marjan"),
    ("2027-04-20", "International Property Show (IPS) Dubai", "event", "Dubai", "UAE", "Usually held in April. Confirm exact dates.", "prediction", None),
    ("2027-09-28", "Cityscape Global / Cityscape Dubai season", "event", "Dubai", "UAE", "Major developer launch season. Confirm exact dates.", "prediction", None),
    ("2028-12-31", "Burj Azizi completion target", "construction", "Dubai", "UAE", "Reported completion year.", "reported", "burj-azizi"),
    ("2028-12-31", "Jeddah Tower completion target", "construction", "Jeddah", "Saudi Arabia", "Reported target after the 2025 restart.", "reported", "jeddah-tower"),
    ("2029-09-09", "Dubai Metro Blue Line opening", "infrastructure", "Dubai", "UAE", "Target opening date (the 20th anniversary of Dubai Metro).", "reported", "dubai-metro-blue-line"),
    ("2030-10-01", "Expo 2030 Riyadh opens", "event", "Riyadh", "Saudi Arabia", "Awarded by the BIE in November 2023.", "confirmed", None),
    ("2034-06-01", "FIFA World Cup 2034, Saudi Arabia", "event", None, "Saudi Arabia", "Confirmed host (December 2024). Big infrastructure pipeline.", "confirmed", None),
]


def upgrade_sources():
    """Add any new built-in feeds; switch Google News off once (an admin can switch it back on, and that sticks)."""
    for name, url, region, tier in SOURCES:
        db.exec_("INSERT OR IGNORE INTO sources(name,url,region,tier,active) VALUES(?,?,?,?,?)",
                 (name, url, region, tier, 0 if "news.google.com" in url else 1))
    if not db.row("SELECT 1 FROM settings WHERE key='sources_v2'"):
        db.exec_("UPDATE sources SET active=0 WHERE url LIKE '%news.google.com%'")
        db.exec_("INSERT INTO settings(key,value) VALUES('sources_v2','1')")


# Community (district) and use type for the built-in projects, SkyscraperCity-style. Filled only where empty, so edits stick.
PROJECT_PLACES = {
    "burj-khalifa": ("Downtown Dubai", "Mixed-Use"), "dubai-creek-tower": ("Dubai Creek Harbour", "Observation"),
    "burj-azizi": ("Sheikh Zayed Road & Trade Centre", "Mixed-Use"), "nakheel-tower": ("Al Furjan & Jebel Ali", "Mixed-Use"),
    "palm-jebel-ali": ("Palm Jebel Ali", "Masterplan"), "deira-islands": ("Dubai Islands", "Masterplan"),
    "dubai-metro-blue-line": (None, "Infrastructure"), "al-maktoum-airport": ("Dubai South", "Infrastructure"),
    "jeddah-tower": (None, "Mixed-Use"), "the-line-neom": (None, "Masterplan"), "mukaab": (None, "Mixed-Use"),
    "wynn-al-marjan": ("Al Marjan Island", "Hotel"), "merdeka-118": (None, "Mixed-Use"), "dubai-2040": (None, "Masterplan"),
    "etihad-rail-passenger": (None, "Infrastructure"), "guggenheim-abu-dhabi": ("Saadiyat Island", "Civic"), "dubailand": ("Dubailand", "Masterplan"),
}


def upgrade_projects():
    for slug, (district, use) in PROJECT_PLACES.items():
        db.exec_("UPDATE projects SET district=COALESCE(district, ?), use_type=COALESCE(use_type, ?) WHERE slug=?", (district, use, slug))


def run():
    if db.row("SELECT 1 FROM users LIMIT 1"):
        return False
    for email, name, role in USERS:
        h, s = hash_pw(DEFAULT_PW)
        db.exec_("INSERT INTO users(email,name,role,pw_hash,salt) VALUES(?,?,?,?,?)", (email, name, role, h, s))
    upgrade_sources()
    cols = ["slug", "name", "aliases", "city", "country", "region", "location", "developer", "architect", "contractor", "category", "status",
            "height_m", "floors", "value_usd", "announced_on", "start_on", "completion_on", "description", "original_plan", "change_summary",
            "change_reason", "decision_by", "alternative", "future_outlook", "verification"]
    for p in P:
        p.setdefault("aliases", "")
        p["sources"] = json.dumps(["Seed data from public reporting up to mid-2026. Verify before publishing."])
        pid = db.exec_(f"INSERT INTO projects({','.join(cols)},sources) VALUES({','.join('?' * (len(cols) + 1))})",
                       [p.get(c) for c in cols] + [p["sources"]])
        for date, typ, title, ver in p["events"]:
            db.exec_("INSERT INTO project_events(project_id,date,type,title,verification) VALUES(?,?,?,?,?)", (pid, date, typ, title, ver))
    for date, title, cat, city, country, desc, ver, slug in EVENTS:
        pid = db.row("SELECT id FROM projects WHERE slug=?", (slug,))["id"] if slug else None
        db.exec_("INSERT INTO events(date,title,category,city,country,description,verification,project_id) VALUES(?,?,?,?,?,?,?,?)",
                 (date, title, cat, city, country, desc, ver, pid))
    upgrade_projects()
    return True
