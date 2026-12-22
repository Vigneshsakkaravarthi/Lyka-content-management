"use strict";
// Lyka Intelligence Portal SPA. Every string from the server is escaped with esc() before it reaches innerHTML.
const $ = (s, r = document) => r.querySelector(s);
const view = $("#view");
let ME = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") || /^\/uploads\/[\w.-]+$/.test(u || "") ? esc(u) : "#");
const can = (p) => ME && ME.perms.includes(p);
const fmtDate = (s) => (s ? new Date(s.length === 10 ? s + "T00:00:00" : s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "");
const ago = (s) => {
  const m = (Date.now() - new Date(s)) / 60000;
  return m < 60 ? `${Math.max(1, m | 0)}m ago` : m < 1440 ? `${(m / 60) | 0}h ago` : m < 10080 ? `${(m / 1440) | 0}d ago` : fmtDate(s);
};
const money = (v) => (v ? (v >= 1e9 ? `US$${(v / 1e9).toFixed(1)}bn` : `US$${(v / 1e6).toFixed(0)}m`) : "-");
const cap = (t) => { t = String(t ?? ""); return t.charAt(0).toUpperCase() + t.slice(1); }; // first letter only: "gpt-oss:20b" must stay as written
const badge = (cls, text) => `<span class="b ${cls}">${esc(cap(String(text ?? "").replace(/_/g, " ")))}</span>`;
// SkyscraperCity-style status codes and pipe-separated title line, e.g. "DUBAI | Burj Azizi | 725m | — fl | U/C"
const SSC_CODE = { Vision: "VISION", Proposed: "PRO", Approved: "APPROVED", "Site Prep": "PREP", "Ground Works": "GROUND WORKS", "Under Construction": "U/C",
  "Topped Out": "T/O", Completed: "COMPLETED", "On Hold": "ON HOLD", Cancelled: "CANCELLED", "Never Built": "NEVER BUILT", Redesigned: "REVISED", "Under Review": "REVIEW", Demolished: "DEMOLISHED" };
// SkyscraperCity's Dubai thread title: #STATUS | Name | height | floors | use | community (city first when outside Dubai)
const sscTitle = (p) => [`#${esc(SSC_CODE[p.status] || p.status)}`, p.city && p.city !== "Dubai" ? esc(p.city.toUpperCase()) : null, esc(p.name),
  p.height_m ? p.height_m + "m" : "?m", p.floors ? p.floors + "F" : "?F", p.use_type ? esc(p.use_type) : null, esc(p.district || p.city || p.country || "")].filter(Boolean).join(" | ");
const hClass = (h) => (!h ? "" : h >= 600 ? "Megatall" : h >= 300 ? "Supertall" : h >= 150 ? "Skyscraper" : "Highrise");
const following = (kind, ref) => (ME.follows || []).some((f) => f.kind === kind && String(f.ref) === String(ref));
const followBtn = (kind, ref) => `<button class="btn small follow ${following(kind, ref) ? "on" : ""}" data-follow="${kind}" data-ref="${esc(ref)}">${following(kind, ref) ? "★ Following" : "☆ Follow"}</button>`;
function wireFollow(root) {
  root.querySelectorAll("[data-follow]").forEach((b) => (b.onclick = async () => {
    const on = !following(b.dataset.follow, b.dataset.ref);
    b.disabled = true;
    try {
      ME.follows = (await api("/follows", { method: "POST", body: { kind: b.dataset.follow, ref: b.dataset.ref, on } })).follows;
      toast(on ? "Following. You'll get an alert when it changes." : "Unfollowed");
      root.querySelectorAll(`[data-follow="${b.dataset.follow}"][data-ref="${CSS.escape(b.dataset.ref)}"]`).forEach((x) => { x.classList.toggle("on", on); x.textContent = on ? "★ Following" : "☆ Follow"; });
    } catch (e) { toast("Error: " + e.message); } finally { b.disabled = false; }
  }));
}
const distLink = (d) => (d ? `<a href="#/communities/${encodeURIComponent(d)}">${esc(d)}</a>` : "");
const vb = (v) => badge("v-" + esc(v), v || "unverified");
const sb = (s) => badge("s-" + String(s || "").replace(/[^A-Za-z]+/g, "-"), s);

function toast(msg, ms = 3500) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), ms);
}

