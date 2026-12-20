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
const badge = (cls, text) => `<span class="b ${cls}">${esc(text)}</span>`;
// SkyscraperCity-style status codes and pipe-separated title line, e.g. "DUBAI | Burj Azizi | 725m | — fl | U/C"
const SSC_CODE = { Vision: "Vision", Proposed: "Pro", Approved: "App", "Site Prep": "Prep", "Under Construction": "U/C",
  "Topped Out": "T/O", Completed: "Com", "On Hold": "Hold", Cancelled: "Canc", Redesigned: "Rev", "Under Review": "Review", Demolished: "Demo" };
const sscTitle = (p) => `${esc((p.city || p.country || p.region || "").toUpperCase())} | ${esc(p.name)} | ${p.height_m ? p.height_m + "m" : "—"} | ${p.floors ? p.floors + " fl" : "— fl"} | ${esc(SSC_CODE[p.status] || p.status)}`;
const vb = (v) => badge("v-" + esc(v), v || "unverified");
const sb = (s) => badge("s-" + esc(s).replace(/ /g, "."), s);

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
function newsLi(n, opts = {}) {
  return `<li>
    <a class="item-t" href="#/news/${n.id}">${esc(n.title)}</a>
    <div class="meta">
      ${n.is_breaking ? badge("brk", "BREAKING") : ""}
      ${badge("c-" + esc(n.category), n.category)} ${vb(n.verification)}
      <span>${esc(n.source_name)}</span>·<span title="${esc(n.published_at)}">${ago(n.published_at)}</span>
      ${n.city || n.country ? `·<span>${esc(n.city || n.country)}</span>` : ""}
      ${n.coverage > 1 ? `·<span>${n.coverage} sources</span>` : ""}
      ${opts.score ? badge("score", "Relevance " + n.relevance) : ""}
    </div></li>`;
}
const newsList = (items, opts) => (items && items.length ? `<ul class="list">${items.map((n) => newsLi(n, opts)).join("")}</ul>` : `<div class="empty">Nothing here yet.</div>`);
const card = (title, body, link) => `<section class="card"><h2>${esc(title)} ${link ? `<a href="${link}">View all →</a>` : ""}</h2>${body}</section>`;
const bars = (rows, key = "category") => {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return `<div class="bars">${rows.map((r) => `<div class="bar"><span>${esc(r[key] ?? r.k ?? "-")}</span><i style="width:${(r.n / max) * 100}%"></i><b>${r.n}</b></div>`).join("") || '<div class="empty">No data</div>'}</div>`;
};
const eventBody = (e) => `<b>${fmtDate(e.date)}</b> · ${esc(e.title)} <div class="meta">${vb(e.verification)} ${esc(e.city || e.country || "")}
  ${e.project_id ? `· <a href="#/projects/${e.project_id}">${esc(e.project_name || "project")}</a>` : ""}</div>
  ${e.description ? `<div class="small muted">${esc(e.description)}</div>` : ""}`;
const eventLi = (e) => `<li>${eventBody(e)}</li>`;

