# Research: SkyscraperCity as a Reference Platform

**Purpose:** Pull lessons from SkyscraperCity (SSC, https://www.skyscrapercity.com) for the Lyka Realty Global Real Estate Intelligence & Content Portal.
**Date:** 2026-12-20, checked live in a browser on 2026-12-22 (section 2.3)

## 0. Sources and confidence

| Source | Result |
|---|---|
| Browser visit on 2026-12-22 (home, forum index, UAE, Dubai Projects, Business Bay, a project thread, "#SUPERTALLS OF DUBAI", "Report Status Changes Here", Never Built, What's New) | **Succeeded.** Findings in section 2.3 are **[verified live]**. |
| Automated fetch of `skyscrapercity.com/`, `/forums/` (2026-12-20) | **Failed.** The site returns `307` to `tollbit.skyscrapercity.com`, which answers `402 Payment Required`. SSC sends automated clients to a paid TollBit gate, so no live page could be read. |
| Web search (Wikipedia article on SkyscraperCity, mirrors of SSC Dubai threads on other forums, CTBUH Skyscraper Center) | Used to confirm the forum software, ownership and the thread-title format. |
| Analyst knowledge of the forum | Used for the information architecture, status codes and workflow. These are well-established community conventions, but **the exact current forum names, URLs and counts were not checked against the live site**. |

Legend used below: **[verified]** = confirmed via a secondary source this session; **[knowledge]** = from prior knowledge, not checked live; **[uncertain]** = may have changed or varies by section.

> Note for engineering: SSC blocks bots behind a paid gate. **Do not plan to scrape SSC** for the portal. Use it as a design reference only. Ingest from primary sources instead (developer press releases, Dubai Media Office, DLD/RERA, WAM, Gulf News, Khaleej Times, The National, Zawya, CTBUH).

---

## 1. What the platform is

- **Type:** A large, community-run discussion forum about skyscrapers, urban development, infrastructure and architecture worldwide. Founded in 2002 in the Netherlands **[knowledge]**.
- **Software:** XenForo. It moved from vBulletin after VerticalScope (a Canadian forum-network operator) bought it **[verified – Wikipedia; Wikipedia gives 2018 for the acquisition, which is uncertain]**.
- **Scale:** Wikipedia cites about 1M+ members, 1M+ threads and 110M+ posts. These figures may be out of date and do not agree with the article's own infobox. **[uncertain – not verified live]**
- **Content model:** Everything is user-generated. Members ("forumers") post news links, copy articles, upload or link renders, and post their own construction-site photos. There is no editorial staff writing articles.
- **Moderation:** Volunteer moderators run regional sections. They merge duplicate threads, rename thread titles when a project's status or height changes, move threads between sections, and enforce posting and photo-credit rules **[knowledge]**.
- **Monetisation:** Display ads, plus paid access for bots and AI crawlers (TollBit) **[verified, from the redirect seen this session]**.

---

## 2. Information architecture

### 2.1 Two axes: geography and topic

SSC organises content along two axes that overlap:

**A. Geographic hierarchy** (the main axis for project threads) **[knowledge]**

```
World / Continent  (e.g. "Middle East & Africa", "Asia", "Europe", "North America", ...)
  └─ Country / region forum  (e.g. "United Arab Emirates")
       └─ City / emirate forum  (e.g. "Dubai", "Abu Dhabi", "Sharjah", "Ras Al Khaimah")
            └─ Sub-forums by type  (Highrise/Skyscrapers, Infrastructure & Transport,
                                    Masterplans/Megaprojects, Urban Showcase/Photos,
                                    General discussion/News)
                 └─ Project threads  (one thread per building or project)
```

**B. Global topic sections** (cross-cutting) **[knowledge; exact names uncertain]**

| Section family | What it holds |
|---|---|
| Skyscrapers / Supertalls / Highrise | International threads for the tallest projects, often 300m+ ("supertall") and 600m+ ("megatall"). |
| Megaprojects | Very large masterplans, new cities and artificial islands (e.g. NEOM, Palm Jebel Ali). |
| Infrastructure & Transport | Metro, rail, airports, bridges, roads, ports. |
| Urban Showcase / Photo threads | Photo tours of cities and skylines. |
| Skyscraper Diagrams / Rankings | Height-comparison diagrams, skyline diagrams, "tallest under construction" lists. |
| Architecture / Design / Historic | Older buildings, demolished landmarks, "lost" or never-built projects. |
| City vs City / Polls / Off-topic | Community games and debates. Low value for us. |

### 2.2 How Dubai / UAE is organised

The UAE has long been one of SSC's busiest regions. Dubai's construction boom is one reason the forum grew in the 2000s **[knowledge]**. The structure is roughly:

- **United Arab Emirates** country forum, with separate forums for each emirate. Dubai is by far the largest.
- **Dubai** splits into sub-forums for **highrise projects** (one thread per tower), **masterplans / communities** (Dubai Creek Harbour, Dubai Hills, Palm Jebel Ali, Dubai South, Business Bay), **infrastructure** (Dubai Metro Blue Line, Etihad Rail, Al Maktoum Airport expansion, roads and bridges), and **general news / real estate market** discussion.
- Landmark threads (e.g. **Burj Khalifa**, **Dubai Creek Tower**, **Burj Azizi**) also appear in, or link to, the global supertall sections **[knowledge]**.
- Threads for completed or cancelled projects stay in place and become an archive.

### 2.3 Verified live on 2026-12-22

- **Scale:** the site header says 152M posts and 1.2M members, since 2002.
- **Top level** is by height class, then topic, then region: Megatalls, Supertalls, Skyscrapers, Highrises, General Urban Developments; Infrastructure (airports, railways, subways, highways); Urban Showcase and photography; then continental and country forums.
- **UAE forum** has: Abu Dhabi Projects, Dubai Projects (370K posts), Other Emirates, Infrastructure and Transport, Completed Projects and Thread Archive, Chat 'n Pics.
- **Dubai Projects is split by district**: Old Dubai and Creek Developments, Downtown District, Business Bay, DubaiLand, Dubai Media City and surroundings, Marsa Dubai, Jumeirah Lakes Towers, Offshore Developments (Palm Jumeirah, Dubai Islands, Palm Jebel Ali), Dubai South, Dubai Completed Projects (218K posts), Never Built (31K).
- **Pinned UAE threads:** "Report Status Changes Here (#COMPLETED, #NEVER BUILT, #TOPPED OUT, #ON HOLD…)", "Projects Gossip: Proposals for the UAE", "#SUPERTALLS OF DUBAI", "Your Personal Property Investments & The UAE Real Estate Market", a list of cancelled projects, and copyright and news-posting rules.
- **Dubai thread titles today** put the status first and end with the district: `#UNDER C | Burj Binghatti Jacob & Co Residences | 103F | 557m | Business Bay`, `#GROUND WORKS | Tiger Sky Tower | 600m+ | 120F+ | Res | Business Bay`, `#U/C | Binghatti Skyrise | 3x54F | 250m | Mixed-Use | Business Bay`. Field order varies. Use codes: Res, Com, Hotel, Mixed-Use. Status codes seen: #PROJECT, #APPROVED, #PREP, #GROUND WORKS, #UNDER C / #U/C, #TOPPED OUT / #T/O, #COMPLETED, #NEVER BUILT, #CANCELLED, #VISION, #ARCHIVE.
- **Business Bay alone** lists about 40 active project threads, plus district reference threads (overview, infrastructure, plot map).
- **A project thread** (Burj Binghatti, 21 pages): page 1 holds the announcement, renders, source links and plot number; later pages are dated member photos and floor counts ("highest point 87th floor, highest fully poured slab 81st, jumped about 5 floors in 19 days").
- **"#SUPERTALLS OF DUBAI"** is one hand-edited post listing every Dubai supertall by status (Completed/Topped Out 21, Ground Works/U/C 15, Approved 14, On Hold 10, Vision 12, Cancelled). It was started in 2016 and misses current towers such as Burj Binghatti and Burj Azizi.
- **Status changes** are reported by members in one thread ("after hours of research…") and applied by moderators later.
- **"Never Built"** (plans that quietly disappeared) is kept apart from **"Cancelled"** (officially cancelled).
- **What's New** has tabs: New Posts, Popular, New Showcase, New Gallery, News & Articles, Looking for Replies. Logged-in members can watch threads.

---

## 3. Thread title convention and status codes

### 3.1 Title format

Moderators keep project-thread titles in a standard, pipe-separated format:

```
CITY | Project Name | Height (m) | Height (ft) | Floors | Status
```

Real examples:
- `DUBAI | Dubai Creek Tower | 800-1300 meters+ | 2625-4265ft+ | ? fl` **[verified – SSC title mirrored on a NYYIMBY forum thread]**. The height range and `? fl` show that the title records uncertainty while the design is unknown.
- `DUBAI | Burj Khalifa | 828m | 2717ft | 163 fl | Com` **[knowledge; format representative]**

Field rules **[knowledge]**:
- **City** is in capitals and comes first, so threads group by place.
- **Height** is architectural height in metres, often with feet added. A range is used when the height is uncertain; `+` means "at least".
- **Floors** is the number of above-ground floors; `? fl` means unknown.
- **Status** is a short code (below). Moderators edit it as the project moves forward.
- Multi-building projects list them, e.g. `2 x 300m`, or name each tower.

### 3.2 Status codes

The codes come from long community practice and are also used by SkyscraperPage and CTBUH. Exact usage varies by regional section **[knowledge / uncertain]**.

| Code | Meaning | Notes |
|---|---|---|
| **Vision** | A concept with no formal submission; often a speech, a masterplan mention, or an architect's portfolio image. | Most speculative stage. |
| **Pro** (Proposed) | Formally announced or submitted, but not yet approved. | May be shown at Cityscape or in a developer press release. |
| **App** (Approved) | Planning or authority approval has been granted. | In Dubai this can be hard to confirm in public. |
| **Prep** (Site Preparation) | Site clearing, enabling works, piling, excavation. | Piling often counts as the real start. |
| **U/C** (Under Construction) | Main construction is under way above the foundations. | Usually comes with a floor counter in the thread ("now 45/80 fl"). |
| **T/O** (Topped Out) | The structure has reached full height; facade and fit-out are still going on. | |
| **Com** (Completed) | Finished, and usually open or handed over. | |
| **On Hold** | Work stopped or paused with no confirmed restart date. | Common for Dubai projects after 2008 and 2020. |
| **Canc** (Cancelled) | Officially or effectively abandoned. | The thread stays as a record and is sometimes renamed with the replacement project. |
| **Demo** (Demolished) | The building has been, or is being, torn down. | |
| **Rev / Redesign** | The design is being revised (height, floors or use changed). | Not a universal code. Often shown with "?" values, as in the Dubai Creek Tower title. |
| **Stale** | No visible progress or news for a long time. | Informal. |

**Lesson:** The code system is compact and well understood, but it is **just text in a title**. It cannot be queried, filtered or aggregated, and the status history is lost when a moderator edits the title.

---

## 4. Content types found in threads

| Content type | Typical form | Value for us |
|---|---|---|
| **Announcements** | Pasted developer press release, news link, Cityscape launch photos. | High. This is the starting point of a project record. |
| **Renders / design images** | Official CGIs, architect images, sometimes leaked or fan-made renders. | High for social content (with copyright checks). |
| **Construction progress updates** | Members' site photos, often monthly or weekly, from the same viewpoints; drone shots; floor counts. | High. These are the "progress tracking" data points. |
| **Cancellations / postponements / redesigns** | News reports, quotes from developers (e.g. Emaar's founder on the Creek Tower redesign and tender delay), plus long community speculation about reasons. | Very high. This is the "what changed and why" story the CEO wants, but on SSC the answer is spread over hundreds of posts. |
| **Market / real estate discussion** | Price, launch and handover talk; off-plan sales news. | Medium–high. Often unsourced opinion. |
| **Historic threads** | Completed, demolished and never-built projects; "Dubai in 2005 vs today" photo comparisons. | Medium. Good for timeline and "then vs now" content. |
| **Diagrams / rankings** | Height-comparison diagrams, tallest-in-city lists, U/C supertall tables kept by volunteers. | High for engagement content ("Top 10 tallest under construction in Dubai"). |
| **Rumours / speculation** | "I heard from a contact...", blurry site photos, readings of permit boards. | Low reliability, but often early. Needs labelling, not deletion. |

---

## 5. Navigation, search and UX

### 5.1 How users navigate **[knowledge]**
- Drill down through the forum tree (continent > country > city > sub-forum > thread).
- "What's new" / latest-posts feed, and watched or followed threads with alerts.
- XenForo search (keyword, title-only, by forum, by member), plus external Google `site:` searches, which many users rely on.
- Thread pagination: big project threads run to hundreds or thousands of pages. Users jump to the last page for the latest update.
- Prefix and tag support exists in XenForo, but its use varies by section **[uncertain]**.

### 5.2 Strengths
1. **Coverage and speed.** Local enthusiasts often post news, permit boards and site activity before the mainstream press.
2. **One thread per project.** A single, long-lived place per building gives an informal, complete history.
3. **Standard titles and status codes.** You can scan a sub-forum's thread list and see heights and status at a glance.
4. **Visual progress record.** Repeated photos from fixed viewpoints work as a time-lapse of construction.
5. **Self-correcting community.** Wrong claims are usually challenged quickly.

### 5.3 Weaknesses (our opportunity)
| Weakness | Effect |
|---|---|
| **Information buried in long threads** | The key facts (current status, latest height, reason for cancellation) sit on page 1 or page 900. There is no summary. |
| **No structured data** | Height, floors, developer, cost, dates and status exist only as title text or prose. You cannot filter "all U/C towers over 300m in Dubai by Emaar". |
| **No status timeline** | Title edits overwrite the previous status, so there is no "Pro (2016) > U/C (2017) > On Hold (2020) > Redesign (2023)" record. |
| **Verification relies on the community** | News, rumour and opinion share the same post format. Nothing marks a confirmed announcement apart from speculation. |
| **Inconsistent sourcing** | Many posts copy articles without the original link or date. |
| **Duplicates and fragmentation** | The same story appears in the city news thread, the project thread and the global thread. |
| **No business-relevance layer** | Nothing explains what a project means for buyers, investors, rental yields or a brokerage. |
| **Enthusiast UX, not executive UX** | Ad-heavy, image-heavy, and you must read a lot. There are no dashboards or digests a CEO could scan in five minutes. |
| **English only, Western-centric phrasing** | Nothing is tailored to a Tamil-speaking diaspora audience. |
| **Closed to automation** | Paid bot gate. No public API or feeds suitable for ingestion. |

---

## 6. Workflow: how a project moves through the forum

```
 Rumour / Vision ──► Proposal ──► Approval ──► Site Prep ──► U/C ──► T/O ──► Completed
        │               │            │             │          │
        └───────────────┴────────────┴─────────────┴──────────┴──► On Hold ──► Cancelled / Redesign / Replaced
```

1. **Rumour / vision.** A member posts a hint (a speech, a masterplan image, an architect's portfolio, a land sale). It is discussed in the city's general or "rumours" thread. There is no dedicated thread yet.
2. **Proposal.** An official announcement (press release, Cityscape launch, Dubai Media Office post) leads to a **new project thread** with the standard title and status `Pro`. The first post gathers renders, specs and source links. Moderators may edit it later.
3. **Approval.** When permits or authority approval are reported, the title changes to `App`. In Dubai this is often inferred from contractor awards or site hoardings.
4. **Site prep and construction.** Members post site photos. The title moves to `Prep`, then `U/C`. Regular updates follow, often with floor counts ("12/60") and comparison shots.
5. **Topping out and completion.** The title changes to `T/O`, then `Com`. A final photo set is posted and the thread becomes an archive.
6. **Disruption.** If work stops, the title becomes `On Hold`. If cancelled, `Canc`. Members dig up the reasons (developer finances, market cycle, redesign, government decision). A replacement project may get a new thread with a cross-link, or the old thread is renamed.

**How updates are posted:** Members reply to the thread chronologically. Moderators handle merges, title edits and moving threads. There is no formal review, no required source field, and no structured "update type".

---

## 7. What we adopt / what we improve

| # | SSC lesson | Adopt (keep) | Improve (Lyka portal) |
|---|---|---|---|
| 1 | One thread per project | **One canonical project record** per building or masterplan, with all news linked to it. | Structured fields: name, city/emirate/country, developer, architect, contractor, type (residential, commercial, mixed-use, infrastructure), height (m), floors, units, estimated cost, start and completion dates, coordinates. |
| 2 | Title status codes | The **same status vocabulary**: Vision, Proposed, Approved, Site Prep, U/C, Topped Out, Completed, On Hold, Cancelled, Demolished, Redesign. | Status is a **queryable field**, shown as colour-coded badges and used in filters and stats. |
| 3 | Status overwritten by title edits | – | A **status-change timeline**: each change stores old status > new status, date, source, reason, and who decided (developer, government, court). This answers "what was planned, what changed, why, who decided, what replaced it". |
| 4 | News and rumour look the same | Keep early, informal signals (they are valuable). | A **verification level on every item**: `Confirmed` (official or primary source), `Reported` (credible media), `Proposal`, `Rumour`, `Prediction`, `Unverified`. Every item stores the **original source URL and publication date**. Badges appear in the UI and can be filtered. |
| 5 | Geographic tree navigation | The geographic hierarchy (region > country > city), with **Dubai/UAE as the home view**. | Combined **geographic + category + status + verification + date filters**, plus full-text search across projects and news. |
| 6 | Global topic sections | Categories: Skyscrapers, Megaprojects, Infrastructure & Transport, Real Estate Market, Policy/Regulation. | Categories are tags, so one item can sit in several. No duplicate posting. |
| 7 | Duplicates across threads | – | **Duplicate detection** at ingestion (URL normalisation and title similarity) that merges same-story items under one record with several sources. |
| 8 | Info buried in long threads | – | An **AI summary** on each project ("current status in 3 lines") and on each news item. An auto-maintained "Key facts" panel. |
| 9 | Latest-posts feed | A **live "What's new" feed** and breaking-news flag. | A **daily / weekly digest** for the CEO: new announcements, status changes, cancellations, top opportunities. |
| 10 | Diagrams and rankings | Rankings: tallest U/C in Dubai, biggest launches this month, projects by developer. | Generated from structured data and always current. They also feed content ideas. |
| 11 | Photo progress updates | Progress notes with dates (and image links where licensed). | A progress percentage or floor counter field on the project record, shown on the timeline. |
| 12 | No business layer | – | **AI business-relevance score and note** for each item: impact on Dubai buyers, investors, off-plan demand and specific communities; whether to "brief the sales team". |
| 13 | No content workflow | – | **AI social-content recommendations for a Tamil audience**: suggested angle, hook, format (Reel, Short, carousel, post), Tamil and English caption drafts, hashtags, urgency. Ideas move through a pipeline (Idea > Assigned > In Production > Published) with reach and engagement tracked. |
| 14 | Community moderation | Human review stays in the loop. | An admin can override AI verification levels and status, and every edit is logged. |
| 15 | Bot paywall / no API | – | Ingest only from **primary and licensed sources** (official RSS and press feeds, government media offices, reputable news). The portal has its own REST API for internal use. |

### 7.1 Data-model implications (short)

- `projects` (structured fields above, plus `status` and `verification`)
- `project_status_history` (project_id, from_status, to_status, changed_at, reason, decided_by, source_url)
- `news_items` (title, summary, source_name, source_url, published_at, verification, categories, region, project_id?, duplicate_of?, relevance_score, is_breaking)
- `content_ideas` (news_id/project_id, platform, format, hook, caption_ta, caption_en, hashtags, status, assignee, metrics)

---

### 7.2 Built from the live check (2026-12-22)

| SSC feature seen live | In the portal |
|---|---|
| Dubai split by district | **Communities**: 31 Dubai, Abu Dhabi and Northern Emirates communities (`app/places.py`). News and projects are tagged automatically; each community page combines projects, news and **live DLD sales** (count, average price, AED/sq ft, off-plan share, best-selling projects). |
| `#STATUS \| Name \| height \| floors \| use \| district` titles | The same title line on every project; new `use_type` and `district` fields; **Import list** turns pasted SSC-style lines into projects. |
| #GROUND WORKS, #NEVER BUILT | Added to the status list. |
| Floor counts in progress posts | **Floor counter** on timeline updates: floors built of total, floors per month, projected topping-out date. |
| "#SUPERTALLS OF DUBAI" hand-kept list | **Rankings**: status groups × height class (Megatall 600m+, Supertall 300m+, Skyscraper 150m+), by city, always current. |
| "Report Status Changes Here" | **Report a status change** for every team member; it joins the news signals in the manager's review queue. |
| What's New tabs | **What's New**: one feed of news, project updates, construction photos, calendar entries, content ideas, new-project leads and "Following". |
| Watched threads | **Follow** a project or community; a toast (and a desktop notification in a background tab) when it changes. |
| New thread when a project is announced; "Projects Gossip" | **New project leads**: a headline with a tower word and a height or floor count that matches no tracked project is queued with one-click **Create project**. |

All of these update live over the event stream (`docs/TRD.md` section 7).

## 8. Bottom line

SkyscraperCity is strong at **early, broad, community-sourced coverage** and its **status-code vocabulary** is well established. It is weak in exactly the areas a CEO needs: **structured, verified, summarised, business-relevant information** and a route **from news to marketing content**. Lyka's portal should copy SSC's taxonomy and its one-record-per-project model. It should add what SSC lacks: structured data, a status history, verification labels, AI summaries and digests, and a Tamil-focused content pipeline.

### Sources consulted this session
- SkyscraperCity live site: blocked (307 > tollbit.skyscrapercity.com > 402 Payment Required)
- [Wikipedia – SkyscraperCity](https://en.wikipedia.org/wiki/SkyscraperCity) (software, ownership, approximate scale)
- [NYYIMBY forum mirror of the SSC Dubai Creek Tower thread](https://forum.newyorkyimby.com/t/dubai-dubai-creek-tower-800-1300-meters-2625-4265ft-fl/21279) (title convention)
- [Wikipedia – Dubai Creek Tower](https://en.wikipedia.org/wiki/Dubai_Creek_Tower) and [CTBUH Skyscraper Center – Dubai Creek Tower](https://www.skyscrapercenter.com/building/wd/23572) (status conflict: On Hold vs U/C; redesign; tender delay)
