# PRD: Lyka Reality Global Real Estate Intelligence & Content Portal

**Version 1.0 · 20 Dec 2026 · Status: v1 built**

## 1. Problem

Lyka Reality is a Tamil-speaking real estate agency in Dubai, and it wins clients through content marketing. Today the CEO and the content team search many news sites, developer pages and forums by hand to find out what is happening and what is worth making content about. Information is scattered and hard to verify, and it is not connected to the content pipeline or to lead results.

## 2. Goal

Give the CEO one portal that answers four questions in under five minutes:
1. What happened today and yesterday, and what is coming tomorrow and in the next months?
2. Which developments (launches, price moves, rules, cancellations, infrastructure) matter for our buyers and investors?
3. How much can we trust each item: confirmed, reported, proposal, rumour, prediction or unverified?
4. Which items should become content, and how? Then track each idea through to reach and leads.

## 3. Users and roles

| Role | Who | Needs |
|---|---|---|
| CEO | Owner / decision maker | Executive dashboard, reports, approve topics; full admin |
| Manager | Marketing / operations lead | Maintain project records and calendar, run syncs, manage the content pipeline |
| Content | Researchers, creators, social media staff | Generate and refine ideas, move them through production, record results |
| Viewer | Other staff | Read only |

## 4. Scope (v1, delivered)

### 4.1 Intelligence
- **Automated collection** from 21 verified RSS/Atom sources: UAE majors, GCC/global trade press, and topic searches. Sync runs every 30 min and on demand.
- **Classification:** region (Dubai, UAE, GCC, Global), country and city; category (launch, prices, regulation, cancellation, rental, investment, infrastructure, construction, market); segments (off-plan, ready, luxury, commercial, residential, hospitality, golden visa, mortgage).
- **Verification level** on every item and project event: confirmed (official source), reported, proposal, rumour, prediction, unverified.
- **Duplicate detection:** reports of the same story are merged. A coverage count shows how many outlets carry it (corroboration).
- **Scores:** importance (0-100) and relevance to Lyka's audience (0-100). A breaking flag marks high-importance items under 6 hours old.
- **Original source link and publication date** on every item.

### 4.2 Projects
- One record per development: name, other names, location, developer, architect, contractor, category, status, height, floors, value, announced, start and completion dates, description, image, and sources.
- **Change story:** original plan → what changed → why → who decided → alternative → current status → outlook.
- **Timeline:** dated events with type and verification. Every status change is logged automatically with a note and source.
- News is linked to projects automatically by name and alias matching.
- Status vocabulary modelled on SkyscraperCity: Vision, Proposed, Approved, Site Prep, Under Construction, Topped Out, Completed, On Hold, Cancelled, Redesigned, Under Review, Demolished.

### 4.3 Time views
- The dashboard shows today, yesterday, tomorrow and coming days, and 24h/7d/30d summaries.
- Reports cover a day, week, month, quarter or year: totals, category, region and verification mix, top stories, project changes, upcoming items, content results, and trending terms. A one-click executive briefing is included.
- The calendar lists scheduled events, expected completions and forward-looking news signals.

### 4.4 Content recommendations
For any news item or project, the portal produces the business analysis and the 13 deliverables listed in the brief. It uses Claude when a key is configured and the rules engine otherwise, and the UI always shows which engine produced an idea. Ideas are scored, and unconfirmed items are hedged ("not confirmed").

### 4.5 Content pipeline
Suggested → Shortlisted → In production → Published / Rejected, with assignee, platform, URL, notes, reach, engagement and leads. Totals appear in Reports and the Studio.

### 4.6 Administration
Users and roles, password resets, and news sources (add or turn off). Sync history shows the status of each feed.

## 5. Out of scope for v1 (candidates for v2)
- Licensed paid data (DLD transaction API, Property Monitor, REIDIN). The Admin source list is where they plug in.
- Pulling reach and engagement automatically from social platform APIs.
- Image hosting and upload. v1 takes an image URL.
- Automatic project status changes from news. By design, people confirm changes, so unverified news never rewrites project facts.
- Arabic/Tamil source feeds, a mobile app, email or WhatsApp digests.

## 6. Success measures
- The CEO opens the dashboard daily, and reading it takes under 5 minutes.
- At least 10 shortlisted ideas per week. Track the share of published ideas that produce at least one lead.
- At least 95% of feeds healthy in sync history. Duplicate rate is visible.
- Zero published items with a wrong verification label (spot-check weekly).

## 7. Reference
Information architecture and status codes follow the SkyscraperCity analysis (see `RESEARCH-SkyscraperCity.md`). v1 adds what that forum lacks: structured data, verification levels, business relevance and a content layer.