async function api(path, opts = {}) {
  const r = await fetch("/api" + path, {
    method: opts.method || "GET", credentials: "same-origin",
    headers: opts.body ? { "Content-Type": "application/json" } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "/login") { showLogin(); throw new Error("login required"); }
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

// Runs an async action on a button, disabling it meanwhile and reporting errors.
async function busy(btn, fn) {
  const label = btn.textContent; btn.disabled = true; btn.textContent = "Working…";
  try { return await fn(); } catch (e) { toast("Error: " + e.message); } finally { btn.disabled = false; btn.textContent = label; }
}

// ---------- news item rendering ----------
function newsLi(n, opts = {}, i = 0) {
  const body = `<a class="item-t" href="#/news/${n.id}">${esc(n.title)}</a>
    <div class="meta">
      ${n.is_breaking ? badge("brk", "BREAKING") : ""}
      ${badge("c-" + esc(n.category), n.category)} ${vb(n.verification)}
      <span>${esc(n.source_name)}</span>·<span title="${esc(n.published_at)}" data-ago="${esc(n.published_at)}">${ago(n.published_at)}</span>
      ${n.district ? `·${distLink(n.district)}` : n.city || n.country ? `·<span>${esc(n.city || n.country)}</span>` : ""}
      ${n.coverage > 1 ? `·<span>${n.coverage} sources</span>` : ""}
      ${opts.score ? badge("score", "Relevance " + n.relevance) : ""}
    </div>`;
  return opts.rank ? `<li class="rank-li"><span class="k">${String(i + 1).padStart(2, "0")}</span><div>${body}</div></li>` : `<li>${body}</li>`;
}
const newsList = (items, opts = {}) => (items && items.length ? `<ul class="list">${items.map((n, i) => newsLi(n, opts, i)).join("")}</ul>` : `<div class="empty">${esc(opts.empty || "Nothing here yet.")}</div>`);
const ico = (name) => `<svg class="i" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const more = (link, label = "View all") => `<a class="more" href="${link}">${esc(label)} ${ico("arrow")}</a>`;
const card = (title, body, link, icon) => `<section class="card"><div class="card-h"><h2>${icon ? ico(icon) : ""}${esc(title)}</h2>${link ? more(link) : ""}</div>${body}</section>`;
// Tabs inside a card. The chosen tab survives live redraws (TABS), so a refresh never jumps back to the first tab.
const TABS = {};
function tabbedCard(id, title, icon, tabs, cls = "") {
  tabs = tabs.filter(Boolean);
  const cur = tabs.some((t) => t.k === TABS[id]) ? TABS[id] : tabs[0].k;
  return `<section class="card ${cls}" id="card-${id}"><div class="card-h"><h2>${icon ? ico(icon) : ""}${esc(title)}</h2>
    <div class="seg right" role="tablist" data-tabs="${id}">${tabs.map((t) => `<button type="button" role="tab" data-tab="${t.k}" class="${t.k === cur ? "on" : ""}" aria-selected="${t.k === cur}">${esc(t.label)}${t.n != null ? `<span class="c ${t.hot && t.n ? "hot" : ""}">${t.n}</span>` : ""}</button>`).join("")}</div></div>
    ${tabs.map((t) => `<div class="tabpanel" role="tabpanel" data-panel="${id}:${t.k}" ${t.k === cur ? "" : "hidden"}>${t.body}${t.link ? `<div class="foot">${more(t.link)}</div>` : ""}</div>`).join("")}</section>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-tabs] [data-tab]");
  if (!b) return;
  const id = b.parentElement.dataset.tabs; TABS[id] = b.dataset.tab;
  b.parentElement.querySelectorAll("button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-selected", x === b); });
  document.querySelectorAll(`[data-panel^="${id}:"]`).forEach((pn) => (pn.hidden = pn.dataset.panel !== `${id}:${b.dataset.tab}`));
});
const nice = (t) => { t = String(t ?? "-"); return /[a-z]/.test(t) || !/[A-Z]{3}/.test(t) ? cap(t) : t.toLowerCase().replace(/(^|[\s(\/-])(\p{L})/gu, (m, a, b) => a + b.toUpperCase()); };
const bars = (rows, key = "category") => {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return `<div class="bars">${rows.map((r) => `<div class="bar"><span title="${esc(nice(r[key] ?? r.k))}">${esc(nice(r[key] ?? r.k))}</span><i style="width:${(r.n / max) * 100}%"></i><b>${r.n}</b></div>`).join("") || '<div class="empty">No data</div>'}</div>`;
};
const eventText = (e) => `<span class="item-t">${esc(e.title)}</span> <div class="meta">${vb(e.verification)} ${esc(e.city || e.country || "")}
  ${e.project_id ? `· <a href="#/projects/${e.project_id}">${esc(e.project_name || "project")}</a>` : ""}${e.source_url ? ` · <a href="${safeUrl(e.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>` : ""}</div>
  ${e.description ? `<div class="small muted" style="margin-top:4px">${esc(e.description)}</div>` : ""}`;
const eventBody = (e) => `<b>${fmtDate(e.date)}</b> · ${eventText(e)}`;
const dateTile = (s) => {
  const d = new Date(String(s || "").slice(0, 10) + "T00:00:00");
  if (isNaN(d)) return `<div class="date"><span>Date</span><b>?</b></div>`;
  return `<div class="date"><span>${d.toLocaleDateString("en-GB", { month: "short" })}</span><b>${d.getDate()}</b><small>${d.getFullYear()}</small></div>`;
};
const eventLi = (e) => `<li class="ev">${dateTile(e.date)}<div>${eventText(e)}</div></li>`;
const eventList = (es, empty) => (es && es.length ? `<ul class="list">${es.map(eventLi).join("")}</ul>` : `<div class="empty">${esc(empty || "Nothing scheduled.")}</div>`);

// ---------- views ----------
async function vDashboard() {
  const d = await api("/dashboard");
  const c = d.counts, m = d.market || {}, sales = m.sales || {};
  const review = d.signals_to_review.length + d.leads.length;
  setNavBadge("projects", review);
  const hr = +new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Dubai" }).format(new Date());
  const greet = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
  const kpi = (n, l, sub, href, cls = "") => `<a class="kpi ${cls}" href="${href}"><span class="l">${l}</span><span class="n">${n}</span><span class="d">${sub}</span></a>`;
  const diff = c.today - c.yesterday;
  const signalLi = (e) => `<li><a class="item-t" href="#/projects/${e.project_id}">${esc(e.project_name)}</a>
      <div class="row" style="margin-top:4px">${sb(e.status)} ${ico("arrow")} ${sb(e.suggested_status)} <span class="small muted">suggested</span></div>
      <div class="small" style="margin-top:4px">${esc(e.title)}</div>
      <div class="meta">${vb(e.verification)} <span>${esc(e.date)}</span> ${e.source_url ? `· <a href="${safeUrl(e.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>` : ""}
      · <a href="#/projects/${e.project_id}">Review on project page</a></div></li>`;
  const listOr = (items, fn, empty) => (items.length ? `<ul class="list">${items.map(fn).join("")}</ul>` : `<div class="empty">${esc(empty)}</div>`);
  const ideaLi = (i) => `<li><a class="item-t" href="#/ideas/${i.id}">${esc(i.title)}</a><div class="meta">${badge("score", "Score " + i.score)} ${badge("", i.status)} <span>${esc(engineName(i.engine))}</span></div></li>`;
  const stalled = d.stalled_projects.length ? `<h3>Tracked projects stalled or changed</h3>${listOr(d.stalled_projects, (p) => `<li><a class="item-t" href="#/projects/${p.id}">${esc(p.name)}</a> ${sb(p.status)}<div class="small muted">${esc(p.change_summary || "")}</div></li>`, "")}` : "";

  view.innerHTML = `
  <div class="head"><div>
      <div class="over">Executive briefing · ${fmtDate(d.dates.today)} · Dubai</div>
      <h1 style="margin-top:6px">${greet}, ${esc((ME.name || "").split(" ")[0])}</h1>
      <div class="muted">${d.last_sync ? `News last checked <span data-ago="${esc(d.last_sync.finished_at)}">${ago(d.last_sync.finished_at)}</span>: ${d.last_sync.inserted} new ${d.last_sync.inserted === 1 ? "story" : "stories"} from ${d.last_sync.sources} sources.` : "No news collected yet. Run a check from Sources & Admin."} This page updates itself as news arrives.</div></div>
    <div class="head-actions"><a class="btn" href="#/reports">${ico("report")}Reports</a>${can("sync") ? `<button class="btn primary" id="syncBtn">${ico("sync")}Check news now</button>` : ""}</div></div>

  <div class="kpis">
    ${kpi(c.today, "Stories today", `${diff >= 0 ? "+" : ""}${diff} vs yesterday (${c.yesterday})`, "#/news")}
    ${kpi(c.week, "Last 7 days", "All regions, de-duplicated", "#/reports")}
    ${kpi(c.breaking, "Breaking (24h)", c.breaking ? "High-impact stories" : "Nothing breaking", "#/news?breaking=1", c.breaking ? "red" : "")}
    ${kpi(review, "Needs your decision", review ? `${d.signals_to_review.length} status · ${d.leads.length} new projects` : "All clear", "#/", review ? "hot" : "")}
    ${kpi(c.projects, "Tracked projects", "With history and status", "#/projects")}
    ${kpi(c.ideas_open, "Open content ideas", "In Content Studio", "#/studio")}
  </div>

  ${review || d.auto_events.length ? `<div style="margin-bottom:18px">${tabbedCard("review", "Needs your decision", "flag", [
      { k: "signals", label: "Status changes", n: d.signals_to_review.length, hot: 1, body: listOr(d.signals_to_review, signalLi, "No status changes waiting.") },
      { k: "leads", label: "New projects", n: d.leads.length, hot: 1, body: d.leads.length ? leadsList(d.leads) : `<div class="empty">No new project leads.</div>` },
      { k: "dates", label: "Dates found in news", n: d.auto_events.length, body: eventList(d.auto_events, "No new dates today."), link: "#/calendar" },
    ], "alert")}</div>` : ""}

  <div class="main-rail">
    <div class="stack">
      ${tabbedCard("stories", "Top stories", "news", [
        { k: "top", label: "Most important", body: newsList(d.today, { rank: 1 }), link: "#/news" },
        { k: "breaking", label: "Breaking", n: d.breaking.length, hot: 1, body: newsList(d.breaking, { empty: "Nothing breaking in the last 24 hours." }), link: "#/news?breaking=1" },
        { k: "dubai", label: "Dubai", body: newsList(d.dubai), link: "#/news?region=Dubai" },
        { k: "uae", label: "UAE", body: newsList(d.uae), link: "#/news?region=UAE" },
        { k: "global", label: "GCC & Global", body: newsList(d.global), link: "#/news?region=Global" },
        { k: "cancel", label: "Cancellations", n: d.cancellations.length, body: newsList(d.cancellations, { empty: "No cancellations or delays in 30 days." }) + stalled, link: "#/news?category=cancellation" },
      ])}
      ${tabbedCard("ahead", "Coming up", "cal", [
        { k: "tomorrow", label: `Tomorrow · ${fmtDate(d.dates.tomorrow)}`, n: d.tomorrow_events.length, body: eventList(d.tomorrow_events, "Nothing on the calendar for tomorrow.") + (d.signals.length ? `<h3>Forward-looking in the news</h3>${newsList(d.signals.slice(0, 4))}` : ""), link: "#/calendar" },
        { k: "upcoming", label: "Next months", n: d.upcoming_events.length, body: eventList(d.upcoming_events), link: "#/calendar" },
        { k: "signals", label: "Forward signals", n: d.signals.length, body: newsList(d.signals) },
      ])}
      ${m.total ? `<section class="card"><div class="card-h"><h2>${ico("chart")}Dubai market pulse</h2><span class="small muted">Dubai Land Department open data${sales.since ? ` · ${fmtDate(sales.since)} to ${fmtDate(sales.until)}` : ""}</span>${more("#/communities", "Communities")}</div>
        ${sales.n ? `<div class="stats">
          <div><div class="n">${sales.n.toLocaleString()}</div><div class="l">Sales registered</div></div>
          <div><div class="n">AED ${(sales.value / 1e9).toFixed(2)}bn</div><div class="l">Total value</div></div>
          <div><div class="n">${sales.offplan_pct ?? "-"}%</div><div class="l">Off-plan share</div></div>
          <div><div class="n">${sales.per_sqft ? "AED " + Number(sales.per_sqft).toLocaleString() : "-"}</div><div class="l">Average per sq ft</div></div></div>` : ""}
        <div class="grid g2"><div><h3 style="margin-top:0">Busiest areas</h3>${bars(m.sales_by_area && m.sales_by_area.length ? m.sales_by_area : m.by_type)}</div>
          <div><h3 style="margin-top:0">Best-selling projects</h3><div class="bars gold">${bars(m.top_projects || []).replace(/^<div class="bars">|<\/div>$/g, "")}</div></div></div></section>` : ""}
      ${tabbedCard("volume", "News by topic", "rank", [
        { k: "day", label: "24h", body: bars(d.summary.day) },
        { k: "week", label: "7 days", body: bars(d.summary.week) },
        { k: "month", label: "30 days", body: bars(d.summary.month), link: "#/reports" },
      ])}
    </div>
    <div class="stack">
      ${card("Content opportunities", newsList(d.opportunities, { score: 1, empty: "No new high-relevance stories in the last 72 hours." }) +
        `<p class="small muted" style="margin:12px 0 0">Most relevant stories of the last 72 hours with no content idea yet. Open one and press <b>Generate content ideas</b>.</p>`, null, "spark").replace('class="card"', 'class="card accent"')}
      ${card("AI-recommended ideas", d.ideas.length ? `<ul class="list">${d.ideas.map(ideaLi).join("")}</ul>` : `<div class="empty">No ideas yet. Generate them from any news story or project.</div>`, "#/studio", "star")}
      ${tabbedCard("activity", "Project activity", "building", [
        { k: "recent", label: "Recent", body: listOr(d.project_activity.slice(0, 6), (e) => `<li><a class="item-t" href="#/projects/${e.project_id}">${esc(e.project_name)}</a><div class="small">${esc(e.title)}</div><div class="meta">${sb(e.status)} ${vb(e.verification)} <span>${fmtDate(e.date)}</span></div></li>`, "No project updates yet."), link: "#/projects" },
        d.following.length ? { k: "following", label: "Following", n: d.following.length, body: `<ul class="list">${d.following.map(feedItem).join("")}</ul>`, link: "#/whatsnew?kind=following" } : null,
      ])}
      ${card("Trending topics", d.trending.length ? `<div class="tags trend">${d.trending.map((t) => `<a class="chip" href="#/news?q=${encodeURIComponent(t.term)}"><span>${esc(t.term)} · ${t.mentions}${t.growth >= 2 ? " <b>↑</b>" : ""}</span></a>`).join("")}</div><p class="small muted" style="margin:10px 0 0">Mentions in the last 48 hours; ↑ means at least twice the week before.</p>` : `<div class="empty">Needs more news history.</div>`, null, "pulse")}
    </div>
  </div>`;
  wireLeads(view, d.leads);
  const rk = view.querySelector('a.kpi[href="#/"]');
  if (rk) rk.onclick = (e) => { e.preventDefault(); const r = $("#card-review"); if (r) r.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const sb_ = $("#syncBtn");
  if (sb_) sb_.onclick = () => busy(sb_, async () => { const r = await api("/sync", { method: "POST" }); toast(r.skipped || "Checking all sources now. New stories appear here as they land."); });
}
const engineName = (e) => ({ rules: "Rules engine", oss: "Open-source AI", claude: "Claude AI" }[e] || e || "");
function setNavBadge(key, n) { const el = $("#nb-" + key); if (el) { el.textContent = n; el.hidden = !n; } }
async function vNews(params) {
  const q = new URLSearchParams(params);
  const d = await api("/news?" + q.toString());
  const sel = (name, facet, label) => `<label>${label}<select name="${name}"><option value="">All</option>${d.facets[facet].map((f) => `<option ${q.get(name) === f.k ? "selected" : ""}>${esc(f.k)}</option>`).join("")}</select></label>`;
  const page = +(q.get("page") || 1), pages = Math.max(1, Math.ceil(d.total / d.size));
  view.innerHTML = `
  <div class="head"><div><h1>News & Updates</h1><div class="muted">${d.total} stories${q.get("q") ? ` matching "${esc(q.get("q"))}"` : ""}. Duplicate reports are merged; the source count shows corroboration.</div></div></div>
  <form class="filters card" id="nf">
    <label>Search<input name="q" value="${esc(q.get("q") || "")}" placeholder="keywords"></label>
    ${sel("region", "region", "Region")}<label>Community<select name="district"><option value="">All</option>${ME.districts.map((x) => `<option ${q.get("district") === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>${sel("category", "category", "Category")}${sel("verification", "verification", "Verification")}
    <label>Segment<select name="tag"><option value="">All</option>${["off-plan", "ready", "luxury", "commercial", "residential", "hospitality", "golden-visa", "mortgage"].map((t) => `<option ${q.get("tag") === t ? "selected" : ""}>${t}</option>`).join("")}</select></label>
    <label>From<input type="date" name="from" value="${esc(q.get("from") || "")}"></label>
    <label>To<input type="date" name="to" value="${esc(q.get("to") || "")}"></label>
    <label>Sort<select name="sort">${[["", "Newest"], ["relevance", "Relevance to Lyka"], ["importance", "Importance"]].map(([v, l]) => `<option value="${v}" ${q.get("sort") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="row" style="display:flex"><input type="checkbox" name="breaking" value="1" ${q.get("breaking") === "1" ? "checked" : ""}> Breaking only</label>
    <button class="btn primary">Apply</button> <a class="btn" href="#/news">Reset</a>
  </form>
  <div class="card">${newsList(d.items, { score: q.get("sort") === "relevance" })}
    <div class="pager"><button class="btn small" id="prev" ${page <= 1 ? "disabled" : ""}>← Prev</button><span class="muted">Page ${page} of ${pages}</span><button class="btn small" id="next" ${page >= pages ? "disabled" : ""}>Next →</button></div></div>`;
  $("#nf").onsubmit = (e) => {
    e.preventDefault();
    const p = new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v));
    location.hash = "#/news?" + p.toString();
  };
  autoApply($("#nf"));
  const go = (n) => { q.set("page", n); location.hash = "#/news?" + q.toString(); };
  $("#prev").onclick = () => go(page - 1); $("#next").onclick = () => go(page + 1);
}

const FACT_KIND = { article: "From the article", summary: "From the feed summary", headline: "Headline only", project: "Project record", related: "Related coverage", dld: "DLD data" };
function factsBlock(fs) {
  if (!fs) return ""; // ideas made before facts were collected
  if (!fs.length) return `<div class="sec srcfacts"><h3>Real figures behind this idea</h3><p class="small muted">No figures could be read from the source, so this idea is built from the headline only. Open the original article before publishing.</p></div>`;
  return `<div class="sec srcfacts"><h3>Real figures behind this idea <span class="small muted">(quoted from the sources; check them before publishing)</span></h3>
    <ul>${fs.map((f) => `<li>${badge("", FACT_KIND[f.kind] || f.kind)} ${esc(f.fact)}
      <span class="small muted">· ${f.url ? `<a href="${safeUrl(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.source)} ↗</a>` : esc(f.source)}${f.date ? " · " + esc(f.date) : ""}</span></li>`).join("")}</ul></div>`;
}

// Filters apply as soon as a dropdown, date or checkbox changes; text search applies on Enter or Apply.
const autoApply = (form) => form.querySelectorAll("select, input[type=date], input[type=checkbox]").forEach((el) => (el.onchange = () => form.requestSubmit()));

function ideaBlock(i) {
  const p = i.payload || {};
  const list = (a) => `<ul>${(a || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  const yes = (b) => (b ? `<b style="color:var(--green)">Yes</b>` : `<span class="muted">No</span>`);
  const eng = { claude: "Claude AI", oss: "Open-source AI" }[i.engine] || "Rules engine";
  return `<div class="card" style="margin-top:12px" data-idea="${i.id}" ${p.ai_pending ? 'data-pending="1"' : ""}>
    <div class="row"><h2 style="margin:0">${esc(p.topic_title || i.title)}</h2><span class="right">${badge("score", "Score " + i.score)} ${badge("", eng + (p.engine_model ? " · " + p.engine_model : ""))} ${badge("", i.status)}</span></div>
    ${p.ai_pending ? `<div class="pending">⏳ ${esc(ME.ai_label || "AI")} is writing a tailored version around these figures. It usually takes 1–3 minutes, and this card updates by itself. Below is the instant version.</div>` : ""}
    ${p.engine_note ? `<p class="small muted">${esc(p.engine_note)}</p>` : ""}
    ${(p.risky_claims || []).length ? `<div class="warnbox"><b>Check before publishing.</b> Wording to remove before publishing (investment promise or hype): <b>${p.risky_claims.map(esc).join(", ")}</b>.</div>` : ""}
    ${(p.misattributed || []).length ? `<div class="warnbox"><b>Check before publishing.</b> Check the on-screen source: ${p.misattributed.map(esc).join("; ")}.</div>` : ""}
    ${(p.unchecked_figures || []).length ? `<div class="warnbox"><b>Check before publishing.</b> The AI used figures not found in the sources: <b>${p.unchecked_figures.map(esc).join(", ")}</b>. Check or remove them before publishing.</div>` : ""}
    ${factsBlock(p.facts)}
    <div class="sec"><h3>Business analysis</h3>
      <div class="story">
        <div class="fact"><div class="l">Why this matters</div>${esc(p.why_important)}</div>
        <div class="fact"><div class="l">Why our audience should care</div>${esc(p.audience_relevance)}</div>
        <div class="fact"><div class="l">Tamil audience relevance (Dubai, UAE, UK, USA)</div>${esc(p.tamil_relevance)}</div>
        <div class="fact"><div class="l">Audience it can attract</div>${esc(p.target_audience)}</div>
        <div class="fact"><div class="l">Formats</div>Instagram Reel: ${yes(p.suitable_for_reels)} · Educational: ${yes(p.suitable_for_educational)} · Trending/awareness: ${yes(p.suitable_for_trending)} · Attracts buyers/investors: ${yes(p.attracts_buyers_investors)}</div>
        <div class="fact"><div class="l">Lead potential: ${esc((p.lead_potential || "").toUpperCase())}</div>${esc(p.lead_potential_reason)}</div>
      </div></div>
    <div class="sec"><h3>1. Topic & title</h3>${esc(p.topic_title)}<h3>2. Opening hook</h3><div class="pre">${esc(p.hook)}</div></div>
    <div class="grid g2"><div class="sec"><h3>3. Instagram Reel concepts</h3>${list(p.reel_concepts)}</div><div class="sec"><h3>4. Video script</h3><div class="pre">${esc(p.video_script)}</div></div></div>
    <div class="grid g3"><div class="sec"><h3>5. Educational ideas</h3>${list(p.educational_ideas)}</div><div class="sec"><h3>6. Trending angles</h3>${list(p.trending_angles)}</div><div class="sec"><h3>7. Tamil audience ideas</h3>${list(p.tamil_ideas)}</div></div>
    <div class="grid g3"><div class="sec"><h3>8. English audience ideas</h3>${list(p.english_ideas)}</div>
      <div class="sec"><h3>9. Captions <button class="btn small" data-copy="${esc(p.caption_en)}">Copy EN</button> <button class="btn small" data-copy="${esc(p.caption_ta)}">Copy TA</button></h3><div class="pre">${esc(p.caption_en)}</div><div class="pre" style="margin-top:6px">${esc(p.caption_ta)}</div></div>
      <div class="sec"><h3>10. Hashtags <button class="btn small" data-copy="${esc((p.hashtags || []).join(" "))}">Copy</button></h3><div class="tags">${(p.hashtags || []).map((h) => `<span>${esc(h)}</span>`).join("")}</div></div></div>
    <div class="grid g3"><div class="sec"><h3>11. SEO keywords</h3><div class="tags">${(p.seo_keywords || []).map((h) => `<span>${esc(h)}</span>`).join("")}</div></div>
      <div class="sec"><h3>12. Calls to action</h3>${list(p.cta)}</div><div class="sec"><h3>13. Lead-generation opportunities</h3>${list(p.lead_opportunities)}</div></div>
    ${can("ideas") ? `<div class="sec row"><a class="btn" href="#/ideas/${i.id}">Open in Content Studio</a><button class="btn${p.facts ? "" : " gold"}" data-regen="${i.id}" ${p.ai_pending ? "disabled" : ""}>↻ Refresh with latest figures</button>${i.status === "suggested" ? `<button class="btn gold" data-shortlist="${i.id}">Select this topic (shortlist)</button>` : ""}</div>` : ""}
  </div>`;
}

function wireIdeaButtons(root, after) {
  root.querySelectorAll("[data-regen]").forEach((b) => (b.onclick = () => busy(b, async () => { await api(`/ideas/${b.dataset.regen}/regenerate`, { method: "POST" }); toast("Rebuilt with the latest figures"); after(); })));
  root.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => navigator.clipboard.writeText(b.dataset.copy).then(() => toast("Copied"))));
  root.querySelectorAll("[data-shortlist]").forEach((b) => (b.onclick = () => busy(b, async () => { await api(`/ideas/${b.dataset.shortlist}`, { method: "PUT", body: { status: "shortlisted" } }); toast("Shortlisted in Content Studio"); after(); })));
}

async function vNewsItem(id) {
  const n = await api("/news/" + id);
  view.innerHTML = `
  <div class="head"><div><a href="#/news">← News</a><h1>${esc(n.title)}</h1>
    <div class="meta">${n.is_breaking ? badge("brk", "BREAKING") : ""} ${badge("c-" + esc(n.category), n.category)} ${vb(n.verification)} ${badge("", n.region)} ${n.district ? badge("", n.district) : ""} ${n.tags ? n.tags.split(",").map((t) => badge("", t)).join(" ") : ""}</div></div>
    ${can("ideas") ? `<button class="btn gold" id="gen">Generate content ideas</button>` : ""}</div>
  <div class="grid g4">
    <div class="fact"><div class="l">Original source</div><a href="${safeUrl(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.source_name)} ↗</a></div>
    <div class="fact"><div class="l">Published</div>${esc(new Date(n.published_at).toLocaleString("en-GB"))}</div>
    <div class="fact"><div class="l">Importance / Relevance to Lyka</div>${n.importance} / ${n.relevance}</div>
    <div class="fact"><div class="l">Corroboration</div>${n.coverage} source${n.coverage > 1 ? "s" : ""}</div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Summary</h2><p>${esc(n.summary) || '<span class="muted">The feed gave no summary. Open the original source.</span>'}</p>
      <p class="small muted">Verification: <b>${esc(n.verification)}</b>. ${{ confirmed: "Official or government source.", reported: "Reported by a news outlet. Not an official statement.", proposal: "Plan or proposal. Not yet approved or confirmed.", rumour: "Unconfirmed or speculative. Do not present as fact.", prediction: "Forecast or expectation.", unverified: "Source not verified." }[n.verification] || ""}</p>
      ${n.project ? `<p>Linked project: <a href="#/projects/${n.project.id}">${esc(n.project.name)}</a> ${sb(n.project.status)}</p>` : ""}</div>
    <div class="card"><h2>Same story, other sources</h2>${n.coverage_items.length ? `<ul class="list">${n.coverage_items.map((c) => `<li><a href="${safeUrl(c.url)}" target="_blank" rel="noopener noreferrer">${esc(c.title)}</a><div class="meta">${esc(c.source_name)} · ${ago(c.published_at)}</div></li>`).join("")}</ul>` : '<div class="empty">Only one source so far.</div>'}
      <h3>Related stories</h3>${newsList(n.related)}</div>
  </div>
  <div id="ideas">${n.ideas.map(ideaBlock).join("")}</div>`;
  wireIdeaButtons(view, () => vNewsItem(id));
  const g = $("#gen");
  if (g) g.onclick = () => busy(g, async () => { await api(`/news/${id}/ideas`, { method: "POST" }); toast("Content ideas generated"); vNewsItem(id); });
}

// SkyscraperCity's main axis: country -> city -> project threads, sorted tallest first within a city.
function locationView(items) {
  const tree = {};
  items.forEach((p) => {
    const country = p.country || p.region || "Other";
    const city = p.city || "—";
    const dist = p.district || "Other areas";
    (((tree[country] ||= {})[city] ||= {})[dist] ||= []).push(p);
  });
  const order = ["UAE", "Saudi Arabia", "Qatar", "Malaysia"];
  const countries = Object.keys(tree).sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99) || a.localeCompare(b));
  return countries.map((country) => {
    const count = (o) => Object.values(o).reduce((n, ps) => n + ps.length, 0);
    const cities = Object.entries(tree[country]).sort((a, b) => count(b[1]) - count(a[1]));
    const total = cities.reduce((n, [, ds]) => n + count(ds), 0);
    return `<section class="card" style="margin-bottom:14px"><h2>${esc(country)} <span class="muted small">${total} project${total > 1 ? "s" : ""}</span></h2>
      ${cities.map(([city, ds]) => `<h3>${esc(city)} <span class="muted small">${count(ds)}</span></h3>
        ${Object.entries(ds).sort((a, b) => (a[0] === "Other areas") - (b[0] === "Other areas") || b[1].length - a[1].length).map(([dist, ps]) => `<div class="district"><h4>${dist === "Other areas" ? esc(dist) : distLink(dist)} <span class="muted small">${ps.length}</span></h4><ul class="list">
        ${ps.sort((a, b) => (b.height_m || 0) - (a.height_m || 0)).map((p) => `<li><a class="item-t" href="#/projects/${p.id}" style="font-family:ui-monospace,monospace">${sscTitle(p)}</a>
          <div class="meta">${sb(p.status)} ${vb(p.verification)} ${esc(p.developer || "")} ${p.news_count ? "· " + p.news_count + " news" : ""}</div></li>`).join("")}</ul></div>`).join("")}`).join("")}</section>`;
  }).join("");
}

async function vProjects(params) {
  const q = new URLSearchParams(params);
  const d = await api("/projects?" + q.toString());
  const sel = (name, label) => `<label>${label}<select name="${name}"><option value="">All</option>${d.facets[name].map((f) => `<option ${q.get(name) === f.k ? "selected" : ""}>${esc(f.k)}</option>`).join("")}</select></label>`;
  const tall = d.items.filter((p) => p.height_m).sort((a, b) => b.height_m - a.height_m).slice(0, 12);
  const maxH = Math.max(1, ...tall.map((p) => p.height_m));
  const byLocation = q.get("view") === "location";
  const qs = (over) => { const n = new URLSearchParams(q); Object.entries(over).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k))); return n.toString(); };
  view.innerHTML = `
  <div class="head"><div><h1>Projects</h1><div class="muted">${d.items.length} tracked developments, with status history, change reasons and linked news.</div></div>
    <div class="row"><a class="btn ${byLocation ? "" : "primary"} small" href="#/projects?${qs({ view: "" })}">Table</a><a class="btn ${byLocation ? "primary" : ""} small" href="#/projects?${qs({ view: "location" })}">By location</a>
    ${can("projects") ? `<button class="btn" id="impP">Import list</button><button class="btn gold" id="newP">+ Add project</button>` : ""}</div></div>
  <form class="filters card" id="pf"><input type="hidden" name="view" value="${esc(q.get("view") || "")}"><label>Search<input name="q" value="${esc(q.get("q") || "")}" placeholder="name, developer, city"></label>
    ${sel("region", "Region")}${sel("country", "Country")}${sel("district", "Community")}${sel("status", "Status")}${sel("use_type", "Use")}
    <label>Height class<select name="class"><option value="">All</option>${["Megatall", "Supertall", "Skyscraper", "Highrise"].map((c) => `<option ${q.get("class") === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
    ${sel("category", "Category")}${sel("verification", "Verification")}
    <label>Sort<select name="sort">${[["", "Recently updated"], ["height", "Height"], ["name", "Name"], ["completion", "Completion"]].map(([v, l]) => `<option value="${v}" ${q.get("sort") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <button class="btn primary">Apply</button> <a class="btn" href="#/projects">Reset</a></form>
  ${d.leads.length ? leadsCard(d.leads) : ""}
  ${tall.length ? `<div class="card" style="margin-bottom:16px"><h2>Height diagram</h2><div class="sky">${tall.map((p) => `<div><b>${p.height_m}m</b><i style="height:${(p.height_m / maxH) * 170}px"></i><a href="#/projects/${p.id}">${esc(p.name)}</a></div>`).join("")}</div></div>` : ""}
  ${byLocation ? locationView(d.items) : `<div class="card"><table><thead><tr><th>Project (city | name | height | floors | status)</th><th>Developer</th><th>Status</th><th>Value</th><th>Completion</th><th>News</th></tr></thead><tbody>
  ${d.items.map((p) => `<tr><td><a class="item-t" href="#/projects/${p.id}">${esc(p.name)}</a><div class="small muted" style="font-family:ui-monospace,monospace">${sscTitle(p)}</div></td><td>${esc(p.developer || "")}</td>
    <td>${sb(p.status)} ${vb(p.verification)}</td><td>${money(p.value_usd)}</td><td>${esc(p.completion_on || "-")}</td><td>${p.news_count}</td></tr>`).join("")}
  </tbody></table></div>`}`;
  $("#pf").onsubmit = (e) => { e.preventDefault(); location.hash = "#/projects?" + new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v)).toString(); };
  autoApply($("#pf"));
  const np = $("#newP"); if (np) np.onclick = () => projectForm(null);
  wireLeads(view, d.leads);
  const ip = $("#impP"); if (ip) ip.onclick = () => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<form class="form"><h2 class="wide">Import projects (SkyscraperCity title format)</h2>
      <p class="wide small muted">One project per line, fields separated by |. Status, height (m), floors (F), use and community are recognised in any order, e.g.<br>
      <code>#U/C | Bayz 101 Tower | 363m | 108F | Res | Business Bay</code><br><code>#APPROVED | Berkeley Tower | 200m+ | 64F | Com | Business Bay</code><br>
      Names already tracked are skipped. Every imported record keeps the verification level and source you pick here.</p>
      <label class="wide">Lines *<textarea name="text" required style="min-height:180px;font-family:ui-monospace,monospace"></textarea></label>
      <label>Verification<select name="verification">${ME.verifications.map((x) => `<option ${x === "reported" ? "selected" : ""}>${x}</option>`).join("")}</select></label>
      <label class="wide" style="grid-column:span 2">Source link for this list<input type="url" name="source_url" placeholder="https://"></label>
      <div class="wide row"><button class="btn primary">Import</button><button class="btn" type="button" id="cx">Close</button><span id="iRes" class="small"></span></div></form>`;
    document.body.appendChild(dlg); dlg.showModal();
    $("#cx", dlg).onclick = () => dlg.remove();
    dlg.querySelector("form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const r = await api("/projects/import", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
        $("#iRes", dlg).innerHTML = `<b>${r.created.length} added</b>${r.skipped.length ? `, ${r.skipped.length} already tracked (${esc(r.skipped.slice(0, 5).join(", "))})` : ""}${r.unreadable.length ? `, <span class="err">${r.unreadable.length} unreadable</span>` : ""}`;
        if (r.created.length) e.target.text.value = r.unreadable.join("\n");
      } catch (err) { $("#iRes", dlg).innerHTML = `<span class="err">${esc(err.message)}</span>`; }
    };
  };
}

// New-project leads: towers announced in the news that the portal doesn't track yet (SSC opens a thread the same day).
const leadsCard = (leads) => `<div class="card leads" style="margin-bottom:16px"><div class="card-h"><h2>${ico("flag")}New project leads from the news</h2><span class="right small muted">${leads.length} to check</span></div>${leadsList(leads)}</div>`;
const leadsList = (leads) => `<ul class="list">${leads.map((l) => `<li><span class="item-t">${esc(l.title)}</span><div class="meta">${l.height_m ? badge("", l.height_m + " m") : ""} ${l.floors ? badge("", l.floors + " floors") : ""}
    ${l.status_guess ? sb(l.status_guess) : ""} ${l.district ? distLink(l.district) : esc(l.city || l.country || l.region || "")} · <a href="#/news/${l.news_id}">story</a>
    ${can("projects") ? `<button class="btn small primary" data-lead="${l.id}">Create project</button><button class="btn small" data-leadx="${l.id}">Not a project</button>` : ""}</div></li>`).join("")}</ul>`;
function wireLeads(root, leads) {
  root.querySelectorAll("[data-lead]").forEach((b) => (b.onclick = () => {
    const l = leads.find((x) => x.id === +b.dataset.lead);
    projectForm(null, { name: l.title, height_m: l.height_m, floors: l.floors, city: l.city, country: l.country, region: l.region || "Dubai",
      district: l.district, use_type: l.use_guess, status: l.status_guess || "Proposed", verification: "reported" }, l.id);
  }));
  root.querySelectorAll("[data-leadx]").forEach((b) => (b.onclick = () => busy(b, async () => { await api(`/leads/${b.dataset.leadx}/dismiss`, { method: "POST" }); b.closest("li").remove(); })));
}

function projectForm(p, prefill, leadId) {
  const v = p || prefill || null;
  const f = (k, label, type = "text", wide) => `<label class="${wide ? "wide" : ""}">${label}${type === "area" ? `<textarea name="${k}">${esc(v?.[k] ?? "")}</textarea>` : `<input name="${k}" type="${type}" step="any" value="${esc(v?.[k] ?? "")}">`}</label>`;
  const dlg = document.createElement("dialog");
  dlg.innerHTML = `<form class="form" method="dialog"><h2 class="wide">${p ? "Edit project" : "New project"}</h2>
    ${f("name", "Name *")}${f("city", "City")}${f("country", "Country")}
    <label>Region<select name="region">${["Dubai", "UAE", "GCC", "Global"].map((r) => `<option ${v?.region === r ? "selected" : ""}>${r}</option>`).join("")}</select></label>
    <label>Community<select name="district"><option value="">—</option>${ME.districts.map((x) => `<option ${v?.district === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
    <label>Use<select name="use_type"><option value="">—</option>${ME.use_types.map((x) => `<option ${v?.use_type === x ? "selected" : ""}>${x}</option>`).join("")}</select></label>
    ${f("location", "Street / plot / location")}${f("developer", "Developer")}${f("architect", "Architect")}${f("contractor", "Contractor")}${f("category", "Category")}
    <label>Status<select name="status">${ME.statuses.map((s) => `<option ${(v?.status || "Proposed") === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
    <label>Verification<select name="verification">${ME.verifications.map((s) => `<option ${(v?.verification || "reported") === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
    ${f("height_m", "Height (m)", "number")}${f("floors", "Floors", "number")}${f("floors_built", "Floors built so far", "number")}${f("value_usd", "Est. value (US$)", "number")}
    ${f("announced_on", "Announced (YYYY-MM-DD)")}${f("start_on", "Construction start")}${f("completion_on", "Expected completion")}
    <label class="wide">Image URL, or upload a file<input name="image_url" type="text" value="${esc(v?.image_url ?? "")}"><input type="file" id="imgUp" accept="image/*" style="margin-top:6px"><span class="small muted" id="upMsg"></span></label>
    ${f("aliases", "Other names (separate with |)", "text", true)}
    ${f("description", "Description", "area", true)}${f("original_plan", "What was originally planned", "area", true)}${f("change_summary", "What changed", "area", true)}
    ${f("change_reason", "Why it changed (verified reason)", "area", true)}${f("decision_by", "Who made the decision", "text", true)}${f("alternative", "Alternative development", "area", true)}
    ${f("future_outlook", "Expected future developments", "area", true)}
    ${p ? `<label class="wide">Note for the history log if the status changes<input name="change_note"></label><label>Change date<input name="change_date" type="date"></label><label class="wide" style="grid-column:span 2">Source URL for the change<input name="change_source" type="url"></label>` : ""}
    <div class="wide row"><button class="btn primary" value="save">Save</button><button class="btn" value="cancel" formnovalidate>Cancel</button><span class="err" id="pErr"></span></div></form>`;
  document.body.appendChild(dlg); dlg.showModal();
  const form = dlg.querySelector("form");
  $("#imgUp", dlg).onchange = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 6e6) { $("#upMsg", dlg).textContent = "Too large (max 6 MB)"; return; }
    $("#upMsg", dlg).textContent = "Uploading…";
    const rd = new FileReader();
    rd.onload = async () => {
      try { const r = await api("/upload", { method: "POST", body: { data: rd.result } }); form.image_url.value = r.url; $("#upMsg", dlg).textContent = "Uploaded ✓"; }
      catch (err) { $("#upMsg", dlg).textContent = err.message; }
    };
    rd.readAsDataURL(file);
  };
  form.onsubmit = async (e) => {
    if (e.submitter?.value !== "save") { dlg.remove(); return; }
    e.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    if (leadId) body.lead_id = leadId;
    try {
      const r = await api(p ? `/projects/${p.id}` : "/projects", { method: p ? "PUT" : "POST", body });
      dlg.remove(); toast("Project saved"); location.hash = "#/projects/" + r.id; route();
    } catch (err) { $("#pErr", dlg).textContent = err.message; }
  };
  dlg.addEventListener("close", () => dlg.remove());
}

async function vProject(id) {
  const p = await api("/projects/" + id);
  const missing = []; // empty details are listed once under the boxes instead of as a wall of "-"
  const fact = (l, v) => (v && v !== "-" ? `<div class="fact"><div class="l">${l}</div><div class="n">${v}</div></div>` : (missing.push(l.toLowerCase()), ""));
  const story = [["What was originally planned", p.original_plan], ["What has changed", p.change_summary], ["Why it changed", p.change_reason],
    ["Who made the decision", p.decision_by], ["Alternative development", p.alternative], ["Current status", p.status], ["Expected future developments", p.future_outlook]].filter(([, v]) => v);
  view.innerHTML = `
  <div class="head"><div><a href="#/projects">← Projects</a><h1>${esc(p.name)}</h1>
    <div class="small muted" style="font-family:ui-monospace,monospace;margin:2px 0 4px">${sscTitle(p)}</div>
    <div class="meta">${sb(p.status)} ${vb(p.verification)} ${p.height_class ? badge("", p.height_class) : ""} ${p.district ? `<span class="row" style="gap:3px">${ico("pin")}${distLink(p.district)}</span>` : ""} ${p.aliases ? `<span>Also known as: ${esc(p.aliases.replace(/\|/g, ", "))}</span>` : ""}</div></div>
    <div class="row">${followBtn("project", p.id)}<button class="btn" id="report">Report a status change</button>${can("ideas") ? `<button class="btn gold" id="gen">Generate content ideas</button>` : ""}${can("projects") ? `<button class="btn" id="edit">Edit / change status</button>` : ""}</div></div>
  ${p.image_url ? `<img src="${safeUrl(p.image_url)}" alt="${esc(p.name)}" style="max-height:280px;border-radius:10px;margin-bottom:12px">` : ""}
  <div class="facts">${fact("Location", esc([p.location, p.city, p.country].filter(Boolean).join(", ")))}${fact("Developer", esc(p.developer))}${fact("Category", esc(p.category))}${fact("Architect", esc(p.architect))}
    ${fact("Contractor", esc(p.contractor))}${fact("Height / floors", p.height_m ? `${p.height_m} m${p.floors ? " · " + p.floors + " floors" : ""}` : "")}${fact("Estimated value", money(p.value_usd))}${fact("Announced", esc(p.announced_on))}
    ${fact("Construction start", esc(p.start_on))}${fact("Expected completion", esc(p.completion_on))}${fact("Record updated", esc(fmtDate(p.updated_at)))}${fact("Linked news", p.news.length)}</div>
  ${missing.length ? `<p class="small muted" style="margin:-8px 0 18px">Not recorded yet: ${esc(missing.join(", "))}.${can("projects") ? " Add them with <b>Edit / change status</b>." : ""}</p>` : ""}
  ${progressBlock(p)}
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Overview</h2><p>${esc(p.description)}</p>
      ${story.length ? `<h3>Project story & changes</h3><div class="story">${story.map(([l, v]) => `<div class="fact"><div class="l">${l}</div>${esc(v)}</div>`).join("")}</div>` : ""}
      <h3>Sources</h3><ul>${p.sources.map((s) => `<li class="small">${/^https?:/.test(s) ? `<a href="${safeUrl(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : esc(s)}</li>`).join("")}</ul></div>
    <div class="card"><h2>History & timeline ${can("projects") ? `<button class="btn small" id="addEv">+ Add update / photo</button>` : ""}</h2>
      <div class="timeline">${p.events.map((e) => `<div class="tl t-${esc(e.type)}${e.suggested_status ? " signal" : ""}"><b>${esc(e.date)}</b> · ${esc(e.title)} <div class="meta">${badge("", e.type.replace(/_/g, " "))} ${e.floor != null ? badge("score", "Floor " + e.floor + (p.floors ? "/" + p.floors : "")) : ""} ${vb(e.verification)} ${e.source_url ? `<a href="${safeUrl(e.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>` : ""}</div>${e.detail ? `<div class="small">${esc(e.detail)}</div>` : ""}
        ${e.image_url ? `<a href="${safeUrl(e.image_url)}" target="_blank" rel="noopener noreferrer"><img src="${safeUrl(e.image_url)}" alt="${esc(e.title)}" style="max-width:220px;max-height:160px;border-radius:8px;margin-top:6px;display:block"></a>` : ""}
        ${e.suggested_status && can("projects") ? `<div class="row" style="margin-top:6px"><button class="btn small primary" data-apply="${e.id}" data-st="${esc(e.suggested_status)}" data-src="${esc(e.source_url || "")}">Apply status "${esc(e.suggested_status)}"</button><button class="btn small" data-dismiss="${e.id}">Not confirmed, dismiss</button></div>` : ""}
        ${can("ideas") ? `<button class="btn small" data-evidea="${e.id}" style="margin-top:6px">Create content from this update</button>` : ""}</div>`).join("") || '<div class="empty">No history yet.</div>'}</div>
      ${p.calendar.length ? `<h3>Scheduled</h3><ul class="list">${p.calendar.map(eventLi).join("")}</ul>` : ""}</div>
  </div>
  ${p.events.some((e) => e.image_url) ? `<div class="card" style="margin-top:16px"><h2>Construction progress photos</h2>
    <div class="row" style="gap:12px;align-items:flex-start">${p.events.filter((e) => e.image_url).map((e) => `<figure style="margin:0;max-width:220px">
      <a href="${safeUrl(e.image_url)}" target="_blank" rel="noopener noreferrer"><img src="${safeUrl(e.image_url)}" alt="${esc(e.title)}" style="width:220px;height:150px;object-fit:cover;border-radius:8px"></a>
      <figcaption class="small muted">${esc(e.date)} · ${esc(e.title)}</figcaption></figure>`).join("")}</div></div>` : ""}
  <div class="card" style="margin-top:16px"><h2>Latest news about this project</h2>${newsList(p.news)}</div>
  <div>${p.ideas.map(ideaBlock).join("")}</div>`;
  wireIdeaButtons(view, () => vProject(id));
  const g = $("#gen"); if (g) g.onclick = () => busy(g, async () => { await api(`/projects/${id}/ideas`, { method: "POST" }); toast("Content ideas generated"); vProject(id); });
  const ed = $("#edit"); if (ed) ed.onclick = () => projectForm(p);
  wireFollow(view);
  $("#report").onclick = () => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<form class="form"><h2 class="wide">Report a status change: ${esc(p.name)}</h2>
      <p class="wide small muted">Currently <b>${esc(p.status)}</b>. Your report goes to the review queue; a manager checks the source and applies it.</p>
      <label>New status *<select name="status">${ME.statuses.filter((x) => x !== p.status).map((x) => `<option>${x}</option>`).join("")}</select></label>
      <label class="wide" style="grid-column:span 2">Source link (news, developer post, site photo)<input type="url" name="source_url" placeholder="https://"></label>
      <label class="wide">What did you see or read?<textarea name="note" placeholder="e.g. Cranes removed, facade complete, developer announced handover"></textarea></label>
      <div class="wide row"><button class="btn primary">Send report</button><button class="btn" type="button" id="cx">Cancel</button><span class="err" id="rErr"></span></div></form>`;
    document.body.appendChild(dlg); dlg.showModal();
    $("#cx", dlg).onclick = () => dlg.remove();
    dlg.querySelector("form").onsubmit = async (e) => {
      e.preventDefault();
      try { await api(`/projects/${id}/reports`, { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); dlg.remove(); toast("Report sent for review"); vProject(id); }
      catch (err) { $("#rErr", dlg).textContent = err.message; }
    };
  };
  view.querySelectorAll("[data-evidea]").forEach((b) => (b.onclick = () => busy(b, async () => {
    const idea = await api(`/projects/${id}/events/${b.dataset.evidea}/ideas`, { method: "POST" });
    toast("Content ideas created for this update"); location.hash = "#/ideas/" + idea.id;
  })));
  view.querySelectorAll("[data-apply]").forEach((b) => (b.onclick = () => busy(b, async () => {
    if (!confirm(`Change the status of ${p.name} from "${p.status}" to "${b.dataset.st}"? Do this only after reading the source.`)) return;
    await api("/projects/" + id, { method: "PUT", body: { status: b.dataset.st, change_source: b.dataset.src, change_note: "Confirmed from a news signal", resolve_signal: b.dataset.apply } });
    toast("Status updated"); vProject(id);
  })));
  view.querySelectorAll("[data-dismiss]").forEach((b) => (b.onclick = () => busy(b, async () => { await api(`/projects/${id}/signals/${b.dataset.dismiss}/dismiss`, { method: "POST" }); vProject(id); })));
  const ae = $("#addEv"); if (ae) ae.onclick = () => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<form class="form"><h2 class="wide">Add project update / construction photo</h2><label>Date *<input type="date" name="date" required value="${new Date().toISOString().slice(0, 10)}"></label>
      <label>Type<select name="type">${["construction_progress", "update", "announced", "approved", "construction_start", "topped_out", "completed", "on_hold", "resumed", "cancelled", "redesign", "renamed", "milestone"].map((t) => `<option>${t}</option>`).join("")}</select></label>
      <label>Verification<select name="verification">${ME.verifications.map((v) => `<option ${v === "reported" ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label>Floor reached (floor counter)<input type="number" name="floor" min="0" max="300" placeholder="${p.progress.floors_built ? "last: " + p.progress.floors_built : "e.g. 42"}"></label>
      <label class="wide" style="grid-column:span 2">Title *<input name="title" required placeholder="e.g. Now at 42 of 80 floors"></label><label class="wide">Detail<textarea name="detail"></textarea></label><label class="wide">Source URL<input type="url" name="source_url"></label>
      <label class="wide">Construction photo<input name="image_url" type="text" placeholder="image URL, or upload below"><input type="file" id="evImg" accept="image/*" style="margin-top:6px"><span class="small muted" id="evUp"></span></label>
      <div class="wide row"><button class="btn primary">Save</button><button class="btn" type="button" id="cx">Cancel</button><span class="err" id="eErr"></span></div></form>`;
    document.body.appendChild(dlg); dlg.showModal();
    $("#cx", dlg).onclick = () => dlg.remove();
    const form = dlg.querySelector("form");
    $("#evImg", dlg).onchange = (e) => {
      const file = e.target.files[0]; if (!file) return;
      if (file.size > 6e6) { $("#evUp", dlg).textContent = "Too large (max 6 MB)"; return; }
      $("#evUp", dlg).textContent = "Uploading…";
      const rd = new FileReader();
      rd.onload = async () => { try { const r = await api("/upload", { method: "POST", body: { data: rd.result } }); form.image_url.value = r.url; $("#evUp", dlg).textContent = "Uploaded ✓"; } catch (err) { $("#evUp", dlg).textContent = err.message; } };
      rd.readAsDataURL(file);
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      try { await api(`/projects/${id}/events`, { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); dlg.remove(); vProject(id); }
      catch (err) { $("#eErr", dlg).textContent = err.message; }
    };
  };
}

// Floor counter, as SSC members post it: floors built of total, pace, projected topping out.
function progressBlock(p) {
  const g = p.progress || {};
  if (!g.floors_built && !["Under Construction", "Ground Works", "Site Prep", "Topped Out"].includes(p.status)) return "";
  const pct = g.pct ?? (p.status === "Topped Out" || p.status === "Completed" ? 100 : null);
  return `<div class="card" style="margin-top:16px"><h2>Construction progress ${g.floors_built ? `<span class="muted small">floor counter</span>` : ""}</h2>
    ${g.floors_built ? `<div class="prog"><i style="width:${Math.min(100, pct || 0)}%"></i></div>
      <div class="row" style="margin-top:8px"><b>${g.floors_built}${g.floors ? " of " + g.floors : ""} floors</b>${pct != null ? `<span class="muted">${pct}%</span>` : ""}
      ${g.pace_per_month ? `<span>· ${g.pace_per_month} floors/month</span>` : ""}${g.projected_topout ? `<span>· projected topping out <b>${fmtDate(g.projected_topout)}</b></span>` : ""}</div>
      ${g.points.length > 1 ? `<div class="small muted" style="margin-top:6px">${g.points.map((x) => `${esc(x.date)}: ${x.floor}F`).join(" → ")}</div>` : ""}`
    : `<p class="muted">No floor count yet. Add an update with "Floor reached" to start the counter${p.floors ? ` (of ${p.floors} floors)` : ""}.</p>`}</div>`;
}

async function vCalendar() {
  const d = await api("/events?from=2000-01-01");
  const today = new Date().toISOString().slice(0, 10);
  const groups = {};
  d.items.forEach((e) => (groups[e.date.slice(0, 7)] ||= []).push(e));
  view.innerHTML = `
  <div class="head"><div><h1>Upcoming & Calendar</h1><div class="muted">Scheduled events, project milestones, expected completions, and forward-looking news signals.</div></div>
    ${can("projects") ? `<button class="btn gold" id="addE">+ Add event</button>` : ""}</div>
  <div class="grid g2">
    <div class="card"><div class="card-h"><h2>${ico("cal")}Events by month</h2></div>${Object.entries(groups).map(([m, es]) => `<h3 class="month">${new Date(m + "-01").toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</h3>
      <ul class="list">${es.map((e) => `<li class="ev has-x" style="${e.date < today ? "opacity:.55" : ""}">${dateTile(e.date)}<div>${eventText(e)}</div>${can("projects") ? `<button class="btn small ghost" data-del="${e.id}" title="Remove this event">Remove</button>` : "<span></span>"}</li>`).join("")}</ul>`).join("") || '<div class="empty">No events.</div>'}</div>
    <div><div class="card"><h2>Expected project completions</h2><ul class="list">${d.completions.map((p) => `<li><b>${esc(p.completion_on)}</b> · <a href="#/projects/${p.id}">${esc(p.name)}</a> ${sb(p.status)} <span class="muted small">${esc(p.city || p.country || "")}</span></li>`).join("") || '<div class="empty">None</div>'}</ul></div>
      <div class="card" style="margin-top:16px"><h2>Forward-looking signals from the news</h2>${newsList(d.signals)}</div></div>
  </div>`;
  view.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => busy(b, async () => { if (confirm("Remove this event?")) { await api("/events/" + b.dataset.del, { method: "DELETE" }); vCalendar(); } })));
  const ae = $("#addE"); if (ae) ae.onclick = () => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<form class="form"><h2 class="wide">Add event</h2><label>Date *<input type="date" name="date" required></label>
      <label>Category<select name="category">${["event", "launch", "market", "regulation", "construction", "infrastructure"].map((c) => `<option>${c}</option>`).join("")}</select></label>
      <label>Verification<select name="verification">${ME.verifications.map((v) => `<option ${v === "reported" ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="wide">Title *<input name="title" required></label><label>City<input name="city"></label><label>Country<input name="country"></label><label>Source URL<input name="source_url" type="url"></label>
      <label class="wide">Description<textarea name="description"></textarea></label>
      <div class="wide row"><button class="btn primary">Save</button><button class="btn" type="button" id="cx">Cancel</button><span class="err" id="eErr"></span></div></form>`;
    document.body.appendChild(dlg); dlg.showModal();
    $("#cx", dlg).onclick = () => dlg.remove();
    dlg.querySelector("form").onsubmit = async (e) => {
      e.preventDefault();
      try { await api("/events", { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); dlg.remove(); vCalendar(); }
      catch (err) { $("#eErr", dlg).textContent = err.message; }
    };
  };
}

async function vReports(params) {
  const period = new URLSearchParams(params).get("period") || "week";
  const r = await api("/reports?period=" + period);
  view.innerHTML = `
  <div class="head"><div><h1>Reports</h1><div class="muted">${fmtDate(r.from)} to ${fmtDate(r.to)} · ${r.total} unique stories · ${r.duplicates_merged} duplicate reports merged</div></div>
    <div class="row">${["day", "week", "month", "quarter", "year"].map((p) => `<a class="btn ${p === period ? "primary" : ""}" href="#/reports?period=${p}">${{ day: "Daily", week: "Weekly", month: "Monthly", quarter: "Quarterly", year: "Yearly" }[p]}</a>`).join("")}
    <button class="btn gold" id="dig">Generate executive briefing</button></div></div>
  <div id="digest"></div>
  <div class="grid g3">${card("By category", bars(r.by_category, "k"))}${card("By region", bars(r.by_region, "k"))}${card("By verification", bars(r.by_verification, "k"))}</div>
  <div class="grid g2" style="margin-top:16px">${card("Top stories", newsList(r.top_stories))}
    <div>${card("Project changes in period", r.project_changes.length ? `<ul class="list">${r.project_changes.map((e) => `<li><b>${esc(e.date)}</b> · <a href="#/projects/${e.project_id}">${esc(e.project_name)}</a>: ${esc(e.title)}</li>`).join("")}</ul>` : '<div class="empty">No project changes recorded.</div>')}
    <div style="height:16px"></div>${card("Coming up next", r.upcoming.length ? `<ul class="list">${r.upcoming.map(eventLi).join("")}</ul>` : '<div class="empty">Nothing scheduled in this window.</div>')}
    <div style="height:16px"></div>${card("Content performance", `<div class="grid g4">${[["Ideas", r.ideas.created || 0], ["Published", r.ideas.published || 0], ["Reach", r.ideas.reach], ["Leads", r.ideas.leads]].map(([l, n]) => `<div class="kpi"><div class="n">${n}</div><div class="l">${l}</div></div>`).join("")}</div>`)}
    <div style="height:16px"></div>${card("Trending terms", `<div class="tags">${r.trending.map((t) => `<span>${esc(t.term)} · ${t.mentions}</span>`).join("") || '<span class="muted">-</span>'}</div>`)}</div></div>`;
  $("#dig").onclick = (e) => busy(e.target, async () => {
    const d = await api("/reports/digest?period=" + period, { method: "POST" });
    $("#digest").innerHTML = `<div class="card" style="margin-bottom:16px"><h2>Executive briefing ${badge("", d.engine === "claude" ? "Claude AI" : "Rules engine (statistics)")}</h2><div class="pre">${esc(d.text)}</div></div>`;
  });
}

async function vStudio() {
  const d = await api("/ideas");
  const cols = { suggested: "Suggested", shortlisted: "Shortlisted", in_production: "In production", published: "Published", rejected: "Rejected" };
  view.innerHTML = `
  <div class="head"><div><h1>Content Studio</h1><div class="muted">From news to published content to leads. Total reach ${d.totals.reach}, engagement ${d.totals.engagement}, leads ${d.totals.leads}.</div></div></div>
  <div class="kanban">${Object.entries(cols).map(([k, l]) => {
    const its = d.items.filter((i) => i.status === k);
    return `<div class="col"><h3>${l}<span class="b">${its.length}</span></h3>${its.map((i) => `<div class="ticket"><a class="item-t" href="#/ideas/${i.id}">${esc(i.title)}</a>
      <div class="meta">${badge("score", "Score " + i.score)} <span>${esc(engineName(i.engine))}</span> ${i.assignee ? "· " + esc(i.assignee) : ""}</div>
      <div class="small muted">${esc(i.news_title || i.project_name || "")}</div>${k === "published" ? `<div class="small">Reach ${i.reach} · Leads ${i.leads}</div>` : ""}
      ${can("ideas") ? `<select data-move="${i.id}" aria-label="Move idea">${Object.entries(cols).map(([v, t]) => `<option value="${v}" ${v === k ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}</div>`).join("") || '<div class="empty small">No ideas here.</div>'}</div>`;
  }).join("")}</div>`;
  view.querySelectorAll("[data-move]").forEach((s) => (s.onchange = async () => { try { await api("/ideas/" + s.dataset.move, { method: "PUT", body: { status: s.value } }); vStudio(); } catch (e) { toast(e.message); } }));
}

async function vIdea(id) {
  const i = await api("/ideas/" + id);
  view.innerHTML = `<div class="head"><div><a href="#/studio">← Content Studio</a>
      <h1 style="margin-top:8px">${esc(i.title || "Content idea")}</h1>
      ${i.news_id ? `<div class="muted">Content idea from <a href="#/news/${i.news_id}">news story #${i.news_id}</a></div>` : i.project_id ? `<div class="muted">Content idea from <a href="#/projects/${i.project_id}">project #${i.project_id}</a></div>` : ""}</div></div>
    <div class="main-rail"><div class="stack">${ideaBlock(i)}</div><div class="stack rail-sticky">
    ${can("ideas") ? `<form class="card form narrow" id="wf"><h2 class="wide">Workflow & performance</h2>
      <label>Status<select name="status">${ME.idea_statuses.map((s) => `<option value="${esc(s)}" ${s === i.status ? "selected" : ""}>${esc(cap(s.replace(/_/g, " ")))}</option>`).join("")}</select></label>
      <label>Assignee<input name="assignee" value="${esc(i.assignee || "")}"></label>
      <label>Platform<select name="platform">${["", "Instagram Reels", "YouTube", "YouTube Shorts", "TikTok", "Facebook", "LinkedIn", "X"].map((p) => `<option ${p === (i.platform || "") ? "selected" : ""}>${p}</option>`).join("")}</select></label>
      <label class="wide">Published URL<input name="published_url" type="url" value="${esc(i.published_url || "")}"></label>
      <label>Reach<input name="reach" type="number" min="0" value="${i.reach}"></label><label>Engagement<input name="engagement" type="number" min="0" value="${i.engagement}"></label><label>Leads<input name="leads" type="number" min="0" value="${i.leads}"></label>
      <label class="wide">Notes<textarea name="notes">${esc(i.notes || "")}</textarea></label>
      <div class="wide row"><button class="btn primary">Save</button>
        <button class="btn" type="button" id="pull">↻ Pull live stats from platform</button>
        <span class="small muted">${i.metrics_updated_at ? "Live stats updated " + ago(i.metrics_updated_at.replace(" ", "T") + "Z") + (i.metric_platform ? " from " + esc(i.metric_platform) : "") : "Put a YouTube or Instagram URL above, then pull. Needs the connector configured in Admin."}</span></div></form>` : ""}
    ${i.metric_history && i.metric_history.length > 1 ? `<div class="card"><h2>Performance over time</h2><table><thead><tr><th>When</th><th>Reach</th><th>Engagement</th><th>Source</th></tr></thead><tbody>${i.metric_history.map((h) => `<tr><td>${esc(new Date(h.date.replace(" ", "T") + "Z").toLocaleString("en-GB"))}</td><td>${h.reach}</td><td>${h.engagement}</td><td>${esc(h.source)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    </div></div>`;
  wireIdeaButtons(view, () => vIdea(id));
  const wf = $("#wf");
  if (wf) wf.onsubmit = async (e) => { e.preventDefault(); try { await api("/ideas/" + id, { method: "PUT", body: Object.fromEntries(new FormData(wf)) }); toast("Saved"); vIdea(id); } catch (err) { toast(err.message); } };
  const pull = $("#pull");
  if (pull) pull.onclick = () => busy(pull, async () => { const r = await api(`/ideas/${id}/refresh`, { method: "POST" }); toast(`Live: reach ${r.reach}, engagement ${r.engagement}`); vIdea(id); });
}

async function vAdmin() {
  const [s, runs] = await Promise.all([api("/sources"), api("/sync/runs")]);
  const users = can("admin") ? await api("/users") : null;
  const settings = can("admin") ? await api("/settings") : null;
  view.innerHTML = `
  <div class="head"><div><h1>Sources & Admin</h1><div class="muted">News sync runs automatically on a schedule. Each item keeps its original source and publication date.</div></div>
    ${can("sync") ? `<button class="btn gold" id="syncBtn">Sync now</button>` : ""}</div>
  <div class="card"><h2>News sources (${s.items.length})</h2><table><thead><tr><th>Source</th><th>Region</th><th>Tier</th><th>Items</th><th>Last fetch</th><th>Status</th><th>Active</th></tr></thead><tbody>
    ${s.items.map((x) => `<tr><td><b>${esc(x.name)}</b><div class="small muted" style="word-break:break-all">${esc(x.url)}</div></td><td>${esc(x.region)}</td><td>${esc(x.tier)}</td><td>${x.items}</td><td>${x.last_fetched ? ago(x.last_fetched) : "-"}</td><td class="small">${esc(x.last_status || "")}</td>
    <td>${can("admin") ? `<input type="checkbox" data-src="${x.id}" ${x.active ? "checked" : ""} aria-label="active">` : x.active ? "Yes" : "No"}</td></tr>`).join("")}</tbody></table>
    ${can("admin") ? `<form class="filters" id="sf" style="margin-top:12px"><label>Name<input name="name" required></label><label>RSS/Atom URL<input name="url" type="url" required style="width:340px"></label>
      <label>Region<select name="region"><option>Dubai</option><option>UAE</option><option>GCC</option><option>Global</option></select></label>
      <label>Tier<select name="tier"><option value="official">official (confirmed)</option><option value="major" selected>major outlet</option><option value="trade">trade press</option><option value="aggregator">aggregator</option></select></label><button class="btn primary">Add source</button></form>` : ""}</div>
  <div class="card" style="margin-top:16px"><h2>Sync history</h2><table><thead><tr><th>Started</th><th>Sources</th><th>Fetched</th><th>New</th><th>Duplicates</th><th>Errors</th></tr></thead><tbody>
    ${runs.items.map((r) => `<tr><td title="${esc(r.log)}">${esc(new Date(r.started_at).toLocaleString("en-GB"))}</td><td>${r.sources}</td><td>${r.fetched}</td><td>${r.inserted}</td><td>${r.duplicates}</td><td>${r.errors}</td></tr>`).join("")}</tbody></table></div>
  ${users ? `<div class="card" style="margin-top:16px"><h2>Users & roles</h2>
    <p class="small muted">CEO: full access, users and sources · Manager: edit projects and events, run syncs, content · Content: generate ideas, manage pipeline · Viewer: read only</p>
    <table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Reset password</th></tr></thead><tbody>
    ${users.items.map((u) => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td><select data-role="${u.id}">${["ceo", "manager", "content", "viewer"].map((r) => `<option ${r === u.role ? "selected" : ""}>${r}</option>`).join("")}</select></td>
      <td><button class="btn small" data-pw="${u.id}">Set password</button></td></tr>`).join("")}</tbody></table>
    <form class="filters" id="uf" style="margin-top:12px"><label>Name<input name="name"></label><label>Email<input name="email" type="email" required></label>
      <label>Role<select name="role"><option>content</option><option>viewer</option><option>manager</option><option>ceo</option></select></label><label>Password (8+)<input name="password" type="password" minlength="8" required></label><button class="btn primary">Add user</button></form></div>` : ""}
  ${settings ? `<div class="card" style="margin-top:16px"><h2>Real-time data connectors</h2>
    <p class="small muted">These use credentials from <b>your own</b> accounts. Secret values are stored on the server and never shown here again. Leave a secret blank to keep it; type "clear" to remove it.</p>
    <form id="cf" class="form">${settings.items.map((x) => `<label class="${x.secret ? "" : "wide"}">${esc(x.label)}${x.secret ? ` <span class="b ${x.set ? "v-confirmed" : "v-unverified"}">${x.set ? "set" : "not set"}</span>` : ""}
      <input name="${x.key}" ${x.secret ? `type="password" placeholder="${x.set ? "•••••• (unchanged)" : "paste value"}"` : `type="text" value="${esc(x.value)}"`}></label>`).join("")}
      <div class="wide row"><button class="btn primary">Save connector settings</button>
        <span class="small muted">YouTube: a Google Cloud API key · Instagram: a Graph API token · Dubai Pulse: free account key + secret at dubaipulse.gov.ae</span></div></form></div>` : ""}
  ${can("sync") ? `<div class="card" style="margin-top:16px"><h2>Dubai Land Department transactions <button class="btn small" id="dldBtn">Sync DLD now</button></h2>
    <div id="dldBox" class="muted">Loading market data…</div></div>` : ""}`;
  const sbn = $("#syncBtn"); if (sbn) sbn.onclick = () => busy(sbn, async () => { const r = await api("/sync", { method: "POST" }); toast(r.skipped || "Collecting news now. This page updates when it finishes."); });
  view.querySelectorAll("[data-src]").forEach((c) => (c.onchange = () => api("/sources/" + c.dataset.src, { method: "PUT", body: { active: c.checked } }).then(() => toast("Saved"), (e) => toast(e.message))));
  view.querySelectorAll("[data-role]").forEach((c) => (c.onchange = () => api("/users/" + c.dataset.role, { method: "PUT", body: { role: c.value } }).then(() => toast("Role updated"), (e) => { toast(e.message); vAdmin(); })));
  view.querySelectorAll("[data-pw]").forEach((b) => (b.onclick = () => { const pw = prompt("New password (8+ characters)"); if (pw) api("/users/" + b.dataset.pw, { method: "PUT", body: { password: pw } }).then(() => toast("Password updated"), (e) => toast(e.message)); }));
  const sf = $("#sf"); if (sf) sf.onsubmit = (e) => { e.preventDefault(); api("/sources", { method: "POST", body: Object.fromEntries(new FormData(sf)) }).then(() => { toast("Source added"); vAdmin(); }, (er) => toast(er.message)); };
  const uf = $("#uf"); if (uf) uf.onsubmit = (e) => { e.preventDefault(); api("/users", { method: "POST", body: Object.fromEntries(new FormData(uf)) }).then(() => { toast("User added"); vAdmin(); }, (er) => toast(er.message)); };
  const cf = $("#cf"); if (cf) cf.onsubmit = (e) => {
    e.preventDefault();
    // Send only changed fields: blank secrets are skipped; "clear" empties a value.
    const body = {};
    for (const [k, v] of new FormData(cf)) { if (v === "clear") body[k] = ""; else if (v !== "") body[k] = v; }
    api("/settings", { method: "PUT", body }).then(() => { toast("Connector settings saved"); vAdmin(); }, (er) => toast(er.message));
  };
  const dbtn = $("#dldBtn"); if (dbtn) dbtn.onclick = () => busy(dbtn, async () => { const r = await api("/dld/sync", { method: "POST" }); toast(r.ok ? "DLD: " + r.detail : "DLD error: " + r.detail); loadDld(); });
  if ($("#dldBox")) loadDld();
}

async function loadDld() {
  const box = $("#dldBox");
  if (!box) return;
  const d = await api("/dld");
  if (!d.total) { box.innerHTML = `<div class="empty">No DLD transactions yet. Press "Sync DLD now" to pull the last 7 days from Dubai Land Department open data (no key needed). ${d.last_run && !d.last_run.ok ? `Last attempt: ${esc(d.last_run.detail)}` : ""}</div>`; return; }
  box.classList.remove("muted");
  const s = d.sales || {}, aed = (n) => "AED " + Number(n || 0).toLocaleString();
  box.innerHTML = `<div class="muted small">Source: Dubai Land Department open data · ${d.total.toLocaleString()} registered transactions · latest ${esc(d.latest || "-")} ${d.last_run ? "· last sync " + ago(d.last_run.finished_at) : ""}</div>
    ${s.n ? `<div class="grid g4" style="margin-top:10px">
      <div class="fact"><div class="l">Sales (${esc(s.since)} to ${esc(s.until)})</div><div class="n">${s.n.toLocaleString()}</div></div>
      <div class="fact"><div class="l">Sales value</div><div class="n">AED ${(s.value / 1e9).toFixed(2)} bn</div></div>
      <div class="fact"><div class="l">Average sale · per sq ft</div><div class="n">${aed(s.avg_amount)} · ${aed(s.per_sqft)}</div></div>
      <div class="fact"><div class="l">Off-plan share of sales</div><div class="n">${s.offplan_pct ?? "-"}%</div></div></div>` : ""}
    <div class="grid g2" style="margin-top:10px">
      <div><h3>Busiest areas (sales count)</h3>${bars((d.sales_by_area && d.sales_by_area.length ? d.sales_by_area : d.by_area))}</div>
      <div><h3>Top projects (sales count)</h3>${bars(d.top_projects || [])}</div></div>
    <h3>Recent transactions</h3><table><thead><tr><th>Date</th><th>Area</th><th>Project</th><th>Type</th><th>Rooms</th><th>Procedure</th><th>Amount (AED)</th></tr></thead>
    <tbody>${d.recent.map((r) => `<tr><td>${esc(r.txn_date)}</td><td>${esc(r.area || "")}</td><td>${esc(r.project || "")}</td><td>${esc(r.property_type || "")}</td><td>${esc(r.rooms || "")}</td><td>${esc(r.procedure || "")}</td><td>${r.amount ? Number(r.amount).toLocaleString() : "-"}</td></tr>`).join("")}</tbody></table>`;
}

// ---------- What's New (SkyscraperCity's live activity feed, across everything the portal records) ----------
const FEED_TABS = [["all", "Everything"], ["news", "News"], ["projects", "Project updates"], ["photos", "Construction photos"], ["calendar", "Calendar"], ["content", "Content ideas"], ["leads", "New project leads"], ["following", "Following"]];
const FEED_ICON = { news: ico("news"), project: ico("building"), calendar: ico("cal"), idea: ico("spark"), lead: ico("flag") };
function feedItem(a) {
  const link = { news: `#/news/${a.ref}`, project: `#/projects/${a.ref}`, calendar: "#/calendar", idea: `#/ideas/${a.ref}`, lead: "#/projects" }[a.kind];
  const sub = a.kind === "news" ? `${badge("c-" + esc(a.sub), a.sub)} ${esc(a.extra || "")}` : a.kind === "project" ? `${badge("", (a.sub || "").replace(/_/g, " "))} ${a.extra ? "suggests " + sb(a.extra) : ""}`
    : a.kind === "calendar" ? `on <b>${fmtDate(a.sub)}</b> ${vb(a.extra)}` : a.kind === "idea" ? `${badge("", a.sub)} <span>${esc(engineName(a.extra))}</span>` : `${badge("", a.sub)}`;
  return `<li class="feed"><span class="ico">${FEED_ICON[a.kind] || "•"}</span><div><a class="item-t" href="${link}">${a.hot ? badge("brk", "BREAKING") + " " : ""}${esc(a.title)}</a>
    <div class="meta">${sub} ${a.district ? "· " + distLink(a.district) : ""} · <span data-ago="${esc(a.ts)}">${ago(a.ts)}</span></div>
    ${a.image_url ? `<a href="${link}"><img src="${safeUrl(a.image_url)}" alt="" class="thumb"></a>` : ""}</div></li>`;
}
async function vWhatsNew(params) {
  const q = new URLSearchParams(params);
  const kind = q.get("kind") || "all";
  const d = await api("/activity?kind=" + kind);
  view.innerHTML = `<div class="head"><div><h1>What's New</h1><div class="muted">Everything that changes in the portal, newest first. Updates itself as things happen.</div></div></div>
    <div class="tabs">${FEED_TABS.map(([k, l]) => `<a class="tab ${k === kind ? "on" : ""}" href="#/whatsnew?kind=${k}">${l}</a>`).join("")}</div>
    <div class="card">${d.items.length ? (kind === "photos" ? `<div class="gallery">${d.items.map((a) => `<figure><a href="#/projects/${a.ref}"><img src="${safeUrl(a.image_url)}" alt="${esc(a.title)}"></a><figcaption class="small">${esc(a.title)}<br><span class="muted" data-ago="${esc(a.ts)}">${ago(a.ts)}</span></figcaption></figure>`).join("")}</div>`
      : `<ul class="list">${d.items.map(feedItem).join("")}</ul>`) : `<div class="empty">${kind === "following" ? "You don't follow anything yet. Press ☆ Follow on a project or community." : "Nothing here yet."}</div>`}</div>`;
}

// ---------- Communities (SSC files Dubai by district; buyers search by community; DLD reports by area) ----------
async function vCommunities() {
  const d = await api("/districts");
  const aed = (v) => (v ? "AED " + Number(v).toLocaleString() : "-");
  const rows = d.items.slice().sort((a, b) => (b.sales || 0) - (a.sales || 0) || b.projects - a.projects);
  view.innerHTML = `<div class="head"><div><h1>Communities</h1><div class="muted">Projects, news and live Dubai Land Department sales for each community. Sales figures are DLD-registered transactions in the synced period.</div></div></div>
    <div class="card"><table><thead><tr><th>Community</th><th>City</th><th>Tracked projects</th><th>News (30d)</th><th>DLD sales</th><th>Avg price</th><th>AED / sq ft</th><th>Off-plan</th><th></th></tr></thead><tbody>
    ${rows.map((c) => `<tr><td><a class="item-t" href="#/communities/${encodeURIComponent(c.name)}">${esc(c.name)}</a></td><td>${esc(c.city)}</td><td>${c.projects || "-"}</td><td>${c.news_30d || "-"}</td>
      <td>${c.sales == null ? '<span class="muted small">no DLD mapping</span>' : c.sales.toLocaleString()}</td><td>${aed(c.avg_amount)}</td><td>${c.per_sqft ? Number(c.per_sqft).toLocaleString() : "-"}</td><td>${c.offplan_pct != null ? c.offplan_pct + "%" : "-"}</td>
      <td>${followBtn("district", c.name)}</td></tr>`).join("")}</tbody></table></div>`;
  wireFollow(view);
}
async function vCommunity(name) {
  const d = await api("/districts/" + encodeURIComponent(name));
  const m = d.market, s = m && m.sales;
  const kpi = (n, l) => `<div class="card kpi"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  view.innerHTML = `<div class="head"><div><a href="#/communities">← Communities</a><h1>${esc(d.name)}</h1><div class="muted">${esc(d.city)} · community page: projects, news and live DLD sales</div></div>
    <div class="row">${followBtn("district", d.name)}<a class="btn" href="#/news?district=${encodeURIComponent(d.name)}">All news here</a></div></div>
    ${s && s.n ? `<div class="grid g6">${kpi(s.n.toLocaleString(), "DLD sales")}${kpi("AED " + (s.value / 1e6).toFixed(0) + "m", "Sales value")}${kpi("AED " + Number(s.avg_amount).toLocaleString(), "Average price")}
      ${kpi(s.per_sqft ? Number(s.per_sqft).toLocaleString() : "-", "AED per sq ft")}${kpi(s.offplan_pct != null ? s.offplan_pct + "%" : "-", "Off-plan share")}${kpi(esc(s.since) + " → " + esc(s.until), "Period")}</div>` : m ? `<div class="card muted">No DLD sales synced for this community yet.</div>` : ""}
    <div class="grid g2" style="margin-top:16px">
      ${card(`Tracked projects (${d.projects.length})`, d.projects.length ? `<ul class="list">${d.projects.map((p) => `<li><a class="item-t" href="#/projects/${p.id}" style="font-family:ui-monospace,monospace">${sscTitle(p)}</a><div class="meta">${sb(p.status)} ${vb(p.verification)} ${esc(p.developer || "")}</div></li>`).join("")}</ul>` : `<div class="empty">No tracked projects here yet.</div>`)}
      ${m ? card("Best-selling projects (DLD)", bars(m.top_projects)) : card("Market", `<div class="empty">DLD data isn't mapped for this community.</div>`)}
    </div>
    <div class="grid g2" style="margin-top:16px">
      ${card("Latest news", newsList(d.news), "#/news?district=" + encodeURIComponent(d.name))}
      ${card("Recent activity", d.activity.length ? `<ul class="list">${d.activity.map(feedItem).join("")}</ul>` : `<div class="empty">Nothing yet.</div>`)}
    </div>
    ${m && m.recent.length ? `<div class="card" style="margin-top:16px"><h2>Latest registered sales</h2><table><thead><tr><th>Date</th><th>Project</th><th>Type</th><th>Rooms</th><th>Off-plan</th><th>Amount (AED)</th></tr></thead><tbody>
      ${m.recent.map((r) => `<tr><td>${esc(r.txn_date)}</td><td>${esc(r.project || "")}</td><td>${esc(r.property_type || "")}</td><td>${esc(r.rooms || "")}</td><td>${r.offplan ? "Yes" : r.offplan === 0 ? "No" : "-"}</td><td>${r.amount ? Number(r.amount).toLocaleString() : "-"}</td></tr>`).join("")}</tbody></table>
      <h3>By rooms</h3>${bars(m.by_rooms)}</div>` : ""}`;
  wireFollow(view);
}

// ---------- Rankings (SSC's hand-kept "#SUPERTALLS OF DUBAI" list, generated and always current) ----------
async function vRankings(params) {
  const q = new URLSearchParams(params);
  const d = await api("/rankings?" + q.toString());
  const cls = q.get("class") || "";
  const set = (k, v) => { const n = new URLSearchParams(q); v ? n.set(k, v) : n.delete(k); return "#/rankings?" + n.toString(); };
  view.innerHTML = `<div class="head"><div><h1>Rankings</h1><div class="muted">Every tracked building with a height, grouped by status, tallest first. Updates the moment a status or height changes.</div></div></div>
    <div class="tabs">${[["", "All heights"], ["Megatall", "Megatalls 600m+"], ["Supertall", "Supertalls 300m+"], ["Skyscraper", "Skyscrapers 150m+"]].map(([k, l]) => `<a class="tab ${k === cls ? "on" : ""}" href="${set("class", k)}">${l}</a>`).join("")}
</div>
    <div class="row" style="margin:-6px 0 16px"><span class="small muted">City</span><div class="seg">${[["", "All cities"], ...d.cities.map((c) => [c.k, `${c.k} (${c.n})`])].map(([k, l]) => `<a class="segl ${k === (q.get("city") || "") ? "on" : ""}" href="${set("city", k)}">${esc(l)}</a>`).join("")}</div></div>
    ${d.groups.map((g) => `<div class="card" style="margin-bottom:16px"><div class="card-h"><h2>${esc(g.group)}</h2><span class="b">${g.items.length}</span></div>
      ${g.items.length ? `<table><thead><tr><th>#</th><th>Building</th><th>Height</th><th>Floors</th><th>Class</th><th>Community</th><th>Status</th><th>Developer</th></tr></thead><tbody>
      ${g.items.map((p, i) => `<tr><td>${i + 1}</td><td><a class="item-t" href="#/projects/${p.id}">${esc(p.name)}</a>${p.floors_built && p.floors ? `<div class="small muted">floor ${p.floors_built} of ${p.floors}</div>` : ""}</td><td><b>${p.height_m}m</b></td><td>${p.floors || "?"}</td>
        <td>${esc(p.height_class)}</td><td>${p.district ? distLink(p.district) : esc(p.city || p.country || "")}</td><td>${sb(p.status)} ${vb(p.verification)}</td><td>${esc(p.developer || "")}</td></tr>`).join("")}</tbody></table>` : `<div class="empty">None.</div>`}</div>`).join("")}`;
}

// ---------- real time ----------
// One event stream per signed-in browser. Every change on the server (news, breaking, projects, calendar, ideas,
// market data, sync progress) arrives within a second, and the page on screen redraws itself in place.
const LIVE = { es: null, sync: {}, conn: "connecting", lastEvent: null, unseen: 0 };
const curView = () => location.hash.slice(2).split("?")[0].split("/");
// Never redraw under someone who is typing or has a form open; offer a refresh instead.
const userBusy = () => !!document.querySelector("dialog[open]") ||
  (document.activeElement && view.contains(document.activeElement) && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName));
let liveTimer = null;
function liveRefresh() {
  clearTimeout(liveTimer);
  liveTimer = setTimeout(async () => {
    if (userBusy()) { showStale("New updates"); return; }
    const y = window.scrollY;
    await route({ quiet: true });
    window.scrollTo(0, y);
  }, 700);
}
function showStale(label) {
  const el = $("#stale");
  el.innerHTML = `${esc(label)} · <b>Show</b>`; el.hidden = false;
  el.onclick = () => { el.hidden = true; const y = window.scrollY; route({ quiet: true }).then(() => window.scrollTo(0, y)); };
}
function renderSync() {
  const s = LIVE.sync || {}, last = s.last || {};
  const dot = { ok: "on", connecting: "wait", down: "off" }[LIVE.conn];
  const conn = { ok: "Live", connecting: "Connecting…", down: "Reconnecting…" }[LIVE.conn];
  let txt = s.running ? "checking news now…" : last.finished_at ? `checked ${ago(last.finished_at)}${last.inserted ? `, ${last.inserted} new` : ""}` : "";
  let next = "";
  if (!s.running && s.next_at) { const m = Math.max(0, Math.round((new Date(s.next_at) - Date.now()) / 60000)); next = `next ${m ? "in " + m + " min" : "now"}`; }
  const el = $("#syncInfo");
  el.innerHTML = `<span class="dot ${dot}"></span><b>${conn}</b>${txt ? `<span class="long">· ${esc(txt)}</span>` : ""}${next ? `<span class="muted">· ${esc(next)}</span>` : ""}`;
  el.title = [conn, txt, next, LIVE.lastEvent ? "last update " + ago(LIVE.lastEvent) : ""].filter(Boolean).join(" · ");
  const nb = $("#notifBtn");
  nb.hidden = !("Notification" in window && Notification.permission === "default");
  nb.onclick = () => Notification.requestPermission().then(renderSync);
}
function showBreaking(d) {
  const el = $("#breaking");
  el.innerHTML = `<b>BREAKING</b> <a href="#/news/${d.id}">${esc(d.title)}</a> <span class="small" style="opacity:.85">${esc(d.source_name || "")} · ${esc(d.region || "")}</span><button class="x" aria-label="Dismiss">×</button>`;
  el.hidden = false;
  el.querySelector("a").onclick = () => (el.hidden = true);
  el.querySelector(".x").onclick = () => (el.hidden = true);
  if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
    const n = new Notification("Breaking: " + d.title, { body: `${d.source_name || ""} · Lyka Intelligence Portal`, icon: "/brand/favicon.svg", tag: "news-" + d.id });
    n.onclick = () => { window.focus(); location.hash = "#/news/" + d.id; n.close(); };
  }
}
async function refreshIdeaCard(id, el) {
  try {
    const i = await api("/ideas/" + id);
    if (!el.isConnected) return;
    const tmp = document.createElement("div"); tmp.innerHTML = ideaBlock(i);
    const c = tmp.firstElementChild; el.replaceWith(c); wireIdeaButtons(c, route);
  } catch (e) { /* the next event will try again */ }
}
const ON = {
  hello(d) { LIVE.sync = d.sync || {}; renderSync(); if (d.gap) liveRefresh(); },
  sync(d) { LIVE.sync = d; renderSync(); if (!d.running && curView()[0] === "admin") liveRefresh(); },
  news(d) {
    const [v, id] = curView();
    if (d.count && document.hidden) { LIVE.unseen += d.count; document.title = `(${LIVE.unseen}) Lyka Realty · Intelligence Portal`; }
    if (!v || ["calendar", "reports", "whatsnew", "communities"].includes(v)) liveRefresh();
    else if (v === "news" && !id && d.count) showStale(`${d.count} new stor${d.count === 1 ? "y" : "ies"}`);
    else if (v === "news" && id && (d.coverage || []).includes(+id)) liveRefresh();
    if (d.count && v) toast(`${d.count} new stor${d.count === 1 ? "y" : "ies"}: ${d.top && d.top[0] ? d.top[0].title : ""}`);
    const fd = (d.districts || []).find((x) => following("district", x));
    const fp = (d.projects || []).find((x) => following("project", x));
    if (fp) followAlert("New story about a project you follow", "#/projects/" + fp);
    else if (fd) followAlert(`New story in ${fd}`, "#/communities/" + encodeURIComponent(fd));
  },
  breaking(d) { showBreaking(d); },
  project(d) {
    const [v, id] = curView();
    if (!v || ["calendar", "whatsnew", "rankings", "communities"].includes(v) || (v === "projects" && (!id || +id === d.id))) liveRefresh();
    if (d.by !== ME.name && (following("project", d.id) || (d.district && following("district", d.district))))
      followAlert(`Update on ${d.name || "a project you follow"}${d.status ? ": now " + d.status : d.suggested ? ": reported " + d.suggested : d.floor != null ? ": floor " + d.floor : ""}`, "#/projects/" + d.id);
  },
  lead() { const [v, id] = curView(); if (!v || v === "whatsnew" || (v === "projects" && !id)) liveRefresh(); },
  calendar() { const [v] = curView(); if (!v || ["calendar", "reports", "whatsnew"].includes(v)) liveRefresh(); },
  idea(d) {
    const [v, id] = curView();
    const el = document.querySelector(`[data-idea="${d.id}"]`);
    if (!v || ["studio", "reports", "whatsnew"].includes(v) || (v === "ideas" && +id === d.id)) liveRefresh();
    else if (el) refreshIdeaCard(d.id, el);
    else if (v === "news" && id && d.news_id === +id) liveRefresh();
    else if (v === "projects" && id && d.project_id === +id) liveRefresh();
    if (d.reason === "ai_ready" && el) toast("AI version ready");
    if (d.auto) toast("New content idea recommended. See Content Studio.");
  },
  market() { const [v] = curView(); if (!v || v === "communities") liveRefresh(); else if (v === "admin" && typeof loadDld === "function") loadDld(); },
  metrics() { if (curView()[0] === "studio") liveRefresh(); },
  sources() { if (curView()[0] === "admin") liveRefresh(); },
};
// Followed projects and communities: a toast always, and a desktop notification when the tab is in the background.
function followAlert(msg, link) {
  toast("★ " + msg, 6000);
  if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
    const n = new Notification(msg, { body: "Lyka Intelligence Portal", icon: "/brand/favicon.svg" });
    n.onclick = () => { window.focus(); location.hash = link; n.close(); };
  }
}
function dispatchLive(kind, data) {
  if (kind !== "hello") { LIVE.lastEvent = new Date().toISOString(); renderSync(); }
  try { (ON[kind] || (() => {}))(data || {}); } catch (err) { console.warn("live event", kind, err); }
}
// Live updates: server-sent events when the link carries them; otherwise long polling on /api/poll.
// Cloudflare quick tunnels (the public workers.dev address) buffer event streams, so there the portal polls
// straight away; elsewhere it falls back when the stream has not said hello within 6 seconds.
function connectLive() {
  const gen = (LIVE.gen = (LIVE.gen || 0) + 1);
  if (LIVE.es) { LIVE.es.close(); LIVE.es = null; }
  if (/(\.trycloudflare\.com|\.workers\.dev)$/.test(location.hostname) || LIVE.mode === "poll") return pollLive(gen);
  LIVE.mode = "stream";
  const es = (LIVE.es = new EventSource("/api/stream"));
  let greeted = false;
  const fallback = setTimeout(() => { if (!greeted && LIVE.gen === gen) { es.close(); LIVE.mode = "poll"; pollLive(gen); } }, 6000);
  es.onopen = () => { LIVE.conn = "ok"; renderSync(); };
  es.onerror = () => {
    LIVE.conn = es.readyState === EventSource.CLOSED ? "down" : "connecting"; renderSync();
    if (es.readyState === EventSource.CLOSED && LIVE.gen === gen) { clearTimeout(fallback); setTimeout(() => LIVE.gen === gen && connectLive(), 5000); }
  };
  for (const kind of Object.keys(ON)) {
    es.addEventListener(kind, (e) => {
      if (kind === "hello") { greeted = true; clearTimeout(fallback); }
      let d = {}; try { d = JSON.parse(e.data || "{}"); } catch (err) { /* ignore a broken event */ }
      dispatchLive(kind, d);
    });
  }
}
async function pollLive(gen) {
  LIVE.mode = "poll";
  let after = -1;
  while (LIVE.gen === gen) {
    try {
      const r = await fetch("/api/poll?after=" + after, { credentials: "same-origin", cache: "no-store" });
      if (LIVE.gen !== gen) return;
      if (r.status === 401) { LIVE.conn = "down"; renderSync(); return; }
      if (!r.ok) throw new Error("poll " + r.status);
      const d = await r.json();
      LIVE.conn = "ok";
      if (after < 0 || d.gap) dispatchLive("hello", { sync: d.sync, gap: after >= 0 && d.gap });
      for (const e of d.events || []) dispatchLive(e.kind, e.data);
      after = d.last;
      renderSync();
    } catch (e) {
      if (LIVE.gen !== gen) return;
      LIVE.conn = "connecting"; renderSync();
      await new Promise((ok) => setTimeout(ok, 5000));
    }
  }
}
// Relative times ("5m ago") and the status bar stay current without a reload.
setInterval(() => { document.querySelectorAll("[data-ago]").forEach((el) => (el.textContent = ago(el.dataset.ago))); if (ME) renderSync(); }, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden && LIVE.unseen) { LIVE.unseen = 0; document.title = "Lyka Realty · Intelligence Portal"; } });

// ---------- router & session ----------
async function route(opts) {
  const quiet = opts && opts.quiet === true; // live redraw: keep the current content on screen until the new one is ready
  const [path, qs] = location.hash.slice(2).split("?");
  const parts = path.split("/");
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.r === (parts[0] === "ideas" ? "studio" : parts[0])));
  if (!quiet) toggleNav(false);
  if (!quiet) { view.innerHTML = `<div class="empty"><span class="pending" style="display:inline-flex;background:none;border:0">Loading…</span></div>`; window.scrollTo(0, 0); $("#stale").hidden = true; }
  try {
    const p = qs || "";
    if (!parts[0]) await vDashboard();
    else if (parts[0] === "news") await (parts[1] ? vNewsItem(parts[1]) : vNews(p));
    else if (parts[0] === "whatsnew") await vWhatsNew(p);
    else if (parts[0] === "communities") await (parts[1] ? vCommunity(decodeURIComponent(parts[1])) : vCommunities());
    else if (parts[0] === "rankings") await vRankings(p);
    else if (parts[0] === "projects") await (parts[1] ? vProject(parts[1]) : vProjects(p));
    else if (parts[0] === "calendar") await vCalendar();
    else if (parts[0] === "reports") await vReports(p);
    else if (parts[0] === "studio") await vStudio();
    else if (parts[0] === "ideas") await vIdea(parts[1]);
    else if (parts[0] === "admin") await vAdmin();
    else view.innerHTML = `<div class="empty">Page not found.</div>`;
  } catch (e) { if (e.message !== "login required") view.innerHTML = `<div class="card err">Could not load: ${esc(e.message)}</div>`; }
}

function showLogin() { $("#shell").hidden = true; $("#login").hidden = false; }

async function start() {
  try { ME = await api("/me?soft=1"); } catch { return; }
  if (ME.anonymous) { showLogin(); return; }
  $("#login").hidden = true; $("#shell").hidden = false;
  const ROLE = { ceo: "CEO", manager: "Manager", creator: "Content creator", viewer: "Viewer", admin: "Administrator" };
  $("#who").innerHTML = `<b>${esc(ME.name)}</b><span>${esc(ROLE[ME.role] || ME.role)}</span>`;
  $("#avatar").textContent = (ME.name || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  const rulesOnly = ME.ai_engine === "rules";
  $("#engine").innerHTML = `<span class="dot ${rulesOnly ? "wait" : "on"}"></span><span><b style="color:#fff;font-weight:600">AI writer</b><br>${esc(ME.ai_label || ME.ai_engine)}${rulesOnly ? "<br>Start Ollama or add a Claude key for AI-written ideas." : ""}</span>`;
  route();
  connectLive();
}

$("#loginForm").onsubmit = async (e) => {
  e.preventDefault();
  try { await api("/login", { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); $("#loginErr").textContent = ""; start(); }
  catch (err) { $("#loginErr").textContent = err.message; }
};
$("#logout").onclick = async () => { await api("/logout", { method: "POST" }); location.reload(); };
$("#globalSearch").onsubmit = (e) => { e.preventDefault(); location.hash = "#/news?q=" + encodeURIComponent(e.target.q.value); };
window.addEventListener("hashchange", () => ME && route());
function toggleNav(open) { $("#shell").classList.toggle("nav-open", open); $("#scrim").hidden = !open; }
$("#menuBtn").onclick = () => toggleNav(!$("#shell").classList.contains("nav-open"));
$("#scrim").onclick = () => toggleNav(false);
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName) && !document.querySelector("dialog[open]")) { e.preventDefault(); $("#globalSearch input").focus(); }
  if (e.key === "Escape") toggleNav(false);
});
start();