// ---------- views ----------
async function vDashboard() {
  const d = await api("/dashboard");
  const c = d.counts;
  const kpi = (n, l) => `<div class="card kpi"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  view.innerHTML = `
  <div class="head"><div><h1>Good day. Here's the market today.</h1>
    <div class="muted">${fmtDate(d.dates.today)} (Dubai time) · ${d.last_sync ? `Last sync ${ago(d.last_sync.finished_at)}: ${d.last_sync.inserted} new stories from ${d.last_sync.sources} sources` : "No sync yet. Run one from Sources & Admin."}</div></div>
    ${can("sync") ? `<button class="btn gold" id="syncBtn">Sync news now</button>` : ""}</div>
  <div class="grid g6">${kpi(c.today, "Stories today")}${kpi(c.yesterday, "Yesterday")}${kpi(c.week, "Last 7 days")}${kpi(c.breaking, "Breaking (24h)")}${kpi(c.projects, "Tracked projects")}${kpi(c.ideas_open, "Open content ideas")}</div>
  <div class="grid g3" style="margin-top:16px">
    ${card("Breaking & high-impact (24h)", newsList(d.breaking), "#/news?breaking=1")}
    ${card("Today's most important", newsList(d.today), "#/news")}
    ${card("High-potential content opportunities", newsList(d.opportunities, { score: 1 }) + `<p class="small muted">Highest relevance to Lyka's audience in the last 72h with no idea yet. Open one and press "Generate content ideas".</p>`)}
  </div>
  <div class="grid g3" style="margin-top:16px">
    ${card(`Tomorrow (${fmtDate(d.dates.tomorrow)}) & coming days`,
      (d.tomorrow_events.length ? `<ul class="list">${d.tomorrow_events.map(eventLi).join("")}</ul>` : `<div class="empty">No calendar events tomorrow.</div>`) +
      `<h3>Forward-looking signals in the news</h3>` + newsList(d.signals), "#/calendar")}
    ${card("Upcoming events & milestones", `<ul class="list">${d.upcoming_events.map(eventLi).join("")}</ul>`, "#/calendar")}
    ${card("AI-recommended content ideas", d.ideas.length ? `<ul class="list">${d.ideas.map((i) => `<li><a class="item-t" href="#/ideas/${i.id}">${esc(i.title)}</a><div class="meta">${badge("score", "Score " + i.score)} ${badge("", i.status)} ${badge("", i.engine)}</div></li>`).join("")}</ul>` : `<div class="empty">No ideas yet. Generate them from any news item or project.</div>`, "#/studio")}
  </div>
  <div class="grid g3" style="margin-top:16px">
    ${card("Dubai", newsList(d.dubai), "#/news?region=Dubai")}
    ${card("UAE", newsList(d.uae), "#/news?region=UAE")}
    ${card("GCC & Global", newsList(d.global), "#/news?region=Global")}
  </div>
  <div class="grid g3" style="margin-top:16px">
    ${card("Cancellations, delays & postponements (30d)", newsList(d.cancellations) + (d.stalled_projects.length ? `<h3>Tracked projects stalled or changed</h3><ul class="list">${d.stalled_projects.map((p) => `<li><a class="item-t" href="#/projects/${p.id}">${esc(p.name)}</a> ${sb(p.status)}<div class="small muted">${esc(p.change_summary || "")}</div></li>`).join("")}</ul>` : ""), "#/news?category=cancellation")}
    ${card("Recent project activity", `<ul class="list">${d.project_activity.map((e) => `<li><b>${fmtDate(e.date)}</b> · <a href="#/projects/${e.project_id}">${esc(e.project_name)}</a><div class="small">${esc(e.title)}</div><div class="meta">${vb(e.verification)} ${sb(e.status)}</div></li>`).join("")}</ul>`, "#/projects")}
    ${card("Trending topics (48h vs prior week)", d.trending.length ? `<div class="tags">${d.trending.map((t) => `<a class="chip" href="#/news?q=${encodeURIComponent(t.term)}"><span>${esc(t.term)} · ${t.mentions}${t.growth >= 2 ? " ↑" : ""}</span></a>`).join("")}</div>` : `<div class="empty">Needs more synced history.</div>`)}
  </div>
  <div class="grid g3" style="margin-top:16px">
    ${card("Summary: last 24h", bars(d.summary.day))}${card("Summary: last 7 days", bars(d.summary.week))}${card("Summary: last 30 days", bars(d.summary.month), "#/reports")}
  </div>
  ${d.market && d.market.total ? `<div class="grid g2" style="margin-top:16px">
    ${card(d.market.sales && d.market.sales.n ? `Dubai sales (DLD): ${d.market.sales.n.toLocaleString()} deals, AED ${(d.market.sales.value / 1e9).toFixed(2)} bn, ${d.market.sales.offplan_pct}% off-plan · ${esc(d.market.sales.since)} to ${esc(d.market.sales.until)}` : `DLD transactions (${d.market.total})`,
      bars(d.market.sales_by_area && d.market.sales_by_area.length ? d.market.sales_by_area : d.market.by_type), "#/admin")}
    ${card("DLD: top projects by sales", bars(d.market.top_projects || []))}
  </div>` : ""}`;
  const sb_ = $("#syncBtn");
  if (sb_) sb_.onclick = () => busy(sb_, async () => { const r = await api("/sync", { method: "POST" }); toast(r.skipped || `Sync done: ${r.inserted} new, ${r.duplicates} duplicates merged, ${r.errors} feed errors`); vDashboard(); });
}

async function vNews(params) {
  const q = new URLSearchParams(params);
  const d = await api("/news?" + q.toString());
  const sel = (name, facet, label) => `<label>${label}<select name="${name}"><option value="">All</option>${d.facets[facet].map((f) => `<option ${q.get(name) === f.k ? "selected" : ""}>${esc(f.k)}</option>`).join("")}</select></label>`;
  const page = +(q.get("page") || 1), pages = Math.max(1, Math.ceil(d.total / d.size));
  view.innerHTML = `
  <div class="head"><div><h1>News & Updates</h1><div class="muted">${d.total} stories${q.get("q") ? ` matching "${esc(q.get("q"))}"` : ""}. Duplicate reports are merged; the source count shows corroboration.</div></div></div>
  <form class="filters card" id="nf">
    <label>Search<input name="q" value="${esc(q.get("q") || "")}" placeholder="keywords"></label>
    ${sel("region", "region", "Region")}${sel("category", "category", "Category")}${sel("verification", "verification", "Verification")}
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
  const yes = (b) => (b ? "✅ Yes" : "No");
  const eng = { claude: "Claude AI", oss: "Open-source AI" }[i.engine] || "Rules engine";
  return `<div class="card" style="margin-top:12px" data-idea="${i.id}" ${p.ai_pending ? 'data-pending="1"' : ""}>
    <div class="row"><h2 style="margin:0">${esc(p.topic_title || i.title)}</h2><span class="right">${badge("score", "Score " + i.score)} ${badge("", eng + (p.engine_model ? " · " + p.engine_model : ""))} ${badge("", i.status)}</span></div>
    ${p.ai_pending ? `<div class="pending">⏳ ${esc(ME.ai_label || "AI")} is writing a tailored version around these figures. It usually takes 1–3 minutes, and this card updates by itself. Below is the instant version.</div>` : ""}
    ${p.engine_note ? `<p class="small muted">${esc(p.engine_note)}</p>` : ""}
    ${(p.unchecked_figures || []).length ? `<div class="warnbox">⚠️ The AI used figures not found in the sources: <b>${p.unchecked_figures.map(esc).join(", ")}</b>. Check or remove them before publishing.</div>` : ""}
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
    <div class="meta">${n.is_breaking ? badge("brk", "BREAKING") : ""} ${badge("c-" + esc(n.category), n.category)} ${vb(n.verification)} ${badge("", n.region)} ${n.tags ? n.tags.split(",").map((t) => badge("", t)).join(" ") : ""}</div></div>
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
    ((tree[country] ||= {})[city] ||= []).push(p);
  });
  const order = ["UAE", "Saudi Arabia", "Qatar", "Malaysia"];
  const countries = Object.keys(tree).sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99) || a.localeCompare(b));
  return countries.map((country) => {
    const cities = Object.entries(tree[country]).sort((a, b) => b[1].length - a[1].length);
    const total = cities.reduce((n, [, ps]) => n + ps.length, 0);
    return `<section class="card" style="margin-bottom:14px"><h2>${esc(country)} <span class="muted small">${total} project${total > 1 ? "s" : ""}</span></h2>
      ${cities.map(([city, ps]) => `<h3>${esc(city)} <span class="muted small">${ps.length}</span></h3><ul class="list">
        ${ps.sort((a, b) => (b.height_m || 0) - (a.height_m || 0)).map((p) => `<li><a class="item-t" href="#/projects/${p.id}" style="font-family:ui-monospace,monospace">${sscTitle(p)}</a>
          <div class="meta">${sb(p.status)} ${vb(p.verification)} ${esc(p.developer || "")} ${p.news_count ? "· " + p.news_count + " news" : ""}</div></li>`).join("")}</ul>`).join("")}</section>`;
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
    ${can("projects") ? `<button class="btn gold" id="newP">+ Add project</button>` : ""}</div></div>
  <form class="filters card" id="pf"><input type="hidden" name="view" value="${esc(q.get("view") || "")}"><label>Search<input name="q" value="${esc(q.get("q") || "")}" placeholder="name, developer, city"></label>
    ${sel("region", "Region")}${sel("country", "Country")}${sel("status", "Status")}${sel("category", "Category")}${sel("verification", "Verification")}
    <label>Sort<select name="sort">${[["", "Recently updated"], ["height", "Height"], ["name", "Name"], ["completion", "Completion"]].map(([v, l]) => `<option value="${v}" ${q.get("sort") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <button class="btn primary">Apply</button> <a class="btn" href="#/projects">Reset</a></form>
  ${tall.length ? `<div class="card" style="margin-bottom:16px"><h2>Height diagram</h2><div class="sky">${tall.map((p) => `<div><b>${p.height_m}m</b><i style="height:${(p.height_m / maxH) * 170}px"></i><a href="#/projects/${p.id}">${esc(p.name)}</a></div>`).join("")}</div></div>` : ""}
  ${byLocation ? locationView(d.items) : `<div class="card"><table><thead><tr><th>Project (city | name | height | floors | status)</th><th>Developer</th><th>Status</th><th>Value</th><th>Completion</th><th>News</th></tr></thead><tbody>
  ${d.items.map((p) => `<tr><td><a class="item-t" href="#/projects/${p.id}">${esc(p.name)}</a><div class="small muted" style="font-family:ui-monospace,monospace">${sscTitle(p)}</div></td><td>${esc(p.developer || "")}</td>
    <td>${sb(p.status)} ${vb(p.verification)}</td><td>${money(p.value_usd)}</td><td>${esc(p.completion_on || "-")}</td><td>${p.news_count}</td></tr>`).join("")}
  </tbody></table></div>`}`;
  $("#pf").onsubmit = (e) => { e.preventDefault(); location.hash = "#/projects?" + new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v)).toString(); };
  autoApply($("#pf"));
  const np = $("#newP"); if (np) np.onclick = () => projectForm(null);
}

function projectForm(p) {
  const f = (k, label, type = "text", wide) => `<label class="${wide ? "wide" : ""}">${label}${type === "area" ? `<textarea name="${k}">${esc(p?.[k] ?? "")}</textarea>` : `<input name="${k}" type="${type}" step="any" value="${esc(p?.[k] ?? "")}">`}</label>`;
  const dlg = document.createElement("dialog");
  dlg.innerHTML = `<form class="form" method="dialog"><h2 class="wide">${p ? "Edit project" : "New project"}</h2>
    ${f("name", "Name *")}${f("city", "City")}${f("country", "Country")}
    <label>Region<select name="region">${["Dubai", "UAE", "GCC", "Global"].map((r) => `<option ${p?.region === r ? "selected" : ""}>${r}</option>`).join("")}</select></label>
    ${f("location", "Location / district")}${f("developer", "Developer")}${f("architect", "Architect")}${f("contractor", "Contractor")}${f("category", "Category")}
    <label>Status<select name="status">${ME.statuses.map((s) => `<option ${(p?.status || "Proposed") === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
    <label>Verification<select name="verification">${ME.verifications.map((s) => `<option ${(p?.verification || "reported") === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
    ${f("height_m", "Height (m)", "number")}${f("floors", "Floors", "number")}${f("value_usd", "Est. value (US$)", "number")}
    ${f("announced_on", "Announced (YYYY-MM-DD)")}${f("start_on", "Construction start")}${f("completion_on", "Expected completion")}
    <label class="wide">Image URL, or upload a file<input name="image_url" type="text" value="${esc(p?.image_url ?? "")}"><input type="file" id="imgUp" accept="image/*" style="margin-top:6px"><span class="small muted" id="upMsg"></span></label>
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
    try {
      const r = await api(p ? `/projects/${p.id}` : "/projects", { method: p ? "PUT" : "POST", body });
      dlg.remove(); toast("Project saved"); location.hash = "#/projects/" + r.id; route();
    } catch (err) { $("#pErr", dlg).textContent = err.message; }
  };
  dlg.addEventListener("close", () => dlg.remove());
}

async function vProject(id) {
  const p = await api("/projects/" + id);
  const fact = (l, v) => `<div class="fact"><div class="l">${l}</div><div class="n">${v || "-"}</div></div>`;
  const story = [["What was originally planned", p.original_plan], ["What has changed", p.change_summary], ["Why it changed", p.change_reason],
    ["Who made the decision", p.decision_by], ["Alternative development", p.alternative], ["Current status", p.status], ["Expected future developments", p.future_outlook]].filter(([, v]) => v);
  view.innerHTML = `
  <div class="head"><div><a href="#/projects">← Projects</a><h1>${esc(p.name)}</h1>
    <div class="small muted" style="font-family:ui-monospace,monospace;margin:2px 0 4px">${sscTitle(p)}</div>
    <div class="meta">${sb(p.status)} ${vb(p.verification)} ${p.aliases ? `<span>Also known as: ${esc(p.aliases.replace(/\|/g, ", "))}</span>` : ""}</div></div>
    <div class="row">${can("ideas") ? `<button class="btn gold" id="gen">Generate content ideas</button>` : ""}${can("projects") ? `<button class="btn" id="edit">Edit / change status</button>` : ""}</div></div>
  ${p.image_url ? `<img src="${safeUrl(p.image_url)}" alt="${esc(p.name)}" style="max-height:280px;border-radius:10px;margin-bottom:12px">` : ""}
  <div class="facts">${fact("Location", esc([p.location, p.city, p.country].filter(Boolean).join(", ")))}${fact("Developer", esc(p.developer))}${fact("Category", esc(p.category))}${fact("Architect", esc(p.architect))}
    ${fact("Contractor", esc(p.contractor))}${fact("Height / floors", p.height_m ? `${p.height_m} m${p.floors ? " · " + p.floors + " floors" : ""}` : "")}${fact("Estimated value", money(p.value_usd))}${fact("Announced", esc(p.announced_on))}
    ${fact("Construction start", esc(p.start_on))}${fact("Expected completion", esc(p.completion_on))}${fact("Record updated", esc(fmtDate(p.updated_at)))}${fact("Linked news", p.news.length)}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Overview</h2><p>${esc(p.description)}</p>
      ${story.length ? `<h3>Project story & changes</h3><div class="story">${story.map(([l, v]) => `<div class="fact"><div class="l">${l}</div>${esc(v)}</div>`).join("")}</div>` : ""}
      <h3>Sources</h3><ul>${p.sources.map((s) => `<li class="small">${/^https?:/.test(s) ? `<a href="${safeUrl(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : esc(s)}</li>`).join("")}</ul></div>
    <div class="card"><h2>History & timeline ${can("projects") ? `<button class="btn small" id="addEv">+ Add update / photo</button>` : ""}</h2>
      <div class="timeline">${p.events.map((e) => `<div class="tl t-${esc(e.type)}"><b>${esc(e.date)}</b> · ${esc(e.title)} <div class="meta">${badge("", e.type.replace(/_/g, " "))} ${vb(e.verification)} ${e.source_url ? `<a href="${safeUrl(e.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>` : ""}</div>${e.detail ? `<div class="small">${esc(e.detail)}</div>` : ""}
        ${e.image_url ? `<a href="${safeUrl(e.image_url)}" target="_blank" rel="noopener noreferrer"><img src="${safeUrl(e.image_url)}" alt="${esc(e.title)}" style="max-width:220px;max-height:160px;border-radius:8px;margin-top:6px;display:block"></a>` : ""}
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
  view.querySelectorAll("[data-evidea]").forEach((b) => (b.onclick = () => busy(b, async () => {
    const idea = await api(`/projects/${id}/events/${b.dataset.evidea}/ideas`, { method: "POST" });
    toast("Content ideas created for this update"); location.hash = "#/ideas/" + idea.id;
  })));
  const ae = $("#addEv"); if (ae) ae.onclick = () => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<form class="form"><h2 class="wide">Add project update / construction photo</h2><label>Date *<input type="date" name="date" required value="${new Date().toISOString().slice(0, 10)}"></label>
      <label>Type<select name="type">${["construction_progress", "update", "announced", "approved", "construction_start", "topped_out", "completed", "on_hold", "resumed", "cancelled", "redesign", "renamed", "milestone"].map((t) => `<option>${t}</option>`).join("")}</select></label>
      <label>Verification<select name="verification">${ME.verifications.map((v) => `<option ${v === "reported" ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="wide">Title *<input name="title" required placeholder="e.g. Now at 42 of 80 floors"></label><label class="wide">Detail<textarea name="detail"></textarea></label><label class="wide">Source URL<input type="url" name="source_url"></label>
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

async function vCalendar() {
  const d = await api("/events?from=2000-01-01");
  const today = new Date().toISOString().slice(0, 10);
  const groups = {};
  d.items.forEach((e) => (groups[e.date.slice(0, 7)] ||= []).push(e));
  view.innerHTML = `
  <div class="head"><div><h1>Upcoming & Calendar</h1><div class="muted">Scheduled events, project milestones, expected completions, and forward-looking news signals.</div></div>
    ${can("projects") ? `<button class="btn gold" id="addE">+ Add event</button>` : ""}</div>
  <div class="grid g2">
    <div class="card"><h2>Events by month</h2>${Object.entries(groups).map(([m, es]) => `<h3>${new Date(m + "-01").toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</h3>
      <ul class="list">${es.map((e) => `<li style="${e.date < today ? "opacity:.55" : ""}">${eventBody(e)} ${can("projects") ? `<button class="btn small" data-del="${e.id}">Remove</button>` : ""}</li>`).join("")}</ul>`).join("") || '<div class="empty">No events.</div>'}</div>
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
    return `<div class="col"><h3>${l}<span class="muted">${its.length}</span></h3>${its.map((i) => `<div class="ticket"><a class="item-t" href="#/ideas/${i.id}">${esc(i.title)}</a>
      <div class="meta">${badge("score", i.score)} ${badge("", i.engine)} ${i.assignee ? "· " + esc(i.assignee) : ""}</div>
      <div class="small muted">${esc(i.news_title || i.project_name || "")}</div>${k === "published" ? `<div class="small">Reach ${i.reach} · Leads ${i.leads}</div>` : ""}
      ${can("ideas") ? `<select data-move="${i.id}" aria-label="Move idea">${Object.entries(cols).map(([v, t]) => `<option value="${v}" ${v === k ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}</div>`).join("") || '<div class="empty small">Empty</div>'}</div>`;
  }).join("")}</div>`;
  view.querySelectorAll("[data-move]").forEach((s) => (s.onchange = async () => { try { await api("/ideas/" + s.dataset.move, { method: "PUT", body: { status: s.value } }); vStudio(); } catch (e) { toast(e.message); } }));
}

async function vIdea(id) {
  const i = await api("/ideas/" + id);
  view.innerHTML = `<a href="#/studio">← Content Studio</a>
    ${i.news_id ? `<div class="muted">From news item <a href="#/news/${i.news_id}">#${i.news_id}</a></div>` : i.project_id ? `<div class="muted">From project <a href="#/projects/${i.project_id}">#${i.project_id}</a></div>` : ""}
    ${can("ideas") ? `<form class="card form" id="wf" style="margin-top:12px"><h2 class="wide">Workflow & performance</h2>
      <label>Status<select name="status">${ME.idea_statuses.map((s) => `<option ${s === i.status ? "selected" : ""}>${s}</option>`).join("")}</select></label>
      <label>Assignee<input name="assignee" value="${esc(i.assignee || "")}"></label>
      <label>Platform<select name="platform">${["", "Instagram Reels", "YouTube", "YouTube Shorts", "TikTok", "Facebook", "LinkedIn", "X"].map((p) => `<option ${p === (i.platform || "") ? "selected" : ""}>${p}</option>`).join("")}</select></label>
      <label class="wide">Published URL<input name="published_url" type="url" value="${esc(i.published_url || "")}"></label>
      <label>Reach<input name="reach" type="number" min="0" value="${i.reach}"></label><label>Engagement<input name="engagement" type="number" min="0" value="${i.engagement}"></label><label>Leads<input name="leads" type="number" min="0" value="${i.leads}"></label>
      <label class="wide">Notes<textarea name="notes">${esc(i.notes || "")}</textarea></label>
      <div class="wide row"><button class="btn primary">Save</button>
        <button class="btn" type="button" id="pull">↻ Pull live stats from platform</button>
        <span class="small muted">${i.metrics_updated_at ? "Live stats updated " + ago(i.metrics_updated_at.replace(" ", "T") + "Z") + (i.metric_platform ? " from " + esc(i.metric_platform) : "") : "Put a YouTube or Instagram URL above, then pull. Needs the connector configured in Admin."}</span></div></form>` : ""}
    ${i.metric_history && i.metric_history.length > 1 ? `<div class="card" style="margin-top:12px"><h2>Performance over time</h2><table><thead><tr><th>When</th><th>Reach</th><th>Engagement</th><th>Source</th></tr></thead><tbody>${i.metric_history.map((h) => `<tr><td>${esc(new Date(h.date.replace(" ", "T") + "Z").toLocaleString("en-GB"))}</td><td>${h.reach}</td><td>${h.engagement}</td><td>${esc(h.source)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    ${ideaBlock(i)}`;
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
  const sbn = $("#syncBtn"); if (sbn) sbn.onclick = () => busy(sbn, async () => { const r = await api("/sync", { method: "POST" }); toast(r.skipped || `Sync done: ${r.inserted} new`); vAdmin(); });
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

// Ideas being rewritten by an AI engine in the background: refresh each card when its rewrite lands.
setInterval(async () => {
  for (const el of document.querySelectorAll("[data-pending]")) {
    try {
      const i = await api("/ideas/" + el.dataset.idea);
      if (i.payload && !i.payload.ai_pending && el.isConnected) {
        const tmp = document.createElement("div"); tmp.innerHTML = ideaBlock(i);
        const card = tmp.firstElementChild; el.replaceWith(card); wireIdeaButtons(card, route); toast("AI version ready");
      }
    } catch (e) { /* try again next tick */ }
  }
}, 8000);

// ---------- router & session ----------
async function route() {
  const [path, qs] = location.hash.slice(2).split("?");
  const parts = path.split("/");
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.r === (parts[0] === "ideas" ? "studio" : parts[0])));
  view.innerHTML = `<div class="empty">Loading…</div>`;
  window.scrollTo(0, 0);
  try {
    const p = qs || "";
    if (!parts[0]) await vDashboard();
    else if (parts[0] === "news") await (parts[1] ? vNewsItem(parts[1]) : vNews(p));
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
  $("#who").innerHTML = `<b style="color:#fff">${esc(ME.name)}</b><div class="small">${esc(ME.role)}</div>`;
  $("#engine").textContent = "AI: " + (ME.ai_label || ME.ai_engine) + (ME.ai_engine === "rules" ? " (start Ollama or set ANTHROPIC_API_KEY)" : "");
  route();
  // Real-time: the server pushes an event when a sync stores new stories.
  const es = new EventSource("/api/stream");
  es.addEventListener("news", () => { toast("New stories arrived"); if (!location.hash.slice(2)) vDashboard(); });
}

$("#loginForm").onsubmit = async (e) => {
  e.preventDefault();
  try { await api("/login", { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); $("#loginErr").textContent = ""; start(); }
  catch (err) { $("#loginErr").textContent = err.message; }
};
$("#logout").onclick = async () => { await api("/logout", { method: "POST" }); location.reload(); };
$("#globalSearch").onsubmit = (e) => { e.preventDefault(); location.hash = "#/news?q=" + encodeURIComponent(e.target.q.value); };
window.addEventListener("hashchange", () => ME && route());
start();
